---
title: "SLURM en profundidad"
subtitle: "Arquitectura, planificación y uso avanzado de un gestor de recursos"
author: "Rafael Puerto · Departamento de Ingeniería de Sistemas y Automática · Universidad Miguel Hernández de Elche · r.puerto@umh.es"
date: "Noviembre de 2026 · Generado con IA · Revisado por el autor"
lang: es-ES
---

# 1. Alcance y cómo leer este documento

Este documento continúa la *Introducción a SLURM* y está pensado para quien ya ha enviado trabajos con `sbatch` y necesita entender **qué ocurre por debajo**: cómo decide SLURM el orden de la cola, cómo aísla los recursos dentro de un nodo, cómo se construyen flujos de cientos de trabajos y cómo se diagnostica un clúster que va lento.

Cada apartado sigue el mismo patrón: primero el mecanismo, después un ejemplo ejecutable y, por último, las consecuencias prácticas. Todo el código está en la carpeta [`codigo/`](codigo/) y se puede descargar y ejecutar tal cual.

| Si busca… | Vaya a |
|---|---|
| Qué hace cada proceso de SLURM y en qué orden | [2. Arquitectura interna](#2-arquitectura-interna-y-vida-de-un-trabajo) |
| Por qué su trabajo no usa todas las CPU que pidió | [3. Modelo de recursos](#3-el-modelo-de-recursos) y [4. Pedir recursos](#4-pedir-recursos-con-precisión) |
| Por qué otro trabajo entró antes que el suyo | [5. Planificación](#5-planificación-cómo-se-decide-el-orden) |
| Cuotas, QOS, preempción y reservas | [6. Políticas](#6-políticas-cuentas-qos-preempción-y-reservas) |
| Arrays, dependencias, reintentos, trabajos heterogéneos | [7. Trabajos avanzados](#7-trabajos-avanzados) |
| MPI, OpenMP, híbrido, MPMD | [8. Paralelismo real](#8-paralelismo-real-openmp-mpi-e-híbrido) |
| GPU y recursos genéricos | [9. GPU y GRES](#9-gpu-y-recursos-genéricos-gres) |
| Medir consumo y eficiencia | [11. Contabilidad](#11-contabilidad-y-eficiencia) |
| Automatizar desde Python o REST | [12. Automatización](#12-automatización-rest-python-y-plugins) |
| Un trabajo que falla o un clúster lento | [14. Diagnóstico](#14-diagnóstico-de-problemas) |

> **Sobre las versiones.** Los conceptos son estables desde hace años, pero los nombres de algunos parámetros cambian entre versiones. Compruebe siempre la suya con `sinfo --version` y consulte `man slurm.conf` en el propio clúster. Las opciones aquí descritas corresponden a las ramas 23.11 a 26.x.

---

# 2. Arquitectura interna y vida de un trabajo

## 2.1. Las piezas

SLURM es un sistema distribuido con un cerebro central y un agente en cada nodo.

![Componentes de SLURM y complementos que determinan su comportamiento](figuras/g10_componentes.png)

- **`slurmctld`** (controlador): mantiene en memoria el estado completo del clúster —nodos, particiones, cola, reservas— y es quien decide. Es el único que escribe en `StateSaveLocation`, el directorio con el estado persistente: si se pierde, se pierden los trabajos en cola. Puede haber un controlador de respaldo que comparte ese directorio y toma el relevo si el principal cae.
- **`slurmd`**: un demonio por nodo de cómputo. Publica los recursos del nodo, recibe las peticiones de lanzamiento, ejecuta el *prolog*, crea el cgroup del trabajo y arranca un `slurmstepd` por cada paso.
- **`slurmstepd`**: el proceso que realmente contiene las tareas del usuario. Gestiona la entrada/salida estándar, la contabilidad del paso y la propagación de señales.
- **`slurmdbd`**: guarda la contabilidad y las reglas (cuentas, QOS, límites) en una base de datos. Es opcional, pero sin él no hay `sacct`, ni fairshare, ni cuotas.
- **`slurmrestd`**: expone la misma funcionalidad como API REST, para portales y automatización.

Casi todo el comportamiento concreto lo deciden **complementos** (*plugins*) intercambiables: qué algoritmo planifica, cómo se calcula la prioridad, cómo se aíslan los procesos, qué se contabiliza. Por eso dos clústeres con la misma versión de SLURM pueden comportarse de forma muy distinta: lo que cambia es `slurm.conf`.

## 2.2. Qué ocurre al enviar un trabajo

![Recorrido de un trabajo desde el envío hasta la limpieza del nodo](figuras/g1_flujo.png)

1. `sbatch` empaqueta el script, el entorno y las opciones y los manda al controlador mediante una llamada autenticada (habitualmente con MUNGE).
2. Antes de aceptarlo, el controlador puede pasarlo por un complemento `job_submit` —a menudo un script Lua del centro— que completa valores, redirige a una partición o rechaza la petición.
3. El trabajo entra en la cola en estado `PENDING` y recibe una prioridad.
4. En cada ciclo, el planificador busca recursos para los trabajos por orden de prioridad; cuando los encuentra, los reserva.
5. El controlador avisa a los `slurmd` implicados.
6. Cada `slurmd` ejecuta el *prolog*, crea el cgroup del trabajo y lanza un `slurmstepd`.
7. `slurmstepd` fija las tareas a sus CPU y ejecuta el programa del usuario. Al terminar, el *epilog* limpia el nodo y la contabilidad se envía a `slurmdbd`.

Dos consecuencias prácticas de este recorrido:

- **El controlador es un recurso escaso.** Cada `squeue` o `sacct` es una llamada al controlador. Un bucle `while true; do squeue; sleep 1; done` multiplicado por cien usuarios degrada el clúster entero. Si necesita esperar a un trabajo, use intervalos de decenas de segundos o `srun --wait`/dependencias.
- **El trabajo no empieza donde lo envió.** El script se ejecuta en un nodo de cómputo, con el entorno que SLURM haya propagado (por defecto, casi todo) y con el directorio de trabajo de la carpeta desde la que lo envió, que debe ser visible desde el nodo.

---

# 3. El modelo de recursos

## 3.1. De nodos a TRES

SLURM no reparte «ordenadores»: reparte **recursos rastreables** o TRES (*Trackable RESources*). <!-- TRES --> Un TRES es un par tipo/nombre que se puede contar, limitar y facturar; siempre existen CPU, memoria, nodos y energía, y el administrador puede añadir GPU (`gres/gpu`), licencias o sistemas de ficheros.

El reparto dentro del nodo lo hace el complemento **`select/cons_tres`**, hoy el estándar. Sin él, SLURM entrega nodos enteros y un trabajo de una CPU deja ociosas las 63 restantes. Con él, varios trabajos conviven en un nodo mientras queden recursos libres. La contrapartida es que un trabajo que necesite el nodo completo debe pedirlo con `--exclusive`.

Lo que se consume se fija con `SelectTypeParameters`:

| Valor | Qué se reparte |
|---|---|
| `CR_CPU` | CPU sueltas, sin noción de socket ni núcleo |
| `CR_Core` | núcleos |
| `CR_Socket` | sockets completos |
| `CR_CPU_Memory`, `CR_Core_Memory`, `CR_Socket_Memory` | lo anterior **y además la memoria** |

La diferencia entre `CR_Core` y `CR_Core_Memory` es enorme en la práctica: si la memoria no es consumible, nada impide que dos trabajos pequeños agoten la RAM del nodo y se maten entre ellos. En un clúster compartido, la memoria debe ser consumible, y entonces `RealMemory` debe estar bien declarado en cada nodo.

## 3.2. Qué es una «CPU»

Según la configuración, una CPU de SLURM puede ser un **núcleo físico** o un **hilo de hardware**. Un nodo con 2 sockets × 32 núcleos × 2 hilos puede aparecer como 64 o como 128 CPU. Conviene comprobarlo antes de dimensionar un trabajo:

```bash
$ sinfo -N -o "%n %c %z %m"     # nodo, CPU, sockets:núcleos:hilos, memoria
$ scontrol show node nodo01 | grep -E "CPUTot|ThreadsPerCore|RealMemory"
```

Si hay dos hilos por núcleo y el programa satura la unidad aritmética, dos hilos en el mismo núcleo rinden mucho menos que dos núcleos distintos. Para esos casos existe `--hint=nomultithread`, que reserva núcleos completos.

## 3.3. El aislamiento real: cgroups

Pedir 4 CPU no impide por sí solo usar 64: el aislamiento lo imponen los **cgroups** del núcleo Linux, configurados en `cgroup.conf`.

![Anatomía de un nodo: cgroup del trabajo, pasos y límites](figuras/g2_nodo.png)

```ini
# codigo/06-admin/cgroup.conf
CgroupPlugin=autodetect
ConstrainCores=yes      # cpuset: el trabajo solo ve sus núcleos
ConstrainRAMSpace=yes   # memory.max: límite duro de memoria
ConstrainSwapSpace=yes
AllowedSwapSpace=0
ConstrainDevices=yes    # solo ve las GPU concedidas
```

Qué implica cada uno:

- **`ConstrainCores=yes`** coloca al trabajo en un *cpuset*. Desde dentro, `nproc` sigue informando de los núcleos del nodo, pero `len(os.sched_getaffinity(0))` y `taskset` muestran los reales. Esta diferencia es la causa de que tantos programas lancen 64 hilos cuando tienen 4 CPU.
- **`ConstrainRAMSpace=yes`** fija `memory.max`. Al superarlo actúa el *OOM killer* del núcleo, que mata procesos del trabajo mientras el paso puede seguir vivo; en la contabilidad aparece como `OUT_OF_MEMORY`. Es distinto de `OverMemoryKill`, que mata el paso entero.
- **`ConstrainDevices=yes`** es lo que hace que `nvidia-smi` dentro del trabajo solo muestre las GPU asignadas.

La jerarquía de cgroups sigue la del trabajo: un cgroup por trabajo, dentro uno por paso y, si procede, uno por tarea. Por eso la contabilidad puede dar consumo desglosado por paso.

> **Dónde mirar.** Si un trabajo muere sin mensaje claro, `dmesg` en el nodo (o el registro de `slurmd`) suele contener la línea del OOM killer con el proceso elegido.

---

# 4. Pedir recursos con precisión

## 4.1. Las cuatro preguntas

Toda petición responde a cuatro preguntas independientes:

| Pregunta | Opción | Error típico |
|---|---|---|
| ¿Cuántos procesos? | `--ntasks` | Pedir muchas tareas para un programa secuencial |
| ¿Cuántas CPU usa cada proceso? | `--cpus-per-task` | Dejarlo en 1 con un programa de hilos |
| ¿Cómo se reparten por nodos? | `--nodes`, `--ntasks-per-node` | Repartir en varios nodos un programa de memoria compartida |
| ¿Cuánta memoria y por cuánto tiempo? | `--mem` / `--mem-per-cpu`, `--time` | Pedir «de más por si acaso» y esperar días |

El primer ejemplo del repositorio muestra lo que SLURM ha concedido realmente:

```bash
# codigo/01-basico/01-recursos.sbatch (fragmento)
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=256M

srun --cpus-per-task=$SLURM_CPUS_PER_TASK --cpu-bind=cores,verbose \
     bash -c 'echo "tarea $SLURM_PROCID en $(hostname) -> CPU $(taskset -cp $$ | cut -d: -f2)"'
```

Salida en el clúster de pruebas:

```text
Tareas=2  CPU/tarea=2  CPU en este nodo=4
cpu-bind=MASK - vm, task  0  0 [1978]: mask 0x1 set
cpu-bind=MASK - vm, task  1  1 [1979]: mask 0x2 set
   ReqTRES=cpu=4,mem=1G,node=1,billing=4
   AllocTRES=cpu=4,mem=1G,node=1,billing=4
```

Tres lecturas: el trabajo ocupa **4 CPU** (2 tareas × 2 CPU), la memoria total es 1 GiB (4 × 256 MiB) y el campo `billing=4` es lo que se facturará a la cuenta. Las máscaras de afinidad de este ejemplo son de un solo bit porque la máquina de pruebas tiene dos CPU físicas; en un nodo real con 2 CPU por tarea se vería `0x3`, `0xc`, etc.

## 4.2. Reparto y fijación de tareas

Dos opciones gobiernan dónde acaba cada proceso:

- **`--distribution=<nodos>[:<sockets>[:<núcleos>]]`** decide el reparto. `block` llena un nodo antes de pasar al siguiente; `cyclic` va rotando. El valor por defecto es `block:cyclic`.
- **`--cpu-bind=`** fija cada tarea a sus CPU: `cores`, `threads`, `sockets`, `map_cpu:0,2,4,6`, `mask_cpu:0x1,0x4`, o `none` para desactivarlo. Añadir `verbose` imprime la máscara efectiva, que es la forma más rápida de comprobar que la colocación es la deseada.

La fijación solo funciona si el administrador ha activado un complemento de tareas (`TaskPlugin=task/affinity`, `task/cgroup` o ambos); con `task/none` las opciones se aceptan pero no hacen nada.

En lugar de calcular máscaras a mano suele bastar con describir la forma del nodo: `--sockets-per-node`, `--cores-per-socket`, `--threads-per-core` (o su forma corta `-B S:C:T`), que además activan la fijación automáticamente.

## 4.3. Un paso no hereda todo

Desde la versión 22.05, `srun` **no hereda** el valor de `--cpus-per-task` que recibió `sbatch`. Es la causa número uno de trabajos que, inexplicablemente, usan una sola CPU por proceso:

```bash
#SBATCH --cpus-per-task=8
srun ./programa                                   # ← recibe 1 CPU por tarea
srun --cpus-per-task=$SLURM_CPUS_PER_TASK ./programa   # ← correcto
```

La alternativa es exportar `SRUN_CPUS_PER_TASK=$SLURM_CPUS_PER_TASK` al principio del script.

## 4.4. Pasos simultáneos dentro de una reserva

Dentro de una misma reserva se pueden lanzar varios pasos a la vez. Desde la versión 20.11 los pasos **no comparten** recursos por defecto: el primero se queda con todo y los siguientes esperan. Las dos opciones que lo resuelven son `--exact` (cada paso toma exactamente lo que pide) y `--overlap` (se permite compartir).

```bash
# codigo/02-paralelismo/pasos-paralelos.sbatch
#SBATCH --ntasks=4
for i in 1 2 3 4; do
    srun --ntasks=1 --cpus-per-task=1 --exact bash -c "echo paso $i; sleep 10" &
done
wait
```

Resultado real, donde se ven los cuatro pasos simultáneos y el paso final que vuelve a usar las cuatro CPU:

```text
JobID             JobName  AllocCPUS      State    Elapsed
------------ ------------ ---------- ---------- ----------
2                   pasos          4    RUNNING   00:00:40
2.batch             batch          4    RUNNING   00:00:40
2.0                  bash          1  COMPLETED   00:00:10
2.1                  bash          1  COMPLETED   00:00:10
2.2                  bash          1  COMPLETED   00:00:10
2.3                  bash          1  COMPLETED   00:00:10
2.4                  bash          4  COMPLETED   00:00:00
```

Este patrón es la forma correcta de agrupar tareas cortas: un trabajo con muchos pasos pesa mucho menos en el planificador que muchos trabajos de un paso.

---

# 5. Planificación: cómo se decide el orden

## 5.1. Dos planificadores a la vez

SLURM ejecuta en realidad dos bucles:

- El **planificador principal** recorre la cola **por orden estricto de prioridad** dentro de cada partición. Si un trabajo no cabe, los siguientes de esa partición tampoco se programan, para no robarle los recursos por los que espera. Se dispara al enviar o terminar trabajos, con una profundidad limitada (`default_queue_depth`, 100 por omisión), y recorre la cola completa cada `sched_interval` (60 s por omisión).
- El **backfill** (`sched/backfill`, activo por defecto) rellena los huecos: adelanta trabajos de menor prioridad **solo si no retrasan el inicio previsto** de ninguno más prioritario.

![El backfill adelanta un trabajo que cabe en el hueco sin tocar la reserva](figuras/g5_backfill_ventana.png)

Parámetros que todo administrador acaba tocando, en `SchedulerParameters`:

| Parámetro | Por defecto | Para qué |
|---|---|---|
| `bf_interval` | 30 s | Cada cuánto se ejecuta el backfill |
| `bf_window` | 1440 min | Hasta dónde mira en el futuro; conviene que cubra el `MaxTime` mayor |
| `bf_resolution` | 60 s | Granularidad del plan; subirla abarata ventanas grandes |
| `bf_max_job_test` | 100 | Cuántos trabajos examina por ciclo |
| `bf_max_job_user` | sin límite | Cuántos puede arrancar un mismo usuario por ciclo |
| `bf_continue` | — | Permite seguir tras soltar los bloqueos y ver más trabajos |

De aquí sale la regla práctica más rentable para el usuario: **declarar un `--time` ajustado**. El backfill solo puede adelantar un trabajo si sabe que terminará antes de la reserva siguiente; quien pide 7 días para un cálculo de 2 horas se excluye de todos los huecos.

## 5.2. La prioridad multifactor

Con `PriorityType=priority/multifactor`, la prioridad es una **suma ponderada** de factores normalizados entre 0 y 1, menos el valor `nice`:

```text
Prioridad = PriorityWeightAge       × factor_antigüedad
          + PriorityWeightFairshare × factor_fairshare
          + PriorityWeightJobSize   × factor_tamaño
          + PriorityWeightPartition × factor_partición
          + PriorityWeightQOS       × factor_qos
          + Σ ( PriorityWeightTRES  × factor_TRES )
          - nice
```

![Factores normalizados y su contribución tras aplicar los pesos](figuras/g3_prioridad.png)

Los factores principales:

- **Antigüedad**: crece con la espera y llega a 1,0 en `PriorityMaxAge` (7 días por omisión). No crece mientras el trabajo está bloqueado por una dependencia.
- **Fairshare**: compara lo que a una cuenta le corresponde con lo que ha consumido. Es casi siempre el factor de mayor peso.
- **Tamaño**: por omisión favorece a los trabajos grandes; con `PriorityFavorSmall=YES` se invierte.
- **Partición** y **QOS**: valores enteros que el administrador asigna.
- **TRES**: permite encarecer recursos escasos, por ejemplo las GPU.

Para ver el desglose real de los trabajos en cola basta con `sprio`. Este es el del clúster de pruebas, con `PriorityWeightFairshare=10000`:

```text
$ sprio -l
   JOBID PARTITION   USER  ACCOUNT  PRIORITY  AGE  FAIRSHARE  JOBSIZE  PARTITION  QOS
      46 batch     alumno   grupoa      6770    0       3333      438       1000 2000
      47 batch     alumno   grupoa      6770    0       3333      438       1000 2000
      48 debug     alumno   grupoa      6645    0       3333      312       1000 2000
```

Se lee así: los tres trabajos comparten fairshare (mismo usuario) y QOS; la diferencia está en el tamaño, porque los de la partición `batch` piden más CPU. Con `sprio -w` se consultan los pesos configurados.

## 5.3. Fairshare con Fair Tree

El algoritmo por omisión desde la versión 19.05 es **Fair Tree**. A cada asociación se le calcula un valor de equidad de nivel:

```text
LF = S / U        S = cuota asignada entre los hermanos
                  U = uso efectivo entre los hermanos
```

`LF > 1` significa que esa cuenta ha consumido **menos** de lo que le corresponde. El árbol se recorre en profundidad ordenando los hijos de cada nivel por `LF`, y los usuarios reciben su factor según el orden en que se los encuentra.

![Recorrido de Fair Tree sobre un árbol de dos cuentas](figuras/g4_fairtree.png)

La propiedad que lo hace predecible: **cualquier usuario de una cuenta mejor situada va por delante de todos los usuarios de una cuenta peor situada**, sin que las decisiones internas de un grupo perjudiquen a otro.

El uso acumulado no pesa eternamente: decae con una semivida `PriorityDecayHalfLife` (7 días por omisión). Para ver la situación propia:

```text
$ sshare -U -o Account,User,RawShares,NormShares,RawUsage,EffectvUsage,FairShare
Account       User  RawShares  NormShares  RawUsage  EffectvUsage  FairShare
grupoa      alumno          1    0.500000       426      1.000000   0.333333
```

`EffectvUsage` (1,00) muy por encima de `NormShares` (0,50) indica que esa cuenta está consumiendo más de lo que le toca; su factor de fairshare bajará hasta que el resto se ponga al día.

## 5.4. Vigilar al planificador: `sdiag`

`sdiag` es la radiografía del controlador y la primera orden ante un «el clúster va lento»:

```text
$ sdiag
Backfilling stats
    Total backfilled jobs (since last slurm start): 1
    Total cycles: 8
    Last cycle: 92            ← microsegundos
    Mean cycle: 179
    Last depth cycle: 2       ← trabajos examinados
    Last queue length: 2
    Mean table size: 3
```

Qué mirar:

- **`Mean cycle` del backfill creciendo hasta decenas de segundos**: la ventana o la profundidad son demasiado grandes para el tamaño de la cola.
- **`Last queue length` muy alto** con `bf_max_job_test` por defecto: hay trabajos que el backfill nunca llega a examinar.
- **Estadísticas de RPC por usuario**: delatan a quien consulta en bucle.

`sdiag --reset` pone los contadores a cero (solo administradores) y permite medir el efecto de un cambio de configuración.

---

# 6. Políticas: cuentas, QOS, preempción y reservas

## 6.1. Asociaciones y jerarquía

Todo lo que no es «recursos» es una **asociación**: la combinación de clúster, cuenta, usuario y, si procede, partición. Las asociaciones viven en `slurmdbd` y son las que llevan las cuotas, el reparto y el historial.

```bash
# codigo/06-admin/cuentas-y-limites.sh (fragmento)
sacctmgr -i add account isa       Cluster=aula Description="Ing. Sistemas y Automática"
sacctmgr -i add account arp       Cluster=aula Parent=isa
sacctmgr -i add user alu01,alu02  Account=arp DefaultAccount=arp
sacctmgr -i modify account arp       set Fairshare=100
sacctmgr -i modify account tecnomoda set Fairshare=50
```

El árbol resultante se consulta así (salida real del clúster de pruebas):

```text
$ sacctmgr show assoc Cluster=aula format=Account,User,Share,QOS tree
root                              1               normal
 grupoa                           1     normal,practicas
  grupoa           alumno         1     normal,practicas
 grupob                           1               normal
```

## 6.2. QOS: reglas que se pueden conceder

Una **QOS** es un conjunto de límites y privilegios que se concede a asociaciones. Es la herramienta natural para separar «prácticas» de «proyectos de investigación» sin crear particiones nuevas.

```bash
sacctmgr -i add qos practicas \
    Priority=10 MaxWall=04:00:00 MaxTRESPerUser=cpu=32,gres/gpu=1 \
    MaxJobsPerUser=4 MaxSubmitJobsPerUser=50 Flags=DenyOnLimit
```

Los límites más usados:

| Límite | Alcance | Efecto |
|---|---|---|
| `GrpTRES` | grupo | TRES simultáneos; al llegar al tope, los demás esperan |
| `GrpTRESMins` | grupo | Presupuesto de TRES·minuto que se consume y decae |
| `MaxTRESPerJob` / `MaxTRESPerUser` | trabajo / usuario | Tope por trabajo o por usuario |
| `MaxJobs`, `MaxSubmitJobs` | asociación | En ejecución y en cola |
| `MaxWallDurationPerJob` | trabajo | Tiempo máximo |

Un detalle que ahorra incidencias: por omisión, un trabajo que excede un límite se queda **pendiente para siempre** sin explicación evidente. Con la marca **`DenyOnLimit`** se rechaza en el momento del envío, que es mucho más fácil de entender. Comprobación real con `MaxSubmitJobsPerUser=10`:

```text
$ for i in $(seq 1 12); do sbatch --qos=practicas ... ; done
Submitted batch job 31
...
Submitted batch job 40
sbatch: error: Batch job submission failed: Job violates accounting/QOS policy
       (job submit limit, user's size and/or time limits)
```

El orden en que se buscan los límites es: QOS de la partición, QOS del trabajo, asociación del usuario, cuentas superiores y, por último, el límite de la partición. **Gana el primero que esté definido**, no el más restrictivo.

## 6.3. Preempción

La preempción permite que un trabajo importante desaloje a otro. Se configura con dos parámetros: **quién puede desalojar** (`PreemptType`) y **qué le pasa al desalojado** (`PreemptMode`).

| `PreemptType` | Criterio |
|---|---|
| `preempt/partition_prio` | Una partición con `PriorityTier` mayor desaloja a las inferiores |
| `preempt/qos` | Las reglas vienen de las QOS definidas en la base de datos |

| `PreemptMode` | Qué ocurre |
|---|---|
| `CANCEL` | El trabajo se cancela |
| `REQUEUE` | Vuelve a la cola y se reiniciará desde el principio |
| `SUSPEND` | Se suspende en memoria y se reanuda después (requiere `GANG`) |

`GraceTime` concede un margen antes de la parada, y `PreemptExemptTime` fija un tiempo mínimo de ejecución antes de que un trabajo pueda ser desalojado —imprescindible para que un trabajo largo no muera a los dos minutos de empezar, una y otra vez.

Prueba real con una partición `urgente` de `PriorityTier=100` frente a `batch` de `PriorityTier=1`:

```text
$ squeue                      # antes
 JOBID PARTITIO      NAME ST   TIME
    41    batch   victima  R   0:12

$ sbatch -p urgente -n8 ...   # llega el trabajo urgente

$ squeue                      # 15 segundos después
    41    batch   victima PD   0:00   (BeginTime)
    42  urgente   urgente  R   0:14
$ sacct -X -o JobID,JobName,State,Elapsed --name=victima
41           victima  PREEMPTED   00:00:12
```

El trabajo 41 quedó en estado `PREEMPTED` y volvió a la cola. **Para el usuario esto significa que, en un clúster con preempción, todo trabajo largo debería guardar su estado periódicamente** (apartado 7.4).

## 6.4. Reservas

Una reserva aparta recursos para un grupo durante una ventana temporal: una práctica, una demostración o una parada de mantenimiento.

```bash
# Parada de mantenimiento: nadie entra y no se respetan los trabajos en curso
scontrol create reservation ReservationName=mant_sabado \
    starttime=2026-12-05T08:00:00 duration=480 nodes=ALL \
    flags=maint,ignore_jobs user=root

# Aula para una práctica, con la marca magnetic
scontrol create reservation ReservationName=practica_arp \
    starttime=now+1hour duration=120 nodecnt=1 accounts=grupoa flags=magnetic
```

Salida real de la segunda:

```text
ReservationName=practica_arp StartTime=2026-11-28T22:15:39 EndTime=2026-11-29T00:15:39
   Nodes=vm NodeCnt=1 CoreCnt=8 PartitionName=debug Flags=MAGNETIC
   TRES=cpu=8
   Accounts=grupoa State=INACTIVE
```

Marcas útiles: `MAINT` (mantenimiento, se contabiliza aparte), `IGNORE_JOBS` (crear la reserva sobre trabajos en marcha), `DAILY`/`WEEKLY` (repetición), `FLEX` (los trabajos pueden empezar antes o acabar después) y `MAGNETIC`, que atrae automáticamente los trabajos de los usuarios autorizados sin que tengan que escribir `--reservation`. Normalmente el usuario sí debe indicarla:

```bash
sbatch --reservation=practica_arp -N1 practica.sbatch
```

El trabajo debe caber entero dentro de la ventana: si faltan diez minutos para el final, un trabajo de una hora no arrancará.

---

# 7. Trabajos avanzados

## 7.1. Job arrays

Un **array** envía con una sola orden un conjunto de trabajos idénticos en recursos y distintos en un índice. Es la herramienta adecuada para barridos de parámetros, procesamiento de muchos ficheros o réplicas con semillas distintas.

```bash
#SBATCH --array=1-18%6        # 18 elementos, como mucho 6 a la vez
#SBATCH --output=salidas/%x_%A_%a.out
srun python3 barrido.py "$SLURM_ARRAY_TASK_ID"
```

Claves:

- `%A` es el identificador del array y `%a` el índice; usar ambos evita que los elementos se pisen la salida.
- El sufijo `%N` limita la concurrencia, lo que evita monopolizar la cola y resulta imprescindible cuando cada elemento usa una licencia o una GPU.
- Los índices admiten listas y saltos: `--array=1,5,9`, `--array=0-20:5`.
- `scancel 123` cancela todo el array; `scancel 123_7`, solo un elemento.
- Si hay más casos que el `MaxArraySize` del clúster, hay que trocear el barrido.

El ejemplo [`codigo/03-arrays-flujos/barrido.py`](codigo/03-arrays-flujos/barrido.py) traduce el índice a una combinación concreta de la rejilla, de modo que no hace falta generar antes un fichero de casos:

```python
REJILLA = {"tasa": [0.001, 0.01, 0.1], "lotes": [16, 32], "capas": [2, 4, 8]}

def casos():
    nombres = list(REJILLA)
    return [dict(zip(nombres, v)) for v in itertools.product(*REJILLA.values())]

caso = casos()[idx - 1]        # idx = SLURM_ARRAY_TASK_ID
```

El patrón alternativo, cuando los casos vienen de un fichero, es igual de corto:

```bash
FICHERO=$(sed -n "${SLURM_ARRAY_TASK_ID}p" lista.txt)
```

## 7.2. Dependencias y flujos de trabajo

`--dependency` encadena trabajos sin que nadie tenga que vigilar la cola.

| Tipo | Cuándo arranca |
|---|---|
| `afterok:ID` | El anterior terminó con código 0 |
| `afterany:ID` | El anterior terminó, con el resultado que sea |
| `afternotok:ID` | El anterior falló (útil para avisos y limpieza) |
| `after:ID[+min]` | El anterior empezó (opcionalmente, hace *min* minutos) |
| `singleton` | No hay otro trabajo mío con el mismo nombre en marcha |

![Flujo completo: preparación, array de 18 casos, agregación e informe](figuras/g9_flujo_trabajo.png)

```bash
# codigo/03-arrays-flujos/flujo.sh
prep=$(sbatch --parsable preparar.sbatch)
barrido=$(sbatch --parsable --dependency=afterok:$prep  barrido.sbatch)
agreg=$(sbatch   --parsable --dependency=afterok:$barrido agregar.sbatch)
informe=$(sbatch --parsable --dependency=afterany:$agreg  informe.sbatch)
```

Ejecución real de principio a fin: las cuatro etapas se enviaron de una vez y, al cabo de unos minutos, la agregación encontró los 18 resultados sin intervención manual.

```text
$ bash flujo.sh
Preparación:  6
Barrido:      7  (array)
Agregación:   8
Informe:      9

     JOBID         NAME    STATE           DEPENDENCY
         9      informe  PENDING afterany:8(unfulfill
         8      agregar  PENDING afterok:7_*(unfulfil
7_[1-18%6]      barrido  PENDING afterok:6(unfulfille
         6     preparar  PENDING               (null)

$ cat salidas/agregar_*.out
18 casos completados

 idx    tasa  lotes  capas    metrica
  15     0.1     16      8   0.050000
  14     0.1     16      4   0.025000
```

Dos avisos:

- Con `afterok` sobre un array se espera a **todos** sus elementos.
- Si una dependencia `afterok` ya no puede cumplirse, el trabajo puede quedarse pendiente indefinidamente con el motivo `DependencyNeverSatisfied`. Conviene revisar la cola o configurar la etapa final con `afterany`, como en el ejemplo, para que siempre quede un informe.

`singleton` merece mención aparte: encadena ejecuciones sucesivas del mismo script sin necesidad de calcular identificadores, lo que resuelve con una línea el caso de la simulación larga que se reanuda por tramos.

## 7.3. Trabajos heterogéneos

Cuando un cálculo necesita piezas distintas —un proceso de control con mucha memoria y veinte trabajadores con GPU—, un **trabajo heterogéneo** reserva varios componentes a la vez:

```bash
sbatch -n1 -c4 --mem=64G -t 2:00:00 : \
       -n20 -c8 --gpus-per-task=1 --mem-per-gpu=32G -t 2:00:00 lanzar.sh
```

En un script se separan con una línea `#SBATCH hetjob`. El primer componente es el **líder** y da nombre al conjunto; `squeue` los muestra como `123+0`, `123+1`:

```text
$ scontrol show job 50
JobId=50 HetJobId=50 HetJobOffset=0 JobName=het
   HetJobIdSet=50-51
   NumNodes=1 NumCPUs=1 NumTasks=1
JobId=51 HetJobId=50 HetJobOffset=1 JobName=het
   HetJobIdSet=50-51
   NumNodes=1 NumCPUs=2 NumTasks=2
```

Puntos a tener en cuenta: el script se ejecuta en el componente 0 y `srun` lanza solo ahí salvo que se indique `--het-group`; `SLURM_HET_SIZE` da el número de componentes; solo el backfill sabe programarlos; y no se pueden combinar con arrays. Cada componente obtiene su propia asignación, de modo que el conjunto necesita suficientes nodos para todos a la vez: en el clúster de pruebas, de un solo nodo, los dos componentes quedaron planificados en instantes distintos y el trabajo no llegó a arrancar.

## 7.4. Señales, reintentos y guardado de estado

En un clúster con límites de tiempo y preempción, un trabajo largo **tiene que** poder reanudarse. SLURM ofrece el mecanismo; el estado lo guarda el programa.

```bash
#SBATCH --signal=B:USR1@30    # SIGUSR1 al script 30 s antes del límite
#SBATCH --requeue
#SBATCH --open-mode=append

guardar_y_reencolar() {
    echo "$PASO" > "$ESTADO"
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
}
trap guardar_y_reencolar USR1
```

La `B:` es esencial: envía la señal al **script** y no a las tareas. Y el bucle de cálculo debe dejar respirar a bash (`sleep 1 & wait $!`), porque de lo contrario la señal no se atiende hasta que termine la orden en curso.

Salida real de las dos ejecuciones encadenadas:

```text
Arranque nº 0, reanudando en el paso 0
Señal recibida: estado guardado en el paso 84
slurmstepd-vm: error: *** JOB 5 ON vm CANCELLED AT 2026-11-28T21:10:06 DUE TO JOB REQUEUE ***
Arranque nº 1, reanudando en el paso 84
Señal recibida: estado guardado en el paso 144
```

`SLURM_RESTART_COUNT` indica cuántas veces se ha reiniciado el trabajo, y `--open-mode=append` evita que la segunda ejecución borre la salida de la primera.

---

# 8. Paralelismo real: OpenMP, MPI e híbrido

## 8.1. Memoria compartida (OpenMP)

Un programa de hilos necesita **una tarea y varias CPU en el mismo nodo**. El número de hilos debe salir de SLURM:

```bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4

export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OMP_PROC_BIND=close     # cada hilo se queda en su CPU
export OMP_PLACES=cores
srun --cpus-per-task=$SLURM_CPUS_PER_TASK ./openmp
```

```text
$ cat openmp_3.out
Hilos OpenMP: 4
Suma = 1.6449340618  (pi^2/6 = 1.6449340668)  t = 0.14 s
```

Lo mismo vale para las bibliotecas numéricas, que miran al nodo y no a la asignación. En un script de Python conviene fijar siempre:

```bash
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export MKL_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OPENBLAS_NUM_THREADS=$SLURM_CPUS_PER_TASK
```

## 8.2. Memoria distribuida (MPI)

SLURM puede lanzar los procesos MPI directamente mediante PMI-2 o PMIx, que es la forma recomendada: así mantiene la contabilidad, la fijación a CPU y el control de los procesos. La alternativa, dejar que `mpirun` lance por SSH, deja los procesos fuera del control de SLURM.

```bash
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=4
srun --mpi=pmix ./mpi_anillo
```

```text
$ srun --mpi=list
MPI plugin types are... none pmix cray_shasta pmi2
specific pmix plugin versions available: pmix_v5

$ cat mpi_4.out
rango 0 de 4 en vm
rango 1 de 4 en vm
rango 2 de 4 en vm
rango 3 de 4 en vm
El testigo volvió al rango 0 con valor 4
```

Con Intel MPI hay que apuntar `I_MPI_PMI_LIBRARY` a la biblioteca PMI-2 de SLURM; con Open MPI 3.1 y posteriores, PMIx funciona de forma nativa. Conviene que SLURM, PMIx y la aplicación usen versiones compatibles: la mayoría de los fallos de lanzamiento vienen de ahí.

## 8.3. Híbrido MPI + OpenMP

El patrón habitual en nodos grandes es un rango MPI por socket y tantos hilos como núcleos tenga:

```bash
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=2      # 2 rangos por nodo (uno por socket)
#SBATCH --cpus-per-task=4        # 4 hilos cada uno

export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
srun --cpus-per-task=$SLURM_CPUS_PER_TASK --cpu-bind=cores \
     --distribution=block:block ./mi_programa_hibrido
```

Sin `--cpu-bind`, los hilos de dos rangos pueden acabar compitiendo por los mismos núcleos y el rendimiento se desploma sin que nada falle visiblemente.

## 8.4. MPMD: programas distintos en el mismo trabajo

`srun --multi-prog` lanza ejecutables diferentes por rango, útil en esquemas maestro/trabajador o acoplamientos de códigos:

```text
# codigo/02-paralelismo/multiprog.conf
0       ./maestro --puerto 7000
1-3     ./trabajador --id %t --maestro 0
```

```bash
srun --ntasks=4 --multi-prog multiprog.conf
```

---

# 9. GPU y recursos genéricos (GRES)

## 9.1. Cómo se piden

Las GPU son un GRES. Hay dos familias de opciones y conviene no mezclarlas: la clásica `--gres=gpu:modelo:n` (por nodo) y la moderna `--gpus*`, más expresiva.

| Objetivo | Opciones |
|---|---|
| 2 GPU en total | `--gpus=2` |
| 2 GPU en cada nodo | `--gpus-per-node=2` |
| 1 GPU por proceso | `--ntasks=4 --gpus-per-task=1` |
| Un modelo concreto | `--gpus=a100:2` |
| CPU y memoria proporcionales | `--cpus-per-gpu=8 --mem-per-gpu=32G` |

![Cuatro tareas, cuatro GPU y la afinidad con los sockets](figuras/g8_gpu.png)

SLURM fija `CUDA_VISIBLE_DEVICES` en cada paso, de modo que **cada proceso ve su GPU como el dispositivo 0**. Codificar índices absolutos en el programa es una fuente clásica de errores; lo correcto es dejar que la biblioteca use el dispositivo 0 o enumerar lo que haya.

```bash
srun bash -c 'echo "tarea $SLURM_PROCID -> CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"'
```

## 9.2. Afinidad: qué GPU con qué CPU

En un nodo con dos sockets, las GPU cuelgan de uno u otro. Usar CPU de un socket con una GPU del otro añade un salto PCIe a cada transferencia. `gres.conf` declara esa relación con el campo `Cores`, y el trabajo puede exigir que se respete:

```bash
#SBATCH --gres=gpu:2
#SBATCH --gres-flags=enforce-binding    # espera hasta que CPU y GPU compartan socket
```

Lo mismo ocurre entre GPU: las unidas por NVLink se comunican mucho más rápido que a través de PCIe. El campo `Links` de `gres.conf` describe esa topología, y `nvidia-smi topo -m` la muestra desde dentro del trabajo.

## 9.3. Compartir una GPU

Cuando muchos trabajos pequeños desperdician GPU completas, hay dos mecanismos:

- **MPS** (`gres/mps`): reparte porcentajes de una GPU NVIDIA; `Count=100` equivale a una GPU entera y cada trabajo recibe `CUDA_MPS_ACTIVE_THREAD_PERCENTAGE`. Entre usuarios distintos, el acceso se serializa.
- **Sharding** (`gres/shard`): divide la GPU en porciones asignables (`--gres=shard:25`). No aísla memoria por defecto, aunque con núcleos recientes y cgroup v2 puede limitarse también la memoria del dispositivo.

Ambos exigen `select/cons_tres` y que el administrador los declare en `GresTypes`.

---

# 10. Topología y colocación

En un clúster grande, dónde se colocan los nodos importa tanto como cuántos. Con `TopologyPlugin=topology/tree`, SLURM conoce el árbol de conmutadores descrito en `topology.conf` y busca la rama más baja capaz de alojar el trabajo.

![Un trabajo de cuatro nodos bajo una sola hoja evita el salto al switch raíz](figuras/g7_topologia.png)

```ini
# topology.conf
SwitchName=hoja1 Nodes=nodo[01-04]
SwitchName=hoja2 Nodes=nodo[05-08]
SwitchName=raiz  Switches=hoja1,hoja2
```

Desde el trabajo, la opción relevante es `--switches=count[@tiempo]`:

```bash
#SBATCH --nodes=4
#SBATCH --switches=1@30:00     # una sola hoja; espera 30 min como máximo
```

Es un compromiso explícito: mejor colocación a cambio de más espera. Sin el `@tiempo`, el trabajo puede esperar mucho más de lo previsto; el administrador puede acotarlo con `max_switch_wait`.

Para redes organizadas en bloques existe `topology/block`, que reparte en bloques jerárquicos de tamaño fijo (`BlockSizes`) para reducir la fragmentación, con las opciones `--segment`, `--spread-segments` y `--consolidate-segments`.

---

# 11. Contabilidad y eficiencia

## 11.1. Qué guarda SLURM

Con `AccountingStorageType=accounting_storage/slurmdbd` y `JobAcctGatherType` activo, cada trabajo y cada paso dejan registro: tiempos, estado, recursos concedidos y consumo muestreado cada `JobAcctGatherFrequency` segundos. De ahí vive `sacct`.

Campos más útiles:

| Campo | Significado |
|---|---|
| `Elapsed` / `CPUTime` | Tiempo de reloj / tiempo × CPU reservadas |
| `TotalCPU` | CPU realmente consumida (usuario + sistema) |
| `MaxRSS` | Pico de memoria residente de la tarea que más usó |
| `ReqTRES` / `AllocTRES` | Lo pedido y lo concedido |
| `State` / `ExitCode` | Resultado y código de salida (`código:señal`) |

Hay una trampa clásica: **`sacct -X` muestra la fila de la asignación, y en ella los contadores de uso aparecen a cero** porque viven en los pasos. Comparación real sobre el mismo trabajo:

```text
$ sacct -j 30 -P -o JobID,Elapsed,AllocCPUS,TotalCPU,MaxRSS
30|00:01:10|2|01:09.625|
30.batch|00:01:10|2|00:00.013|12124K
30.0|00:01:10|2|01:09.612|368624K

$ sacct -j 30 -X -P -o TotalCPU,CPUTime
00:00:00|00:02:20
```

## 11.2. Medir la eficiencia

El script [`codigo/05-monitorizacion/eficiencia.sh`](codigo/05-monitorizacion/eficiencia.sh) resume lo anterior en algo accionable (equivale a `seff`, que no siempre está instalado):

```text
$ bash eficiencia.sh 30
Trabajo 30 · estado COMPLETED
  Tiempo     : 00:01:10 de 00:10:00 solicitado
  CPU        : 01:09.625 de 0:02:20 reservadas  -> eficiencia 49.3%
  Memoria    : pico 359.98 MiB de 2G solicitados
  Reservado  : billing=2,cpu=2,mem=2G,node=1
```

Se lee de un vistazo: el programa usó **la mitad** de la CPU reservada —era monohilo y pidió 2 CPU— y una sexta parte de la memoria. Ajustar la petición a `-c 1 --mem=1G` liberaría recursos y, sobre todo, haría que el trabajo entrara antes por backfill.

Para un trabajo en marcha, `sstat -j <id> --format=JobID,MaxRSS,AveCPU` da la misma información en vivo.

## 11.3. Cuánto cuesta un trabajo: el TRES `billing`

El consumo no se mide en CPU sino en **`billing`**, un TRES derivado que el administrador define por partición con `TRESBillingWeights`. Es lo que permite que una GPU «cueste» lo mismo que veinte núcleos:

```ini
PartitionName=gpu TRESBillingWeights="CPU=1.0,Mem=0.25G,GRES/gpu=20.0"
```

Con esos pesos, un trabajo de 8 CPU, 32 GiB y 1 GPU factura 8 + 8 + 20 = 36 unidades. Por omisión `billing` equivale al número de CPU. La marca `PriorityFlags=MAX_TRES` cambia la suma por el máximo de los recursos ligados al nodo, para no penalizar dos veces al que pide CPU y memoria a la vez.

## 11.4. Informes

```bash
sreport cluster AccountUtilizationByUser start=2026-11-01 end=2026-12-01 -t hours
sreport user top start=2026-11-01 TopCount=10 -t hours
sreport cluster utilization start=2026-11-01 -t percent
```

Son la base de los informes de uso por grupo o proyecto, y la forma honesta de justificar una ampliación del clúster.

---

# 12. Automatización: REST, Python y plugins

## 12.1. API REST

`slurmrestd` expone todo SLURM sobre HTTP, con autenticación por JWT. Es la vía para integrar un portal web o un panel de control sin dar acceso por SSH.

```bash
unset SLURM_JWT
export $(scontrol token lifespan=3600)        # token temporal
curl -s -H "X-SLURM-USER-TOKEN: $SLURM_JWT" \
     "http://cabeza:6820/slurm/v0.0.41/nodes" | jq -r '.nodes[].name'
```

El envío de un trabajo es un `POST` con el script y sus opciones en JSON; el ejemplo completo está en [`codigo/07-api/rest-ejemplos.sh`](codigo/07-api/rest-ejemplos.sh). Dos avisos: la versión de la ruta (`v0.0.41`) depende de la versión de SLURM, y si `SLURM_JWT` queda exportado, las órdenes normales de SLURM empiezan a fallar.

## 12.2. Desde Python

Cuando no hay REST, envolver las órdenes es suficiente y funciona en cualquier clúster. [`codigo/07-api/cliente.py`](codigo/07-api/cliente.py) implementa el patrón completo: enviar, consultar y esperar.

```python
def enviar(script: str, **opciones) -> int:
    orden = ["sbatch", "--parsable"]
    orden += [f"--{k.replace('_', '-')}={v}" for k, v in opciones.items()]
    orden.append(script)
    return int(_correr(orden).split(";")[0])   # con federación devuelve id;clúster
```

La consulta combina las dos fuentes, porque **un trabajo desaparece de `squeue` en cuanto termina** y a partir de ahí solo existe en `sacct`. Y la espera usa intervalos largos: sondear cada segundo es la forma más rápida de saturar el controlador.

## 12.3. Filtrar y corregir envíos: `job_submit/lua`

El complemento `job_submit/lua` se ejecuta en el controlador con cada envío y puede completar, corregir o rechazar la petición. Es la pieza más rentable para imponer buenas prácticas sin perseguir a los usuarios:

```lua
function slurm_job_submit(job_desc, part_list, submit_uid)
    if job_desc.time_limit == slurm.NO_VAL then
        slurm.log_user("Indica un tiempo límite con --time")
        return slurm.ESLURM_INVALID_TIME_LIMIT
    end
    local pide_gpu = (job_desc.tres_per_job and job_desc.tres_per_job:find("gpu"))
    if pide_gpu and (job_desc.partition == nil or job_desc.partition == "") then
        job_desc.partition = "gpu"
    end
    return slurm.SUCCESS
end
```

El script se llama obligatoriamente `job_submit.lua`, vive junto a `slurm.conf` y se recarga en cada envío; si tiene un error de sintaxis, SLURM sigue con la última versión válida. Se ejecuta **con bloqueos tomados**, así que debe ser rápido y no llamar a órdenes de SLURM.

## 12.4. Prolog y epilog

Son los ganchos del administrador alrededor de cada trabajo:

| Script | Dónde | Como quién | Si falla |
|---|---|---|---|
| `Prolog` | nodo de cómputo | root | El nodo pasa a DRAIN y el trabajo se reencola |
| `PrologSlurmctld` | controlador | SlurmctldUser | Los trabajos por lotes se reencolan |
| `Epilog` | nodo de cómputo | root | El nodo pasa a DRAIN |
| `TaskProlog` / `TaskEpilog` | nodo de cómputo | el usuario | Se cancela la tarea / solo se registra |

Usos típicos: crear y borrar el directorio temporal local, comprobar la salud del nodo y matar procesos huérfanos. Como en el caso de Lua, deben ser cortos y no invocar `squeue` ni `scontrol`.

## 12.5. Tareas periódicas: `scrontab`

Para trabajos recurrentes, `scrontab` sustituye al cron del nodo de acceso con una ventaja decisiva: las ejecuciones pasan por la cola y respetan las políticas del clúster.

```bash
scrontab -e
# Formato cron + opciones #SCRON
#SCRON --partition=batch --time=00:30:00 --mem=4G
0 3 * * *  /home/alumno/informes/nocturno.sh
```

---

# 13. Contenedores

Ejecutar contenedores en un clúster resuelve el problema de las dependencias, pero exige que no haga falta ser root. Hay tres vías:

- **Nativa (OCI)**: el centro configura `oci.conf` con un runtime (runc, crun, nvidia-container-runtime…) y el usuario añade `--container=<ruta>` a `sbatch`, `salloc` o `srun`. SLURM no transfiere la imagen: el *bundle* debe existir ya en el nodo. Los contenedores se ejecutan sin privilegios y con la red del anfitrión.
- **Pyxis/Enroot**: un complemento SPANK de NVIDIA, muy extendido en clústeres de IA, que añade `--container-image` y descarga imágenes de un registro. No lo mantiene SchedMD, y los centros que lo usan no deben configurar además `oci.conf`.
- **Apptainer** (sucesor de Singularity): se integra como runtime de `oci.conf` y es la opción más común en HPC académico.

Existe además `scrun`, que permite usar Docker o Podman *rootless* de modo que cada `docker run` se convierte en un trabajo de SLURM.

Para GPU, cualquiera de las vías necesita que el runtime exponga los dispositivos; con NVIDIA, lo habitual es `nvidia-container-runtime` o la integración de Pyxis.

---

# 14. Diagnóstico de problemas

## 14.1. El trabajo no arranca

Lo primero es leer el motivo:

```bash
squeue -j <id> -o "%.10i %.9T %.20r %.20S"   # estado, motivo e inicio estimado
scontrol show job <id> | grep -E "Reason|Dependency|StartTime"
```

| Motivo | Significado y salida |
|---|---|
| `Resources` | No hay recursos libres; es normal, mire `--start` |
| `Priority` | Hay trabajos por delante; baje la petición o espere |
| `Dependency` | Espera a otro trabajo |
| `DependencyNeverSatisfied` | La dependencia falló: el trabajo no arrancará nunca, hay que cancelarlo |
| `QOSMaxJobsPerUserLimit`, `AssocMaxJobsLimit` | Ha llegado a un límite de su QOS o cuenta |
| `PartitionTimeLimit` | Pidió más tiempo del que permite la partición |
| `ReqNodeNotAvail` | Pidió nodos o características no disponibles; a veces por mantenimiento |
| `BeginTime` | Hay un `--begin`, o el trabajo acaba de ser reencolado |
| `JobArrayTaskLimit` | El array ya tiene el máximo de elementos en marcha |

`sbatch --test-only` responde sin encolar nada y es la forma más rápida de validar una petición:

```text
$ sbatch --test-only -p batch -n8 --mem=2G -t 10 --wrap="hostname"
sbatch: Job 49 to start at 2026-11-28T21:46:43 using 8 processors on nodes vm in partition batch
```

## 14.2. El trabajo falla

| Síntoma | Causa habitual |
|---|---|
| `OUT_OF_MEMORY` o el OOM killer en el registro | Memoria insuficiente: suba `--mem` o reduzca el consumo |
| `TIMEOUT` | `--time` corto: amplíelo o guarde estado (apartado 7.4) |
| `ExitCode 127` | Orden no encontrada: falta cargar el módulo o activar el entorno en el script |
| `ExitCode 0:53` o similar | El proceso murió por una señal; el número tras los dos puntos la identifica |
| Funciona en el nodo de acceso y falla en el de cómputo | Ruta no visible, módulo no cargado o arquitectura distinta |
| `$'\r': command not found` | Script editado en Windows: `dos2unix trabajo.sh` |
| Directivas `#SBATCH` ignoradas | Están después de la primera orden del script |
| El fichero de salida no aparece | La carpeta de `--output` no existía al enviar |

Para reproducir el entorno exacto del fallo, `srun --pty bash` en la misma partición y con los mismos recursos suele bastar.

## 14.3. El clúster va lento

1. `sdiag`: ciclos y longitud de la cola (apartado 5.4).
2. `sinfo -R`: nodos caídos o drenados y su motivo.
3. `squeue -t PD --sort=-p | head`: qué está bloqueando la cabeza de la cola.
4. Registro del controlador: mensajes de `slurmdbd` inalcanzable o de agentes saturados.

Causas frecuentes: un usuario con decenas de miles de trabajos pequeños (la solución son los arrays y los pasos), un `bf_window` enorme con una cola larga, o consultas en bucle.

---

# 15. Referencia rápida

## 15.1. Opciones de `sbatch` más usadas

| Opción | Para qué |
|---|---|
| `-J, --job-name` | Nombre del trabajo |
| `-p, --partition` | Partición (cola) |
| `-N, --nodes` | Número de nodos |
| `-n, --ntasks` | Número de tareas (procesos) |
| `-c, --cpus-per-task` | CPU por tarea |
| `--ntasks-per-node` | Tareas en cada nodo |
| `--mem`, `--mem-per-cpu` | Memoria por nodo o por CPU |
| `-t, --time` | Límite de tiempo (`min`, `HH:MM:SS`, `D-HH:MM:SS`) |
| `-o, --output`, `-e, --error` | Ficheros de salida (`%x` nombre, `%j` id, `%A_%a` array) |
| `-a, --array` | Array de trabajos (`1-100%10`) |
| `-d, --dependency` | Dependencia (`afterok:ID`, `singleton`…) |
| `--gpus`, `--gres` | GPU y otros recursos genéricos |
| `-C, --constraint` | Características del nodo (`avx512`, `gpu`) |
| `--exclusive` | Nodo completo para este trabajo |
| `--requeue`, `--signal` | Reintento y aviso previo |
| `--begin` | Retrasar la elegibilidad (`--begin=now+2hours`) |
| `--mail-type`, `--mail-user` | Avisos por correo |
| `--test-only`, `--parsable` | Validar sin encolar; salida apta para scripts |

## 15.2. Variables dentro del trabajo

| Variable | Contenido |
|---|---|
| `SLURM_JOB_ID`, `SLURM_JOB_NAME` | Identificador y nombre |
| `SLURM_ARRAY_JOB_ID`, `SLURM_ARRAY_TASK_ID` | Array: identificador e índice |
| `SLURM_JOB_NODELIST`, `SLURM_JOB_NUM_NODES` | Nodos concedidos |
| `SLURM_NTASKS`, `SLURM_PROCID` | Tareas totales y número de esta |
| `SLURM_CPUS_PER_TASK`, `SLURM_CPUS_ON_NODE` | CPU por tarea y en el nodo |
| `SLURM_MEM_PER_CPU`, `SLURM_MEM_PER_NODE` | Memoria concedida |
| `SLURM_JOB_GPUS`, `CUDA_VISIBLE_DEVICES` | GPU del trabajo y del paso |
| `SLURM_SUBMIT_DIR`, `SLURM_SUBMIT_HOST` | Desde dónde se envió |
| `SLURM_RESTART_COUNT` | Veces que se ha reiniciado |

## 15.3. Órdenes por tarea

| Quiero… | Orden |
|---|---|
| Ver colas y nodos | `sinfo -s`, `sinfo -N -l`, `sinfo -R` |
| Enviar / lanzar / reservar | `sbatch`, `srun`, `salloc` |
| Ver mi cola y por qué espera | `squeue -u $USER --start` |
| Detalle de un trabajo | `scontrol show job <id>` |
| Cancelar | `scancel <id>`, `scancel -u $USER -t PENDING` |
| Modificar sin reenviar | `scontrol update JobId=<id> TimeLimit=…` |
| Consumo y eficiencia | `sacct -j <id>`, `sstat -j <id>`, `seff <id>` |
| Prioridad y fairshare | `sprio -l`, `sshare -U` |
| Informes de uso | `sreport cluster AccountUtilizationByUser …` |
| Salud del planificador | `sdiag` |
| Cuentas, QOS y límites | `sacctmgr show assoc tree`, `sacctmgr show qos` |

## 15.4. Decálogo del usuario avanzado

1. Pida lo que va a usar: mida con `sacct`/`seff` y ajuste la siguiente petición.
2. Declare un `--time` realista: es lo que más acelera la entrada por backfill.
3. Fije los hilos con `$SLURM_CPUS_PER_TASK`, nunca con un número escrito a mano.
4. Repita `--cpus-per-task` en el `srun`.
5. Agrupe el trabajo menudo en arrays y pasos, no en miles de envíos.
6. Limite la concurrencia de los arrays con `%N`.
7. Encadene con dependencias en lugar de vigilar la cola.
8. Guarde estado y use `--requeue` si el clúster tiene preempción.
9. Escriba los temporales en el disco local del nodo, no en el almacenamiento compartido.
10. No consulte en bucle: el controlador es compartido.

---

# 16. Material de apoyo y fuentes

## 16.1. Contenido de esta carpeta

| Carpeta | Contenido |
|---|---|
| [`codigo/01-basico/`](codigo/01-basico/) | Comprobación de recursos y afinidad; señales, reintento y guardado de estado |
| [`codigo/02-paralelismo/`](codigo/02-paralelismo/) | OpenMP, MPI (anillo), híbrido, MPMD y pasos simultáneos |
| [`codigo/03-arrays-flujos/`](codigo/03-arrays-flujos/) | Barrido de parámetros y flujo completo con dependencias |
| [`codigo/04-gpu/`](codigo/04-gpu/) | Reparto de GPU entre tareas y chuleta de opciones |
| [`codigo/05-monitorizacion/`](codigo/05-monitorizacion/) | Eficiencia, estado de la cola, prioridad e informes de uso |
| [`codigo/06-admin/`](codigo/06-admin/) | `slurm.conf`, `cgroup.conf`, `gres.conf`, `job_submit.lua`, prolog/epilog, cuentas y operación |
| [`codigo/07-api/`](codigo/07-api/) | API REST con JWT y cliente de Python |
| [`codigo/08-python/`](codigo/08-python/) | Monte Carlo adaptado a la asignación y plantilla de entorno reproducible |

## 16.2. Cómo se han comprobado los ejemplos

Las salidas reproducidas en el documento proceden de un clúster de pruebas de **un solo nodo** con SLURM 23.11.4, `slurmdbd` sobre MariaDB, `select/cons_tres` con `CR_Core_Memory`, prioridad multifactor, backfill y preempción por partición. El nodo declara 8 CPU sobre 2 físicas, de modo que las salidas son válidas para comprobar el **funcionamiento**, no el rendimiento.

Se ejecutaron y verificaron: comprobación de recursos y afinidad, pasos simultáneos, OpenMP, MPI con PMIx, array de barrido, flujo completo con dependencias, señales con reencolado, límites de QOS con `DenyOnLimit`, preempción entre particiones, reservas, `sprio`/`sshare`/`sdiag`/`sacct` y los scripts de monitorización.

No se ejecutaron, por no disponer del hardware o del servicio: los ejemplos de GPU, el trabajo híbrido y el MPMD, la API REST, los contenedores, la topología y los scripts de administración de `slurm.conf`, prolog/epilog y alta de cuentas (salvo la parte de cuentas y QOS, que sí se probó). El trabajo heterogéneo se envió y se comprobó su estructura, pero no llegó a ejecutarse por tratarse de un clúster de un solo nodo.

## 16.3. Fuentes

Documentación oficial de SLURM (SchedMD), consultada en noviembre de 2026:

- Visión general y arquitectura: <https://slurm.schedmd.com/overview.html>
- Recursos consumibles: <https://slurm.schedmd.com/cons_tres.html>
- Configuración de cgroups: <https://slurm.schedmd.com/cgroup.conf.html>
- Soporte multinúcleo, reparto y afinidad: <https://slurm.schedmd.com/mc_support.html>
- Configuración del planificador y backfill: <https://slurm.schedmd.com/sched_config.html>
- Prioridad multifactor: <https://slurm.schedmd.com/priority_multifactor.html>
- Fair Tree: <https://slurm.schedmd.com/fair_tree.html>
- Límites de recursos: <https://slurm.schedmd.com/resource_limits.html>
- TRES y facturación: <https://slurm.schedmd.com/tres.html>
- Contabilidad: <https://slurm.schedmd.com/accounting.html>
- Preempción: <https://slurm.schedmd.com/preempt.html>
- Reservas: <https://slurm.schedmd.com/reservations.html>
- Trabajos heterogéneos: <https://slurm.schedmd.com/heterogeneous_jobs.html>
- GRES y GPU: <https://slurm.schedmd.com/gres.html>
- Guía de MPI: <https://slurm.schedmd.com/mpi_guide.html>
- Topología de red: <https://slurm.schedmd.com/topology.html>
- Contenedores: <https://slurm.schedmd.com/containers.html>
- API REST: <https://slurm.schedmd.com/rest_quickstart.html>
- Complementos de envío: <https://slurm.schedmd.com/job_submit_plugins.html>
- Prolog y epilog: <https://slurm.schedmd.com/prolog_epilog.html>
- Diagnóstico del planificador: <https://slurm.schedmd.com/sdiag.html>
- Contabilidad por trabajo: <https://slurm.schedmd.com/sacct.html>

Las figuras son de elaboración propia.
