"""
Las órdenes que escribes tú, con «/» delante.

Se distinguen de los mensajes normales (que van al modelo) porque empiezan por «/».
Cada orden es un método de `Comandos` cuyo nombre es `cmd_<orden>`; así, para
añadir una orden nueva basta con escribir un método (y su línea en AYUDA).
La mayoría cambia un ajuste de `Config` en caliente: lo siguiente que se envíe al
modelo ya usa el valor nuevo.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any

from .agente import PETICION_ANALISIS, Agente
from .cliente import ErrorDeApi
from .config import ESFUERZOS, Config, ErrorDeConfiguracion, carpeta_o_nada, mensaje_python_inexistente
from .imagenes import ErrorDeImagen, preparar_imagen
from .lotes import Lotes
from .raices import CAPTURAS, ErrorDeRuta

AYUDA = """\
Órdenes (todo lo que no empiece por «/» se envía al modelo):

  /ayuda                 esta lista
  /analizar              analiza los documentos de «documentos/» frente al código y propone el orden de trabajo
  /lote [petición]       API por lotes (50 % más barata, no inmediata): envía un único análisis de solo lectura
                         con los documentos y el código dentro; sin texto, pide el análisis de mejoras
  /lotes                 lotes enviados y su estado
  /recoger [ID]          descarga el resultado de un lote terminado (por defecto, el último)
  /esperar [ID]          espera a que termine el lote y muestra su resultado (Ctrl+C deja de esperar)
  /cancelarlote ID       cancela un lote en curso
  /config                muestra los ajustes actuales
  /markdown [ruta|no]    muestra o cambia la carpeta donde se guarda en .md lo que escribe el modelo
  /python [ruta]         muestra o cambia el Python de las órdenes («auto» = busca un .venv, «-» = el del PATH)
  /tema [claro|oscuro|auto]  paleta de colores según el fondo de tu terminal
  /nombre [texto]        muestra o cambia el nombre del indicador de entrada
  /modelo [id]           muestra o cambia el modelo            (/modelos lista el catálogo de tu cuenta)
  /tokens [N]            muestra o cambia max_tokens (tope de salida por llamada)
  /esfuerzo [nivel]      low | medium | high | xhigh | max | ninguno
  /presupuesto [USD]     muestra o cambia el tope de gasto de la sesión (0 = sin tope)
  /auto [on|off]         aplicar las ediciones sin preguntar (on) o preguntando (off)
  /coste                 gasto de la sesión, desglosado por modelo
  /documentos            lista los documentos disponibles en «docs/»
  /imagen RUTA [pregunta]  adjunta una captura (de la carpeta de capturas) a tu mensaje; sin pregunta, a tu próximo mensaje
  /capturas [ruta]       muestra o cambia la carpeta de capturas y lista las imágenes
  /compactar             sustituye la conversación por un resumen (menos contexto, menos coste)
  /traspaso [resumen]    reescribe traspaso.md; con «resumen», el modelo añade un resumen (cuesta una llamada)
  /revertir <ruta>       devuelve un fichero a como estaba al empezar la sesión
  /log                   dónde está el registro de esta sesión
  /limpiar               olvida la conversación (el gasto y el registro se conservan)
  /salir                 termina (también Ctrl+D)

