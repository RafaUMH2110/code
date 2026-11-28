// Presentación «SLURM en profundidad» — pptxgenjs
const fs = require('fs');
const pptxgen = require('pptxgenjs');
const { applyTheme } = require('/root/.claude/skills/synced/5b6a77f1-64ec-4a37-b6a8-6547ae4d7046_13b1fca2-7c15-49fd-a5b2-67acf760d4c8/pptx/scripts/apply_theme.js');

const THEME = {
  name: 'SLURM UMH',
  headFontFace: 'Cambria',
  bodyFontFace: 'Calibri',
  colors: {
    dk1: '1F3A5F', lt1: 'FFFFFF', dk2: '12243C', lt2: 'EEF3F8',
    accent1: '2E6DA4', accent2: '1D7A6E', accent3: 'B7791F', accent4: 'A63D40',
    accent5: '6B4E9B', accent6: '5F6B76', hlink: '2E6DA4', folHlink: '6B4E9B',
  },
};

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';            // 13.3 × 7.5 pulgadas
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = 'Rafael Puerto';
pres.company = 'Universidad Miguel Hernandez de Elche';
pres.title = 'SLURM en profundidad';
const C = pres.SchemeColor;

const PIE = 'Rafael Puerto · Dpto. de Ingeniería de Sistemas y Automática · UMH · Generado con IA · Revisado por el autor';

// ------------------------------------------------------------------ layouts
pres.defineSlideMaster({
  title: 'PORTADA', background: { color: C.text1 },
  objects: [
    { text: { text: '', options: { x: 0, y: 0, w: 0.22, h: 7.5, fill: { color: C.accent2 } } } },
    { placeholder: { options: { name: 'title', type: 'title', x: 0.9, y: 2.3, w: 11.5, h: 1.5,
        fontSize: 48, bold: true, color: C.background1, align: 'left' }, text: ' ' } },
    { placeholder: { options: { name: 'body', type: 'body', x: 0.95, y: 3.8, w: 11.5, h: 1.6,
        fontSize: 20, color: 'CADCFC', align: 'left' }, text: ' ' } },
  ],
});

pres.defineSlideMaster({
  title: 'SECCION', background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 1.0, y: 2.7, w: 11.3, h: 1.2,
        fontSize: 40, bold: true, color: C.background1, align: 'left' }, text: ' ' } },
    { placeholder: { options: { name: 'body', type: 'body', x: 1.05, y: 3.9, w: 11.3, h: 1.0,
        fontSize: 18, color: 'CADCFC', align: 'left' }, text: ' ' } },
  ],
  slideNumber: { x: 12.6, y: 7.0, color: '7F93AC', fontSize: 11 },
});

pres.defineSlideMaster({
  title: 'CONTENIDO', background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.42, w: 12.1, h: 0.8,
        fontSize: 32, bold: true, color: C.text1, align: 'left' }, text: ' ' } },
    { text: { text: PIE, options: { x: 0.6, y: 7.02, w: 11.3, h: 0.3, fontSize: 9,
        color: C.accent6, align: 'left', isTextBox: true } } },
  ],
  slideNumber: { x: 12.5, y: 7.02, color: C.accent6, fontSize: 11 },
});

pres.defineSlideMaster({
  title: 'CIERRE', background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.9, y: 0.6, w: 11.5, h: 0.9,
        fontSize: 34, bold: true, color: C.background1, align: 'left' }, text: ' ' } },
  ],
  slideNumber: { x: 12.5, y: 7.02, color: '7F93AC', fontSize: 11 },
});

// ------------------------------------------------------------------ ayudas
const dim = f => {
  const b = fs.readFileSync(f);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
};

/** Coloca una figura ajustada a una caja, conservando la proporción. */
function figura(s, file, box, nombre) {
  const { w, h } = dim(file);
  const r = Math.min(box.w / w, box.h / h);
  const fw = w * r, fh = h * r;
  s.addImage({ path: file, x: box.x + (box.w - fw) / 2, y: box.y + (box.h - fh) / 2,
    w: fw, h: fh, objectName: nombre, altText: nombre });
}

/** Bloque de código monoespaciado sobre fondo claro. */
function codigo(s, txt, o) {
  s.addShape(pres.ShapeType.roundRect, { x: o.x, y: o.y, w: o.w, h: o.h,
    fill: { color: o.dark ? '12243C' : 'EEF1F4' }, line: { color: o.dark ? '12243C' : 'DCE3EA' },
    rectRadius: 0.06, objectName: (o.nombre || 'codigo') + '-fondo' });
  s.addText(txt, { x: o.x + 0.15, y: o.y + 0.1, w: o.w - 0.3, h: o.h - 0.2,
    fontFace: 'Courier New', fontSize: o.size || 12, color: o.dark ? 'DCE9F6' : '1F3A5F',
    align: 'left', valign: 'top', margin: 0, isTextBox: true, objectName: o.nombre || 'codigo' });
}

