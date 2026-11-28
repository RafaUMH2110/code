const fs = require('fs');
const d = require('docx');
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, Header, Footer,
  AlignmentType, LevelFormat, HeadingLevel, WidthType, ShadingType, BorderStyle, PageNumber,
  TableOfContents, ExternalHyperlink, PageBreak } = d;

const W = 9638; // A4 con márgenes de 2 cm
const NAVY = '1F3A5F', BLUE = '2E6DA4';

// Texto con `código` y **negrita**
function rich(text, base = {}) {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).filter(Boolean).map(t => {
    if (t[0] === '`') return new TextRun({ ...base, text: t.slice(1, -1), font: 'Consolas', size: (base.size || 22) - 2, color: NAVY });
    if (t.startsWith('**')) return new TextRun({ ...base, text: t.slice(2, -2), bold: true });
    return new TextRun({ ...base, text: t });
  });
}
const P = (t, o = {}) => new Paragraph({ children: rich(t), ...o });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, text: t });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, text: t });
const B = t => new Paragraph({ numbering: { reference: 'vi', level: 0 }, children: rich(t) });

function code(src, title) {
  const lines = src.replace(/\n$/, '').split('\n');
  const side = { style: BorderStyle.SINGLE, size: 18, color: BLUE, space: 8 };
  const out = [];
  if (title) out.push(new Paragraph({ style: 'CodeTitle', children: [new TextRun(title)] }));
  lines.forEach((l, i) => out.push(new Paragraph({
    style: 'Code', keepNext: i < lines.length - 1, keepLines: true,
    spacing: { after: i === lines.length - 1 ? 160 : 0 },
    border: { left: side }, children: [new TextRun(l || ' ')]
  })));
  return out;
}

const thin = { style: BorderStyle.SINGLE, size: 4, color: 'BFC8D2' };
const borders = { top: thin, bottom: thin, left: thin, right: thin };
function table(widths, rows, mono = []) {
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({
      tableHeader: i === 0, cantSplit: true,
      children: r.map((c, j) => new TableCell({
        width: { size: widths[j], type: WidthType.DXA }, borders,
        margins: { top: 50, bottom: 50, left: 100, right: 100 },
        shading: i === 0 ? { fill: NAVY, type: ShadingType.CLEAR } : (i % 2 === 0 ? { fill: 'F2F5F8', type: ShadingType.CLEAR } : undefined),
        children: [new Paragraph({
          style: 'Cell', keepNext: i < rows.length - 1,
          children: i === 0 ? [new TextRun({ text: c, bold: true, color: 'FFFFFF' })]
            : rich(mono.includes(j) ? '`' + c + '`' : c, { size: 19 })
        })]
      }))
    }))
  });
}
const gap = () => new Paragraph({ style: 'Gap', children: [] });

function note(label, text, fill = 'FCEFD3', color = 'B7791F') {
  return new Paragraph({
    style: 'Note', shading: { fill, type: ShadingType.CLEAR },
    border: { left: { style: BorderStyle.SINGLE, size: 24, color, space: 8 } },
    children: [new TextRun({ text: label + ' ', bold: true }), ...rich(text, { size: 21 })]
  });
}

let nfig = 0;
function figure(file, caption, alt, px = 610) {
  const buf = fs.readFileSync(`fig/${file}.png`);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  nfig++;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
      children: [new ImageRun({ type: 'png', data: buf, transformation: { width: px, height: Math.round(px * h / w) },
        altText: { name: file, title: caption, description: alt } })] }),
    new Paragraph({ style: 'Caption', children: [new TextRun(`Figura ${nfig}. ${caption}`)] })
  ];
}
const ej = f => fs.readFileSync(`ej/${f}`, 'utf8');
const link = (t, url) => new Paragraph({ numbering: { reference: 'vi', level: 0 }, children: [
  new TextRun(t + ': '), new ExternalHyperlink({ link: url, children: [new TextRun({ text: url, style: 'Hyperlink' })] })] });

const toc = JSON.parse(fs.existsSync('toc.json') ? fs.readFileSync('toc.json') : '{}');
const titles = ['1. ¿Qué es SLURM?', '2. ¿Para qué se utiliza?', '3. Aplicaciones', '4. Arquitectura de un clúster SLURM',
  '5. Conceptos básicos', '6. Ciclo de vida de un trabajo', '7. Planificación: prioridades y backfill', '8. Órdenes esenciales',
  '9. Ejemplos prácticos', '10. Buenas prácticas y errores frecuentes', '11. Referencias'];

