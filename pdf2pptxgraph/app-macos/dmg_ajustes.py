"""
Ajustes de dmgbuild para la ventana del .dmg (lo lanza crear_dmg.sh).

    dmgbuild -s dmg_ajustes.py -D app=dist/PDF2PPTXGraph.app -D fondo=ruta.tiff \
             [-D icono=recursos/icono.icns] "PDF2PPTXGraph" dist/PDF2PPTXGraph.dmg

Las medidas de la ventana y de los iconos tienen que coincidir con las de
`fondo_dmg.py`, que dibuja la flecha y el texto justo entre ellos.
"""

import os.path

app = defines["app"]  # noqa: F821 - `defines` lo pone dmgbuild
nombre_app = os.path.basename(app)

format = "UDZO"  # comprimido y de solo lectura, el que abre cualquier Mac
files = [app]
symlinks = {"Applications": "/Applications"}
background = defines["fondo"]  # noqa: F821
if defines.get("icono"):  # noqa: F821
    icon = defines["icono"]  # noqa: F821  # el icono del volumen, el de la app

# Una ventana limpia: sin barras, sin lista lateral, vista de iconos grandes.
window_rect = ((200, 140), (660, 400))  # (esquina, tamaño) en puntos
default_view = "icon-view"
show_status_bar = False
show_tab_view = False
show_toolbar = False
show_pathbar = False
show_sidebar = False
arrange_by = None
icon_size = 128
text_size = 13
label_pos = "bottom"
icon_locations = {nombre_app: (180, 215), "Applications": (480, 215)}