/** Tarjeta con título, texto y color de acento. */
function tarjeta(s, o) {
  s.addShape(pres.ShapeType.roundRect, { x: o.x, y: o.y, w: o.w, h: o.h,
    fill: { color: o.fill || 'F4F7FA' }, line: { color: o.color, width: 1 }, rectRadius: 0.08,
    objectName: o.nombre + '-caja' });
  s.addText(o.titulo, { x: o.x + 0.22, y: o.y + 0.16, w: o.w - 0.44, h: 0.4, fontSize: o.ts || 17,
    bold: true, color: o.color, align: 'left', margin: 0, isTextBox: true, objectName: o.nombre + '-t' });
  s.addText(o.texto, { x: o.x + 0.22, y: o.y + 0.62, w: o.w - 0.44, h: o.h - 0.8, fontSize: o.bs || 13.5,
    color: '2B3B4C', align: 'left', valign: 'top', margin: 0, isTextBox: true, objectName: o.nombre + '-c' });
}

/** Cifra grande con etiqueta. */
function cifra(s, o) {
  s.addText(o.valor, { x: o.x, y: o.y, w: o.w, h: 0.95, fontSize: o.size || 54, bold: true,
    color: o.color, align: 'center', margin: 0, isTextBox: true, objectName: o.nombre + '-v' });
  s.addText(o.texto, { x: o.x, y: o.y + 0.95, w: o.w, h: 0.75, fontSize: 13, color: '2B3B4C',
    align: 'center', valign: 'top', margin: 0, isTextBox: true, objectName: o.nombre + '-e' });
}

const vinetas = (s, items, o) => s.addText(
  items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } })),
  { x: o.x, y: o.y, w: o.w, h: o.h, fontSize: o.size || 15, color: '2B3B4C',
    paraSpaceAfter: o.gap === undefined ? 8 : o.gap, align: 'left', valign: 'top',
    isTextBox: true, objectName: o.nombre || 'lista' });

const F = n => `figuras/${n}.png`;
let S;

// ================================================================= portada
pres.addSection({ title: 'Portada' });
S = pres.addSlide({ masterName: 'PORTADA', sectionTitle: 'Portada' });
S.addText('SLURM en profundidad', { placeholder: 'title' });
S.addText('Arquitectura, planificación y uso avanzado de un gestor de recursos', { placeholder: 'body' });
S.addText('Rafael Puerto  ·  Dpto. de Ingeniería de Sistemas y Automática  ·  UMH\nNoviembre de 2026  ·  Generado con IA · Revisado por el autor',
  { x: 0.95, y: 5.9, w: 11.5, h: 0.9, fontSize: 13, color: '9BB3CC', align: 'left', isTextBox: true, objectName: 'firma' });
S.addNotes('Continuación de la introducción: aquí se explica el funcionamiento interno y el uso avanzado.');

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Portada' });
S.addText('Qué vamos a ver', { placeholder: 'title' });
const agenda = [
  ['1', 'Arquitectura', 'Qué hace cada proceso y qué ocurre al enviar un trabajo', C.accent1],
  ['2', 'Recursos', 'TRES, cons_tres y el aislamiento real con cgroups', C.accent2],
  ['3', 'Planificación', 'Backfill, prioridad multifactor y Fair Tree', C.accent3],
  ['4', 'Políticas', 'Cuentas, QOS, preempción y reservas', C.accent5],
  ['5', 'Uso avanzado', 'Arrays, flujos, GPU y medición de la eficiencia', C.accent4],
];
agenda.forEach(([n, t, d, col], i) => {
  const y = 1.45 + i * 1.05;
  S.addShape(pres.ShapeType.ellipse, { x: 0.75, y, w: 0.62, h: 0.62, fill: { color: col },
    objectName: `ag${i}-c` });
  S.addText(n, { x: 0.75, y, w: 0.62, h: 0.62, fontSize: 20, bold: true, color: 'FFFFFF',
    align: 'center', valign: 'middle', margin: 0, isTextBox: true, objectName: `ag${i}-n` });
  S.addText(t, { x: 1.6, y: y - 0.03, w: 3.0, h: 0.4, fontSize: 19, bold: true, color: C.text1,
    margin: 0, isTextBox: true, objectName: `ag${i}-t` });
  S.addText(d, { x: 4.6, y, w: 8.0, h: 0.5, fontSize: 14.5, color: '2B3B4C', margin: 0,
    isTextBox: true, objectName: `ag${i}-d` });
});
S.addText('Todo el material —documento, fichas y código ejecutable— está en el repositorio del departamento.',
  { x: 0.75, y: 6.5, w: 11.8, h: 0.4, fontSize: 13, italic: true, color: C.accent6, isTextBox: true, objectName: 'nota' });