const c = [];
// Portada compacta
c.push(new Paragraph({ style: 'Title', children: [new TextRun('Introducción a SLURM')] }));
c.push(new Paragraph({ style: 'Subtitle', children: [new TextRun('Gestión de recursos y trabajos en clústeres Linux')] }));
[ 'Rafael Puerto', 'Departamento de Ingeniería de Sistemas y Automática', 'Universidad Miguel Hernández de Elche · r.puerto@umh.es' ]
  .forEach((t, i) => c.push(new Paragraph({ style: 'Author', children: [new TextRun({ text: t, bold: i === 0 })] })));
c.push(new Paragraph({ style: 'Author', border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: BLUE, space: 10 } },
  spacing: { after: 320 }, children: [new TextRun({ text: 'Noviembre de 2026 · Generado con IA · Revisado por el autor', italics: true })] }));
c.push(new Paragraph({ style: 'TocTitle', children: [new TextRun('Contenido')] }));
c.push(new TableOfContents('Contenido', { hyperlink: true, headingStyleRange: '1-1',
  cachedEntries: titles.map(t => ({ title: t, level: 1, page: toc[t] })) }));
c.push(new Paragraph({ children: [new PageBreak()] }));

// 1
c.push(H1(titles[0]));
c.push(P('**SLURM** es un sistema de **código abierto** para gestionar clústeres Linux y planificar los trabajos que se ejecutan en ellos. Está diseñado para ser escalable y tolerante a fallos, sirve tanto para clústeres pequeños como grandes y no requiere modificar el núcleo del sistema operativo. El nombre procede de las siglas de *Simple Linux Utility for Resource Management*; hoy se denomina *Slurm Workload Manager* y suele escribirse «Slurm».'.replace(/\*(Simple[^*]+|Slurm Workload Manager)\*/g, '$1')));
c.push(P('Un **clúster** es un conjunto de ordenadores (nodos) conectados en red que se usan de forma coordinada. SLURM actúa como árbitro entre los usuarios y esas máquinas, y cumple tres funciones:'));
c.push(B('**Asignar recursos** (nodos, CPU, memoria, GPU) a los usuarios durante un tiempo, en exclusiva o compartidos.'));
c.push(B('**Lanzar, ejecutar y supervisar** el trabajo, normalmente paralelo, en los recursos asignados.'));
c.push(B('**Gestionar una cola** de trabajos pendientes para resolver la competencia por los recursos.'));
c.push(P('Una analogía útil es la recepción de un hotel: cada cliente indica qué necesita y por cuánto tiempo, la recepción asigna habitaciones libres y, si no las hay, mantiene una lista de espera.'));
c.push(note('Conviene saberlo:', 'SLURM no paraleliza un programa. Si un código secuencial pide 32 CPU, seguirá usando una sola y las otras 31 quedarán reservadas sin aprovecharse. El paralelismo lo aporta el programa (hilos, procesos, MPI) o el lanzamiento de muchas ejecuciones independientes.'));
c.push(H2('Un poco de historia'));
c.push(table([1900, 7738], [
  ['Fecha', 'Hito'],
  ['2002', 'Aparece la primera versión. Entre sus primeros impulsores están el Lawrence Livermore National Laboratory (EE. UU.) y la empresa francesa Bull.'],
  ['2010', 'Morris Jette y Danny Auble, desarrolladores principales, fundan SchedMD.'],
  ['Diciembre 2025', 'NVIDIA adquiere SchedMD y declara que Slurm seguirá siendo de código abierto e independiente del fabricante.'],
  ['Noviembre 2026', 'Se publica la versión 26.11.0. La versión instalada en cada clúster puede ser anterior: compruébela con `sinfo --version`.'],
]));

// 2
c.push(H1(titles[1]));
c.push(P('Sin un gestor de trabajos, varias personas que comparten servidores acaban conectándose por SSH y lanzando programas donde les parece. El resultado son máquinas saturadas junto a otras ociosas, procesos que compiten por la memoria y ningún registro de quién ha usado qué. SLURM sustituye ese reparto informal por una **petición explícita de recursos**: el usuario describe lo que necesita y el sistema decide cuándo y dónde ejecutarlo.'));
c.push(table([3000, 6638], [
  ['Necesidad', 'Qué aporta SLURM'],
  ['Compartir equipos caros', 'Cola común con reglas de prioridad y reparto equitativo.'],
  ['Evitar interferencias', 'Reserva CPU, memoria y GPU para cada trabajo; con la configuración adecuada (por ejemplo, cgroups) también impone esos límites.'],
  ['Trabajar sin supervisión', 'Los trabajos por lotes se ejecutan aunque el usuario cierre su sesión.'],
  ['Escalar los cálculos', 'Lanza tareas en uno o en muchos nodos y se integra con MPI.'],
  ['Repetir experimentos', 'El script de envío documenta recursos, entorno y órdenes ejecutadas.'],
  ['Controlar el consumo', 'Con la contabilidad activada, registra el uso y permite fijar límites por usuario, cuenta o proyecto.'],
]));

