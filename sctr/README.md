# sctr

Código en C y Python de la asignatura **Sistemas de Control en Tiempo Real** (4.º curso del Grado en Ingeniería Electrónica y Automática, UMH). Aquí se va añadiendo el código que se genera para la asignatura. Las aplicaciones web están en el repositorio [`apps`](https://github.com/RafaUMH2110/apps/tree/main/sctr).

**Autor:** Rafa · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es
*Generado con IA · Revisado por el autor*

## Organización

| Directorio | Contenido |
|---|---|
| `temaNN-…/` | Ejemplos en C de cada tema (POSIX). El tema 8 tiene dos: mutex y semáforos |
| [`ejercicios/`](ejercicios/) | Programas en C de los ejercicios que se citan en apuntes y transparencias |
| [`practica-lorca/`](practica-lorca/) | Práctica de entorno de trabajo: VS Code, gcc, gdb y make en el servidor lorca |
| [`practica-procesos/`](practica-procesos/) | Práctica de creación y manejo de procesos, con un supervisor |
| [`practica-deposito/`](practica-deposito/) | Práctica de control todo/nada de un depósito con pthreads |
| [`practica-pid/`](practica-pid/) | Práctica de control PID de un motor de CC simulado: código base del alumno y scripts Python de análisis |
| [`generadores/`](generadores/) | Scripts Python que generan figuras, portadas y transparencias. Ver su [README](generadores/README.md) |

En los apuntes estos directorios aparecen con guion bajo y dentro de `codigo/`: `codigo/tema05_threads` es aquí `tema05-threads`.

## VS Code

Cada directorio tiene su workspace, `<directorio>/<directorio>.code-workspace`. Se abre con *Archivo → Abrir área de trabajo desde archivo…* o desde el terminal: `code tema05-threads/tema05-threads.code-workspace`.

- **F5** compila el fichero C activo y lo depura con gdb. En `practica-pid` y `generadores` hay además una configuración para Python, que pide los argumentos.
- **Ctrl+Mayús+B** (⇧⌘B) compila el fichero activo.
- *Terminal → Ejecutar tarea…* permite ejecutar el programa con argumentos, ejecutarlo con `sudo`, compilar todo el directorio o borrar los ejecutables.

Para depurar con argumentos, escríbelos en `args`, dentro de `launch`, en el `.code-workspace`.

## Compilar

Hace falta **Linux** con gcc y make: muchos programas usan llamadas propias de Linux (futex, timerfd, afinidad de CPU). Desde macOS o Windows, usa una máquina virtual, WSL o *Remote - SSH*.

```bash
make                        # todo
make DIR=tema05-threads     # un directorio
make clean                  # borra los ejecutables
gcc -Wall -Wextra -std=gnu11 -o prog prog.c -pthread -lrt -lm   # un programa
```

Necesitan privilegios (`sudo ./programa`) los de `tema06-posix-planificacion` (salvo `01`; el `06`, solo con `rt`), `tema08-mutex/09_inversion_medida` y `ejercicios/ej6_1_tareas_rm`. `tema05-threads/06_tarea_periodica` sin privilegios sigue con la política por defecto y lo indica.

## Programas

### [`tema01-introduccion/`](tema01-introduccion/)

| Programa | Qué muestra |
|---|---|
| `01_latencia_periodica` | Latencia y jitter de una tarea periódica (`./01_latencia_periodica [periodo_us] [ciclos]`) |
| `02_ejecutivo_ciclico` | Ejecutivo cíclico de tres tareas y ocupación máxima de cada marco |
| `03_retardo_control` | Efecto del retardo de cómputo en la respuesta de un lazo PI |

### [`tema02-procesos-threads/`](tema02-procesos-threads/)

| Programa | Qué muestra |
|---|---|
| `01_coste_creacion` | Coste de crear 2000 procesos frente a 2000 threads |
| `02_memoria_compartida` | Un hijo no cambia la memoria del padre; un thread sí |
| `03_cambio_contexto` | Coste del cambio de contexto entre procesos y entre threads |

### [`tema03-posix-procesos/`](tema03-posix-procesos/)

| Programa | Qué muestra |
|---|---|
| `01_fork` | fork básico: valor devuelto, getpid/getppid |
| `02_fork_bucle` | fork en bucle: `abanico N` o `arbol N` |
| `03_wait_estado` | waitpid y macros WIFEXITED/WEXITSTATUS/WIFSIGNALED/WTERMSIG |
| `04_zombie_huerfano` | `zombie` o `huerfano` para observarlos con ps |
| `05_fork_exec` | Mini intérprete de órdenes con fork + execvp + waitpid |
| `06_kill_sigaction` | kill y sigaction entre padre e hijo |
| `07_sigchld` | Recogida de hijos sin bloquear al padre |
| `08_supervisor` | Supervisor que relanza un proceso de control que falla |

### [`tema04-planificacion/`](tema04-planificacion/)

| Programa | Qué muestra |
|---|---|
| `01_simulador` | Simulador de FCFS, SJF, SRTF, prioridades y RR (`./01_simulador rr 4 rr.txt`) |
| `02_analisis_rm` | Liu-Layland, tiempo de respuesta RM y test EDF (`./02_analisis_rm C1 T1 C2 T2 …`) |
| `03_analisis_bloqueo` | Tiempos de respuesta con plazos y bloqueos (`./03_analisis_bloqueo C1 T1 D1 B1 …`) |

### [`tema05-threads/`](tema05-threads/)

| Programa | Qué muestra |
|---|---|
| `01_crear_threads` | pthread_create / pthread_join básicos |
| `02_join_retorno` | Valor de retorno de un thread recogido con pthread_join |
| `03_paso_parametros` | Una estructura por thread (y el error de pasar &i) |
| `04_cancelacion` | Cancelación diferida, pthread_testcancel y rutina de limpieza |
| `05_atributos` | Consulta y modificación de atributos; thread detached |
| `06_tarea_periodica` | Lazo de control periódico con clock_nanosleep(TIMER_ABSTIME) y SCHED_FIFO opcional |
| `07_thread_local` | pthread_once y variables _Thread_local |
| `08_barrera` | Arranque simultáneo con pthread_barrier |

### [`tema06-posix-planificacion/`](tema06-posix-planificacion/)

| Programa | Qué muestra |
|---|---|
| `01_politicas` | Rangos de prioridad y cuanto de RR (sin privilegios) |
| `02_proceso_fifo` | Proceso SCHED_FIFO con hijo en la misma CPU (`sleep` para alternar) |
| `03_fifo_vs_rr` | Dos threads de igual prioridad: `fifo` o `rr` |
| `04_thread_prioridad` | Thread con PTHREAD_EXPLICIT_SCHED y cambio con pthread_setschedparam |
| `05_tarea_rt` | Esqueleto de tarea de tiempo real: mlockall, SCHED_FIFO, afinidad, latencia |
| `06_fallos_pagina` | Coste de los fallos de página con y sin mlockall |

### [`tema07-sincronizacion/`](tema07-sincronizacion/)

| Programa | Qué muestra |
|---|---|
| `01_peterson` | Algoritmo de Peterson con atómicos C11 (`ingenuo` para ver el fallo con volatile) |
| `02_spinlock` | Carrera sin protección, cerrojo test-and-set y atomic_fetch_add |
| `03_pipe` | Comunicación padre-hijo por tubería |
| `04_cola_mensajes` | Cola de mensajes POSIX con prioridades |
| `05_memoria_compartida` | shm_open + mmap con semáforo compartido (`sin` para comparar) |
| `06_semaforo_propio` | Operaciones P y V de Dijkstra con cerrojo, cola y futex |
| `07_lectores_escritores` | Lectores y escritores con semáforos |

### [`tema08-mutex/`](tema08-mutex/)

| Programa | Qué muestra |
|---|---|
| `01_carrera_sin_mutex` | Condición de carrera sobre un contador |
| `02_contador_mutex` | El mismo contador protegido con mutex |
| `03_pantalla_mutex` | Pantalla como recurso compartido (`./03_pantalla_mutex sin` para comparar) |
| `04_trylock` | pthread_mutex_trylock y EBUSY |
| `05_prod_cons_mutex_cond` | Productor-consumidor con mutex y variables condicionales |
| `06_herencia_prioridad` | Atributos de mutex: PTHREAD_PRIO_INHERIT y ERRORCHECK |
| `07_semaforo_monitor` | P y V construidas con mutex y variable condicional |
| `08_rwlock` | Cerrojo de lectura-escritura frente a mutex |
| `09_inversion_medida` | Inversión de prioridad medida, con y sin herencia (requiere sudo) |

### [`tema08-semaforos/`](tema08-semaforos/)

| Programa | Qué muestra |
|---|---|
| `01_seccion_critica_threads` | Semáforo no nombrado como mutex entre threads |
| `02_secuenciacion_threads` | Alternancia par/impar entre dos threads |
| `03_seccion_critica_procesos` | Semáforo nombrado entre N procesos (`sin` para comparar) |
| `04_secuenciacion_procesos` | Alternancia padre/hijo con semáforos nombrados |
| `05_prod_cons_sem` | Productor-consumidor con semáforos contadores |
| `06_sem_timedwait` | Espera con plazo (timeout) en un lazo de control |
| `07_traza_pv` | Traza de P y V con tres threads |
| `08_v_de_mas` | Una V de más rompe la exclusión mutua |

### [`tema09-relojes/`](tema09-relojes/)

| Programa | Qué muestra |
|---|---|
| `01_resolucion` | Resolución, granularidad y coste de lectura de los relojes de Linux |
| `02_parametros_temporales` | Mide J, C y R de una tarea periódica (`T D n`) |
| `03_cristian` | Estimación del desfase entre dos relojes con cuatro marcas de tiempo |

### [`tema10-relojes-posix/`](tema10-relojes-posix/)

| Programa | Qué muestra |
|---|---|
| `01_medir_tiempo` | Tiempo transcurrido frente a tiempo de CPU |
| `02_retardos` | Tarea periódica con retardo relativo frente a absoluto (deriva) |
| `03_timeout` | pthread_cond_timedwait con reloj monótono (condattr_setclock) |
| `04_temporizador_senal` | timer_create con SIGEV_SIGNAL, sigwaitinfo y timer_getoverrun |
| `05_temporizador_thread` | timer_create con SIGEV_THREAD y primera expiración absoluta |
| `06_watchdog` | Perro guardián con un temporizador de un solo disparo |
| `07_timerfd_poll` | Dos periodos y una alarma en un thread con timerfd y poll |

### [`ejercicios/`](ejercicios/)

`ejT_N_nombre.c`. Destacan `ej6_1_tareas_rm` (tareas RM con SCHED_FIFO), `ej7_1_filosofos` (`ingenuo` para ver el interbloqueo) y `ej10_1_tarea_periodica` (mide J y R).

### [`practica-lorca/`](practica-lorca/)

| Fichero | Contenido |
|---|---|
| `hola.c` | Primer programa |
| `ficha_alumno.c` | Código base: datos de la máquina que interesan en tiempo real |
| `averiado.c` | Programa con seis errores a propósito. **Da avisos al compilar**; no hay que corregirlo aquí |
| `nivel.c` | Depósito sin threads, con un error que se busca con el depurador |
| `bucle.c` | Proceso que no termina, para practicar `ps`, `top` y `kill` |
| `vscode/` | `tasks.json` y `launch.json` para copiar en `.vscode/` |

### [`practica-procesos/`](practica-procesos/)

| Fichero | Contenido |
|---|---|
| `programa1.c`, `programa2.c`, `programa3.c` | `fork`, `wait` y `exec` básicos |
| `buffer.c` | Salida duplicada por el buffer de `stdio` |
| `arboles.c` | Tres árboles de procesos (`./arboles a`, `b` o `c`) |
| `terminaciones_alumno.c` | Código base: causa de terminación de cuatro hijos |
| `cronometro_alumno.c` | Código base: tiempo real y de CPU de una orden |
| `supervisor_alumno.c` | Código base: supervisor que relanza y para tres procesos |
| `tuberia_alumno.c` | Código base: control de un depósito con dos tuberías |

### [`practica-deposito/`](practica-deposito/)

| Fichero | Contenido |
|---|---|
| `deposito_esqueleto.c` | Esqueleto de las partes 1 y 2: cabeceras, prototipos y comentarios donde va cada función |
| `deposito_alumno.c` | Código base de las partes 1 y 2: threads y mutex |
| `deposito_rt_alumno.c` | Código base de las partes 3 y 4: periodos absolutos, histéresis y alarma por evento |
| `espera_activa.c` | Una espera activa que no termina con `-O2` |
| `carrera_deposito.c` | Condición de carrera sobre el volumen |
| `experimentos.sh` | Ejecuta los experimentos y guarda los CSV en `datos/` (unos 2 minutos) |
| `graficas.py` | Dibuja los CSV: `python3 graficas.py figura.png datos/base.csv` (matplotlib) |

### [`practica-pid/`](practica-pid/)

| Fichero | Contenido |
|---|---|
| `pid_motor_alumno.c` | Código base para el alumno, con TODO 1 a 5. Compila y se ejecuta, pero no controla hasta completarlo |
| `metricas.py` | Sobreoscilación, tiempos y caída por la carga: `python3 metricas.py respuesta.csv` |
| `graficas.py` | Figuras a partir de los CSV de los experimentos: `python3 graficas.py datos figs` (matplotlib) |

Las soluciones de las prácticas y las de la colección de ejercicios no están en este repositorio, que es público.

## Añadir código

1. Ponlo en el directorio de su tema (`NN_nombre.c`) y añade su fila en este README.
2. Si es un directorio nuevo, nómbralo en minúsculas y con guiones y copia en él un `.code-workspace` de otro, con el nombre cambiado. El `Makefile` recoge solo los `tema*/`, `ejercicios/` y `practica*/`.
3. Comprueba que `make` compila sin avisos (salvo `practica-lorca/averiado.c`).
