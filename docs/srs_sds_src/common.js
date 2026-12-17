const fs = require('fs');
const D = require('docx');
const { Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  ImageRun, PageBreak, TableOfContents, Footer, PageNumber, LevelFormat } = D;

const HEAD = 'Times New Roman', BODY = 'Cambria', NAVY = '1F3864', GREY = '595959';
const W = 9360; // text width in DXA (US Letter, 1" margins)

const p = (text, o = {}) => new Paragraph({ spacing: { after: 120, line: 276 }, alignment: o.align || AlignmentType.JUSTIFIED,
  children: runs(text, o), ...(o.keepNext ? { keepNext: true } : {}) });
// **bold** inline markup
function runs(text, o = {}) {
  if (Array.isArray(text)) return text;
  return String(text).split(/(\*\*[^*]+\*\*)/).filter(Boolean).map(s => s.startsWith('**')
    ? new TextRun({ text: s.slice(2, -2), bold: true, size: o.size, color: o.color, italics: o.italics })
    : new TextRun({ text: s, size: o.size, color: o.color, italics: o.italics }));
}
const h1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const h2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const h3 = t => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const bullets = items => items.map(t => new Paragraph({ numbering: { reference: 'bul', level: 0 }, spacing: { after: 60, line: 264 }, children: runs(t) }));
const numbered = (items, ref = 'num') => items.map(t => new Paragraph({ numbering: { reference: ref, level: 0 }, spacing: { after: 60, line: 264 }, children: runs(t) }));
const brk = () => new Paragraph({ children: [new PageBreak()] });

const border = { style: BorderStyle.SINGLE, size: 4, color: 'A6A6A6' };
const borders = { top: border, bottom: border, left: border, right: border };
function table(header, rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  const mk = (r, hdr) => new TableRow({ tableHeader: hdr, cantSplit: true, children: r.map((t, i) => {
    return new TableCell({ borders, width: { size: widths[i], type: WidthType.DXA },
      shading: hdr ? { fill: 'D9E2F3', type: ShadingType.CLEAR, color: 'auto' } : undefined, margins: { top: 60, bottom: 60, left: 100, right: 100 },
      children: String(t).split('\n').map(line => new Paragraph({ spacing: { after: 0, line: 252 }, children: hdr
        ? [new TextRun({ text: line, bold: true, size: 19 })] : runs(line, { size: 19 }) })) }); }) });
  return [new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [mk(header, true), ...rows.map(r => mk(r, false))] }),
    new Paragraph({ spacing: { after: 120 }, children: [] })];
}
let SEQ = false; const useSeq = v => { SEQ = v; };
function captionRuns(label, text) {
  if (!SEQ) return [new TextRun({ text, italics: true, size: 19, color: GREY })];
  const m = text.match(/^(Figure|Table) \d+: (.*)$/); const body = m ? m[2] : text;
  return [new TextRun({ text: label + ' ', italics: true, size: 19, color: GREY }), new TextRun({ children: [new D.SequentialIdentifier(label)], italics: true, size: 19, color: GREY }),
    new TextRun({ text: ': ' + body, italics: true, size: 19, color: GREY })];
}
const tcap = text => new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 80 }, children: captionRuns('Table', text) });
function image(file, widthIn, caption) {
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20); // PNG header
  const px = widthIn * 96;
  return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
    children: [new ImageRun({ type: 'png', data: buf, transformation: { width: px, height: px * h / w }, altText: { title: caption, description: caption, name: caption } })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, children: captionRuns('Figure', caption) })];
}
function cover(docTitle, version, date) {
  const c = (t, size, o = {}) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: o.after ?? 120 },
    children: [new TextRun({ text: t, size, color: o.color || NAVY, bold: o.bold, font: o.font || HEAD })] });
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600, after: 200 }, children: [new ImageRun({ type: 'png', data: fs.readFileSync(__dirname + '/nust_logo.png'),
      transformation: { width: 130, height: 130 }, altText: { title: 'NUST logo', description: 'NUST logo', name: 'logo' } })] }),
    c('National University of Sciences & Technology (NUST)', 24, { after: 0 }),
    c('School of Electrical Engineering and Computer Science (SEECS)', 24, { after: 0 }),
    c('Department of Computing', 24, { after: 600 }),
    c('Final Year Project', 32, { after: 360 }),
    c(docTitle, 40, { bold: true, after: 300 }),
    c('For', 28, { after: 240 }),
    c('3D-Grounded Visual Compliance Assessment', 32, { after: 0 }),
    c('for Commercial and Residential Spaces', 32, { after: 400 }),
    c(`Version ${version}`, 28, { after: 400 }),
    c('Jarrar Haider Nemati (467291)', 24, { after: 0 }),
    c('Abdul Rafay (457174)', 24, { after: 0 }),
    c('Muhammad Nauman Hashir (460829)', 24, { after: 300 }),
    c('Advisor: Dr. Bilal Ali', 24, { after: 0 }),
    c('Co-Advisor: Dr. Daud Abdullah Asif', 24, { after: 300 }),
    c(date, 24, { after: 0 }),
    brk(),
  ];
}
function toc() {
  return [new Paragraph({ spacing: { after: 200 }, children: [new TextRun({ text: 'Table of Contents', bold: true, size: 36, font: HEAD })] }),
    new TableOfContents('Table of Contents', { hyperlink: true, headingStyleRange: '1-2' })];
}
function doc(children, opts = {}) {
  return new D.Document({
    creator: 'FYP Team', title: 'FYP document',
    styles: {
      default: { document: { run: { font: BODY, size: 22 } } },
      paragraphStyles: [
        { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true,
          run: { font: HEAD, size: 32, bold: true, color: '000000' }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
        { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true,
          run: { font: HEAD, size: 26, bold: true, color: '000000' }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
        { id: 'Heading3', name: 'Heading 3', basedOn: 'Normal', next: 'Normal', quickFormat: true,
          run: { font: HEAD, size: 23, bold: true, underline: {}, color: '000000' }, paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 } },
      ],
    },
    numbering: { config: [
      { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
      { reference: 'num', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
      { reference: 'num2', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
      { reference: 'num3', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
      ...[1,2,3,4,5,6,7,8,9].map(i => ({ reference: 'c' + i, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] })),
    ] },
    sections: [{
      properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } }, titlePage: true },
      ...(opts.header ? { headers: { default: new D.Header({ children: [new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: 'A6A6A6', space: 4 } }, tabStops: [{ type: D.TabStopType.RIGHT, position: 9360 }],
        children: [new TextRun({ text: opts.header, size: 18, color: GREY }), new TextRun({ text: '\tPage ', size: 18, color: GREY }), new TextRun({ children: [PageNumber.CURRENT], size: 18, color: GREY })] })] }), first: new D.Header({ children: [] }) } } : {}),
      footers: opts.header ? { default: new Footer({ children: [] }), first: new Footer({ children: [] }) } : { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, color: GREY })] })] }),
        first: new Footer({ children: [] }) },
      children,
    }],
  });
}
async function save(d, file) { fs.writeFileSync(file, await D.Packer.toBuffer(d)); console.log('wrote', file); }
module.exports = { useSeq, tcap, D, p, h1, h2, h3, bullets, numbered, brk, table, image, cover, toc, doc, save, W, runs };