// 3
c.push(H1(titles[2]));
c.push(P('SLURM es habitual en la computación de altas prestaciones (HPC). Según NVIDIA, en diciembre de 2025 se usaba en más de la mitad de los sistemas del top 10 y del top 100 de la lista TOP500 de supercomputadores. También se emplea en el entrenamiento y la inferencia de modelos de inteligencia artificial. La tabla recoge usos típicos:'));
c.push(table([2500, 4338, 2800], [
  ['Ámbito', 'Ejemplos', 'Recurso o función típica'],
  ['Inteligencia artificial', 'Entrenamiento de redes neuronales, ajuste de hiperparámetros, inferencia por lotes.', 'GPU, job arrays'],
  ['Ingeniería', 'Elementos finitos, dinámica de fluidos, simulación electromagnética.', 'MPI, varios nodos'],
  ['Control y robótica', 'Barridos de parámetros de controladores, simulaciones Monte Carlo, entrenamiento por refuerzo.', 'Job arrays, GPU'],
  ['Bioinformática', 'Análisis de genomas, procesamiento de muchas muestras.', 'Memoria, dependencias'],
  ['Ciencias físicas', 'Meteorología, clima, química computacional, astrofísica.', 'MPI a gran escala'],
  ['Imagen y diseño', 'Renderizado, simulación de materiales y tejidos, generación o clasificación de imágenes por lotes.', 'GPU, job arrays'],
  ['Docencia e investigación', 'Prácticas y proyectos que comparten un servidor o un pequeño clúster.', 'Particiones, límites'],
]));
c.push(gap());
c.push(P('No hace falta un supercomputador: SLURM puede instalarse incluso en un único equipo, lo que resulta práctico para aprender o para ordenar el uso de un servidor con GPU compartido.'));

// 4
c.push(H1(titles[3]));
c.push(P('En la instalación habitual, el usuario se conecta a un **nodo de acceso** (login), prepara allí sus ficheros y envía los trabajos. Los cálculos se ejecutan en los **nodos de cómputo**. Un almacenamiento compartido permite que todos vean los mismos ficheros; SLURM **no copia automáticamente** el programa ni los datos a los nodos (para copiar ficheros a disco local existe `sbcast`).'));
c.push(...figure('f1_cluster', 'Organización típica de un clúster gestionado con SLURM', 'Varios usuarios entran por SSH en el nodo de acceso, SLURM reparte los trabajos entre tres nodos de cómputo y un almacenamiento compartido conecta ambos.'));
c.push(P('Internamente, SLURM se compone de varios servicios (demonios) y de un conjunto de órdenes:'));
c.push(...figure('f2_arquitectura', 'Componentes principales de SLURM', 'Las órdenes se comunican con el controlador slurmctld, que coordina un demonio slurmd en cada nodo. slurmdbd y slurmrestd son opcionales.'));
c.push(table([1900, 7738], [
  ['Componente', 'Función'],
  ['`slurmctld`', 'Controlador central: vigila recursos y trabajos y toma las decisiones. Puede haber un controlador de respaldo.'],
  ['`slurmd`', 'Se ejecuta en cada nodo de cómputo: espera trabajo, lo ejecuta e informa del estado.'],
  ['`slurmdbd`', 'Opcional. Guarda la contabilidad en una base de datos, que puede ser común a varios clústeres.'],
  ['`slurmrestd`', 'Opcional. Permite interactuar con SLURM mediante una API REST.'],
]));
c.push(gap());
c.push(P('La configuración principal reside en el fichero `slurm.conf`, que gestiona el administrador. La autenticación entre componentes se resuelve con frecuencia mediante el servicio MUNGE. La funcionalidad se amplía con complementos (plugins): planificación, contabilidad, GPU, topología de red, etc.'));

