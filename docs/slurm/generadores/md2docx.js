// Convierte el documento Markdown en .docx con el mismo estilo que el resto
// del material. Uso: node md2docx.js <entrada.md> <salida.docx> [toc.json]
const fs = require('fs');
const path = require('path');
const d = require('docx');
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun,
  Header, Footer, AlignmentType, LevelFormat, HeadingLevel, WidthType, ShadingType,
  BorderStyle, PageNumber, TableOfContents, ExternalHyperlink, PageBreak } = d;

const SRC = process.argv[2], OUT = process.argv[3];
const TOC = fs.existsSync(process.argv[4] || '') ? JSON.parse(fs.readFileSync(process.argv[4])) : {};
const BASE = path.dirname(SRC);
const W = 9638;                       // ancho útil A4 con márgenes de 2 cm (DXA)
const NAVY = '1F3A5F', BLUE = '2E6DA4', GREY = '5F6B76';

// ---------------------------------------------------------------- utilidades
function meta(txt) {
  const m = txt.match(/^---\n([\s\S]*?)\n---\n/);
  if (!m) return [{}, txt];
  const o = {};
  for (const l of m[1].split('\n')) {
    const i = l.indexOf(':');
    if (i > 0) o[l.slice(0, i).trim()] = l.slice(i + 1).trim().replace(/^"|"$/g, '');
  }
  return [o, txt.slice(m[0].length)];
}

// Texto con **negrita**, `código`, [enlace](url) y *cursiva*
function rich(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|<https?:\/\/[^>]+>|\*[^*\n]+\*)/g;
  let last = 0, m;
  const plain = t => t.replace(/\\([*_`])/g, '$1');
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ ...base, text: plain(text.slice(last, m.index)) }));
    const t = m[0];
    if (t.startsWith('**')) out.push(...rich(t.slice(2, -2), { ...base, bold: true }));
    else if (t.startsWith('`')) out.push(new TextRun({ ...base, text: t.slice(1, -1), font: 'Consolas',
      size: (base.size || 22) - 3, color: NAVY }));
    else if (t.startsWith('<http')) {
      const u = t.slice(1, -1);
      out.push(new ExternalHyperlink({ link: u, children: [new TextRun({ ...base, text: u, style: 'Hyperlink' })] }));
    } else if (t.startsWith('[')) {
      const mm = t.match(/\[([^\]]+)\]\(([^)]+)\)/);
      if (/^https?:/.test(mm[2])) {
        out.push(new ExternalHyperlink({ link: mm[2],
          children: [new TextRun({ ...base, text: mm[1].replace(/`/g, ''), style: 'Hyperlink' })] }));
      } else {                       // enlace interno o a un fichero del repo
        const txt = mm[1].replace(/`/g, '');
        out.push(new TextRun({ ...base, text: txt, font: mm[1].includes('`') ? 'Consolas' : undefined,
          size: mm[1].includes('`') ? (base.size || 22) - 3 : base.size, color: BLUE }));
      }
    } else out.push(new TextRun({ ...base, text: t.slice(1, -1), italics: true }));
    last = re.lastIndex;
  }
  if (last < text.length) out.push(new TextRun({ ...base, text: plain(text.slice(last)) }));
  return out.length ? out : [new TextRun({ ...base, text: '' })];
}

const thin = { style: BorderStyle.SINGLE, size: 4, color: 'BFC8D2' };
const cellBorders = { top: thin, bottom: thin, left: thin, right: thin };

function table(rows) {
  const n = rows[0].length;
  // Primera columna algo más ancha salvo en tablas de dos columnas muy anchas
  const base = Math.floor(W / n);
  const widths = Array(n).fill(base);
  widths[n - 1] = W - base * (n - 1);
  if (n >= 3) { widths[0] = Math.floor(base * 0.8); widths[n - 1] = W - widths[0] - base * (n - 2); }
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({
      tableHeader: i === 0, cantSplit: true,
      children: r.map((c, j) => new TableCell({
        width: { size: widths[j], type: WidthType.DXA }, borders: cellBorders,
        margins: { top: 40, bottom: 40, left: 90, right: 90 },
        shading: i === 0 ? { fill: NAVY, type: ShadingType.CLEAR }
          : (i % 2 === 0 ? { fill: 'F2F5F8', type: ShadingType.CLEAR } : undefined),
        children: [new Paragraph({
          style: 'Cell', keepNext: i < rows.length - 1,
          children: i === 0 ? [new TextRun({ text: c.replace(/\*\*/g, ''), bold: true, color: 'FFFFFF', size: 18 })]
            : rich(c, { size: 18 })
        })]
      }))
    }))
  });
}