Mensajes largos: termina una línea con «\\» para seguir en la siguiente, o abre y cierra con una línea que sea «\"\"\"».
Ctrl+C durante una respuesta la interrumpe sin cerrar el programa.
"""


class Comandos:
    def __init__(self, agente: Agente, cfg: Config) -> None:
        self.agente = agente
        self.cfg = cfg
        self.terminal = agente.terminal
        self.lotes = Lotes(
            agente, agente.cliente.api, agente.registro, agente.contador, agente.terminal, agente.exportador
        )

    def ejecutar(self, linea: str) -> bool:
        """Ejecuta una orden «/…». Devuelve False cuando hay que salir del programa."""
        nombre, _, argumento = linea[1:].partition(" ")
        metodo = getattr(self, f"cmd_{nombre.strip().lower()}", None)
        if metodo is None:
            self.terminal.error(f"No conozco la orden «/{nombre}». Escribe /ayuda.")
            return True
        self.agente.registro.evento("orden_usuario", orden=nombre, argumento=argumento.strip())
        try:
            return metodo(argumento.strip()) is not False
        except ErrorDeApi as exc:
            self.terminal.error(str(exc))
            return True

    # ── Ajustes ──────────────────────────────────────────────────────────────
    def _cambiar(self, campo: str, valor: Any) -> bool:
        """Cambia un ajuste comprobando que sigue siendo válido; si no, lo deja como estaba."""
        anterior = getattr(self.cfg, campo)
        setattr(self.cfg, campo, valor)
        try:
            self.cfg.validar()
        except ErrorDeConfiguracion as exc:
            setattr(self.cfg, campo, anterior)
            self.terminal.error(str(exc))
            return False
        self.agente.registro.evento("ajuste", campo=campo, antes=str(anterior), ahora=str(valor))
        return True

    def cmd_ayuda(self, _: str) -> None:
        self.terminal.info(AYUDA)

    def cmd_config(self, _: str) -> None:
        for linea in self.cfg.resumen():
            self.terminal.info(f"  {linea}")

    def cmd_modelo(self, argumento: str) -> None:
        if not argumento:
            self.terminal.info(f"Modelo actual: {self.cfg.modelo}")
        elif self._cambiar("modelo", argumento):
            self.terminal.exito(f"Modelo: {self.cfg.modelo}")

    def cmd_nombre(self, argumento: str) -> None:
        if not argumento:
            self.terminal.info(f"Nombre en el indicador: {self.cfg.nombre_usuario}")
        elif self._cambiar("nombre_usuario", argumento):
            self.terminal.exito(f"Indicador: {self.cfg.nombre_usuario}> ")

    def cmd_python(self, argumento: str) -> None:
        def actual() -> str:
            return str(self.cfg.python_efectivo() or "(el del PATH)")

        if not argumento:
            self.terminal.info(f"Python para las órdenes: {actual()}  [ajuste: {self.cfg.python_objetivo}]")
        elif argumento not in ("-", "ninguno", "auto") and not Path(argumento).expanduser().is_file():
            # Antes de intentar guardar, se explica la ruta mal escrita y los intérpretes válidos.
            self.terminal.error(mensaje_python_inexistente(argumento, self.cfg.pythons_candidatos()))
        elif self._cambiar("python_objetivo", {"-": "ninguno"}.get(argumento, argumento)):
            self.terminal.exito(f"Python para las órdenes: {actual()}")

    def cmd_tema(self, argumento: str) -> None:
        if argumento and not self._cambiar("tema", argumento):
            return
        self.terminal.tema = self.cfg.tema
        self.terminal.exito(f"Tema de colores: {self.cfg.tema}  (claro | oscuro | auto)")

    def cmd_markdown(self, argumento: str) -> None:
        if argumento and not self._cambiar("carpeta_markdown", carpeta_o_nada(Path.cwd(), argumento)):
            return
        self.terminal.info(f"Markdown guardado en: {self.cfg.carpeta_markdown or '(no se guarda)'}")

    def cmd_modelos(self, _: str) -> None:
        for identificador, nombre, precio in self.agente.cliente.listar_modelos():
            marca = "→" if identificador == self.cfg.modelo else " "
            self.terminal.info(f" {marca} {identificador:<28} {nombre:<28} {precio}")

    def cmd_tokens(self, argumento: str) -> None:
        if not argumento:
            self.terminal.info(f"max_tokens actual: {self.cfg.max_tokens:,}")
            return
        try:
            valor = int(argumento.replace(".", "").replace(",", ""))
        except ValueError:
            self.terminal.error("Indica un número, p. ej. /tokens 32000")
            return
        if self._cambiar("max_tokens", valor):
            self.terminal.exito(f"max_tokens: {self.cfg.max_tokens:,}")

    def cmd_esfuerzo(self, argumento: str) -> None:
        if not argumento:
            self.terminal.info(f"Esfuerzo actual: {self.cfg.esfuerzo or 'ninguno'}")
            return
        nivel = argumento.lower()
        if nivel not in (*ESFUERZOS, "ninguno"):
            self.terminal.error(f"Usa uno de: {', '.join(ESFUERZOS)}, ninguno")
            return
        if self._cambiar("esfuerzo", None if nivel == "ninguno" else nivel):
            self.terminal.exito(f"Esfuerzo: {self.cfg.esfuerzo or 'ninguno'}")

    def cmd_presupuesto(self, argumento: str) -> None:
        if not argumento:
            tope = self.cfg.presupuesto_usd
            self.terminal.info(f"Tope de la sesión: {f'${tope:.2f}' if tope else 'sin tope'}")
            return
        try:
            valor = float(argumento.replace(",", "."))
        except ValueError:
            self.terminal.error("Indica una cantidad en dólares, p. ej. /presupuesto 10")
            return
        if self._cambiar("presupuesto_usd", valor):
            self.terminal.exito(f"Tope de la sesión: {f'${valor:.2f}' if valor else 'sin tope'}")

    def cmd_auto(self, argumento: str) -> None:
        herramientas = self.agente.herramientas
        if argumento.lower() in ("on", "si", "sí"):
            herramientas.aceptar_todo = True
        elif argumento.lower() in ("off", "no"):
            herramientas.aceptar_todo = False
        self.terminal.info(
            "Las ediciones se aplican SIN preguntar."
            if herramientas.aceptar_todo
            else "Cada edición pide confirmación."
        )

    # ── Información ──────────────────────────────────────────────────────────
    def cmd_coste(self, _: str) -> None:
        contador = self.agente.contador
        if not contador.llamadas:
            self.terminal.info("Todavía no se ha hecho ninguna llamada.")
            return
        self.terminal.info(f"Llamadas: {contador.llamadas}")
        for linea in contador.desglose():
            self.terminal.info(f"  {linea}")
        self.terminal.info(f"Total: {contador.formatear(contador.coste_total())}")
        if contador.sin_tarifa:
            self.terminal.aviso(
                f"Sin tarifa para: {', '.join(sorted(contador.sin_tarifa))} (añádela a PRECIOS en costes.py)."
            )

    # ── Imágenes ─────────────────────────────────────────────────────────────
    def preparar_adjunto(self, texto: str) -> bool:
        """
        Prepara una imagen para el próximo mensaje. Un nombre suelto se busca en la carpeta de
        capturas. Devuelve False (y lo explica) si no se puede.
        """
        nombre = texto.strip()
        primera = nombre.replace("\\", "/").lstrip("/").partition("/")[0]
        if primera not in self.agente.raices.carpetas:
            nombre = f"{CAPTURAS}/{nombre}"
        try:
            ruta = self.agente.raices.resolver(nombre)
            imagen = preparar_imagen(ruta.absoluta, ruta.para_el_modelo, self.cfg.imagen_max_mb)
        except (ErrorDeImagen, ErrorDeRuta) as exc:
            self.terminal.error(str(exc))
            return False
        self.agente.adjuntos.append((imagen.ruta_modelo, imagen.bloque()))
        self.agente.registro.evento(
            "imagen_adjuntada", ruta=imagen.ruta_modelo, bytes=imagen.bytes, tokens=imagen.tokens_estimados
        )
        self.terminal.exito(f"Imagen lista: {imagen.descripcion()}")
        return True

    def cmd_imagen(self, argumento: str) -> None:
        """/imagen RUTA [pregunta]: con pregunta la envía ya; sin ella, queda para tu próximo mensaje."""
        if not argumento:
            self.terminal.error("Uso: /imagen nombre.png [pregunta]   (las capturas están en: /capturas)")
            return
        try:
            partes = shlex.split(argumento)  # admite comillas: /imagen "Captura de pantalla 12.38.png" ¿qué ves?
        except ValueError:
            partes = argumento.split(maxsplit=1)
        # Los nombres de las capturas de macOS llevan espacios: si no hay comillas, se prueba con el
        # nombre más largo que exista y el resto es la pregunta.
        nombre, pregunta = partes[0], " ".join(partes[1:])
        if not argumento.lstrip().startswith(('"', "'")):
            palabras = argumento.split()
            for n in range(len(palabras), 0, -1):
                candidato = " ".join(palabras[:n])
                if self._existe_captura(candidato):
                    nombre, pregunta = candidato, " ".join(palabras[n:])
                    break
        if not self.preparar_adjunto(nombre):
            return
        if pregunta:
            self.agente.turno(pregunta)
        else:
            self.terminal.info("Escribe ahora tu pregunta sobre la imagen: viajará con ella.")

    def _existe_captura(self, texto: str) -> bool:
        primera = texto.replace("\\", "/").lstrip("/").partition("/")[0]
        if primera not in self.agente.raices.carpetas:
            texto = f"{CAPTURAS}/{texto}"
        try:
            return self.agente.raices.resolver(texto).absoluta.is_file()
        except ErrorDeRuta:
            return False

    def cmd_capturas(self, argumento: str) -> None:
        if argumento and not self._cambiar("carpeta_capturas", argumento):
            return
        self.terminal.info(f"Carpeta de capturas: {self.cfg.carpeta_capturas}")
        capturas = self.agente.capturas()
        if not capturas:
            self.terminal.info("  (no hay imágenes: deja aquí tus capturas y usa /imagen nombre.png)")
        for nombre in capturas:
            self.terminal.info(f"  capturas/{nombre}")

    def cmd_documentos(self, _: str) -> None:
        documentos = self.agente.documentos()
        if not documentos:
            self.terminal.info(f"No hay documentos. Deja ficheros en {self.cfg.documentos}")
        for nombre in documentos:
            self.terminal.info(f"  docs/{nombre}")

    def cmd_log(self, _: str) -> None:
        self.terminal.info(f"Sesión {self.agente.registro.id}")
        self.terminal.info(f"  Carpeta:  {self.agente.registro.carpeta}")
        self.terminal.info("  Eventos:  eventos.jsonl · Traspaso: traspaso.md · Cambios: cambios.patch")

    # ── Trabajo ──────────────────────────────────────────────────────────────
    def cmd_analizar(self, _: str) -> None:
        if not self.agente.documentos():
            self.terminal.error(f"No hay documentos que analizar: deja el de mejoras en {self.cfg.documentos}")
            return
        self.agente.turno(PETICION_ANALISIS)

    # ── API por lotes ────────────────────────────────────────────────────────
    def cmd_lote(self, argumento: str) -> None:
        self.lotes.enviar(argumento, confirmar=self.cfg.confirmar_ediciones)

    def cmd_lotes(self, _: str) -> None:
        lotes = self.lotes.listar()
        if not lotes:
            self.terminal.info("Todavía no has enviado ningún lote.")
        for meta in lotes:
            estado = meta.get("estado_api") or meta.get("estado", "?")
            coste = f" · ${meta['coste_usd']:.4f}" if meta.get("coste_usd") else ""
            self.terminal.info(
                f"  {meta.get('id')}  {str(meta.get('creado', ''))[:16]}  {meta.get('modelo', '?')}  "
                f"{estado}{coste}  «{str(meta.get('peticion', ''))[:50]}»"
            )

    def recoger_y_mostrar(self, id_lote: str) -> None:
        """Recoge un lote, enseña el resultado y lo añade a la conversación para poder seguir."""
        resultado = self.lotes.recoger(id_lote)
        if resultado.estado == "en curso":
            return
        if resultado.ya_recogido:
            self.terminal.tenue("  (ya recogido antes: copia local, sin coste nuevo)")
        self.terminal.escribir(resultado.texto)
        if resultado.estado != "correcto":
            return
        mensajes = self.agente.mensajes
        if not mensajes or mensajes[-1]["role"] == "assistant":
            meta = self.lotes._leer_meta(id_lote)
            mensajes.append({"role": "user", "content": f"[Consulta enviada por lotes] {meta.get('peticion', '')}"})
            mensajes.append({"role": "assistant", "content": [{"type": "text", "text": resultado.texto}]})
            self.agente.guardar()
            self.terminal.tenue("  El resultado queda en la conversación: puedes seguir hablando de él.")

    def cmd_recoger(self, argumento: str) -> None:
        self.recoger_y_mostrar(self.lotes.resolver_id(argumento))

    def esperar_y_recoger(self, id_lote: str) -> None:
        """Espera a que termine el lote y lo recoge. Ctrl+C deja de esperar, no cancela el lote."""
        try:
            self.lotes.esperar(id_lote)
        except KeyboardInterrupt:
            self.terminal.aviso(f"Dejo de esperar. El lote sigue en marcha: /recoger {id_lote}")
            return
        self.recoger_y_mostrar(id_lote)

    def cmd_esperar(self, argumento: str) -> None:
        self.esperar_y_recoger(self.lotes.resolver_id(argumento))

    def cmd_cancelarlote(self, argumento: str) -> None:
        if not argumento:
            self.terminal.error("Indica el ID del lote: /cancelarlote msgbatch_…  (/lotes los lista)")
            return
        self.lotes.cancelar(argumento)

    def cmd_compactar(self, _: str) -> None:
        self.agente.compactar()

    def cmd_traspaso(self, argumento: str) -> None:
        if argumento.lower().startswith("resumen"):
            self.terminal.info("Pidiendo al modelo un resumen…")
            self.agente.resumen_para_traspaso()
        self.agente.guardar()
        self.terminal.exito(f"Traspaso escrito: {self.agente.registro.carpeta / 'traspaso.md'}")

    def cmd_revertir(self, argumento: str) -> None:
        if not argumento:
            self.terminal.error("Indica el fichero: /revertir codigo/app-macos/motor/guion.py")
            return
        resultado = self.agente.herramientas.revertir(argumento)
        (self.terminal.error if resultado.error else self.terminal.exito)(resultado.texto)
        self.agente.guardar()

    def cmd_limpiar(self, _: str) -> None:
        self.agente.mensajes = []
        self.agente.registro.evento("conversacion_limpiada")
        self.terminal.exito("Conversación olvidada. El gasto y el registro se conservan.")

    def cmd_salir(self, _: str) -> bool:
        return False
