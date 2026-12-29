# generadores

Scripts Python que generan el material docente de SCTR. Los documentos de Word y PowerPoint que toman como entrada no están en el repositorio: se indican por parámetro.

Dependencias: `pip install matplotlib numpy python-pptx pillow lxml` y las fuentes Liberation (`fonts-liberation`).

| Directorio | Qué hace | Uso |
|---|---|---|
| `figuras/` | Figuras de los apuntes. `figbase.py` es el módulo común; `figs.py` cubre los temas 1 a 3, `figsN.py` el tema N y `figs_ampl.py` la ampliación | `python3 figuras/figs5.py figs` |
| `portadas/` | `portadas.py`: portadas de los apuntes. `portada.py`: rediseño de una portada suelta. `portadas_pptx.py`: portadas de las transparencias | `CSV_PID=fifo.csv CSV_DEP=base.csv python3 portadas/portadas.py plantilla.docx salida/` |
| `apuntes/` | `poner_portada.py` cambia la portada de unos apuntes; `pages.py` busca la página de cada título para el índice (necesita poppler) | `python3 apuntes/poner_portada.py apuntes.docx portada.docx salida.docx` |
| `presentaciones/` | Añade diapositivas a las transparencias; el contenido está en `temas/tNN.py` | `ORIG=orig OUT=out FIGS=figs python3 presentaciones/hazlo.py t07` |

- `CSV_PID` es un CSV de resultados de la práctica PID; `portadas.py` lo necesita para la portada de la solución.
- `CSV_DEP` es un CSV de la práctica del depósito (`base.csv`); hace falta para la portada de su solución.
- `hazlo.py` parte de las presentaciones anteriores a la ampliación, en `ORIG`. La carpeta de `OUT` debe existir.
