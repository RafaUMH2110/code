// Fichas de referencia rápida de SLURM — una ficha por página, tamaño A5 apaisado.
const fs = require('fs');
const d = require('docx');
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, Footer,
  AlignmentType, WidthType, ShadingType, BorderStyle, PageNumber, PageBreak } = d;

const NAVY = '1F3A5F', BLUE = '2E6DA4', TEAL = '1D7A6E', AMB = 'B7791F', GREY = '5F6B76';
const W = 10546;   // A5 apaisado (21 cm) menos 2 × 1,2 cm de margen, en DXA

function rich(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ ...base, text: text.slice(last, m.index) }));
    const t = m[0];
    if (t.startsWith('**')) out.push(...rich(t.slice(2, -2), { ...base, bold: true }));
    else out.push(new TextRun({ ...base, text: t.slice(1, -1), font: 'Consolas',
      size: (base.size || 20) - 1, color: NAVY }));
    last = re.lastIndex;
  }
  if (last < text.length) out.push(new TextRun({ ...base, text: text.slice(last) }));
  return out;
}

const thin = { style: BorderStyle.SINGLE, size: 3, color: 'C8D0D8' };
const bord = { top: thin, bottom: thin, left: thin, right: thin };

function tabla(rows, anchos, color = NAVY) {
  const widths = anchos.map(a => Math.round(W * a));
  widths[widths.length - 1] = W - widths.slice(0, -1).reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({
      cantSplit: true, tableHeader: i === 0,
      children: r.map((c, j) => new TableCell({
        width: { size: widths[j], type: WidthType.DXA }, borders: bord,
        margins: { top: 40, bottom: 40, left: 80, right: 80 },
        shading: i === 0 ? { fill: color, type: ShadingType.CLEAR }
          : (i % 2 === 0 ? { fill: 'F3F6F9', type: ShadingType.CLEAR } : undefined),
        children: [new Paragraph({
          style: 'Celda',
          children: i === 0 ? [new TextRun({ text: c.replace(/`/g, ''), bold: true, color: 'FFFFFF', size: 18 })]
            : rich(c, { size: 18 })
        })]
      }))
    }))
  });
}

function cod(txt, color = BLUE) {
  return txt.split('\n').map((l, i, a) => new Paragraph({
    style: 'Codigo', keepLines: true, keepNext: i < a.length - 1,
    spacing: { after: i === a.length - 1 ? 90 : 0 },
    border: { left: { style: BorderStyle.SINGLE, size: 16, color, space: 6 } },
    children: [new TextRun(l.length ? l : ' ')]
  }));
}

const titulo = (n, t, sub) => [
  new Paragraph({
    shading: { fill: NAVY, type: ShadingType.CLEAR }, spacing: { after: 0 },
    children: [new TextRun({ text: `  FICHA ${n}  ·  ${t}`, bold: true, size: 28, color: 'FFFFFF' })]
  }),
  new Paragraph({ style: 'Subtitulo', children: [new TextRun(sub)] }),
];
const sec = t => new Paragraph({ style: 'Seccion', children: [new TextRun(t)] });
const p = (t, s = 19) => new Paragraph({ style: 'Cuerpo', children: rich(t, { size: s }) });
const hueco = () => new Paragraph({ style: 'Hueco', children: [] });
const salto = () => new Paragraph({ children: [new PageBreak()] });

const c = [];

// ---------------------------------------------------------------- ficha 1
c.push(...titulo(1, 'ENVIAR UN TRABAJO', 'La plantilla mínima y las opciones que casi siempre hacen falta'));
c.push(...cod(`#!/bin/bash
#SBATCH --job-name=mi_trabajo      # nombre en la cola
#SBATCH --partition=batch          # cola (sinfo las lista)
#SBATCH --nodes=1                  # nodos
#SBATCH --ntasks=1                 # procesos
#SBATCH --cpus-per-task=8          # CPU por proceso
#SBATCH --mem=16G                  # memoria POR NODO
#SBATCH --time=04:00:00            # tiempo máximo (¡ajustado!)
#SBATCH --output=salidas/%x_%j.out # %x nombre, %j identificador

export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
srun --cpus-per-task=$SLURM_CPUS_PER_TASK ./programa`));
c.push(sec('Enviar, vigilar, cancelar'));
c.push(tabla([
  ['Orden', 'Para qué'],
  ['`sbatch t.sbatch`', 'Envía y devuelve el identificador'],
  ['`sbatch --test-only …`', 'Comprueba la petición y estima el inicio, sin encolar'],
  ['`squeue -u $USER --start`', 'Mis trabajos y cuándo prevé SLURM que arranquen'],
  ['`scontrol show job <id>`', 'Todo el detalle del trabajo'],
  ['`scancel <id>`', '`scancel -u $USER -t PENDING` cancela solo los pendientes'],
  ['`srun --pty bash`', 'Terminal interactiva en un nodo de cómputo'],
], [0.3, 0.7]));
c.push(hueco());
c.push(p('**Las carpetas de `--output` deben existir antes de enviar**; si no, el trabajo arranca y no deja rastro.'));
c.push(salto());

// ---------------------------------------------------------------- ficha 2
c.push(...titulo(2, 'RECURSOS Y VARIABLES', 'Pedir lo justo y que el programa lo respete'));
c.push(tabla([
  ['Quiero…', 'Opciones'],
  ['Un programa de hilos (OpenMP, numpy)', '`--nodes=1 --ntasks=1 --cpus-per-task=N`'],
  ['N procesos independientes o MPI', '`--ntasks=N --cpus-per-task=1`'],
  ['Híbrido MPI + hilos', '`--nodes=2 --ntasks-per-node=2 --cpus-per-task=8`'],
  ['El nodo entero', '`--exclusive`'],
  ['Un tipo de nodo', '`--constraint=avx512`'],
  ['Memoria por CPU en vez de por nodo', '`--mem-per-cpu=4G`'],
], [0.42, 0.58]));
c.push(sec('Variables que el script debe usar'));
c.push(tabla([
  ['Variable', 'Contenido'],
  ['`SLURM_JOB_ID`', 'Identificador: úselo en nombres de ficheros temporales'],
  ['`SLURM_CPUS_PER_TASK`', 'CPU concedidas: de aquí salen los hilos'],
  ['`SLURM_ARRAY_TASK_ID`', 'Índice del elemento dentro de un array'],
  ['`SLURM_JOB_NODELIST`', 'Nodos asignados'],
  ['`SLURM_SUBMIT_DIR`', 'Carpeta desde la que se envió'],
  ['`SLURM_RESTART_COUNT`', 'Veces que el trabajo se ha reiniciado'],
], [0.33, 0.67]));
c.push(hueco());
c.push(...cod(`export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK   # y MKL_, OPENBLAS_, NUMEXPR_
srun --cpus-per-task=$SLURM_CPUS_PER_TASK ./prog   # srun NO lo hereda de sbatch`, AMB));
c.push(salto());

// ---------------------------------------------------------------- ficha 3
c.push(...titulo(3, 'ARRAYS Y FLUJOS', 'Cientos de ejecuciones con un solo envío'));
c.push(...cod(`#SBATCH --array=1-100%10          # 100 casos, 10 a la vez
#SBATCH --output=salidas/%x_%A_%a.out   # %A array, %a índice

CASO=$(sed -n "\${SLURM_ARRAY_TASK_ID}p" lista.txt)
srun python3 procesar.py "$CASO"`));
c.push(sec('Dependencias'));
c.push(tabla([
  ['Tipo', 'El trabajo arranca cuando…'],
  ['`afterok:ID`', 'el anterior terminó con código 0'],
  ['`afterany:ID`', 'el anterior terminó, pase lo que pase'],
  ['`afternotok:ID`', 'el anterior falló (avisos y limpieza)'],
  ['`after:ID+10`', 'el anterior empezó hace 10 minutos'],
  ['`singleton`', 'no hay otro trabajo mío con el mismo nombre'],
], [0.27, 0.73]));
c.push(hueco());
c.push(...cod(`prep=$(sbatch --parsable preparar.sbatch)
barr=$(sbatch --parsable --dependency=afterok:$prep barrido.sbatch)
sbatch --dependency=afterany:$barr informe.sbatch`, TEAL));
c.push(p('Con un array, `afterok` espera a **todos** sus elementos. Si la dependencia ya no puede cumplirse, el trabajo queda con el motivo `DependencyNeverSatisfied` y hay que cancelarlo.'));
c.push(salto());

// ---------------------------------------------------------------- ficha 4
c.push(...titulo(4, 'PARALELISMO', 'OpenMP, MPI, híbrido y pasos simultáneos'));
c.push(sec('Memoria compartida (un nodo)'));
c.push(...cod(`#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=16
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OMP_PROC_BIND=close OMP_PLACES=cores
srun --cpus-per-task=$SLURM_CPUS_PER_TASK ./programa`));
c.push(sec('MPI (varios nodos)'));
c.push(...cod(`#SBATCH --nodes=4 --ntasks-per-node=32
srun --mpi=pmix ./programa_mpi        # srun --mpi=list muestra los disponibles`, TEAL));
c.push(sec('Híbrido: un rango por socket'));
c.push(...cod(`#SBATCH --nodes=2 --ntasks-per-node=2 --cpus-per-task=16
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
srun --cpus-per-task=$SLURM_CPUS_PER_TASK --cpu-bind=cores ./hibrido`, AMB));
c.push(sec('Varios pasos a la vez dentro de un trabajo'));
c.push(...cod(`for i in 1 2 3 4; do srun --ntasks=1 --exact ./caso $i & done
wait      # sin --exact el primer paso se queda con todos los recursos`, 'A63D40'));
c.push(salto());

// ---------------------------------------------------------------- ficha 5
c.push(...titulo(5, 'GPU', 'Pedirlas, repartirlas y comprobar que se usan'));
c.push(tabla([
  ['Objetivo', 'Opciones'],
  ['1 GPU para el trabajo', '`--gpus=1`'],
  ['2 GPU en cada nodo', '`--gpus-per-node=2`'],
  ['1 GPU por proceso', '`--ntasks=4 --gpus-per-task=1`'],
  ['Un modelo concreto', '`--gpus=a100:2` o `--gres=gpu:a100:2`'],
  ['CPU y memoria por GPU', '`--cpus-per-gpu=8 --mem-per-gpu=32G`'],
  ['GPU unidas al mismo socket', '`--gres-flags=enforce-binding`'],
  ['Una fracción de GPU', '`--gres=shard:25` (si el centro lo ofrece)'],
], [0.4, 0.6]));
c.push(sec('Comprobaciones dentro del trabajo'));
c.push(...cod(`echo $SLURM_JOB_GPUS            # GPU del trabajo en este nodo
echo $CUDA_VISIBLE_DEVICES      # cada proceso ve la suya como dispositivo 0
nvidia-smi --query-gpu=index,name,memory.used --format=csv
nvidia-smi topo -m              # NVLink o PCIe entre las GPU visibles`, TEAL));
c.push(p('Si el programa fija índices absolutos de GPU, fallará: SLURM ya renumera los dispositivos visibles. Una GPU al 10 % de uso es el mayor desperdicio posible en un clúster: compruébelo con `nvidia-smi` durante la ejecución.'));
c.push(salto());

// ---------------------------------------------------------------- ficha 6
c.push(...titulo(6, 'MEDIR Y AJUSTAR', 'Qué consumió el trabajo y cómo pedir mejor la próxima vez'));
c.push(...cod(`sacct -j <id> --format=JobID,JobName%15,State,Elapsed,TotalCPU,MaxRSS,AllocTRES%40
seff <id>                     # resumen de eficiencia, si está instalado
sstat -j <id> --format=JobID,MaxRSS,AveCPU     # trabajo aún en marcha
sreport cluster AccountUtilizationByUser start=2026-11-01 -t hours`));
c.push(sec('Cómo leerlo'));
c.push(tabla([
  ['Observación', 'Qué hacer'],
  ['`TotalCPU` ≪ `Elapsed` × CPU', 'El programa no usa las CPU pedidas: baje `--cpus-per-task`'],
  ['`MaxRSS` ≪ `--mem`', 'Baje la memoria: entrará antes por backfill'],
  ['`Elapsed` ≪ `--time`', 'Ajuste el tiempo: el backfill premia las estimaciones realistas'],
  ['Estado `OUT_OF_MEMORY`', 'Suba `--mem` o reduzca el consumo del programa'],
  ['Estado `TIMEOUT`', 'Amplíe `--time` o guarde estado y reencole'],
], [0.37, 0.63]));
c.push(hueco());
c.push(p('Ojo: con `sacct -X` los contadores de uso salen a cero, porque viven en los pasos. Pida la salida sin `-X` para ver `TotalCPU` y `MaxRSS`.'));
c.push(salto());

// ---------------------------------------------------------------- ficha 7
c.push(...titulo(7, 'NO ARRANCA O FALLA', 'Diagnóstico en dos minutos'));
c.push(sec('Está pendiente: lea el motivo'));
c.push(tabla([
  ['Motivo en `squeue`', 'Significado'],
  ['`Resources`', 'No hay sitio todavía; `squeue --start` da la estimación'],
  ['`Priority`', 'Hay trabajos por delante'],
  ['`Dependency`', 'Espera a otro trabajo'],
  ['`DependencyNeverSatisfied`', 'La dependencia falló: no arrancará nunca, cancélelo'],
  ['`QOSMax…Limit`, `AssocMax…`', 'Ha llegado a un límite de su QOS o de su cuenta'],
  ['`PartitionTimeLimit`', 'Pide más tiempo del que admite la partición'],
  ['`ReqNodeNotAvail`', 'Pide nodos o características no disponibles'],
  ['`BeginTime`', 'Hay un `--begin`, o acaba de ser reencolado'],
], [0.36, 0.64]));
c.push(sec('Ha fallado'));
c.push(tabla([
  ['Síntoma', 'Causa habitual'],
  ['`ExitCode 127`', 'Falta cargar el módulo o activar el entorno dentro del script'],
  ['`$\'\\r\': command not found`', 'Script guardado en Windows: `dos2unix trabajo.sh`'],
  ['Las `#SBATCH` se ignoran', 'Están después de la primera orden del script'],
  ['Va bien en el acceso y falla en el nodo', 'Ruta no visible o entorno distinto'],
], [0.36, 0.64], 'A63D40'));
c.push(salto());

// ---------------------------------------------------------------- ficha 8
c.push(...titulo(8, 'ADMINISTRACIÓN', 'Operaciones del día a día'));
c.push(sec('Nodos y trabajos'));
c.push(...cod(`sinfo -R                                  # por qué está caído o drenado cada nodo
scontrol update NodeName=nodo03 State=DRAIN Reason="disco"
scontrol update NodeName=nodo03 State=RESUME
scontrol update JobId=1234 TimeLimit=+02:00:00 Priority=100000
scontrol requeue 1234      ·      scontrol hold|release 1234
scontrol reconfigure                      # relee slurm.conf sin parar nada`));
c.push(sec('Cuentas, QOS y reservas'));
c.push(...cod(`sacctmgr -i add account arp Cluster=aula Parent=isa
sacctmgr -i add user alu01 Account=arp DefaultAccount=arp
sacctmgr -i add qos practicas Priority=10 MaxWall=04:00:00 \\
         MaxJobsPerUser=4 Flags=DenyOnLimit
sacctmgr show assoc Cluster=aula format=Account,User,Share,QOS tree
scontrol create reservation starttime=now+1hour duration=120 \\
         nodecnt=4 accounts=arp flags=magnetic`, TEAL));
c.push(sec('Salud del planificador'));
c.push(...cod(`sdiag           # ciclos, profundidad, longitud de la cola y RPC por usuario
sprio -w        # pesos de la prioridad multifactor
sshare -a       # reparto equitativo por cuenta`, AMB));

const doc = new Document({
  creator: 'Rafael Puerto', title: 'Fichas de referencia de SLURM',
  styles: {
    default: { document: { run: { font: 'Calibri', size: 20, language: { value: 'es-ES' } },
                           paragraph: { spacing: { after: 90, line: 250, lineRule: 'auto' } } } },
    paragraphStyles: [
      { id: 'Subtitulo', name: 'Subtitulo', basedOn: 'Normal',
        run: { size: 19, italics: true, color: GREY }, paragraph: { spacing: { before: 60, after: 140 } } },
      { id: 'Seccion', name: 'Seccion', basedOn: 'Normal',
        run: { size: 21, bold: true, color: BLUE },
        paragraph: { spacing: { before: 150, after: 70 }, keepNext: true } },
      { id: 'Cuerpo', name: 'Cuerpo', basedOn: 'Normal', run: { size: 19 },
        paragraph: { spacing: { before: 60, after: 60 } } },
      { id: 'Codigo', name: 'Codigo', basedOn: 'Normal',
        run: { font: 'Consolas', size: 16.5, noProof: true },
        paragraph: { spacing: { after: 0, line: 220, lineRule: 'auto' }, indent: { left: 140 },
                     shading: { fill: 'EEF1F4', type: ShadingType.CLEAR } } },
      { id: 'Celda', name: 'Celda', basedOn: 'Normal', run: { size: 18 },
        paragraph: { spacing: { after: 0, line: 230, lineRule: 'auto' } } },
      { id: 'Hueco', name: 'Hueco', basedOn: 'Normal', run: { size: 6 }, paragraph: { spacing: { after: 40 } } },
    ],
  },
  sections: [{
    properties: {
      page: { size: { width: 8392, height: 11906, orientation: d.PageOrientation.LANDSCAPE },
              margin: { top: 567, bottom: 454, left: 680, right: 680 } }
    },
    footers: {
      default: new Footer({ children: [new Paragraph({
        alignment: AlignmentType.RIGHT,
        children: [new TextRun({ children: ['Fichas de SLURM · Rafael Puerto · UMH · Generado con IA · Revisado por el autor · ',
          PageNumber.CURRENT, '/8'], size: 14, color: GREY })] })] })
    },
    children: c,
  }],
});

Packer.toBuffer(doc).then(b => { fs.writeFileSync('slurm-fichas.docx', b); console.log('ok', b.length); });