// 5
c.push(H1(titles[4]));
c.push(P('Conviene separar dos puntos de vista: los **recursos** que ofrece el clúster y el **trabajo** que solicita el usuario.'));
c.push(...figure('f3_jerarquia', 'Jerarquía de recursos y jerarquía de ejecución', 'Recursos: clúster, partición, nodo y CPU. Ejecución: trabajo, paso, tarea y CPU por tarea.', 540));
c.push(table([2300, 7338], [
  ['Concepto', 'Definición'],
  ['**Nodo**', 'Cada uno de los servidores de cómputo.'],
  ['**Partición**', 'Agrupación lógica de nodos que funciona como una cola. Puede limitar tiempo, tamaño o usuarios. Un nodo puede pertenecer a varias.'],
  ['**CPU**', 'Unidad de proceso asignable. Según la configuración, es un núcleo físico o un hilo de hardware.'],
  ['**GRES**', 'Recursos genéricos (Generic RESources) además de CPU y memoria; el caso más común son las GPU.'],
  ['**Trabajo (job)**', 'Asignación de recursos concedida a un usuario durante un tiempo. Se identifica con un número (JobID).'],
  ['**Paso (job step)**', 'Conjunto de tareas lanzadas dentro de un trabajo, normalmente con `srun`. Un trabajo puede tener varios, en secuencia o simultáneos.'],
  ['**Tarea (task)**', 'Cada proceso que lanza un paso; en MPI, normalmente un rango.'],
  ['**Cuenta (account)**', 'Etiqueta, por ejemplo un grupo o proyecto, a la que se imputa el consumo.'],
  ['**QOS**', 'Calidad de servicio: reglas que afectan a la prioridad y a los límites de los trabajos.'],
]));
c.push(H2('Ejemplo: particiones'));
c.push(P('Un clúster podría definir las siguientes colas. Los nombres y límites son ilustrativos: cada centro establece los suyos.'));
c.push(table([1800, 2100, 1900, 3838], [
  ['Partición', 'Nodos', 'Tiempo máximo', 'Uso previsto'],
  ['debug', 'nodo[01-02]', '30 minutos', 'Pruebas cortas con poca espera.'],
  ['batch', 'nodo[03-20]', '24 horas', 'Cálculo general con CPU.'],
  ['gpu', 'gpu[01-04]', '12 horas', 'Trabajos que necesitan GPU.'],
], [0, 1]));
c.push(gap());
c.push(P('La notación `nodo[03-20]` es una lista compacta que representa los nodos `nodo03` a `nodo20`.'));
c.push(H2('Ejemplo: tareas y CPU'));
c.push(P('La diferencia entre `--ntasks` (cuántos procesos) y `--cpus-per-task` (cuántas CPU para cada uno) es la que más dudas genera:'));
c.push(table([4300, 5338], [
  ['Petición', 'Caso de uso'],
  ['`--ntasks=1 --cpus-per-task=8`', 'Un proceso con 8 hilos o subprocesos (OpenMP, `multiprocessing` de Python). Las 8 CPU están en el mismo nodo.'],
  ['`--ntasks=8 --cpus-per-task=1`', 'Ocho procesos independientes o rangos MPI. Pueden repartirse entre varios nodos.'],
  ['`--nodes=2 --ntasks-per-node=4 --cpus-per-task=2`', 'Programa híbrido MPI + OpenMP: 8 tareas y 16 CPU en total.'],
]));

// 6
c.push(H1(titles[5]));
c.push(P('Al enviar un trabajo, este entra en la cola en estado pendiente. Cuando hay recursos y le corresponde por prioridad, se ejecuta y termina en un estado final que indica lo ocurrido.'));
c.push(...figure('f4_estados', 'Principales estados de un trabajo (diagrama simplificado)', 'sbatch, PENDING, CONFIGURING, RUNNING, COMPLETING y estados finales COMPLETED, FAILED, TIMEOUT, OUT_OF_MEMORY y CANCELLED.'));
c.push(P('Cuando un trabajo espera, la columna `NODELIST(REASON)` de `squeue` explica el motivo. Algunos habituales:'));
c.push(table([3300, 6338], [
  ['Motivo', 'Significado'],
  ['`Resources`', 'Espera a que queden libres los recursos pedidos.'],
  ['`Priority`', 'Hay trabajos con más prioridad por delante.'],
  ['`Dependency`', 'Espera a que se cumpla una dependencia con otro trabajo.'],
  ['`JobArrayTaskLimit`', 'El array ha alcanzado su máximo de tareas simultáneas.'],
  ['`ReqNodeNotAvail`', 'Algún nodo necesario no está disponible, por ejemplo por mantenimiento.'],
  ['`PartitionTimeLimit`', 'El tiempo pedido supera el límite de la partición.'],
]));