function code(lines, lang) {
  const side = { style: BorderStyle.SINGLE, size: 18, color: lang === 'text' ? GREY : BLUE, space: 8 };
  return lines.map((l, i) => new Paragraph({
    style: 'Code', keepLines: true, keepNext: i < lines.length - 1,
    spacing: { after: i === lines.length - 1 ? 160 : 0 },
    border: { left: side },
    children: [new TextRun(l.length ? l : ' ')]
  }));
}

let nfig = 0;
function figure(rel, alt) {
  const file = path.join(BASE, rel);
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const px = 600;
  nfig++;
  return [
    new Paragraph({
      alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 140, after: 60 },
      children: [new ImageRun({ type: 'png', data: buf,
        transformation: { width: px, height: Math.round(px * h / w) },
        altText: { name: path.basename(rel), title: alt, description: alt } })]
    }),
    new Paragraph({ style: 'Caption', children: [new TextRun(`Figura ${nfig}. ${alt}`)] })
  ];
}

// ---------------------------------------------------------------- analizador
const [fm, body] = meta(fs.readFileSync(SRC, 'utf8'));
const lines = body.split('\n');
const children = [];
const titulos = [];
let i = 0;

// Portada
children.push(new Paragraph({ style: 'Titulo', children: [new TextRun(fm.title)] }));
children.push(new Paragraph({ style: 'Subtitulo', children: [new TextRun(fm.subtitle || '')] }));
for (const [t, b] of [[fm.author, true], [fm.date, false]]) {
  if (!t) continue;
  children.push(new Paragraph({ style: 'Autor', children: [new TextRun({ text: t, italics: !b })] }));
}
children.push(new Paragraph({
  style: 'Autor', spacing: { after: 300 },
  border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: BLUE, space: 10 } }, children: []
}));
children.push(new Paragraph({ style: 'TocTitle', children: [new TextRun('Contenido')] }));
const tocIndex = children.length;
children.push(null);                   // se sustituye al final (necesita los títulos)
children.push(new Paragraph({ children: [new PageBreak()] }));