// ================================================================= 1. arquitectura
pres.addSection({ title: 'Arquitectura' });
S = pres.addSlide({ masterName: 'SECCION', sectionTitle: 'Arquitectura' });
S.addText('1 · Arquitectura interna', { placeholder: 'title' });
S.addText('Un cerebro central, un agente por nodo y complementos que lo deciden casi todo', { placeholder: 'body' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Arquitectura' });
S.addText('Las piezas y sus complementos', { placeholder: 'title' });
figura(S, F('g10_componentes'), { x: 0.6, y: 1.25, w: 8.4, h: 5.4 }, 'componentes');
tarjeta(S, { x: 9.3, y: 1.3, w: 3.4, h: 1.25, color: C.accent1, nombre: 'c1',
  titulo: 'slurmctld', texto: 'Decide. Único que escribe el estado persistente.' });
tarjeta(S, { x: 9.3, y: 2.68, w: 3.4, h: 1.25, color: C.accent2, nombre: 'c2',
  titulo: 'slurmd / slurmstepd', texto: 'Ejecutan y contienen las tareas del usuario.', ts: 15 });
tarjeta(S, { x: 9.3, y: 4.06, w: 3.4, h: 1.25, color: C.accent5, nombre: 'c3',
  titulo: 'slurmdbd', texto: 'Contabilidad, cuentas y límites. Sin él no hay sacct ni fairshare.' });
tarjeta(S, { x: 9.3, y: 5.44, w: 3.4, h: 1.25, color: C.accent3, nombre: 'c4',
  titulo: 'Complementos', texto: 'Dos clústeres iguales se comportan distinto: cambia slurm.conf.' });
S.addNotes('El comportamiento concreto lo deciden los plugins, no el núcleo de SLURM.');

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Arquitectura' });
S.addText('Qué ocurre al enviar un trabajo', { placeholder: 'title' });
figura(S, F('g1_flujo'), { x: 0.75, y: 1.2, w: 11.8, h: 4.6 }, 'flujo');
tarjeta(S, { x: 0.75, y: 5.95, w: 5.8, h: 1.0, color: C.accent4, fill: 'FBF0F0', nombre: 'r1',
  titulo: 'El controlador es un recurso compartido', texto: 'Consultar en bucle degrada el clúster entero.', ts: 15, bs: 13 });
tarjeta(S, { x: 6.75, y: 5.95, w: 5.8, h: 1.0, color: C.accent2, fill: 'EDF6F4', nombre: 'r2',
  titulo: 'El trabajo no se ejecuta donde lo envía', texto: 'Rutas y módulos deben existir en el nodo de cómputo.', ts: 15, bs: 13 });

// ================================================================= 2. recursos
pres.addSection({ title: 'Recursos' });
S = pres.addSlide({ masterName: 'SECCION', sectionTitle: 'Recursos' });
S.addText('2 · El modelo de recursos', { placeholder: 'title' });
S.addText('SLURM no reparte ordenadores: reparte recursos rastreables', { placeholder: 'body' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Recursos' });
S.addText('El aislamiento real lo hacen los cgroups', { placeholder: 'title' });
figura(S, F('g2_nodo'), { x: 0.6, y: 1.2, w: 7.9, h: 5.0 }, 'nodo');
S.addText('Pedir 4 CPU no impide usar 64', { x: 8.8, y: 1.3, w: 4.0, h: 0.5, fontSize: 18, bold: true,
  color: C.text1, margin: 0, isTextBox: true, objectName: 'tit2' });
vinetas(S, [
  'ConstrainCores: el trabajo solo ve su cpuset',
  'ConstrainRAMSpace: límite duro; al superarlo, OOM',
  'ConstrainDevices: solo las GPU concedidas',
  'Un cgroup por trabajo, paso y tarea',
], { x: 8.8, y: 1.95, w: 4.0, h: 2.2, size: 14, nombre: 'lista-cg' });
codigo(S, 'nproc            → 64   (todo el nodo)\nsched_getaffinity → 4   (lo real)',
  { x: 8.8, y: 4.25, w: 4.0, h: 0.85, size: 11.5, nombre: 'cod-nproc' });
tarjeta(S, { x: 8.8, y: 5.3, w: 4.0, h: 1.15, color: C.accent3, fill: 'FDF6E7', nombre: 'adv',
  titulo: 'Causa nº 1 de trabajos lentos', texto: 'El programa cuenta las CPU del nodo y lanza 64 hilos en 4 CPU.', ts: 14.5, bs: 13 });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Recursos' });
S.addText('Pedir recursos: cuatro preguntas independientes', { placeholder: 'title' });
const preg = [
  ['¿Cuántos procesos?', '--ntasks', 'Un programa secuencial no mejora con más tareas', C.accent1],
  ['¿Cuántas CPU usa cada uno?', '--cpus-per-task', 'Los hilos de OpenMP y numpy viven aquí', C.accent2],
  ['¿Cómo se reparten?', '--nodes, --ntasks-per-node', 'La memoria compartida no cruza nodos', C.accent5],
  ['¿Cuánta memoria y tiempo?', '--mem, --time', 'Pedir de más alarga la espera', C.accent3],
];
preg.forEach(([t, o, d, col], i) => {
  const x = 0.7 + (i % 2) * 6.15, y = 1.45 + Math.floor(i / 2) * 2.35;
  S.addShape(pres.ShapeType.roundRect, { x, y, w: 5.75, h: 2.0, fill: { color: 'F4F7FA' },
    line: { color: col, width: 1 }, rectRadius: 0.08, objectName: `p${i}-caja` });
  S.addText(t, { x: x + 0.25, y: y + 0.18, w: 5.25, h: 0.4, fontSize: 17, bold: true, color: col,
    margin: 0, isTextBox: true, objectName: `p${i}-t` });
  S.addText(o, { x: x + 0.25, y: y + 0.68, w: 5.25, h: 0.4, fontSize: 14, fontFace: 'Courier New',
    color: C.text1, margin: 0, isTextBox: true, objectName: `p${i}-o` });
  S.addText(d, { x: x + 0.25, y: y + 1.18, w: 5.25, h: 0.6, fontSize: 13.5, color: '2B3B4C',
    margin: 0, isTextBox: true, objectName: `p${i}-d` });
});
S.addText('Y una quinta, implícita: ¿de verdad el programa sabe usar lo que le pido?',
  { x: 0.7, y: 6.3, w: 11.9, h: 0.4, fontSize: 15, italic: true, color: C.accent4, isTextBox: true, objectName: 'quinta' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Recursos' });
S.addText('Dos trampas que cuestan CPU todos los días', { placeholder: 'title' });
S.addText('srun no hereda --cpus-per-task desde 22.05', { x: 0.7, y: 1.3, w: 5.8, h: 0.45,
  fontSize: 18, bold: true, color: C.accent4, margin: 0, isTextBox: true, objectName: 't-a' });
codigo(S, '#SBATCH --cpus-per-task=8\n\nsrun ./prog                 # 1 CPU por tarea\nsrun --cpus-per-task=$SLURM_CPUS_PER_TASK \\\n     ./prog                 # correcto',
  { x: 0.7, y: 1.85, w: 5.8, h: 1.95, size: 12, nombre: 'cod-a' });
S.addText('Los pasos ya no comparten recursos', { x: 6.85, y: 1.3, w: 5.8, h: 0.45,
  fontSize: 18, bold: true, color: C.accent4, margin: 0, isTextBox: true, objectName: 't-b' });
codigo(S, 'for i in 1 2 3 4; do\n  srun --ntasks=1 --exact ./caso $i &\ndone\nwait   # sin --exact, el 1.º se queda con todo',
  { x: 6.85, y: 1.85, w: 5.8, h: 1.95, size: 12, nombre: 'cod-b' });
S.addText('Un trabajo con muchos pasos pesa mucho menos en el planificador que muchos trabajos de un paso',
  { x: 0.7, y: 4.05, w: 11.95, h: 0.4, fontSize: 15, bold: true, color: C.text1, isTextBox: true, objectName: 'regla' });
codigo(S, `$ sacct -j 2 --format=JobID,JobName%10,AllocCPUS,State,Elapsed
JobID          JobName  AllocCPUS      State    Elapsed
2                pasos          4    RUNNING   00:00:40
2.batch          batch          4    RUNNING   00:00:40
2.0               bash          1  COMPLETED   00:00:10
2.1               bash          1  COMPLETED   00:00:10
2.2               bash          1  COMPLETED   00:00:10
2.3               bash          1  COMPLETED   00:00:10`,
  { x: 0.7, y: 4.55, w: 11.95, h: 2.2, size: 12, dark: true, nombre: 'cod-sacct' });

// ================================================================= 3. planificación
pres.addSection({ title: 'Planificación' });
S = pres.addSlide({ masterName: 'SECCION', sectionTitle: 'Planificación' });
S.addText('3 · Cómo se decide el orden', { placeholder: 'title' });
S.addText('Dos planificadores, seis factores de prioridad y un árbol de equidad', { placeholder: 'body' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Planificación' });
S.addText('Backfill: rellenar huecos sin retrasar a nadie', { placeholder: 'title' });
figura(S, F('g5_backfill_ventana'), { x: 0.7, y: 1.2, w: 8.2, h: 4.6 }, 'backfill');
tarjeta(S, { x: 9.2, y: 1.3, w: 3.5, h: 1.75, color: C.accent1, nombre: 'b1',
  titulo: 'Planificador principal', texto: 'Orden estricto de prioridad. Si el primero no cabe, nadie de esa partición avanza.', ts: 16 });
tarjeta(S, { x: 9.2, y: 3.2, w: 3.5, h: 1.75, color: C.accent2, nombre: 'b2',
  titulo: 'Backfill', texto: 'Adelanta trabajos pequeños solo si no retrasan la reserva del grande.', ts: 16 });
tarjeta(S, { x: 9.2, y: 5.1, w: 3.5, h: 1.6, color: C.accent3, fill: 'FDF6E7', nombre: 'b3',
  titulo: 'Consecuencia para el usuario', texto: 'Un --time ajustado es lo que más acelera la entrada.', ts: 15 });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Planificación' });
S.addText('Prioridad multifactor: una suma ponderada', { placeholder: 'title' });
figura(S, F('g3_prioridad'), { x: 0.7, y: 1.15, w: 7.6, h: 5.3 }, 'prioridad');
S.addText('Lo que ve el usuario', { x: 8.6, y: 1.25, w: 4.1, h: 0.4, fontSize: 18, bold: true,
  color: C.text1, margin: 0, isTextBox: true, objectName: 'tt' });
codigo(S, `$ sprio -l
 JOBID PART   PRIO  FAIRSH JOBSIZE  QOS
    46 batch  6770    3333     438 2000
    47 batch  6770    3333     438 2000
    48 debug  6645    3333     312 2000`,
  { x: 8.6, y: 1.8, w: 4.1, h: 1.7, size: 11, nombre: 'cod-sprio' });
vinetas(S, [
  'sprio -w muestra los pesos del clúster',
  'La antigüedad llega a 1,0 en PriorityMaxAge',
  'El fairshare suele ser el factor dominante',
  'PriorityWeightTRES encarece recursos escasos, como las GPU',
], { x: 8.6, y: 3.7, w: 4.1, h: 2.4, size: 14, nombre: 'lista-prio' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Planificación' });
S.addText('Fair Tree: equidad por ramas, no por usuarios sueltos', { placeholder: 'title' });
figura(S, F('g4_fairtree'), { x: 1.2, y: 1.15, w: 8.3, h: 4.6 }, 'fairtree');
tarjeta(S, { x: 9.7, y: 1.3, w: 3.0, h: 1.9, color: C.accent2, nombre: 'ft1',
  titulo: 'LF = S / U', texto: 'S: cuota asignada entre hermanos.\nU: uso efectivo.\nLF > 1 → consume menos de lo que le toca.', ts: 17, bs: 13 });
tarjeta(S, { x: 9.7, y: 3.35, w: 3.0, h: 1.8, color: C.accent1, nombre: 'ft2',
  titulo: 'Garantía', texto: 'Ningún grupo puede perjudicar a otro con sus decisiones internas.', ts: 16, bs: 13 });
codigo(S, '$ sshare -U\nEffectvUsage 1.00\nNormShares   0.50\nFairShare    0.33',
  { x: 9.7, y: 5.3, w: 3.0, h: 1.3, size: 11, nombre: 'cod-sshare' });

// ================================================================= 4. políticas
pres.addSection({ title: 'Políticas' });
S = pres.addSlide({ masterName: 'SECCION', sectionTitle: 'Políticas' });
S.addText('4 · Cuentas, QOS y preempción', { placeholder: 'title' });
S.addText('Las reglas del centro, aplicadas sin perseguir a nadie', { placeholder: 'body' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Políticas' });
S.addText('QOS: límites que se conceden, no que se imponen', { placeholder: 'title' });
codigo(S, `sacctmgr -i add qos practicas \\
    Priority=10 MaxWall=04:00:00 \\
    MaxTRESPerUser=cpu=32,gres/gpu=1 \\
    MaxJobsPerUser=4 MaxSubmitJobsPerUser=10 \\
    Flags=DenyOnLimit`,
  { x: 0.7, y: 1.3, w: 6.0, h: 1.75, size: 12.5, nombre: 'cod-qos' });
vinetas(S, [
  'Sin DenyOnLimit el trabajo se queda pendiente «sin motivo»',
  'Gana el primer límite definido: QOS de partición, QOS del trabajo, usuario, cuenta, partición',
  'GrpTRESMins es un presupuesto que se consume y decae',
], { x: 0.7, y: 3.25, w: 6.0, h: 2.2, size: 14, nombre: 'lista-qos' });
S.addText('Con DenyOnLimit el usuario se entera al enviar', { x: 7.0, y: 1.3, w: 5.6, h: 0.4,
  fontSize: 16, bold: true, color: C.accent4, margin: 0, isTextBox: true, objectName: 'tdeny' });
codigo(S, `$ for i in $(seq 1 12); do sbatch ... ; done
Submitted batch job 31
...
Submitted batch job 40
sbatch: error: Batch job submission failed:
  Job violates accounting/QOS policy
  (job submit limit, user's size and/or
   time limits)`,
  { x: 7.0, y: 1.85, w: 5.6, h: 2.4, size: 11.5, dark: true, nombre: 'cod-deny' });
tarjeta(S, { x: 7.0, y: 4.45, w: 5.6, h: 1.2, color: C.accent6, nombre: 'qnota',
  titulo: 'Probado en el clúster de pruebas', texto: 'Con MaxSubmitJobsPerUser=10, los envíos 11 y 12 se rechazan en el acto.', ts: 15, bs: 13 });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Políticas' });
S.addText('Preempción: cuando llega algo urgente', { placeholder: 'title' });
S.addText('Antes', { x: 0.7, y: 1.35, w: 5.8, h: 0.35, fontSize: 16, bold: true, color: C.accent6,
  margin: 0, isTextBox: true, objectName: 'antes' });
codigo(S, ' JOBID PARTITIO      NAME ST   TIME\n    41    batch   victima  R   0:12',
  { x: 0.7, y: 1.8, w: 5.8, h: 0.85, size: 12, nombre: 'c-antes' });
S.addText('Después de enviar un trabajo a la partición urgente', { x: 6.8, y: 1.35, w: 5.8, h: 0.35,
  fontSize: 16, bold: true, color: C.accent4, margin: 0, isTextBox: true, objectName: 'despues' });
codigo(S, ' JOBID PARTITIO      NAME ST   TIME\n    41    batch   victima PD   0:00  (BeginTime)\n    42  urgente   urgente  R   0:14',
  { x: 6.8, y: 1.8, w: 5.8, h: 0.85, size: 12, dark: true, nombre: 'c-despues' });
codigo(S, '$ sacct -X -o JobID,JobName,State,Elapsed --name=victima\n41           victima  PREEMPTED   00:00:12',
  { x: 0.7, y: 2.9, w: 11.9, h: 0.75, size: 12, nombre: 'c-sacct-pre' });
const pre = [
  ['PreemptType', 'partition_prio: manda el PriorityTier de la partición\nqos: las reglas vienen de la base de datos', C.accent1],
  ['PreemptMode', 'CANCEL · REQUEUE · SUSPEND (con GANG)', C.accent5],
  ['GraceTime y PreemptExemptTime', 'Margen antes de parar y tiempo mínimo antes de poder ser desalojado', C.accent3],
];
pre.forEach(([t, d, col], i) => {
  tarjeta(S, { x: 0.7 + i * 4.07, y: 3.95, w: 3.85, h: 1.65, color: col, nombre: `pre${i}`,
    titulo: t, texto: d, ts: 15, bs: 13 });
});
tarjeta(S, { x: 0.7, y: 5.8, w: 11.9, h: 0.95, color: C.accent4, fill: 'FBF0F0', nombre: 'preconc',
  titulo: 'Consecuencia para el usuario', texto: 'En un clúster con preempción, todo trabajo largo debe guardar su estado y poder reanudarse.', ts: 16 });

// ================================================================= 5. uso avanzado
pres.addSection({ title: 'Uso avanzado' });
S = pres.addSlide({ masterName: 'SECCION', sectionTitle: 'Uso avanzado' });
S.addText('5 · Trabajos avanzados y medición', { placeholder: 'title' });
S.addText('Arrays, flujos, GPU y la pregunta final: ¿se usó lo que se pidió?', { placeholder: 'body' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Uso avanzado' });
S.addText('Un flujo completo en cuatro órdenes', { placeholder: 'title' });
figura(S, F('g9_flujo_trabajo'), { x: 0.9, y: 1.15, w: 11.5, h: 2.5 }, 'flujo-trabajo');
codigo(S, `prep=$(sbatch --parsable preparar.sbatch)
barr=$(sbatch --parsable --dependency=afterok:$prep  barrido.sbatch)
agre=$(sbatch --parsable --dependency=afterok:$barr  agregar.sbatch)
sbatch --dependency=afterany:$agre informe.sbatch`,
  { x: 0.7, y: 3.85, w: 7.2, h: 1.65, size: 12.5, nombre: 'cod-flujo' });
vinetas(S, [
  '%6 limita la concurrencia del array',
  'afterok sobre un array espera a todos sus elementos',
  'afterany en la última etapa: siempre queda un informe',
  'singleton encadena ejecuciones del mismo nombre',
], { x: 8.2, y: 3.85, w: 4.4, h: 2.0, size: 14, nombre: 'lista-flujo' });
codigo(S, '$ cat salidas/agregar_8.out\n18 casos completados',
  { x: 0.7, y: 5.7, w: 7.2, h: 0.75, size: 12, dark: true, nombre: 'cod-res' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Uso avanzado' });
S.addText('Guardar estado: sobrevivir al límite de tiempo', { placeholder: 'title' });
codigo(S, `#SBATCH --signal=B:USR1@30   # avisa 30 s antes del final
#SBATCH --requeue
#SBATCH --open-mode=append

guardar_y_reencolar() {
    echo "$PASO" > "$ESTADO"
    scontrol requeue "$SLURM_JOB_ID"
    exit 0
}
trap guardar_y_reencolar USR1`,
  { x: 0.7, y: 1.3, w: 6.3, h: 2.9, size: 12.5, nombre: 'cod-signal' });
S.addText('Las dos ejecuciones encadenadas, de verdad', { x: 7.3, y: 1.3, w: 5.3, h: 0.4,
  fontSize: 16, bold: true, color: C.accent2, margin: 0, isTextBox: true, objectName: 'tsig' });
codigo(S, `Arranque nº 0, reanudando en el paso 0
Señal recibida: estado guardado en el paso 84
*** JOB 5 CANCELLED DUE TO JOB REQUEUE ***
Arranque nº 1, reanudando en el paso 84
Señal recibida: estado guardado en el paso 144`,
  { x: 7.3, y: 1.85, w: 5.3, h: 2.0, size: 11.5, dark: true, nombre: 'cod-sigout' });
vinetas(S, [
  'La B: envía la señal al script, no a las tareas',
  'El bucle debe dejar respirar a bash: sleep 1 & wait',
  'SLURM_RESTART_COUNT dice por dónde iba',
  '--open-mode=append conserva la salida anterior',
], { x: 0.7, y: 4.45, w: 11.9, h: 1.6, size: 14.5, nombre: 'lista-sig' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Uso avanzado' });
S.addText('GPU: pedirlas bien y comprobar que se usan', { placeholder: 'title' });
figura(S, F('g8_gpu'), { x: 0.6, y: 1.2, w: 8.0, h: 4.3 }, 'gpu');
codigo(S, '--ntasks=4\n--gpus-per-task=1\n--cpus-per-gpu=8\n--mem-per-gpu=32G',
  { x: 8.9, y: 1.3, w: 3.8, h: 1.4, size: 13, nombre: 'cod-gpu' });
vinetas(S, [
  'Cada proceso ve su GPU como el dispositivo 0',
  'No codifique índices absolutos de GPU',
  'enforce-binding mantiene CPU y GPU en el mismo socket',
  'Una GPU al 10 % es el mayor desperdicio del clúster',
], { x: 8.9, y: 2.9, w: 3.8, h: 2.6, size: 14, nombre: 'lista-gpu' });
codigo(S, '$ srun bash -c \'echo $CUDA_VISIBLE_DEVICES\'   →   0 en cada tarea',
  { x: 0.7, y: 5.75, w: 11.9, h: 0.6, size: 12.5, nombre: 'cod-cuda' });

S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Uso avanzado' });
S.addText('La pregunta final: ¿se usó lo que se pidió?', { placeholder: 'title' });
codigo(S, `$ bash eficiencia.sh 30
Trabajo 30 · estado COMPLETED
  Tiempo     : 00:01:10 de 00:10:00 solicitado
  CPU        : 01:09.625 de 0:02:20 reservadas  -> eficiencia 49.3%
  Memoria    : pico 359.98 MiB de 2G solicitados
  Reservado  : billing=2,cpu=2,mem=2G,node=1`,
  { x: 0.7, y: 1.3, w: 11.9, h: 1.85, size: 13, dark: true, nombre: 'cod-ef' });
cifra(S, { x: 0.8, y: 3.4, w: 3.5, valor: '49,3 %', color: C.accent4, nombre: 'k1',
  texto: 'de la CPU reservada\nEl programa era monohilo y pidió 2 CPU' });
cifra(S, { x: 4.9, y: 3.4, w: 3.5, valor: '18 %', color: C.accent3, nombre: 'k2',
  texto: 'de la memoria pedida\n360 MiB de los 2 GiB reservados' });
cifra(S, { x: 9.0, y: 3.4, w: 3.5, valor: '12 %', color: C.accent2, nombre: 'k3',
  texto: 'del tiempo solicitado\nUn --time ajustado entra antes por backfill' });
tarjeta(S, { x: 0.8, y: 5.55, w: 11.7, h: 1.1, color: C.accent1, nombre: 'efn',
  titulo: 'Ojo con sacct -X', texto: 'Con -X los contadores de uso salen a cero: TotalCPU y MaxRSS viven en los pasos, no en la asignación.', ts: 16 });

// ================================================================= cierre
pres.addSection({ title: 'Cierre' });
S = pres.addSlide({ masterName: 'CONTENIDO', sectionTitle: 'Cierre' });
S.addText('Diez hábitos que cambian el resultado', { placeholder: 'title' });
const dec = [
  'Pida lo que va a usar: mida y ajuste',
  'Declare un --time realista',
  'Fije los hilos con $SLURM_CPUS_PER_TASK',
  'Repita --cpus-per-task en el srun',
  'Agrupe el trabajo menudo en arrays y pasos',
  'Limite la concurrencia de los arrays con %N',
  'Encadene con dependencias, no vigilando la cola',
  'Guarde estado y use --requeue',
  'Temporales en el disco local del nodo',
  'No consulte la cola en bucle',
];
dec.forEach((t, i) => {
  const x = 0.75 + (i % 2) * 6.2, y = 1.4 + Math.floor(i / 2) * 1.05;
  S.addShape(pres.ShapeType.ellipse, { x, y, w: 0.5, h: 0.5,
    fill: { color: i % 2 ? C.accent2 : C.accent1 }, objectName: `d${i}-c` });
  S.addText(String(i + 1), { x, y, w: 0.5, h: 0.5, fontSize: 15, bold: true, color: 'FFFFFF',
    align: 'center', valign: 'middle', margin: 0, isTextBox: true, objectName: `d${i}-n` });
  S.addText(t, { x: x + 0.7, y: y - 0.02, w: 5.2, h: 0.55, fontSize: 14.5, color: '2B3B4C',
    valign: 'middle', margin: 0, isTextBox: true, objectName: `d${i}-t` });
});

S = pres.addSlide({ masterName: 'CIERRE', sectionTitle: 'Cierre' });
S.addText('El material completo', { placeholder: 'title' });
const mat = [   // tonos claros: sobre fondo oscuro los acentos no contrastan
  ['Documento técnico', 'slurm-avanzado.docx y .md · 23 páginas, 10 figuras', '9CC4E8'],
  ['Fichas de referencia', 'slurm-fichas.pdf · 8 fichas A5 para imprimir', '7FD4C4'],
  ['Código ejecutable', '34 ficheros: sbatch, Python, MPI, administración y API', 'E9BE70'],
  ['Introducción', 'slurm-introduccion.docx para quien empieza', 'BCA9E6'],
];
mat.forEach(([t, d, col], i) => {
  const y = 1.75 + i * 1.15;
  S.addShape(pres.ShapeType.roundRect, { x: 0.9, y, w: 11.5, h: 0.95, fill: { color: '17304F' },
    line: { color: col, width: 1 }, rectRadius: 0.06, objectName: `m${i}-caja` });
  S.addText(t, { x: 1.2, y: y + 0.12, w: 3.6, h: 0.35, fontSize: 17, bold: true, color: col,
    margin: 0, isTextBox: true, objectName: `m${i}-t` });
  S.addText(d, { x: 1.2, y: y + 0.5, w: 10.8, h: 0.35, fontSize: 13.5, color: 'C7D6E6',
    margin: 0, isTextBox: true, objectName: `m${i}-d` });
});
S.addText('github.com/RafaUMH2110/code  ·  docs/slurm', { x: 0.9, y: 6.45, w: 11.5, h: 0.4,
  fontSize: 15, color: 'CADCFC', isTextBox: true, objectName: 'repo' });
S.addNotes('Todo el material está versionado en el repositorio del departamento.');

(async () => {
  await pres.writeFile({ fileName: 'slurm-slides.pptx' });
  await applyTheme('slurm-slides.pptx', THEME);
  console.log('deck listo');
})();