// 7
c.push(H1(titles[6]));
c.push(P('SLURM atiende los trabajos por **orden de prioridad**. Con el complemento de prioridad multifactor, esta se calcula como una suma ponderada de factores como la antigüedad en la cola, el reparto equitativo (**fair-share**: quien ha consumido menos de lo que le corresponde gana prioridad), el tamaño del trabajo, la partición, la QOS y los recursos solicitados, menos el valor `nice`. El administrador decide el peso de cada factor, y `sprio` muestra el desglose. Con la prioridad básica, el orden se aproxima al de llegada.'));
c.push(P('Respetar estrictamente la cola dejaría nodos vacíos mientras un trabajo grande espera. El algoritmo de **backfill** (relleno de huecos), activo por defecto, adelanta trabajos de menor prioridad **solo si no retrasan el inicio previsto** de los que tienen más prioridad.'));
c.push(P('En el ejemplo, A está en ejecución en dos de los cuatro nodos y le quedan 4 horas. Detrás esperan B (mayor prioridad, 4 nodos) y C (2 nodos, 3 horas). C cabe en el hueco, porque acaba antes de que B pueda empezar:'));
c.push(...figure('f5_backfill', 'Efecto del backfill en un clúster de cuatro nodos', 'Sin backfill, C empieza a las 6 horas y termina a las 9. Con backfill, C se ejecuta de 0 a 3 horas junto a A y B sigue empezando a las 4.'));
c.push(note('Consecuencia práctica:', 'el planificador necesita saber cuánto durará cada trabajo. Un `--time` ajustado (con un margen razonable) aumenta las posibilidades de entrar antes en un hueco. Si el valor es demasiado corto, el trabajo se cancelará al superar el límite (más el margen que haya configurado el administrador).'));

// 8
c.push(H1(titles[7]));
c.push(table([1700, 3938, 4000], [
  ['Orden', 'Para qué sirve', 'Ejemplo'],
  ['sinfo', 'Estado de particiones y nodos.', 'sinfo -N -l'],
  ['sbatch', 'Enviar un script para ejecución diferida.', 'sbatch trabajo.sh'],
  ['srun', 'Lanzar tareas, dentro de un trabajo o creando uno.', 'srun -n4 hostname'],
  ['salloc', 'Reservar recursos para trabajar de forma interactiva.', 'salloc -n4 --time=30'],
  ['squeue', 'Ver trabajos pendientes y en ejecución.', 'squeue -u $USER'],
  ['scancel', 'Cancelar trabajos.', 'scancel 1234'],
  ['scontrol', 'Consultar el detalle (y, el administrador, modificar).', 'scontrol show job 1234'],
  ['sacct', 'Historial y consumo (requiere contabilidad).', 'sacct -j 1234'],
  ['sstat', 'Consumo de un trabajo en ejecución.', 'sstat -j 1234'],
  ['sprio', 'Factores de prioridad de los trabajos pendientes.', 'sprio -l'],
], [0, 2]));
c.push(H2('Interpretar sinfo'));
c.push(P('Salida ilustrativa, tomada de la guía de inicio rápido oficial:'));
c.push(...code(`$ sinfo
PARTITION AVAIL  TIMELIMIT NODES  STATE NODELIST
debug*       up      30:00     2  down* adev[1-2]
debug*       up      30:00     3   idle adev[3-5]
batch        up      30:00     3  down* adev[6,13,15]
batch        up      30:00     3  alloc adev[7-8,14]
batch        up      30:00     4   idle adev[9-12]`));
c.push(P('El asterisco junto a `debug` indica la partición por defecto; junto a un estado (`down*`), que el nodo no responde. `idle` significa libre y `alloc`, asignado. También es frecuente `mix` (parcialmente ocupado).'));
c.push(H2('Interpretar squeue'));
c.push(...code(`$ squeue
JOBID PARTITION  NAME  USER ST  TIME NODES NODELIST(REASON)
65646     batch  chem  mike  R 24:19     2 adev[7-8]
65647     batch   bio  joan  R  0:09     1 adev14
65648     batch  math  phil PD  0:00     6 (Resources)`));
c.push(P('Dos trabajos se están ejecutando (`R`) y el tercero está pendiente (`PD`) porque no hay recursos suficientes. Para conocer la hora de inicio estimada, pruebe `squeue --start`.'));

// 9
c.push(H1(titles[8]));
c.push(note('Cómo se han probado:', 'los ejemplos 9.1, 9.3, 9.4 y 9.5 y la orden `srun -n4` de 9.2 se ejecutaron en un clúster de prueba de un solo nodo con SLURM 23.11.4, sin contabilidad y con 8 CPU declaradas sobre 2 reales (válido para comprobar el funcionamiento, no el rendimiento). La sesión interactiva y los ejemplos MPI y GPU no se han ejecutado. Adapte particiones, memoria y módulos a su clúster.', 'DCEAF6', BLUE));
c.push(H2('9.1. El primer script de trabajo'));
c.push(P('Un script de SLURM es un script de shell con líneas `#SBATCH` que describen los recursos. Bash las considera comentarios, pero `sbatch` las lee. Deben ir **antes de la primera orden** del script.'));
c.push(...code(ej('hola.sh'), 'hola.sh'));
c.push(table([2900, 6738], [
  ['Directiva', 'Significado'],
  ['--job-name', 'Nombre visible en la cola.'],
  ['--partition', 'Partición solicitada.'],
  ['--ntasks', 'Número de tareas (procesos).'],
  ['--cpus-per-task', 'CPU para cada tarea.'],
  ['--mem', 'Memoria **por nodo**. Sin sufijo se interpreta en MiB; admite K, M, G y T. Alternativa: `--mem-per-cpu`.'],
  ['--time', 'Tiempo límite. Formatos habituales: minutos, `HH:MM:SS` o `D-HH:MM:SS`.'],
  ['--output', 'Fichero de salida; `%x` es el nombre del trabajo y `%j` su identificador. Sin `--error`, incluye también los errores.'],
], [0]));
c.push(gap());
c.push(P('Envío, seguimiento y resultado (el nodo de prueba se llama `vm`):'));
c.push(...code(`$ sbatch hola.sh
Submitted batch job 1
$ squeue                       # estado del trabajo
$ scontrol show job 1          # todos sus detalles
$ cat hola_1.out               # cuando ha terminado
Trabajo 1 en el nodo vm
Fin`));
c.push(P('`sbatch` devuelve el control inmediatamente: que el trabajo se haya enviado no significa que haya empezado. Las opciones escritas en la línea de órdenes tienen preferencia sobre las del script, por ejemplo `sbatch --time=5 hola.sh`.'));

