# Casos de prueba: Referencia_pruebas_tecnologia.pdf

Cada caso indica la página del PDF donde está. Las figuras se numeran según el propio PDF.

| # | Caso | Página | Qué debe pasar al convertir |
|---|------|--------|-----------------------------|
| 1 | Banda de título de color gris (fondo a lado a lado, sin columnas) | 1 | No se toma como figura |
| 2 | Logotipo PNG con transparencia | 1 | Figura o imagen sin fondo blanco |
| 3 | Índice generado (con puntos y números de página) | 1 | No se convierte en diapositiva de contenido |
| 4 | Encabezado y pie con número de página, en todas las páginas | 1-7 | No aparecen como texto de diapositiva |
| 5 | Sección numerada con texto en tipo de párrafo | 2 | Título de sección y texto de cuerpo |
| 6 | Viñetas simples | 2 | Puntos de la diapositiva |
| 7 | Nota al pie | 2 | Sale como texto, no como ecuación ni figura |
| 8 | Fracción dentro de una frase, en línea | 2 | Fórmula con «$…$», no como figura |
| 9 | Igualdad `G_p(z)=…` en línea y repetida en bloque (ecuación 1) | 2 | Con «Ecuaciones editables», no se repite como figura |
| 10 | Figura vectorial dibujada (lazo de realimentación, «Figura 1») | 2 | Figura vectorial con su rótulo |
| 11 | Suma con límites (ecuación 2) | 2 | Ecuación de PowerPoint |
| 12 | Raíces y cociente (ecuación 3) | 2 | Ecuación de PowerPoint |
| 13 | Matrices `pmatrix` (ecuación 4) | 2 | Ecuación o figura, sin partir |
| 14 | Flecha con rótulo `\xrightarrow` (ecuación 5) | 2 | Ecuación; las dos igualdades a cada lado de la flecha |
| 15 | `\overset` (ecuación 6) | 2 | Ecuación |
| 16 | Sistema de dos ecuaciones alineadas (ecuaciones 7-8) | 2 | Dos ecuaciones o una con varias líneas |
| 17 | Integral y transformada (ecuación 9) | 3 | Ecuación |
| 18 | Expresión larga que ocupa la línea entera (ecuación 10) | 3 | Ecuación que cabe o reduce su letra; lo que no quepa se avisa |
| 19 | Dos gráficas lado a lado, una ráster y otra vectorial («Figura 2», subfiguras (a) y (b)) | 3 | Dos figuras o una sola, sin que se pisen |
| 20 | Imagen tipo fotografía JPEG («Figura 3») | 3 | Figura a todo el ancho, sin partir |
| 21 | Tabla numérica con reglas de booktabs («Tabla 1») | 4 | Tabla de PowerPoint o tabla de texto, con sus filas |
| 22 | Tabla con cuadrícula y texto («Tabla 2») | 4 | Tabla con sus celdas |
| 23 | Listado de código Python («Listado 1») | 4 | Listado en fuente monoespaciada, sin tildes |
| 24 | Diagrama de etapas con rótulos y flecha de retorno («Figura 4») | 4 | Figura vectorial |
| 25 | Cuadro de aviso «Importante» | 4 | Texto dentro de un recuadro |
| 26 | Ejercicio con puntos alineados a la derecha («(3 puntos)») | 4-5 | Texto, con la puntuación en su sitio |
| 27 | Lista numerada con lista anidada de viñetas | 5 | Puntos de tres niveles |
| 28 | Figura a página completa (diagrama de bloques, «Figura 5», con pie) | 6 | Figura grande, sin cortarse ni salirse de la diapositiva |
| 29 | Enlaces con URL y texto de enlace | 7 | Texto con el enlace visible |
| 30 | Ecuación con \texttt y \text dentro de la fórmula | 2, 4 | Texto dentro de la ecuación |

Avisos del propio documento: en la página 4 hay una línea de texto que sobresale un poco del margen («Overfull» en LaTeX); no es un fallo del PDF que se quiere probar.
