# docs

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

Guías y documentos **generales** del repo, es decir, los que no pertenecen a una app concreta.

## Dónde va cada documento

| Tipo | Dónde |
|---|---|
| Manual, README o guía de **una app** | Junto a su app (`telemetria/home/telehome-servicio/README.md`, `scripts/telemet-collector-info/MANUAL.md`…). Así se actualiza con su código |
| Guía o documento **general** (flujo de trabajo, traspasos, procedimientos) | Aquí, en `docs/` |

Reglas: nombres de fichero en minúsculas y con guiones, en Markdown, con la fecha de la última revisión cuando el contenido pueda quedarse viejo.

## Índice

| Documento | De qué trata |
|---|---|
| [`trabajar-con-el-clon-y-vscode.md`](trabajar-con-el-clon-y-vscode.md) | Flujo de trabajo con el clon del repo, VS Code (espacios de trabajo, intérpretes) y el asistente de mejoras, de principio a fin. Redactado el 2026-12-07 |
| [`manejar-el-clon-y-las-ramas.md`](manejar-el-clon-y-las-ramas.md) | Manual de git para tu clon local: ramas, probar PR de Claude, PR apilados, fusionar, limpiar, deshacer y `gh`; cada comando explicado. Redactado el 2026-12-09 |
| [`guia-parches-git.md`](guia-parches-git.md) | Cómo funcionan los parches en git y GitHub: crearlos, aplicarlos (`git apply` / `git am`), errores típicos y flujo seguro |
| [`scripts-traspaso.md`](scripts-traspaso.md) | Traspaso del trabajo sobre `scripts/` (instaladores, informe del colector por SSH, convenciones). Foto del 2026-11-08 |
| [`publicar-apps-rpuertoumh.md`](publicar-apps-rpuertoumh.md) | Publicar apps en `RafaUMH2110/apps` desde tu terminal cuando una sesión de Claude no tiene push, y crear repos nuevos. Redactado el 2026-10-16 |
| [`slurm/`](slurm/) | Material sobre SLURM: documento introductorio, documento técnico avanzado, fichas de referencia, presentación y código de ejemplo. Redactado el 2026-11-28 |
| [`git-github/`](git-github/) | Material docente de Git y GitHub: manual (Markdown y Word), fichas y presentación (PDF). Redactado el 2026-12-03 |
| [`parches-pendientes/`](parches-pendientes/) | Parches generados y **aún sin aplicar**, con sus instrucciones. Carpeta temporal: se borra al aplicarlos |

## Copias fuera del repo

Estos documentos también existen en el proyecto «Telemetría» de Claude y en la carpeta «Claude» de Google Drive. **La versión de referencia es la de este repo**; las otras son copias para consulta y pueden quedarse desactualizadas.
