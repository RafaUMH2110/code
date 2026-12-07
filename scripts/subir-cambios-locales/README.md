# subir-cambios-locales

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

Para cuando trabajas en una carpeta **sin git** (por ejemplo `~/Programas/pdf2pptxgraph/`, obtenida descomprimiendo zips y modificada después con el asistente de mejoras) y quieres saber qué has cambiado respecto al repo y subirlo sin perder nada.

Sin `--subir` es de **solo lectura**. Nunca borra ficheros, nunca toca `main` (trabaja siempre en una rama `local/…`) y excluye `.venv`, `__pycache__`, cachés, `salidas/`, `build/`, `dist/`, `.empaquetado/`, `.env`, `config.ini`, bases de datos, `historial.jsonl` (tu historial), `*.icns` y todo lo que el `.gitignore` del repo ignora. Si algo falla antes del commit, deja el clon como estaba. **No sube ficheros que contengan algo parecido a una clave de API** (Anthropic, OpenAI, Google, GitHub, AWS o claves privadas): hay que pasarla a `.env`.

## Uso

```bash
cd ~/Repos/code            # el clon del repo (o donde lo tengas)
scripts/subir-cambios-locales/subir-cambios-locales.sh             # 1. mira qué difiere
scripts/subir-cambios-locales/subir-cambios-locales.sh --subir     # 2. elige fichero a fichero y abre el PR
```

| Opción | Efecto |
|---|---|
| `-l, --local DIR` | Carpeta local (def.: `~/Programas/pdf2pptxgraph`). La subcarpeta del repo es su nombre en minúsculas (`-s` para cambiarla). |
| `-c, --clon DIR` | Clon del repo. Si no se indica, usa el primero que exista de `~/Repos/code`, `/Users/rafa/Repos/code`, `~/RafaUMH2110/code`; si no hay, clona en `~/Repos/code`. El clon debe estar limpio. |
| `-b, --base COMMIT` | Commit del que partía tu copia. Los ficheros **iguales a ese commit** no son cambios tuyos (solo ha cambiado el repo) y se ignoran. Muy recomendable. |
| `--subir` | Pregunta por cada fichero: `s` subir tu versión, `n` dejar la del repo, `v` ver las diferencias, `q` salir. Crea rama, commit, push y PR (con `gh`; sin él, te da el enlace). |
| `--todo` | Con `--subir`, no pregunta: sube todo lo distinto. |
| `--sin-push` | Crea la rama y el commit en el clon, pero no sube nada. |

## Por qué `--base`

Tu carpeta viene de un zip antiguo. Sin base, un fichero que el repo ha mejorado después y que tú no tocaste sale como «distinto» igual que uno que sí modificaste; subirlo **desharía** el trabajo nuevo del repo. Con `--base` solo salen tus cambios. Si no sabes de qué commit partes, usa la versión del primer zip que descomprimiste (`git log` en el repo da el commit de esa fecha) y, aun así, mira cada diferencia con `v`.

Los ficheros que están en el repo y no en tu carpeta solo se listan: no se borran.
