"""
Lanzar una conversión, seguirla por señales y recoger su resultado.

Se mezcla en `Ventana` (ventana.py); todos los métodos usan `self` de la ventana.
"""

from __future__ import annotations

import copy
import html
import re
from datetime import datetime
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, QTimer, Slot
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMessageBox, QPushButton,
)

import ajustes as aj
import estilo
import vocabulario as voc
from motor import catalogo
from dialogos import (
    DialogoNuevaPlantilla,
)
from motor import ErrorDeUso
from motor import pdf_a_pptx as nucleo
from repaso import DialogoRepaso
from trabajador import Peticion, Trabajador
from ventana_comun import en_hilo_principal



def _para_shell(texto: str) -> str:
    """El texto, dentro de comillas dobles de shell: escapa lo que las rompería."""
    for caracter in ("\\", '"', "$", "`"):
        texto = texto.replace(caracter, "\\" + caracter)
    return texto


class ConversionMixin:
    """Lanzar una conversión, seguirla por señales y recoger su resultado."""

    def _orden_de_entrada_y_salida(self) -> list[str]:
        """Las partes de la orden sobre qué se convierte y dónde se guarda."""
        partes = ["python -m motor"]
        pdf = self.campo_pdf.text().strip()
        if pdf:
            partes.append(f'"{pdf}"')
        if self.casilla_desde_pptx.isChecked():
            partes.append("--desde-pptx")
        if self.casilla_ecuaciones.isChecked():
            partes.append("--ecuaciones-editables")
        nombre = self.campo_nombre.text().strip()
        carpeta = self.campo_carpeta.text().strip()
        if nombre:
            partes.append(f'-o "{Path(carpeta) / nombre}"' if carpeta else f'-o "{nombre}"')
        # Solo si hay entre qué elegir: si no, --clave sería ruido. Las del
        # llavero no se nombran: la línea de órdenes no lo lee.
        if self.combo_clave.count() > 1 and self.combo_clave.currentIndex() > 0 \
                and not self._clave_elegida().startswith("llavero"):
            partes.append(f"--clave {self._clave_elegida()}")
        return partes

    def _orden_del_modelo(self) -> list[str]:
        """Las partes de la orden sobre el modelo y sus parámetros."""
        partes = [
            f"--modelo {self.combo_modelo.currentText().strip()}",
            f"--effort {voc.valor(self.combo_effort)}",
            f"--max-tokens {self.spin_tokens.value()}",
            f"--modo {self.combo_modo.currentData()}",
            f"--paginas-por-lote {self.spin_lote.value()}",
            f"--max-diapositivas {self.spin_diapositivas.value()}",
        ]
        propios = self._parametros_del_proveedor()
        if propios["detalle_pdf"] != "auto":
            partes.append(f"--detalle-pdf {propios['detalle_pdf']}")
        if propios["verbosidad"] != "auto":
            partes.append(f"--verbosidad {propios['verbosidad']}")
        if propios["servicio"] != "estandar":
            partes.append(f"--servicio {propios['servicio']}")
        if propios["modo_pro"]:
            partes.append("--modo-pro")
        return partes

    def _orden_del_aspecto_y_el_texto(self) -> list[str]:
        """Las partes de la orden sobre páginas, plantilla, idioma, público y tono."""
        partes: list[str] = []
        if self.campo_paginas.text().strip():
            partes.append(f"--paginas {self.campo_paginas.text().strip()}")
        if self._plantilla_elegida():
            partes.append(f"--plantilla {self._plantilla_elegida()}")
        if self.color_elegido:
            partes.append(f"--color {self.color_elegido}")
        for texto, opcion in (
            (self._idioma(), "--idioma"),
            (self.campo_publico.text().strip(), "--publico"),
            (self.campo_tono.text().strip(), "--tono"),
        ):
            if texto:
                partes.append(f'{opcion} "{_para_shell(texto)}"')
        return partes

    def _orden_de_las_casillas(self) -> list[str]:
        """Las partes de la orden que salen de las casillas (notas, figuras, plan, verificación…)."""
        partes: list[str] = []
        for casilla, opcion in (
            (self.casilla_notas, "--sin-notas"),
            (self.casilla_indice, "--sin-indice"),
            (self.casilla_cierre, "--sin-cierre"),
        ):
            if not casilla.isChecked():
                partes.append(opcion)
        if self.casilla_figuras.isChecked():
            partes.append("--figuras-hueco" if self.casilla_hueco.isChecked() else "--figuras")
            if self.casilla_svg.isChecked() and not self.casilla_hueco.isChecked():
                partes.append("--figuras-vectoriales")
        if self.casilla_planificar.isChecked():
            partes.append("--planificar")
        if not self.casilla_verificar.isChecked():
            partes.append("--sin-verificar")
        return partes

    def _orden_de_los_ajustes(self) -> list[str]:
        """Las partes de la orden que salen de los ajustes, las instrucciones y el guion."""
        partes: list[str] = []
        if int(self.ajustes.obtener("lotes_paralelo")) > 0:
            partes.append(f"--lotes-a-la-vez {int(self.ajustes.obtener('lotes_paralelo'))}")
        instrucciones = self.campo_instrucciones.toPlainText().strip()
        if instrucciones:
            partes.append(f'--instrucciones "{_para_shell(instrucciones)}"')
        tope = float(self.ajustes.obtener("tope_coste"))
        if tope > 0:
            partes.append(f"--tope-coste {tope:g}")
        if self.casilla_guion.isChecked():
            partes.append("--guion-salida guion.json")
        return partes

    def _orden_equivalente(self) -> str:
        """La misma conversión, escrita para la línea de órdenes."""
        entrada = self._orden_de_entrada_y_salida()
        partes = [
            *entrada,
            *self._orden_del_modelo(),
            *self._orden_del_aspecto_y_el_texto(),
            *self._orden_de_las_casillas(),
            *self._orden_de_los_ajustes(),
        ]
        return " \\\n  ".join(partes)

    def _peticion_base(self) -> Peticion:
        """Parte común de cualquier petición: parámetros y entorno."""
        modelo = self.combo_modelo.currentText().strip()
        clave, _ = aj.clave_elegida(
            self.carpeta_app, self._clave_elegida(), catalogo.proveedor_de(modelo)
        )
        nombre = self.campo_nombre.text().strip()
        carpeta = self.campo_carpeta.text().strip()
        salida = Path(carpeta) / nombre if (carpeta and nombre) else (Path(nombre) if nombre else None)
        return Peticion(
            salida=salida,
            guardar_guion=self.casilla_guion.isChecked(),
            modelo=modelo,
            effort=voc.valor(self.combo_effort),
            **self._parametros_del_proveedor(),
            max_tokens=self.spin_tokens.value(),
            modo=str(self.combo_modo.currentData()),
            paginas=self._rango_paginas(),
            paginas_por_lote=self.spin_lote.value(),
            max_diapositivas=self.spin_diapositivas.value(),
            idioma=self._idioma(),
            publico=self.campo_publico.text().strip(),
            tono=self.campo_tono.text().strip(),
            notas=self.casilla_notas.isChecked(),
            indice=self.casilla_indice.isChecked(),
            cierre=self.casilla_cierre.isChecked(),
            figuras=self.casilla_figuras.isChecked(),
            figuras_hueco=self.casilla_hueco.isChecked() and self.casilla_figuras.isChecked(),
            figuras_vectoriales=self.casilla_svg.isChecked() and self.casilla_figuras.isChecked()
            and not self.casilla_hueco.isChecked(),
            planificar=self.casilla_planificar.isChecked(),
            verificar=self.casilla_verificar.isChecked(),
            lotes_paralelo=int(self.ajustes.obtener("lotes_paralelo")),
            ecuaciones_editables=self.casilla_ecuaciones.isChecked(),
            parar_en_guion=self.casilla_repaso.isChecked(),
            bloques=list(self.bloques),
            extras=self._extras_elegidos(),
            preguntas=self.spin_preguntas.value(),
            preguntas_destino=str(self.combo_preguntas.currentData() or "diapositivas"),
            figuras_excluidas=set(self.figuras_excluidas),
            figuras_elegidas=dict(self.figuras_elegidas),
            instrucciones=self.campo_instrucciones.toPlainText().strip(),
            tope_coste=float(self.ajustes.obtener("tope_coste")),
            plantilla=self._plantilla_elegida(),
            color=self.color_elegido,
            contrasena=self.campo_contrasena.text(),
            clave_api=clave,
            autoria=self.ajustes.autoria(),
            carpeta_plantillas=self.ajustes.carpeta("carpeta_plantillas"),
            carpeta_salidas=Path(carpeta).expanduser() if carpeta else None,
        )

    def _rango_paginas(self) -> tuple[int, int] | None:
        """Interpreta el campo «Páginas» («8-30», «7» o vacío)."""
        texto = self.campo_paginas.text().strip()
        if not texto:
            return None
        coincidencia = re.fullmatch(r"\s*(\d+)\s*(?:[-:]\s*(\d+))?\s*", texto)
        if not coincidencia:
            raise ErrorDeUso(f"El rango de páginas no se entiende: {texto!r}. Usa «8-30» o «7».")
        primera = int(coincidencia.group(1))
        ultima = int(coincidencia.group(2) or primera)
        if primera < 1 or ultima < primera:
            raise ErrorDeUso(f"Rango de páginas inválido: {texto!r}.")
        return primera, ultima

    def convertir(self) -> None:
        self._lanzar_conversion("convertir")

    def solo_guion(self) -> None:
        self._lanzar_conversion("guion")

    def regenerar(self) -> None:
        """Repite la conversión desde cero, sin reutilizar caché ni guion previo."""
        self._lanzar_conversion("convertir", regenerar=True)

    def _lanzar_conversion(self, tarea: str, regenerar: bool = False) -> None:
        if self._ocupado():
            return
        pdf = self.campo_pdf.text().strip()
        if not pdf:
            QMessageBox.information(self, "Falta el PDF", "Elige primero un PDF que convertir.")
            return
        copiar = self.casilla_desde_pptx.isChecked()
        if copiar and tarea == "guion":
            QMessageBox.information(
                self,
                "Sin guion",
                "Al copiar un PowerPoint no hay guion. Pulsa «Convertir», o desmarca\n"
                "«El PDF viene de un PowerPoint».",
            )
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            return
        if copiar:
            if peticion.ecuaciones_editables and not peticion.clave_api:
                QMessageBox.information(
                    self,
                    "Sin clave de API",
                    "Para leer las ecuaciones hace falta una clave de API. Ponla en las preferencias\n"
                    "o desmarca «Ecuaciones editables».",
                )
                return
            peticion.tarea = "copiar"
            peticion.regenerar = regenerar
            peticion.pdf = Path(pdf).expanduser()
            self._guardar_valores()
            self._arrancar(peticion, "Copiando las diapositivas")
            return
        if not peticion.clave_api:
            self._avisar_sin_clave()
            return
        peticion.tarea = tarea
        peticion.regenerar = regenerar
        peticion.pdf = Path(pdf).expanduser()
        self._actualizar_prevision()  # el historial puede haber cambiado
        if not self._confirmar_coste():
            return
        self._guardar_valores()
        self._arrancar(peticion, "Convirtiendo" if tarea == "convertir" else "Generando el guion")

    def desde_guion(self) -> None:
        """Monta una presentación a partir de un guion ya revisado."""
        if self._ocupado():
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige un guion", self._carpeta_de_guiones(), "Guiones (*.json)"
        )
        if not ruta:
            return
        peticion = self._peticion_base()
        peticion.tarea = "desde_guion"
        peticion.guion = Path(ruta)
        if not self.campo_nombre.text().strip():
            peticion.salida = None
        self._arrancar(peticion, "Montando la presentación")

    def unir_varios_pdf(self) -> None:
        """Junta varios PDF y deja el resultado puesto como entrada."""
        if self._ocupado():
            return
        elegidos, _ = QFileDialog.getOpenFileNames(
            self, "Elige los PDF que quieres unir",
            str(self.ajustes.obtener("ultima_carpeta_pdf")), "Documentos PDF (*.pdf)",
        )
        if not elegidos:
            return
        rutas = sorted((Path(r) for r in elegidos), key=lambda r: r.name.lower())
        destino, _ = QFileDialog.getSaveFileName(
            self, "Guardar el PDF unido como",
            str(rutas[0].with_name(f"{rutas[0].stem}-unido.pdf")), "Documentos PDF (*.pdf)",
        )
        if not destino:
            return
        try:
            unido = nucleo.unir_pdfs(rutas, Path(destino))
        except (nucleo.ErrorDeUso, OSError) as exc:
            QMessageBox.warning(self, "Unir PDF", str(exc))
            return
        self.cargar_pdf(unido)
        self._al_registrar(f"✓ {len(rutas)} PDF unidos en {unido.name}: " + ", ".join(r.name for r in rutas))

    def traducir_un_guion(self) -> None:
        """Traduce un guion ya hecho y monta la presentación en ese idioma."""
        if self._ocupado():
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige el guion que quieres traducir", self._carpeta_de_guiones(), "Guiones (*.json)"
        )
        if not ruta:
            return
        idioma, vale = QInputDialog.getItem(
            self, "Traducir", "Idioma de la traducción:",
            ["inglés", "valenciano", "francés", "alemán", "italiano", "portugués", "español"], 0, True,
        )
        if not vale or not idioma.strip():
            return
        peticion = self._peticion_base()
        if not peticion.clave_api:
            self._avisar_sin_clave()
            return
        peticion.tarea = "traducir"
        peticion.guion = Path(ruta)
        peticion.idioma = idioma.strip()
        peticion.salida = None
        self._arrancar(peticion, "Traduciendo")

    def modificar_un_guion(self) -> None:
        """Aplica un cambio escrito con palabras a todo un guion."""
        if self._ocupado():
            return
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige el guion que quieres modificar", self._carpeta_de_guiones(), "Guiones (*.json)"
        )
        if not ruta:
            return
        orden, vale = QInputDialog.getText(
            self, "Modificar el guion",
            "¿Qué quieres cambiar en todas las diapositivas?\n"
            "(por ejemplo: «pon los títulos en forma de pregunta» o «acorta los puntos»)\n"
            "Se hace una consulta por diapositiva con texto; el código y las tablas no se tocan.",
        )
        if not vale or not orden.strip():
            return
        peticion = self._peticion_base()
        if not peticion.clave_api:
            self._avisar_sin_clave()
            return
        peticion.tarea = "modificar"
        peticion.guion = Path(ruta)
        peticion.orden = orden.strip()
        peticion.salida = None
        self._arrancar(peticion, "Modificando el guion")

    def comparar_modelos_con_el_pdf(self) -> None:
        """Convierte el PDF puesto con el modelo elegido y con otro."""
        if self._ocupado():
            return
        pdf = self.campo_pdf.text().strip()
        if not pdf:
            QMessageBox.information(self, "Comparar", "Elige antes un PDF.")
            return
        peticion = self._peticion_base()
        if not peticion.clave_api:
            self._avisar_sin_clave()
            return
        otros = [m for m in nucleo.MODELOS if m != peticion.modelo]
        otro, vale = QInputDialog.getItem(
            self, "Comparar", f"Además de {peticion.modelo}, convertir con:", otros, 0, False
        )
        if not vale:
            return
        if QMessageBox.question(
            self, "Comparar", "Se hacen dos conversiones completas y se pagan las dos. ¿Sigo?"
        ) != QMessageBox.StandardButton.Yes:
            return
        peticion.tarea = "comparar"
        peticion.comparar_con = otro
        peticion.pdf = Path(pdf).expanduser()
        self._arrancar(peticion, "Comparando")

    def crear_plantilla(self) -> None:
        """Deduce una plantilla a partir de una presentación existente."""
        if self._ocupado():
            return
        carpeta = self.ajustes.carpeta("carpeta_plantillas")
        if carpeta is None:
            QMessageBox.information(
                self,
                "Plantillas",
                "Para guardar plantillas tuyas hace falta una carpeta propia: "
                "las que vienen con el programa no se tocan.\n\nElígela en "
                "Preferencias → Carpetas.",
            )
            return
        dialogo = DialogoNuevaPlantilla(self, carpeta)
        if not dialogo.exec():
            return
        origen, nombre = dialogo.datos()
        peticion = self._peticion_base()
        peticion.tarea = "crear_plantilla"
        peticion.origen_plantilla = origen
        peticion.nombre_plantilla = nombre
        self._arrancar(peticion, "Analizando la presentación")

    def _ocupado(self) -> bool:
        if self.hilo is not None and self.hilo.isRunning():
            QMessageBox.information(
                self, "Un momento", "Ya hay una conversión en marcha. Espera o púlsale a «Cancelar»."
            )
            return True
        return False

    def _arrancar(self, peticion: Peticion, titulo: str, continuar: bool = False) -> None:
        """
        Monta el hilo, conecta las señales y pone la interfaz en marcha.

        `continuar` es el montaje que viene después de repasar el guion: sigue
        en el mismo registro y suma al tiempo de las consultas.
        """
        if continuar:
            peticion.segundos_previos = self._acumulado
            self._al_registrar("")
        else:
            self.registro.clear()
            self.accion_ver_registro.setChecked(True)  # al empezar, el registro se ve
            self._acumulado = 0.0
            peticion.segundos_previos = 0.0
            self._avisos_conversion = []
            self.tarjeta.setVisible(False)
            self._olvidar_guion_por_repasar()
        self.ultima_salida = None
        self._t_inicio = time.monotonic()
        self._reloj.start()
        self.boton_abrir.setEnabled(False)
        self.boton_finder.setEnabled(False)
        self.boton_diapositivas.setEnabled(False)
        self.vista_resultado = None
        self._bloquear(True)
        self.barra.setVisible(True)
        # Determinada y a cero, no «indeterminada» (rango 0-0): la barra ocupada
        # de macOS lleva una animación de Qt que, con Python 3.15 y PySide6 6.12,
        # tumbaba el programa con un fallo de segmento mientras el hilo trabajaba.
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.barra.setFormat("%p% · Empezando")
        self._poner_estado(f"{titulo}…", "acento")
        self.statusBar().showMessage(f"{titulo}…")

        self.hilo = QThread(self)
        self.trabajador = Trabajador(peticion)
        self.trabajador.moveToThread(self.hilo)
        self.hilo.started.connect(self.trabajador.ejecutar)
        # Las ranuras están en una mezcla, no en un QObject: se fuerza el hilo
        # principal (ver ventana_comun._Despachador).
        en_hilo_principal(self.trabajador.registro, self._al_registrar)
        en_hilo_principal(self.trabajador.paso, self._al_paso)
        en_hilo_principal(self.trabajador.terminado, self._al_terminar)
        en_hilo_principal(self.trabajador.fallo, self._al_fallar)
        en_hilo_principal(self.trabajador.detenido, self._al_detener)
        en_hilo_principal(self.trabajador.parado_por_coste, self._al_parar_por_coste)
        for senal in (
            self.trabajador.terminado,
            self.trabajador.fallo,
            self.trabajador.detenido,
            self.trabajador.parado_por_coste,
        ):
            senal.connect(self.hilo.quit)
        en_hilo_principal(self.hilo.finished, self._al_acabar_hilo)
        self._marcar("Reanudado" if continuar else "Inicio")
        self.hilo.start()

    def _marcar(self, etiqueta: str, total: str = "") -> None:
        """Una línea del registro con la fecha y la hora: inicio o fin."""
        ahora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        extra = f" · Tiempo total: {total}" if total else ""
        if etiqueta == "Reanudado":
            extra = " · El tiempo de repasar el guion no cuenta"
        self._al_registrar(f"{etiqueta}: {ahora}{extra}")

    def cancelar(self) -> None:
        if self.trabajador is not None and self.hilo is not None and self.hilo.isRunning():
            self.trabajador.cancelar()
            self.boton_cancelar.setEnabled(False)
            self._poner_estado("Cancelando… (termina la llamada en curso)", "aviso")
            self._al_registrar("■ Cancelando… (termina la llamada en curso)")

    def _bloquear(self, trabajando: bool) -> None:
        self.boton_convertir.setEnabled(not trabajando)
        copiar = self.casilla_desde_pptx.isChecked()
        self.boton_guion.setEnabled(not trabajando and not copiar)
        self.boton_regenerar.setEnabled(not trabajando)
        self.boton_borrar_cache.setEnabled(not trabajando)
        self.boton_cancelar.setEnabled(trabajando)

    def _html_de_linea(self, linea: str) -> str:
        """Colorea la línea del registro según lo que anuncie."""
        desnudo = linea.strip()
        tono, negrita = None, False
        if desnudo.startswith("→"):
            tono, negrita = "acento", True
        elif desnudo.startswith("✓"):
            tono, negrita = "exito", True
        elif desnudo.startswith("✖"):
            tono, negrita = "error", True
        elif desnudo.startswith(("⚠", "■")):
            tono, negrita = "aviso", True
        elif desnudo.startswith("Coste aproximado"):
            tono = "error"  # el gasto, en rojo para que no pase desapercibido
        elif desnudo.startswith(("Inicio:", "Fin:", "Reanudado:")):
            tono, negrita = "acento", True

        sangria = len(linea) - len(linea.lstrip(" "))
        texto = "&nbsp;" * sangria + html.escape(linea.strip())
        if tono != "error":
            # Las cifras de dinero, en rojo también dentro de otra línea.
            rojo = estilo.color("error", self).name()
            texto = re.sub(
                r"(menos de )?\d+(,\d+)? \$",
                lambda m: f'<span style="color:{rojo};font-weight:600">{m.group(0)}</span>',
                texto,
            )
        if tono is None:
            return f'<span style="white-space:pre">{texto}</span>'
        peso = "600" if negrita else "400"
        color = estilo.color(tono, self).name()
        return f'<span style="color:{color};font-weight:{peso};white-space:pre">{texto}</span>'

    @Slot(str)
    def _al_registrar(self, linea: str) -> None:
        if not linea.strip():
            self.registro.appendPlainText("")
        else:
            self.registro.appendHtml(self._html_de_linea(linea))
        barra = self.registro.verticalScrollBar()
        barra.setValue(barra.maximum())

    @Slot(str, int, int)
    def _al_paso(self, descripcion: str, hechos: int, total: int) -> None:
        self.barra.setRange(0, max(total, hechos))
        self.barra.setValue(hechos)
        self._avance = (hechos, total)
        # Con mayúscula inicial en la columna de Convertir y en la barra
        # inferior («Lote 1/3 …»); en el registro va tal cual.
        visible = descripcion[:1].upper() + descripcion[1:]
        self.barra.setFormat(f"%p% · {visible}")
        self._poner_estado(visible, "acento")
        self.statusBar().showMessage(visible)

    def _sumar_gasto(self, dolares: float) -> None:
        """Suma al gasto de esta sesión y lo enseña en la barra de estado."""
        if dolares > 0:
            self.gasto_sesion += dolares
            self._pintar_gasto()

    def _pintar_gasto(self) -> None:
        cifra = f"{self.gasto_sesion:.2f}".replace(".", ",")
        self.etiqueta_gasto.setText(f"Gasto de la sesión: {cifra} $")
        self.etiqueta_gasto.setToolTip(
            "Lo gastado en conversiones terminadas desde que abriste la aplicación.\n"
            "Una conversión cancelada o fallida puede haber costado algo que aquí no se cuenta."
        )
        if self.gasto_sesion > 0:
            estilo.pintar(self.etiqueta_gasto, estilo.color("error", self))
        else:
            estilo.atenuar(self.etiqueta_gasto)

    @Slot(dict)
    def _al_terminar(self, resultado: dict[str, Any]) -> None:
        self.barra.setVisible(False)
        tarea = resultado.get("tarea")
        hallado = re.search(r"([\d.]+,\d+) \$", str(resultado.get("coste") or ""))
        if hallado:
            self._sumar_gasto(float(hallado[1].replace(".", "").replace(",", ".")))
        self._acumular_avisos(resultado.get("avisos") or [])
        if tarea == "para_repasar":
            self._pausar_reloj()  # el repaso no cuenta; las consultas sí
            total = ""
        else:
            total = self._parar_reloj()

        if tarea == "crear_plantilla":
            self.recargar_plantillas()
            indice = self.combo_plantilla.findText(str(resultado.get("plantilla", "")))
            if indice >= 0:
                self.combo_plantilla.setCurrentIndex(indice)
            self._poner_estado("Plantilla creada", "exito")
            self.statusBar().showMessage("Plantilla creada", 6000)
            return

        if tarea == "para_repasar":
            self._anunciar_guion(resultado)
            self._notificar(
                "Guion listo para repasar",
                f"{resultado.get('diapositivas', 0)} diapositivas · ábrelo para corregirlo",
            )
            # El hilo está acabando de recogerse: que termine antes de abrir el
            # panel, para que el siguiente arranque no se encuentre uno vivo.
            QTimer.singleShot(0, lambda: self._repasar_guion(resultado))
            return

        if tarea == "guion":
            guion = resultado.get("guion")
            self._poner_estado(
                f"Guion listo · {resultado.get('diapositivas', 0)} diapositivas", "exito"
            )
            self.statusBar().showMessage(f"Guion con {resultado.get('diapositivas', 0)} diapositivas", 8000)
            self._mostrar_tarjeta(resultado, "")
            self._notificar("Guion listo", f"{resultado.get('diapositivas', 0)} diapositivas")
            if guion:
                self._al_registrar("")
                self._al_registrar(f"✓ Guion listo: {guion}")
                self._al_registrar("  Pulsa «Repasar el guion» para corregirlo y montar la presentación.")
            self._ofrecer_repaso(resultado)
            return

        salida = resultado.get("salida")
        if isinstance(salida, Path):
            self.ultima_salida = salida
            self.boton_abrir.setEnabled(True)
            self.boton_finder.setEnabled(True)
            self.vista_resultado = resultado.get("vista")
            self.boton_diapositivas.setEnabled(self.vista_resultado is not None)
            self._al_registrar("")
            self._marcar("Fin", total)
            origen = (
                "copiadas del PDF"
                if tarea == "copiar"
                else f"plantilla «{resultado.get('plantilla', '')}»"
            )
            self._al_registrar(
                f"✓ {salida.name} · {resultado.get('diapositivas', 0)} diapositivas · {origen} · {total}"
            )
            self._al_registrar(f"  {salida.parent}")
            self._al_registrar(f"  {resultado.get('uso', '')}")
            if resultado.get("coste"):
                self._al_registrar(f"  {resultado['coste']}")
            self._al_registrar(
                "  Ábrela y compárala con el PDF: la colocación y las letras pueden variar algo."
                if tarea == "copiar"
                else "  Revisa el resultado: lo ha redactado un modelo de lenguaje."
            )
            self._poner_estado(
                f"Listo · {resultado.get('diapositivas', 0)} diapositivas · tiempo total {total}",
                "exito",
            )
            self.statusBar().showMessage(f"Listo: {salida.name}", 10_000)
            self._mostrar_tarjeta(resultado, total)
            self._notificar(
                "Presentación lista",
                f"{salida.name} · {resultado.get('diapositivas', 0)} diapositivas",
            )
            if self.ajustes.obtener("abrir_al_terminar"):
                self.abrir_resultado()

    # ── Repasar después un guion pedido con «Solo el guion» ─────────────────

    def _crear_boton_repasar(self) -> QPushButton:
        self._guion_por_repasar: dict[str, Any] | None = None
        self.boton_repasar = QPushButton("Repasar el guion")
        self.boton_repasar.setAutoDefault(False)
        self.boton_repasar.setToolTip(
            "Abre este guion para borrar, ordenar o corregir diapositivas y montar la\n"
            "presentación. No vuelve a llamar al modelo."
        )
        self.boton_repasar.clicked.connect(lambda _marcado=False: self.repasar_guion_pendiente())
        self.boton_repasar.setVisible(False)
        return self.boton_repasar

    def _ofrecer_repaso(self, resultado: dict[str, Any]) -> None:
        if resultado.get("guion_objeto") is not None:
            self._guion_por_repasar = {**resultado, "pdf": self.campo_pdf.text().strip()}
            self.boton_repasar.setVisible(True)

    def _olvidar_guion_por_repasar(self) -> None:
        self._guion_por_repasar = None
        self.boton_repasar.setVisible(False)

    def repasar_guion_pendiente(self) -> None:
        """Abre el repaso del último «Solo el guion»; cancelar no estropea el guion."""
        pendiente = self._guion_por_repasar
        if pendiente is None or self._ocupado():
            return
        self._repasar_guion({**pendiente, "guion_objeto": copy.deepcopy(pendiente["guion_objeto"])})

    # ── Tarjeta de resultado y avisos ────────────────────────────────────────

    def _acumular_avisos(self, nuevos: list[dict[str, Any]]) -> None:
        """Suma los avisos de esta tarea a los de la conversión, sin repetir."""
        for aviso in nuevos:
            if aviso not in self._avisos_conversion:
                self._avisos_conversion.append(aviso)

    def _texto_de_avisos(self) -> str:
        bloques = []
        for aviso in self._avisos_conversion:
            lineas = [f"⚠ {aviso['titulo']}"] + [f"   {d}" for d in aviso.get("detalles", [])]
            bloques.append("\n".join(lineas))
        return "\n\n".join(bloques)

    def _mostrar_tarjeta(self, resultado: dict[str, Any], total: str) -> None:
        """Lo que ha salido, de un vistazo, y los avisos a un clic."""
        partes = [f"<b>{resultado.get('diapositivas', 0)} diapositivas</b>"]
        figuras = int(resultado.get("figuras") or 0)
        if figuras:
            svg = int(resultado.get("figuras_svg") or 0)
            partes.append(f"{figuras} figura{'s' if figuras != 1 else ''}" + (f" ({svg} con SVG)" if svg else ""))
        coste = str(resultado.get("coste") or "").split(" · ")[0]
        if coste:
            partes.append(html.escape(coste))
        if total:
            partes.append(html.escape(total))
        verde = estilo.color("exito", self).name()
        self.tarjeta_resumen.setText(f'<span style="color:{verde}">✓</span> ' + " · ".join(partes))
        n = len(self._avisos_conversion)
        self.fila_avisos.setVisible(n > 0)
        if n:
            self.boton_avisos.setText(f"Ver {n} aviso{'s' if n != 1 else ''}")
            self.lista_avisos.setPlainText(self._texto_de_avisos())
        self.boton_avisos.setChecked(False)
        self.lista_avisos.setVisible(False)
        self.tarjeta.setVisible(True)

    def _mostrar_avisos(self, ver: bool) -> None:
        n = len(self._avisos_conversion)
        self.lista_avisos.setVisible(ver)
        self.boton_avisos.setText("Ocultar los avisos" if ver else f"Ver {n} aviso{'s' if n != 1 else ''}")

    def copiar_avisos(self) -> None:
        """Deja los avisos en el portapapeles, para pegarlos donde haga falta."""
        QApplication.clipboard().setText(self._texto_de_avisos())
        self.statusBar().showMessage("Avisos copiados", 4000)

    def _anunciar_guion(self, resultado: dict[str, Any]) -> None:
        """Deja en el registro lo que ha costado el guion, antes de abrir el panel."""
        diapositivas = resultado.get("diapositivas", 0)
        senaladas = resultado.get("senaladas", 0)
        self._al_registrar("")
        self._al_registrar(f"✓ Guion con {diapositivas} diapositivas. Lo abro para repasarlo.")
        if senaladas:
            self._al_registrar(f"  ⚠ {senaladas} con cifras o siglas que no cuadran con el PDF.")
        if resultado.get("uso"):
            self._al_registrar(f"  {resultado['uso']}")
        if resultado.get("coste"):
            self._al_registrar(f"  {resultado['coste']}")
        self._poner_estado(
            f"Guion listo · {diapositivas} diapositivas · a repasar · "
            f"consultas: {self._tiempo(self._acumulado)}",
            "acento",
        )

    def _repasar_guion(self, resultado: dict[str, Any]) -> None:
        """Abre el panel de repaso y, si se acepta, monta el guion corregido."""
        guion = resultado.get("guion_objeto")
        if guion is None:
            return
        pdf_texto = self.campo_pdf.text().strip()
        try:
            base = self._peticion_base()
            base.pdf = Path(pdf_texto).expanduser() if pdf_texto else None
        except ErrorDeUso:
            base = None
        dialogo = DialogoRepaso(
            self,
            guion,
            Path(pdf_texto).expanduser() if pdf_texto else None,
            self.casilla_figuras.isChecked() and not self.casilla_hueco.isChecked(),
            self.campo_contrasena.text() or None,
            base,
        )
        if not dialogo.exec():
            self._al_registrar("■ Repaso cancelado. No se ha montado ninguna presentación.")
            if isinstance(resultado.get("guion"), Path):
                self._al_registrar(f"  El guion sigue en {resultado['guion']}")
            self._poner_estado(f"Repaso cancelado · tiempo total {self._parar_reloj()}", "aviso")
            return

        if self._ocupado():
            return
        try:
            peticion = self._peticion_base()
        except ErrorDeUso as exc:
            QMessageBox.warning(self, "Parámetros", str(exc))
            return
        peticion.tarea = "montar"
        peticion.parar_en_guion = False
        peticion.guion_objeto = dialogo.guion_repasado()
        peticion.pdf = Path(pdf_texto).expanduser() if pdf_texto else None
        self._arrancar(peticion, "Montando la presentación", continuar=True)

    @Slot(str)
    def _al_fallar(self, mensaje: str) -> None:
        self.barra.setVisible(False)
        total = self._parar_reloj()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(f"✖ {mensaje}")
        self._poner_estado(f"Ha fallado · tiempo total {total}", "error")
        self.statusBar().showMessage("Ha fallado", 8000)
        self._notificar("La conversión ha fallado", mensaje[:140])
        self._avisar_del_fallo(mensaje)

    def _avisar_del_fallo(self, mensaje: str) -> None:
        """El aviso del fallo; si se arregla en Preferencias, con un botón que lleva allí."""
        texto = mensaje.lower()
        if not any(x in texto for x in ("clave de api", "anthropic_api_key", "preferencias")):
            QMessageBox.warning(self, "No he podido terminar", mensaje)
            return
        caja = QMessageBox(QMessageBox.Icon.Warning, "No he podido terminar", mensaje, parent=self)
        abrir = caja.addButton("Abrir Preferencias…", QMessageBox.ButtonRole.ActionRole)
        caja.addButton(QMessageBox.StandardButton.Close)
        caja.exec()
        if caja.clickedButton() is abrir:
            self.preferencias()

    @Slot()
    def _al_detener(self) -> None:
        self.barra.setVisible(False)
        total = self._parar_reloj()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar("■ Cancelado. No se ha escrito ninguna presentación.")
        self._poner_estado(f"Cancelado · tiempo total {total}", "aviso")
        self.statusBar().showMessage("Cancelado", 6000)

    @Slot(str)
    def _al_parar_por_coste(self, motivo: str) -> None:
        """Parada por el tope de coste: se explica y se deja claro que lo hecho no se pierde."""
        self.barra.setVisible(False)
        total = self._parar_reloj()
        self._al_registrar("")
        self._marcar("Fin", total)
        self._al_registrar(f"■ {motivo}")
        self._poner_estado(f"Parada por el tope de coste · tiempo total {total}", "aviso")
        self.statusBar().showMessage("Parada por el tope de coste", 8000)
        self._notificar("Conversión parada por el tope de coste", motivo[:140])

    @Slot()
    def _al_acabar_hilo(self) -> None:
        self._bloquear(False)
        if self.hilo is not None:
            self.hilo.deleteLater()
        self.hilo = None
        self.trabajador = None