c.push(H2('9.2. Ejecución con srun y sesiones interactivas'));
c.push(...code(`# Cuatro tareas; --label antepone el número de tarea a cada línea
$ srun -n4 --label hostname
0: vm
2: vm
1: vm
3: vm

# Terminal interactiva en un nodo de cómputo durante 30 minutos
$ srun --ntasks=1 --cpus-per-task=2 --mem=2G --time=30 --pty bash
$ exit          # al terminar, libera los recursos`));
c.push(P('El orden de las líneas puede variar porque las tareas se ejecutan en paralelo. En un clúster con varios nodos, los nombres mostrados dependerán de dónde se ubique cada tarea. Con `salloc` se obtiene primero la reserva y después se lanzan en ella uno o varios `srun`; el lugar en el que se abre su terminal depende de la configuración.'));

c.push(H2('9.3. Un programa de Python en varias CPU'));
c.push(P('El siguiente programa estima π por el método de Monte Carlo. Lee la variable `SLURM_CPUS_PER_TASK` para crear tantos procesos como CPU se le han concedido, en lugar de usar todas las que vea en el nodo.'));
c.push(...code(ej('pi.py'), 'pi.py'));
c.push(...code(ej('pi.sh'), 'pi.sh'));
c.push(P('Envío y resultado:'));
c.push(...code(`$ sbatch pi.sh
Submitted batch job 2
$ cat pi_2.out
semilla=0 procesos=4 pi=3.14094`));
c.push(P('Desde SLURM 22.05, `srun` no hereda el valor de `--cpus-per-task` indicado a `sbatch`. Por eso el script lo repite en la línea de `srun` (también puede definirse la variable `SRUN_CPUS_PER_TASK`).'));
c.push(P('Otras variables útiles dentro de un trabajo son `SLURM_JOB_ID`, `SLURM_JOB_NODELIST`, `SLURM_NTASKS`, `SLURM_SUBMIT_DIR` (carpeta desde la que se envió) y `SLURM_ARRAY_TASK_ID`.'));

c.push(H2('9.4. Job arrays: muchas ejecuciones con un solo envío'));
c.push(P('Un **job array** envía un conjunto de trabajos con los mismos requisitos. Cada elemento recibe un índice distinto en `SLURM_ARRAY_TASK_ID`, que sirve para elegir un fichero, un parámetro o una semilla. En `1-10%4`, hay diez elementos y como máximo cuatro se ejecutan a la vez.'));
c.push(...code(ej('pi_array.sh'), 'pi_array.sh'));
c.push(P('Se envía con `sbatch pi_array.sh`. En el nombre de salida, `%A` es el identificador del array y `%a` el índice. Para cancelar solo un elemento se usa `scancel IDARRAY_3`; para cancelar el array completo, `scancel IDARRAY`.'));
c.push(P('Un patrón muy común es asociar cada índice con una línea de una lista de ficheros:'));
c.push(...code(`FICHERO=$(sed -n "\${SLURM_ARRAY_TASK_ID}p" lista.txt)
srun python3 procesar.py "$FICHERO"`));