while (i < lines.length) {
  let l = lines[i];

  if (/^<!--/.test(l)) { i++; continue; }

  if (/^#{1,4}\s/.test(l)) {                                   // títulos
    const nivel = l.match(/^#+/)[0].length;
    const texto = l.replace(/^#+\s*/, '').trim();
    if (nivel === 1) titulos.push(texto);
    children.push(new Paragraph({
      heading: [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3,
                HeadingLevel.HEADING_4][nivel - 1],
      children: rich(texto)
    }));
    i++; continue;
  }

  if (/^---+\s*$/.test(l)) { i++; continue; }                  // separador

  if (/^!\[/.test(l)) {                                        // figura
    const m = l.match(/^!\[([^\]]*)\]\(([^)]+)\)/);
    children.push(...figure(m[2], m[1]));
    i++; continue;
  }

  if (/^```/.test(l)) {                                        // bloque de código
    const lang = l.slice(3).trim();
    const buf = [];
    i++;
    while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
    i++;
    children.push(...code(buf, lang));
    continue;
  }

  if (/^\|/.test(l) && /^\|[\s:|-]+\|\s*$/.test(lines[i + 1] || '')) {   // tabla
    const rows = [];
    const corta = s => s.replace(/^\||\|$/g, '').split('|').map(c => c.trim());
    rows.push(corta(l)); i += 2;
    while (i < lines.length && /^\|/.test(lines[i])) rows.push(corta(lines[i++]));
    children.push(table(rows));
    children.push(new Paragraph({ style: 'Hueco', children: [] }));
    continue;
  }

  if (/^>\s?/.test(l)) {                                        // nota
    const buf = [];
    while (i < lines.length && /^>/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ''));
    children.push(new Paragraph({
      style: 'Nota', shading: { fill: 'FCEFD3', type: ShadingType.CLEAR },
      border: { left: { style: BorderStyle.SINGLE, size: 24, color: 'B7791F', space: 8 } },
      children: rich(buf.join(' '), { size: 21 })
    }));
    continue;
  }

  if (/^[-*]\s/.test(l)) {                                      // lista con viñetas
    while (i < lines.length && /^[-*]\s/.test(lines[i])) {
      let t = lines[i++].replace(/^[-*]\s+/, '');
      while (i < lines.length && /^\s{2,}\S/.test(lines[i])) t += ' ' + lines[i++].trim();
      children.push(new Paragraph({ numbering: { reference: 'vinetas', level: 0 }, children: rich(t) }));
    }
    continue;
  }

  if (/^\d+\.\s/.test(l)) {                                     // lista numerada
    while (i < lines.length && /^\d+\.\s/.test(lines[i])) {
      let t = lines[i++].replace(/^\d+\.\s+/, '');
      while (i < lines.length && /^\s{3,}\S/.test(lines[i])) t += ' ' + lines[i++].trim();
      children.push(new Paragraph({ numbering: { reference: 'numeros', level: 0 }, children: rich(t) }));
    }
    continue;
  }

  if (l.trim() === '') { i++; continue; }

  const buf = [l];                                              // párrafo
  i++;
  while (i < lines.length && lines[i].trim() !== '' && !/^(#{1,4}\s|```|\||>|!\[|[-*]\s|\d+\.\s|---)/.test(lines[i]))
    buf.push(lines[i++]);
  children.push(new Paragraph({ children: rich(buf.join(' ')) }));
}

children[tocIndex] = new TableOfContents('Contenido', {
  hyperlink: true, headingStyleRange: '1-1',
  cachedEntries: titulos.map(t => ({ title: t, level: 1, page: TOC[t] }))
});

// ---------------------------------------------------------------- documento
const hs = (size, color, before, after) => ({
  run: { font: 'Calibri', size, bold: true, color },
  paragraph: { spacing: { before, after }, keepNext: true, keepLines: true }
});

const doc = new Document({
  creator: fm.author, title: fm.title, description: fm.subtitle,
  styles: {
    default: {
      document: { run: { font: 'Calibri', size: 21, language: { value: 'es-ES' } },
                  paragraph: { spacing: { after: 120, line: 264, lineRule: 'auto' }, alignment: AlignmentType.JUSTIFIED } },
      title: hs(50, NAVY, 0, 60),
      heading1: hs(30, NAVY, 320, 150), heading2: hs(24, BLUE, 240, 110),
      heading3: hs(21, BLUE, 180, 90), heading4: hs(20, GREY, 150, 80),
    },
    paragraphStyles: [
      { id: 'Titulo', name: 'Titulo', basedOn: 'Normal', run: { size: 50, bold: true, color: NAVY },
        paragraph: { spacing: { after: 60 }, alignment: AlignmentType.LEFT } },
      { id: 'Subtitulo', name: 'Subtitulo', basedOn: 'Normal', run: { size: 26, color: BLUE },
        paragraph: { spacing: { after: 220 }, alignment: AlignmentType.LEFT } },
      { id: 'Autor', name: 'Autor', basedOn: 'Normal', run: { size: 19, color: '444444' },
        paragraph: { spacing: { after: 0 }, alignment: AlignmentType.LEFT } },
      { id: 'TocTitle', name: 'TocTitle', basedOn: 'Normal', run: { size: 28, bold: true, color: NAVY },
        paragraph: { spacing: { after: 120 }, alignment: AlignmentType.LEFT } },
      { id: 'TOC1', name: 'toc 1', basedOn: 'Normal', next: 'Normal',
        paragraph: { tabStops: [{ type: 'right', position: W, leader: 'dot' }],
                     spacing: { after: 50 }, alignment: AlignmentType.LEFT } },
      { id: 'Code', name: 'Code', basedOn: 'Normal',
        run: { font: 'Consolas', size: 16, noProof: true },
        paragraph: { spacing: { after: 0, line: 224, lineRule: 'auto' }, indent: { left: 200 },
                     alignment: AlignmentType.LEFT, shading: { fill: 'EEF1F4', type: ShadingType.CLEAR } } },
      { id: 'Cell', name: 'Cell', basedOn: 'Normal', run: { size: 18 },
        paragraph: { spacing: { after: 0, line: 240, lineRule: 'auto' }, alignment: AlignmentType.LEFT } },
      { id: 'Hueco', name: 'Hueco', basedOn: 'Normal', run: { size: 8 }, paragraph: { spacing: { after: 60 } } },
      { id: 'Nota', name: 'Nota', basedOn: 'Normal', run: { size: 21 },
        paragraph: { keepLines: true, indent: { left: 200 }, spacing: { before: 120, after: 160 } } },
      { id: 'Caption', name: 'caption', basedOn: 'Normal', next: 'Normal',
        run: { size: 17, italics: true, color: GREY },
        paragraph: { alignment: AlignmentType.CENTER, spacing: { after: 160 } } },
    ],
  },
  numbering: {
    config: [
      { reference: 'vinetas', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•',
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 560, hanging: 280 }, spacing: { after: 60 } } } }] },
      { reference: 'numeros', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.',
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 560, hanging: 280 }, spacing: { after: 60 } } } }] },
    ]
  },
  sections: [{
    properties: { titlePage: true,
      page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    headers: {
      default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
        children: [new TextRun({ text: `${fm.title} · UMH`, size: 16, color: GREY })] })] }),
      first: new Header({ children: [new Paragraph({})] })
    },
    footers: {
      default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
        children: [new TextRun({ children: ['Rafael Puerto · Generado con IA · Revisado por el autor · Página ',
          PageNumber.CURRENT], size: 16, color: GREY })] })] }),
      first: new Footer({ children: [new Paragraph({})] })
    },
    children,
  }],
});

Packer.toBuffer(doc).then(b => { fs.writeFileSync(OUT, b); console.log('ok', OUT, b.length); });
