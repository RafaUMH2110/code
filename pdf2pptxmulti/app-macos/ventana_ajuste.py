"""Ajuste del formulario a la pantalla: compacta la letra y los espacios si no cabe."""

from __future__ import annotations

from PySide6.QtCore import QRect, QTimer

from campo_texto import CampoTexto


#: Alto de la barra de título: antes de mostrar la ventana no se le puede preguntar.
ALTO_TITULO = 30


def geometria_inicial(disponible: QRect, ancho: int, alto: int) -> QRect:
    """
    Dónde y de qué tamaño abrir la ventana: centrada y sin salirse de la pantalla.

    La posición es la del marco (con su barra de título) y el tamaño el del
    interior, que es lo que entienden `move()` y `resize()`. Si lo pedido no cabe,
    se usa todo el ancho o el alto que deja el sistema, sin márgenes que, en un
    portátil, dejarían el formulario en una sola columna.
    """
    ancho = min(ancho, disponible.width())
    alto = min(alto, disponible.height() - ALTO_TITULO)
    x = disponible.x() + (disponible.width() - ancho) // 2
    y = disponible.y() + (disponible.height() - alto - ALTO_TITULO) // 2
    return QRect(x, y, ancho, alto)


class AjusteMixin:
    """Hace que, a pantalla completa en un portátil, el formulario quepa sin desplazarse."""

    # Niveles de compactación, del holgado al más apretado: (letra, espacios, ver la muestra
    # de la plantilla). La letra es una fracción de la de Preferencias y no baja de LETRA_MINIMA_PT.
    NIVELES_COMPACTOS = (
        (1.00, 1.00, True),
        (0.92, 0.80, True),
        (0.86, 0.65, True),
        (0.80, 0.50, False),
        (0.74, 0.40, False),
        (0.68, 0.30, False),
        (0.62, 0.20, False),
        (0.62, 0.20, False),  # último recurso: además deja juntar más las filas
    )
    LETRA_MINIMA_PT = 8.0
    #: Con alguna sección desplegada no se aprieta más: mejor desplazarse que leer letra diminuta.
    NIVEL_MAXIMO_DESPLEGADO = 2
    #: Separación entre filas por debajo de la cual textos y casillas se ven pegados.
    ESPACIO_MINIMO = 6
    #: La que se admite en el último nivel, cuando ni así cabe en la pantalla.
    ESPACIO_ULTIMO_RECURSO = 3

    def _programar_ajuste(self) -> None:
        """Pide ajustar la letra a la ventana; se agrupan los avisos de un arrastre del borde."""
        temporizador = getattr(self, "_temporizador_ajuste", None)
        if temporizador is None:
            temporizador = QTimer(self)
            temporizador.setSingleShot(True)
            temporizador.setInterval(120)
            temporizador.timeout.connect(self._ajustar_a_pantalla)
            self._temporizador_ajuste = temporizador
        temporizador.start()

    def _alto_que_pide_el_formulario(self) -> int:
        """Píxeles de alto que necesita el formulario con la letra y el ancho de ahora."""
        contenido = self.area_parametros.widget()
        distribucion = contenido.layout()
        distribucion.invalidate()
        distribucion.activate()
        ancho = self.area_parametros.maximumViewportSize().width()
        alto = contenido.minimumSizeHint().height()
        if distribucion.hasHeightForWidth():  # etiquetas que envuelven al estrecharse
            alto = max(alto, distribucion.totalHeightForWidth(ancho))
        return alto

    ANCHO_MINIMO_REGISTRO = 320

    def _dar_ancho_al_formulario(self) -> None:
        """
        En una ventana estrecha, el registro cede ancho para que el formulario quepa en dos columnas.

        Con menos de ANCHO_DOS_COLUMNAS el formulario se apila en una columna y se alarga
        mucho; casi siempre sobra estrechando un poco el panel de la derecha. Solo se
        toca cuando hace falta, así que lo que el usuario deje arrastrado se respeta.
        """
        division = self.division
        formulario, registro = division.sizes()
        total = formulario + registro
        falta = self.ANCHO_DOS_COLUMNAS + 20 - formulario
        if falta > 0 and registro - falta >= self.ANCHO_MINIMO_REGISTRO:
            division.setSizes([formulario + falta, registro - falta])
        elif falta > 0 and total - self.ANCHO_MINIMO_REGISTRO >= self.ANCHO_DOS_COLUMNAS + 20:
            division.setSizes([total - self.ANCHO_MINIMO_REGISTRO, self.ANCHO_MINIMO_REGISTRO])

    def _aplicar_nivel_compacto(self, nivel: int, partida: float) -> None:
        """Pone la letra, los espacios y la muestra de la plantilla de ese nivel."""
        from PySide6.QtWidgets import QFormLayout, QLayout

        letra, espacios, muestra = self.NIVELES_COMPACTOS[nivel]
        ultimo = nivel == len(self.NIVELES_COMPACTOS) - 1
        minimo = self.ESPACIO_ULTIMO_RECURSO if ultimo else self.ESPACIO_MINIMO
        contenido = self.area_parametros.widget()
        fuente = self._fuente_base_formulario()
        fuente.setPointSizeF(max(min(partida, self.LETRA_MINIMA_PT), round(partida * letra * 2) / 2))
        contenido.setFont(fuente)
        if not hasattr(self, "_medidas_originales"):
            self._medidas_originales = {}
        for distribucion in [contenido.layout(), *contenido.findChildren(QLayout)]:
            # La lista de cada desplegable cuelga de él pero es una ventana aparte: con
            # márgenes o huecos añadidos se queda sin alto y no enseña sus opciones.
            duenio = distribucion.parentWidget()
            if duenio is not None and duenio.window() is not contenido.window():
                continue
            clave = id(distribucion)
            if clave not in self._medidas_originales:
                m = distribucion.contentsMargins()
                formulario = isinstance(distribucion, QFormLayout)
                self._medidas_originales[clave] = (
                    (distribucion.verticalSpacing(), distribucion.horizontalSpacing())
                    if formulario else (distribucion.spacing(), 0),
                    (m.left(), m.top(), m.right(), m.bottom()),
                )
            (vertical, horizontal), (izq, arr, der, aba) = self._medidas_originales[clave]
            if isinstance(distribucion, QFormLayout):
                if vertical >= 0:
                    distribucion.setVerticalSpacing(max(minimo, round(vertical * espacios)))
            elif vertical >= 0:
                distribucion.setSpacing(max(minimo, round(vertical * espacios)))
            distribucion.setContentsMargins(
                izq, max(2, round(arr * espacios)), der, max(2, round(aba * espacios))
            )
        self.vista_plantilla.setVisible(muestra and self.seccion_abierta("diseno"))
        # Los cuadros de varias líneas también ceden: con menos espacio, menos líneas a la vista.
        for campo in contenido.findChildren(CampoTexto):
            campo.ajustar_alto(1.0 if espacios >= 0.8 else max(0.55, espacios + 0.15))

    def _ajustar_a_pantalla(self) -> None:
        """
        Compacta el formulario, lo justo, para que quepa sin barra de desplazamiento.

        Se mide con la ventana tal como está: a pantalla completa en un portátil
        de 14″ el alto disponible es mucho menor que en un monitor de 27″. Se prueba
        desde el nivel holgado hasta el más apretado (letra, espacios y la muestra
        de la plantilla) y se deja el primero con el que cabe; con sitio de sobra
        vuelve al holgado. Con una sola columna (ventana estrecha) no se toca: ahí
        se desplaza. Se desactiva en Preferencias → Apariencia.
        """
        area = getattr(self, "area_parametros", None)
        if area is None or not self.isVisible():
            return
        base = self._fuente_base_formulario()
        partida = base.pointSizeF() if base.pointSizeF() > 0 else float(base.pointSize())
        if partida <= 0:
            return
        self._dar_ancho_al_formulario()
        hueco = area.maximumViewportSize()  # no depende de que haya barra de desplazamiento
        disponible = hueco.height()
        activo = bool(self.ajustes.obtener("ajustar_letra")) and not self._una_columna and disponible >= 200
        # Probar niveles cambia el alto del formulario y eso puede mostrar u ocultar la barra
        # de desplazamiento, que vuelve a pedir un ajuste. Además la altura medida justo después
        # de cambiar la letra no siempre es la definitiva. Por eso, con la misma ventana, el
        # ajuste solo puede apretar más: los niveles son pocos y siempre termina. Quien cambia
        # lo que ocupa el formulario (desplegar una sección…) pone `_nivel_compacto = None`.
        situacion = (hueco.width(), disponible, partida, activo)
        actual = getattr(self, "_nivel_compacto", None)
        primero = 0
        ultimo = self.NIVEL_MAXIMO_DESPLEGADO if self._secciones_abiertas() else len(self.NIVELES_COMPACTOS) - 1
        if actual is not None and situacion == getattr(self, "_ajustado_para", None):
            if not activo or actual >= ultimo or self._alto_que_pide_el_formulario() <= disponible:
                return
            primero = actual + 1
        elegido = 0
        if activo:
            for nivel in range(primero, ultimo + 1):
                elegido = nivel
                self._aplicar_nivel_compacto(nivel, partida)
                if self._alto_que_pide_el_formulario() <= disponible:
                    break
        if getattr(self, "_nivel_compacto", None) != elegido or not activo:
            self._aplicar_nivel_compacto(elegido, partida)
        self._nivel_compacto = elegido
        self._ajustado_para = situacion