c.push(H2('9.5. Dependencias: encadenar trabajos'));
c.push(P('Con `--dependency` se construyen flujos de trabajo. Aquí, un segundo trabajo calcula la media de las diez estimaciones, pero solo cuando todas han terminado correctamente.'));
c.push(...figure('f6_flujo', 'Flujo formado por un job array y un trabajo dependiente', 'flujo.sh envía el array de diez elementos y después resumen.sh, que depende del éxito de todos ellos.'));
c.push(...code(ej('resumen.sh'), 'resumen.sh'));
c.push(...code(ej('flujo.sh'), 'flujo.sh'));
c.push(...code(`$ bash flujo.sh
Submitted batch job 27
$ cat resumen_*.out            # al finalizar todo
Media de 10 ejecuciones: 3.14176`));
c.push(P('`--parsable` hace que `sbatch` devuelva el identificador en un formato fácil de capturar (en un sistema multiclúster añade el nombre del clúster). `afterok` exige que el trabajo anterior termine con código 0; `afterany` espera a que termine con cualquier resultado. Si una dependencia `afterok` ya no puede cumplirse, revise la cola: según la configuración, el trabajo dependiente puede quedar pendiente con el motivo `DependencyNeverSatisfied` hasta que se cancele.'));

c.push(H2('9.6. Plantillas para MPI y GPU'));
c.push(P('Los programas **MPI** reparten procesos que se comunican entre sí, incluso entre nodos. La forma de lanzarlos depende de la implementación instalada; muchas admiten `srun` directamente mediante PMI2 o PMIx.'));
c.push(...code(`#!/bin/bash
#SBATCH --job-name=mpi
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=8
#SBATCH --time=01:00:00

module load openmpi          # depende de cada clúster
srun ./mi_programa_mpi       # 16 procesos en total`, 'mpi.sh'));
c.push(P('Para usar **GPU** hay que pedirlas expresamente, y el administrador debe haberlas configurado como GRES:'));
c.push(...code(`#!/bin/bash
#SBATCH --job-name=entrena
#SBATCH --partition=gpu       # nombre propio de cada clúster
#SBATCH --gres=gpu:1          # una GPU por nodo
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=04:00:00

source ~/entornos/ia/bin/activate
srun nvidia-smi               # comprobación (GPU NVIDIA)
srun --cpus-per-task=$SLURM_CPUS_PER_TASK python3 entrena.py`, 'gpu.sh'));

// 10
c.push(H1(titles[9]));
c.push(H2('Buenas prácticas'));
c.push(B('No ejecute cálculos pesados en el nodo de acceso: lo comparten todos los usuarios.'));
c.push(B('Haga primero una prueba pequeña y corta; después, escale.'));
c.push(B('Pida recursos realistas y ajústelos con los datos de consumo (`sacct` o, si está instalado, `seff`). Pedir de más alarga la espera y bloquea recursos.'));
c.push(B('Use job arrays en lugar de un bucle que haga cientos de envíos independientes. Si cada ejecución dura segundos, agrupe varias en un mismo trabajo.'));
c.push(B('Incluya `%j` (o `%A_%a`) en los nombres de salida para no sobrescribir resultados.'));
c.push(B('Antes de enviar, `sbatch --test-only trabajo.sh` valida la petición y estima cuándo podría empezar, sin ponerla en la cola.'));
c.push(H2('Errores frecuentes'));
c.push(table([3600, 6038], [
  ['Síntoma', 'Causa probable y solución'],
  ['El trabajo acaba en `OUT_OF_MEMORY`', 'Memoria insuficiente: aumente `--mem` o reduzca el consumo del programa.'],
  ['Acaba en `TIMEOUT`', 'El límite `--time` se ha quedado corto. Amplíelo o guarde puntos de control para reanudar.'],
  ['Una directiva `#SBATCH` no tiene efecto', 'Está escrita después de la primera orden, o tiene un error en el prefijo.'],
  ['Error por saltos de línea DOS', 'El script se editó en Windows (CRLF). Conviértalo con `dos2unix trabajo.sh`.'],
  ['No se crea el fichero de salida', 'La carpeta indicada en `--output` no existe o no se puede escribir en ella. Créela antes de enviar.'],
  ['Funciona en el acceso, pero falla en el nodo', 'Falta cargar el módulo o activar el entorno en el script, o la ruta no es visible desde el nodo.'],
  ['Pide muchas CPU y no va más rápido', 'El programa no es paralelo o no está usando las CPU asignadas.'],
]));
c.push(H2('Resumen en cinco pasos'));
['Consultar las colas disponibles con `sinfo`.', 'Escribir un script con los recursos y las órdenes.', 'Enviarlo con `sbatch` y anotar el JobID.', 'Seguirlo con `squeue` y revisar los ficheros de salida.', 'Analizar el consumo y ajustar la siguiente petición.']
  .forEach(t => c.push(new Paragraph({ numbering: { reference: 'num', level: 0 }, children: rich(t) })));

