# SLURM — material docente y de referencia

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor* · Última revisión: 2026-11-28

Material sobre **SLURM** (*Slurm Workload Manager*), el gestor de recursos y planificador de trabajos que se usa en la mayoría de los clústeres de cálculo: dos documentos, un juego de fichas, una presentación y código listo para ejecutar.

## Documentos

| Fichero | Qué es | Para quién |
|---|---|---|
| [`slurm-introduccion.docx`](slurm-introduccion.docx) · [pdf](slurm-introduccion.pdf) | Introducción: qué es SLURM, para qué sirve, conceptos básicos y primeros ejemplos. 12 páginas, 6 figuras | Quien no ha enviado nunca un trabajo |
| [`slurm-avanzado.md`](slurm-avanzado.md) · [docx](slurm-avanzado.docx) · [pdf](slurm-avanzado.pdf) | Documento técnico: arquitectura interna, cgroups, planificación, prioridad, QOS, preempción, arrays y flujos, MPI, GPU, contabilidad, API REST y diagnóstico. 23 páginas, 10 figuras | Quien ya usa el clúster y quiere entender el porqué |
| [`slurm-fichas.pdf`](slurm-fichas.pdf) · [docx](slurm-fichas.docx) | 8 fichas de referencia rápida en A5, pensadas para imprimir | Consulta durante el trabajo |
| [`slurm-slides.pptx`](slurm-slides.pptx) · [pdf](slurm-slides.pdf) | Presentación de 23 diapositivas del documento avanzado | Clase o seminario de 40 minutos |

La versión de referencia del documento avanzado es el Markdown; el `.docx` y el `.pdf` se generan a partir de él.

## Carpetas

| Carpeta | Contenido |
|---|---|
| [`codigo/`](codigo/) | 40 ficheros ejecutables, agrupados por tema (ver tabla siguiente) |
| [`figuras/`](figuras/) | Figuras de los dos documentos, en PNG |
| [`generadores/`](generadores/) | Scripts que construyen los documentos, las fichas, la presentación y las figuras |

### Código de ejemplo

| Carpeta | Contenido |
|---|---|
| `codigo/00-introduccion/` | Ejemplos del documento introductorio: primer trabajo, Monte Carlo, array y encadenado |
| `codigo/01-basico/` | Comprobación de lo que concede SLURM y de la afinidad; señales, reintento y guardado de estado |
| `codigo/02-paralelismo/` | OpenMP, MPI (anillo), híbrido MPI+OpenMP, MPMD y pasos simultáneos |
| `codigo/03-arrays-flujos/` | Barrido de parámetros con *job array* y flujo completo con dependencias |
| `codigo/04-gpu/` | Reparto de GPU entre tareas y chuleta de opciones |
| `codigo/05-monitorizacion/` | Eficiencia de un trabajo, estado de la cola, prioridad e informes de uso |
| `codigo/06-admin/` | `slurm.conf`, `cgroup.conf`, `gres.conf`, `job_submit.lua`, prolog/epilog, alta de cuentas y operación diaria |
| `codigo/07-api/` | API REST con JWT y cliente de Python sin dependencias |
| `codigo/08-python/` | Monte Carlo ajustado a la asignación y plantilla de entorno reproducible |

Los scripts `.sbatch` se envían con `sbatch fichero.sbatch`; los `.sh` se ejecutan con `bash fichero.sh` en el nodo de acceso. **Las particiones, la memoria y los módulos son de ejemplo: ajústelos a su clúster antes de usarlos.**

## Cómo se comprobaron los ejemplos

Las salidas que aparecen en los documentos proceden de un clúster de pruebas de **un solo nodo** con SLURM 23.11.4, `slurmdbd` sobre MariaDB, `select/cons_tres` con `CR_Core_Memory`, prioridad multifactor, backfill y preempción por partición. El nodo declara 8 CPU sobre 2 físicas: las salidas sirven para comprobar el funcionamiento, no el rendimiento.

Se ejecutaron y verificaron los ejemplos básicos, los pasos simultáneos, OpenMP, MPI con PMIx, el array de barrido, el flujo con dependencias, las señales con reencolado, los límites de QOS, la preempción, las reservas y los scripts de monitorización. No se ejecutaron los de GPU, contenedores, topología, API REST ni la mayor parte de los de administración, por no disponer del hardware o del servicio; el apartado 16.2 del documento avanzado lo detalla.

## Regenerar el material

Los generadores están en [`generadores/`](generadores/) y esperan encontrar el documento Markdown, `figuras/` y `codigo/` en el directorio de trabajo:

```bash
python3 figs2.py                                  # figuras del documento avanzado
node md2docx.js slurm-avanzado.md slurm-avanzado.docx toc.json
node fichas.js                                    # fichas A5
node slides.js                                    # presentación
```

Dependencias: `python3` con `matplotlib`, `node` con `docx` y `pptxgenjs`, y LibreOffice para convertir a PDF.

## Fuentes

Documentación oficial de SchedMD (<https://slurm.schedmd.com/>), consultada en noviembre de 2026. El apartado 16.3 del documento avanzado enumera las páginas concretas. Las figuras son de elaboración propia.