// 11
c.push(H1(titles[10]));
[['Visión general y arquitectura', 'https://slurm.schedmd.com/overview.html'],
 ['Guía de inicio rápido', 'https://slurm.schedmd.com/quickstart.html'],
 ['Manual de sbatch', 'https://slurm.schedmd.com/sbatch.html'],
 ['Planificación y backfill', 'https://slurm.schedmd.com/sched_config.html'],
 ['Prioridad multifactor', 'https://slurm.schedmd.com/priority_multifactor.html'],
 ['Versiones publicadas', 'https://github.com/SchedMD/slurm/releases'],
 ['NVIDIA, anuncio de la adquisición de SchedMD (15-12-2025)', 'https://blogs.nvidia.com/blog/nvidia-acquires-schedmd'],
 ['TechCrunch, datos sobre el origen de SchedMD (15-12-2025)', 'https://techcrunch.com/2025/12/15/nvidia-bulks-up-open-source-offerings-with-an-acquisition-and-new-open-ai-models/'],
 ['The Register, antecedentes de Slurm (16-12-2025)', 'https://www.theregister.com/2025/12/16/nvidia_slurm_nemotron/'],
].forEach(([t, u]) => c.push(link(t, u)));
c.push(P('La documentación en línea describe la versión más reciente. En un clúster concreto, consulte `man sbatch` y la guía de usuario del centro. Las figuras de este documento son de elaboración propia.'));

const hs = (size, color, before, after) => ({ run: { font: 'Calibri', size, bold: true, color }, paragraph: { spacing: { before, after }, keepNext: true, keepLines: true } });
const doc = new Document({
  creator: 'Rafael Puerto', title: 'Introducción a SLURM', description: 'Documento introductorio sobre SLURM',
  features: { updateFields: false },
  styles: {
    default: {
      document: { run: { font: 'Calibri', size: 22, language: { value: 'es-ES' } }, paragraph: { spacing: { after: 120, line: 259, lineRule: 'auto' } } },
      title: hs(52, NAVY, 0, 60), heading1: hs(30, NAVY, 300, 140), heading2: hs(25, BLUE, 200, 100),
    },
    paragraphStyles: [
      { id: 'Subtitle', name: 'Subtitle', basedOn: 'Normal', run: { size: 28, color: BLUE }, paragraph: { spacing: { after: 220 } } },
      { id: 'Author', name: 'Author', basedOn: 'Normal', run: { size: 20, color: '444444' }, paragraph: { spacing: { after: 0 } } },
      { id: 'TocTitle', name: 'Titulo indice', basedOn: 'Normal', run: { size: 28, bold: true, color: NAVY }, paragraph: { spacing: { after: 120 } } },
      { id: 'TOC1', name: 'toc 1', basedOn: 'Normal', next: 'Normal', paragraph: { tabStops: [{ type: 'right', position: W, leader: 'dot' }], spacing: { after: 60 } } },
      { id: 'Code', name: 'Codigo', basedOn: 'Normal', run: { font: 'Consolas', size: 17, noProof: true },
        paragraph: { spacing: { after: 0, line: 228, lineRule: 'auto' }, indent: { left: 220 }, shading: { fill: 'EEF1F4', type: ShadingType.CLEAR } } },
      { id: 'CodeTitle', name: 'Nombre de fichero', basedOn: 'Normal', run: { font: 'Consolas', size: 18, bold: true, color: BLUE }, paragraph: { keepNext: true, spacing: { after: 40 } } },
      { id: 'Cell', name: 'Celda', basedOn: 'Normal', run: { size: 19 }, paragraph: { spacing: { after: 0, line: 240, lineRule: 'auto' } } },
      { id: 'Gap', name: 'Separador', basedOn: 'Normal', run: { size: 8 }, paragraph: { spacing: { after: 60 } } },
      { id: 'Note', name: 'Nota', basedOn: 'Normal', run: { size: 21 }, paragraph: { keepLines: true, indent: { left: 220 }, spacing: { before: 120, after: 160 } } },
      { id: 'Caption', name: 'caption', basedOn: 'Normal', next: 'Normal', run: { size: 18, italics: true, color: '5F6B76' }, paragraph: { alignment: AlignmentType.CENTER, spacing: { after: 160 } } },
    ],
  },
  numbering: { config: [
    { reference: 'vi', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 300 }, spacing: { after: 60 } } } }] },
    { reference: 'num', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 300 }, spacing: { after: 60 } } } }] },
  ] },
  sections: [{
    properties: { titlePage: true, page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [new TextRun({ text: 'Introducción a SLURM · UMH', size: 17, color: '5F6B76' })] })] }),
      first: new Header({ children: [new Paragraph({})] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: ['Rafael Puerto · Generado con IA · Revisado por el autor · Página ', PageNumber.CURRENT], size: 17, color: '5F6B76' })] })] }),
      first: new Footer({ children: [new Paragraph({})] }) },
    children: c,
  }],
});
Packer.toBuffer(doc).then(b => fs.writeFileSync('Introduccion_a_SLURM.docx', b));
