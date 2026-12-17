// Builds FYP_Final_Defense.pptx. Run: node docs/build_defense_deck.js <output.pptx>
// Numbers come from docs/deck_numbers.json (filled from outputs/ by the results scripts).
const path = require('path');
const fs = require('fs');
const pptxgen = require(process.env.PPTXGEN || 'pptxgenjs');
const { applyTheme } = require(process.env.APPLY_THEME);

const ROOT = path.resolve(__dirname, '..');
const FIG = (f) => path.join(ROOT, 'docs/figures', f);
const N = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs/deck_numbers.json'), 'utf8'));
const OUT = process.argv[2] || path.join(ROOT, 'FYP_Final_Defense.pptx');

const THEME = {
  name: 'FYP Teal', headFontFace: 'Calibri', bodyFontFace: 'Calibri',
  colors: { dk1: '1B2B34', lt1: 'FFFFFF', dk2: '0B2A3F', lt2: 'F3F7F8',
    accent1: '0E8C8C', accent2: '5ED3C7', accent3: 'F99D26', accent4: '3E5C76',
    accent5: 'C0392B', accent6: '5B6B73', hlink: '0E8C8C', folHlink: '3E5C76' },
};
const HEX = { navy: '0B2A3F', ink: '1B2B34', teal: '0E8C8C', mint: '5ED3C7', line: 'D0DADD',
  soft: 'F3F7F8', tint: 'E6F3F2', muted: '5B6B73', amber: 'F99D26', red: 'C0392B' };

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = '3D-Grounded Visual Compliance Assessment — FYDP Mid Defense';
const C = pres.SchemeColor;
const W = 13.333;

pres.defineSlideMaster({
  title: 'DARK', background: { color: HEX.navy },
  objects: [{ placeholder: { options: { name: 'title', type: 'title', x: 0.75, y: 2.0, w: 11.8, h: 1.6,
    fontSize: 40, bold: true, color: 'FFFFFF', valign: 'top', align: 'left' }, text: '' } }],
  slideNumber: { x: 12.4, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: HEX.mint },
});
pres.defineSlideMaster({
  title: 'CONTENT', background: { color: 'FFFFFF' },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.35, w: 12.1, h: 0.8,
      fontSize: 32, bold: true, color: HEX.navy, valign: 'middle', align: 'left', margin: 0 }, text: '' } },
    { placeholder: { options: { name: 'takeaway', type: 'body', x: 0.6, y: 6.75, w: 11.6, h: 0.45,
      fontSize: 14, italic: true, color: HEX.teal, margin: 0, valign: 'middle' }, text: '' } },
  ],
  slideNumber: { x: 12.4, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: HEX.muted },
});

let section = '';
function slide(master, sec) {
  if (sec && sec !== section) { pres.addSection({ title: sec }); section = sec; }
  return pres.addSlide({ masterName: master, sectionTitle: section });
}
function text(s, t, o) { s.addText(t, Object.assign({ isTextBox: true, fontSize: 16, color: HEX.ink, margin: 0, valign: 'top' }, o)); }
function card(s, x, y, w, h, fill, name) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || HEX.soft },
    line: { color: HEX.line, width: 0.75 }, objectName: name });
}
function stat(s, x, y, w, big, small, color) {
  text(s, big, { x, y, w, h: 0.9, fontSize: 44, bold: true, color: color || HEX.teal });
  text(s, small, { x, y: y + 0.9, w, h: 0.7, fontSize: 14, color: HEX.muted });
}
function table(s, rows, o) {
  const head = rows[0].map((c) => ({ text: c, options: { bold: true, color: 'FFFFFF', fill: { color: HEX.navy } } }));
  const body = rows.slice(1).map((r, i) => r.map((c) => (typeof c === 'object' ? c : {
    text: String(c), options: { fill: { color: i % 2 ? 'FFFFFF' : HEX.soft } } })));
  s.addTable([head, ...body], Object.assign({ fontSize: 13, color: HEX.ink, fontFace: 'Calibri',
    border: { type: 'solid', color: HEX.line, pt: 0.75 }, margin: 0.06, valign: 'middle' }, o));
}
const hl = (t, color) => ({ text: t, options: { bold: true, color: color || HEX.teal, fill: { color: HEX.tint } } });

// 1 ── Title
let s = slide('DARK', 'Introduction');
text(s, 'FYDP MID DEFENSE  ·  18 DECEMBER 2026', { x: 0.75, y: 0.7, w: 11, h: 0.4, fontSize: 14, bold: true, color: HEX.mint });
s.addText('3D-Grounded Visual Compliance Assessment for Commercial and Residential Spaces', { placeholder: 'title' });
text(s, 'From an ordinary phone video to a checkable PASS / FAIL / NOT ASSESSABLE report', {
  x: 0.75, y: 3.65, w: 11.5, h: 0.5, fontSize: 20, italic: true, color: 'D6E4EA' });
text(s, [
  { text: 'Jarrar Haider Nemati (467291)  ·  Abdul Rafay (457174)  ·  Muhammad Nauman Hashir (460829)', options: { breakLine: true } },
  { text: 'Advisor: Dr. Bilal Ali  ·  Co-Advisor: Dr. Daud Abdullah Asif  ·  BESE-14-B  ·  NUST SEECS' },
], { x: 0.75, y: 5.3, w: 11.5, h: 0.9, fontSize: 16, color: 'FFFFFF', paraSpaceAfter: 6 });

// 2 ── Problem and objectives
s = slide('CONTENT');
s.addText('Problem and objectives', { placeholder: 'title' });
card(s, 0.6, 1.3, 12.1, 1.05, HEX.tint, 'problem');
text(s, [
  { text: 'Problem: ', options: { bold: true, color: HEX.navy } },
  { text: 'a phone video shows a room but gives no measurements, no object locations and no verdicts. A VLM can describe it, but it guesses sizes. Can ordinary phone video support repeatable, evidence-backed compliance checks?' },
], { x: 0.85, y: 1.42, w: 11.6, h: 0.85, fontSize: 15, valign: 'middle' });
table(s, [
  ['Objective (proposal module)', 'Status', 'Evidence'],
  ['1  Capture and 3D reconstruction', hl('Done'), 'VGGT-Ω on the laptop, 9 runs, best 0.54% multi-view error'],
  ['2  Recognition and 3D grounding', hl('Done'), 'Grounding DINO + SAM objects placed in 3D; merging needs work'],
  ['3  Calibration and geometry', hl('Done'), '2.7 cm mean error vs tape; one-click scale in the app'],
  ['4  Visual condition (VLM)', hl('Done'), 'Qwen2.5-VL with 5-view agreement; house photo test pending'],
  ['5  Rule engine and report', hl('Done'), '19 rules citing ADA / HUD NSPIRE / CDA; HTML + JSON report'],
  ['6  Evaluation', hl('In progress', HEX.amber), 'One taped door + baseline; more rooms in FYDP-II'],
], { x: 0.6, y: 2.65, w: 12.1, colW: [4.0, 1.6, 6.5], rowH: 0.56, fontSize: 15 });
s.addText('All six modules exist and run end to end; evaluation at scale is the remaining work.', { placeholder: 'takeaway' });

// 3 ── Architecture
s = slide('CONTENT');
s.addText('System architecture', { placeholder: 'title' });
s.addImage({ path: FIG('system_arch_notitle.png'), x: 0.6, y: 1.35, w: 9.1, h: 9.1 * 920 / 1800, altText: 'Layered architecture: Streamlit app on top, six-stage processing pipeline, VLM and rule engine, file-based evidence store' });
[['Geometry measures', 'Every pixel gets a 3D position, so doors and heights come out in metres.'],
 ['Recognition names', 'Outlines say which points are the door, wall or floor.'],
 ['The VLM describes', 'Yes / no on defects, with the frames as evidence. It never measures.'],
 ['Rules decide', 'Close to a limit or views disagree → NOT ASSESSABLE.']]
  .forEach(([a, b], i) => {
    const y = 1.25 + i * 1.28;
    card(s, 9.95, y, 2.75, 1.15, i % 2 ? 'FFFFFF' : HEX.soft, `role${i + 1}`);
    text(s, a, { x: 10.1, y: y + 0.1, w: 2.5, h: 0.35, fontSize: 14, bold: true, color: HEX.navy });
    text(s, b, { x: 10.1, y: y + 0.45, w: 2.5, h: 0.65, fontSize: 11 });
  });
s.addText('A pipeline of independent stages joined by files: each can be re-run, tested or replaced alone.', { placeholder: 'takeaway' });

// 3 ── Since the proposal
s = slide('CONTENT');
s.addText('What changed since the proposal', { placeholder: 'title' });
table(s, [
  ['Proposal (October)', 'Now', 'Why'],
  ['VGGT-Ω on a paid Modal GPU', hl('VGGT-Ω runs free on a MacBook Air M4 (≈2 min / 36 frames)'), 'No card needed; full control of the pipeline'],
  ['Long video split into windows', hl('One window of 36 sharp frames'), 'Windows drifted to different scales and ghosted'],
  ['Qwen3-VL on a server', hl('Qwen2.5-VL-7B locally via Ollama'), 'Free, private; same OpenAI-style interface'],
  ['2–3 illustrative demo rules', hl('Standards rule pack: ADA 2010, HUD NSPIRE, CDA'), 'Every verdict cites a clause, limit and severity'],
  ['Measurement accuracy unknown', hl('2.7 cm mean error vs tape (door)'), 'Leave-one-out test on taped dimensions'],
  ['One classroom', hl(`${N.spaces} spaces: classroom + ${N.house_spaces} rooms of a house`), 'Residential and commercial, as in the title'],
], { x: 0.6, y: 1.4, w: 12.1, colW: [3.6, 4.9, 3.6], rowH: 0.62 });
s.addText('The plan held; the parts that did not work were replaced with measured reasons.', { placeholder: 'takeaway' });

// 4b ── Working MVS
s = slide('CONTENT');
s.addText('Minimum viable solution: video in, report out', { placeholder: 'title' });
[['app_process_crop.png', '1  Upload the walkthrough', 'Frames → 3D → objects in one step (5.5 min on the laptop)'],
 ['app_measure_crop.png', '2  Type one known size', 'Door height 210 cm → every measurement in metres'],
 ['app_assess_crop.png', '3  Read the report', 'Verdict, cited clause and evidence frames for each rule']]
  .forEach(([f, h, b], i) => {
    const x = 0.6 + i * 4.1;
    s.addImage({ path: FIG(f), x, y: 1.35, w: 3.9, h: 3.9 * 690 / 1010, altText: h });
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.35, w: 3.9, h: 3.9 * 690 / 1010, fill: { type: 'none' }, line: { color: HEX.line, width: 0.75 }, objectName: `frame${i + 1}` });
    text(s, h, { x, y: 4.2, w: 3.9, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
    text(s, b, { x, y: 4.6, w: 3.9, h: 0.7, fontSize: 14 });
  });
card(s, 0.6, 5.5, 12.1, 0.95, HEX.tint, 'mvsresult');
text(s, [
  { text: 'Tested end to end: ', options: { bold: true, color: HEX.navy } },
  { text: 'drawing-room video → 3D model (0.54% error) → door measured 0.965 × 2.10 m → standards report. Live demo follows.' },
], { x: 0.85, y: 5.6, w: 11.6, h: 0.75, fontSize: 15, valign: 'middle' });
s.addText('A non-technical user goes from a phone video to a cited report in five clicks.', { placeholder: 'takeaway' });

// 4 ── Data
s = slide('CONTENT', 'Results');
s.addText('Test data we collected', { placeholder: 'title' });
table(s, N.data_rows, { x: 0.6, y: 1.4, w: 12.1, colW: [2.6, 3.4, 2.6, 3.5], rowH: 0.55 });
s.addText('Two kinds of space, real defects, and tape measurements where we have them.', { placeholder: 'takeaway' });

// 5 ── 3D quality
s = slide('CONTENT');
s.addText('3D reconstruction quality', { placeholder: 'title' });
s.addImage({ path: FIG('bedroom_3d.png'), x: 0.6, y: 1.35, w: 4.6, h: 4.6 * N.bedroom_img_ratio, altText: 'Bedroom point cloud from above: bed, sofa, side tables and TV unit are visible' });
text(s, 'Bedroom, 36 frames, VGGT-Ω, seen from above', { x: 0.6, y: 1.4 + 4.6 * N.bedroom_img_ratio, w: 4.6, h: 0.3, fontSize: 11, color: HEX.muted });
text(s, 'Multi-view depth error, median (lower is better)', { x: 5.6, y: 1.35, w: 7.1, h: 0.4, fontSize: 16, bold: true, color: HEX.navy });
const qmax = Math.max(...N.quality.map((q) => q[1]));
const rowH = Math.min(0.62, 4.0 / N.quality.length);
N.quality.forEach(([label, v], i) => {
  const y = 1.95 + i * rowH, old = label.startsWith('VGGT-1B');
  text(s, label, { x: 5.6, y, w: 3.1, h: rowH * 0.8, fontSize: 13, valign: 'middle' });
  const bwid = 3.2 * v / qmax;
  s.addShape(pres.shapes.RECTANGLE, { x: 8.8, y: y + rowH * 0.12, w: bwid, h: rowH * 0.56,
    fill: { color: old ? '9AA9B0' : HEX.teal }, line: { color: old ? '9AA9B0' : HEX.teal }, objectName: `bar${i + 1}` });
  text(s, `${v.toFixed(2)}%`, { x: 8.9 + bwid, y, w: 0.9, h: rowH * 0.8, fontSize: 13, bold: true, valign: 'middle' });
});
text(s, 'Each frame’s 3D points are projected into the other frames and compared with their depth. Grey = original VGGT, teal = VGGT-Ω.',
  { x: 5.6, y: 5.95, w: 7.1, h: 0.6, fontSize: 12, color: HEX.muted });
s.addText(N.quality_takeaway, { placeholder: 'takeaway' });

// 6 ── Measurement accuracy
s = slide('CONTENT');
s.addText('Measurement accuracy against a tape measure', { placeholder: 'title' });
s.addImage({ path: FIG('door_tape_clicks.png'), x: 0.6, y: 1.35, w: 3.6, h: 3.6 * 710 / 480, altText: 'Classroom door with clicked width (red) and height (yellow) lines' });
const sx = 4.7;
text(s, 'VGGT-Ω vs original VGGT, same clicked pixels, 12 leave-one-out estimates', { x: sx, y: 1.35, w: 8, h: 0.4, fontSize: 16, bold: true, color: HEX.navy });
[['2.7 cm', 'mean error with VGGT-Ω\n(7.5 cm with VGGT)'], ['100%', 'of estimates within 5%\n(67% with VGGT)'], ['1.0%', 'scale spread between views\n(2.7% with VGGT)']]
  .forEach(([b, t], i) => stat(s, sx + i * 2.75, 1.95, 2.6, b, t));
table(s, [
  ['Protocol (door: tape 1.75 m wide, 2.10 m high)', 'Result'],
  ['Width sets the scale → predict height', '2.066 m (−3.4 cm, 1.6%)'],
  ['Height sets the scale → predict width', '1.779 m (+2.9 cm, 1.7%)'],
  ['Every taped length predicts the others (VGGT-Ω)', 'MAE 2.74 cm · median 1.37% · max 5.7 cm'],
], { x: sx, y: 3.85, w: 8.0, colW: [4.6, 3.4], rowH: 0.5 });
s.addText('One known length turns the 3D model into a ruler accurate to a few centimetres.', { placeholder: 'takeaway' });

// 7 ── Automatic door
s = slide('CONTENT');
s.addText('Automatic door sizing, and an honest limit', { placeholder: 'title' });
s.addImage({ path: FIG('door_auto_outline.png'), x: 0.6, y: 1.35, w: 4.0, h: 4.0, altText: 'Automatic door outline traced around the outer black frame' });
text(s, 'Automatic outline (green) follows the black jamb, not the leaves', { x: 0.6, y: 5.4, w: 4.0, h: 0.5, fontSize: 11, color: HEX.muted });
card(s, 5.0, 1.35, 7.7, 2.1, HEX.soft, 'howcard');
text(s, 'How it works (no clicks)', { x: 5.25, y: 1.5, w: 7.2, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
text(s, [
  { text: 'Fit a plane to the door’s 3D points; cast the four traced edges onto it', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Reject a view if edges are not straight, parallel, square or flat', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Median over views: 1.94 m × 2.13 m (tape: 1.75 × 2.10 m leaves)', options: { bullet: { indent: 14 } } },
], { x: 5.25, y: 1.95, w: 7.2, h: 1.4, fontSize: 15, paraSpaceAfter: 4 });
card(s, 5.0, 3.65, 7.7, 2.55, HEX.tint, 'fixcard');
text(s, 'Black jamb + black leaves → the outline is an upper bound', { x: 5.25, y: 3.8, w: 7.2, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
text(s, [
  { text: 'PASS only if the door passes even with the widest jamb removed', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'FAIL if even the oversized outline is too small', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'This door: 0.79–0.91 m per leaf vs ADA 0.815 m → NOT ASSESSABLE', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Tape agrees: the leaf gives 0.815 m, exactly on the limit', options: { bullet: { indent: 14 } } },
], { x: 5.25, y: 4.25, w: 7.2, h: 1.9, fontSize: 15, paraSpaceAfter: 4 });
s.addText('When the evidence cannot separate pass from fail, the system says so.', { placeholder: 'takeaway' });

// 8 ── Objects
s = slide('CONTENT');
s.addText('Finding objects and placing them in 3D', { placeholder: 'title' });
s.addImage({ path: FIG('bedroom_detections.jpg'), x: 0.6, y: 1.35, w: 2.85, h: 2.85 * 1280 / 720, altText: 'Bedroom frame with TV, lamp, table and switch board outlined' });
table(s, N.object_rows, { x: 3.9, y: 1.35, w: 5.2, colW: [2.0, 1.6, 1.6], rowH: 0.42 });
card(s, 9.45, 1.35, 3.25, 4.9, HEX.soft, 'objnote');
text(s, 'What works', { x: 9.65, y: 1.5, w: 2.9, h: 0.4, fontSize: 16, bold: true, color: HEX.navy });
text(s, 'Large furniture, doors, TV and walls are found and outlined in most frames, then lifted onto the 3D points.',
  { x: 9.65, y: 1.9, w: 2.9, h: 1.6, fontSize: 13 });
text(s, 'What does not yet', { x: 9.65, y: 3.55, w: 2.9, h: 0.4, fontSize: 16, bold: true, color: HEX.red });
text(s, 'One object seen from many angles can become several instances, and some labels are wrong (ceiling fans in a bedroom without one).',
  { x: 9.65, y: 3.95, w: 2.9, h: 2.2, fontSize: 13 });
s.addText('Detection is good enough to select evidence; counting needs better merging.', { placeholder: 'takeaway' });

// 9 ── Parameters
s = slide('CONTENT', 'Assessment');
s.addText('Inspection parameters and where the limits come from', { placeholder: 'title' });
table(s, [
  ['Parameter', 'Faulty if', 'Standard', 'Severity'],
  ['Door clear width', '< 815 mm (one leaf of a pair)', 'ADA 2010 · 404.2.3', '—'],
  ['Door / passage height', '< 2030 mm', 'ADA 2010 · 307.4', '—'],
  ['Door handle height', 'outside 865–1220 mm', 'ADA 2010 · 404.2.7', '—'],
  ['Walking route width', '< 915 mm', 'ADA 2010 · 403.5.1', '—'],
  ['Habitable room height / area', '< 2.59 m / < 9.29 m²', 'CDA Islamabad (to verify)', '—'],
  ['Exposed wiring', 'bare conductor, missing cover', 'HUD NSPIRE · Electrical', 'Life-threatening'],
  ['Trip hazard', 'step ≥ 19 mm or gap ≥ 51 mm', 'HUD NSPIRE · Trip hazard', 'Moderate'],
  ['Wall hole', '> 51 mm across', 'HUD NSPIRE · Wall, interior', 'Moderate'],
  ['Damp, ceiling, door damage', 'stains, mould, broken parts', 'HUD NSPIRE (to verify)', 'Moderate'],
  ['Exit blocked / exit sign', 'objects in path / sign missing', 'NFPA 101 / local fire code', '—'],
], { x: 0.6, y: 1.3, w: 12.1, colW: [3.0, 3.4, 3.4, 2.3], rowH: 0.45, fontSize: 13 });
s.addText('Every rule carries its standard, clause and limit; secondary-source limits are marked “to verify”.', { placeholder: 'takeaway' });

// 10 ── Decision logic
s = slide('CONTENT');
s.addText('How a verdict is decided', { placeholder: 'title' });
[['PASS', HEX.teal, 'Clearly meets the limit, or ≥ 75% of the views agree there is no defect.'],
 ['FAIL', HEX.red, 'Clearly breaks the limit, or ≥ 75% of the views show the defect. Rated 2 (repair) or 3 (serious, urgent).'],
 ['NOT ASSESSABLE', HEX.amber, 'Within ±4% of a limit, object not found, or the views disagree. Goes to a human.']]
  .forEach(([h, col, b], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.4, 3.9, 2.4, 'FFFFFF', `verdict${i + 1}`);
    text(s, h, { x: x + 0.25, y: 1.6, w: 3.4, h: 0.55, fontSize: 24, bold: true, color: col });
    text(s, b, { x: x + 0.25, y: 2.25, w: 3.4, h: 1.5, fontSize: 15 });
  });
card(s, 0.6, 4.1, 12.1, 2.3, HEX.soft, 'whycard');
text(s, 'Why these thresholds', { x: 0.85, y: 4.25, w: 11.6, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
text(s, [
  { text: '±4% band: our measured error is 1–4%, so a value closer to the limit than that cannot be called either way', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: '75% agreement over 5 views: one hallucinated answer cannot become a verdict', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Missing evidence is never a PASS; rules for the wrong space type (CDA in a classroom) are “not applicable”', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Condition ratings follow the RICS home-survey style: 1 no repair · 2 repair · 3 serious or urgent', options: { bullet: { indent: 14 } } },
], { x: 0.85, y: 4.7, w: 11.6, h: 1.65, fontSize: 15, paraSpaceAfter: 3 });
s.addText('The system is allowed to say “I can’t tell” — the cost of a false PASS is higher.', { placeholder: 'takeaway' });

// 11 ── VLM defects
s = slide('CONTENT');
s.addText('Visual defects: what the VLM catches', { placeholder: 'title' });
s.addImage({ path: FIG('defect_damp_lounge.jpg'), x: 0.6, y: 1.35, w: 2.55, h: 3.4, sizing: { type: 'cover', w: 2.55, h: 3.4 }, altText: 'Damp stains on the lounge wall by the stairs' });
s.addImage({ path: FIG('defect_door_bedroom.jpg'), x: 3.3, y: 1.35, w: 2.55, h: 3.4, sizing: { type: 'cover', w: 2.55, h: 3.4 }, altText: 'Water-damaged finish at the bottom of the bedroom door' });
text(s, 'Real defects in our captures: damp stains (lounge), water-worn door finish (bedroom)', { x: 0.6, y: 4.82, w: 5.25, h: 0.5, fontSize: 11, color: HEX.muted });
table(s, N.vlm_rows, { x: 6.25, y: 1.35, w: 6.45, colW: [2.65, 1.25, 1.25, 1.3], rowH: 0.42, fontSize: 13 });
text(s, N.vlm_note, { x: 6.25, y: 5.15, w: 6.45, h: 1.3, fontSize: 13, color: HEX.muted });
s.addText(N.vlm_takeaway, { placeholder: 'takeaway' });

// 12 ── Baseline
s = slide('CONTENT');
s.addText('Does the 3D part matter? VLM alone vs our pipeline', { placeholder: 'title' });
card(s, 0.6, 1.4, 5.9, 3.0, HEX.soft, 'vlmonly');
text(s, 'VLM alone (Qwen2.5-VL), told the door is 1.75 m wide', { x: 0.85, y: 1.55, w: 5.4, h: 0.5, fontSize: 16, bold: true, color: HEX.navy });
stat(s, 0.85, 2.15, 5.4, '2.00 m', 'door height on every frame — error 10 cm (4.8%)', HEX.red);
text(s, '“A standard door is around 2 m”: it recalls a typical size; it does not measure.', { x: 0.85, y: 3.7, w: 5.4, h: 0.6, fontSize: 13, italic: true });
card(s, 6.8, 1.4, 5.9, 3.0, HEX.tint, 'ours');
text(s, 'Our pipeline: 3D + the same one reference length', { x: 7.05, y: 1.55, w: 5.4, h: 0.5, fontSize: 16, bold: true, color: HEX.navy });
stat(s, 7.05, 2.15, 5.4, '2.066 m', 'tape 2.10 m — error 3.4 cm (1.6%)', HEX.teal);
text(s, 'Measured from the reconstructed geometry, with the source frames as evidence.', { x: 7.05, y: 3.7, w: 5.4, h: 0.6, fontSize: 13, italic: true });
text(s, [
  { text: 'Against a 2.00 m rule the VLM’s guess sits exactly on the limit and cannot support a decision; the measurement can.', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'A door is the VLM’s best case (standard size). Non-standard objects are the planned harder test.', options: { bullet: { indent: 14 } } },
], { x: 0.6, y: 4.75, w: 12.1, h: 1.3, fontSize: 15, paraSpaceAfter: 4 });
s.addText('Language models describe; geometry measures. Compliance needs both.', { placeholder: 'takeaway' });

// 13 ── Example report
s = slide('CONTENT');
s.addText('Example output: assessment report', { placeholder: 'title' });
table(s, N.report_rows, { x: 0.6, y: 1.3, w: 8.0, colW: [3.6, 2.3, 2.1], rowH: 0.33, fontSize: 12, margin: 0.04 });
card(s, 8.95, 1.3, 3.75, 4.9, HEX.soft, 'reportsum');
text(s, N.report_title, { x: 9.15, y: 1.45, w: 3.4, h: 0.5, fontSize: 16, bold: true, color: HEX.navy });
N.report_summary.forEach(([n, l, col], i) => stat(s, 9.15, 2.0 + i * 1.35, 3.4, String(n), l, col === 'red' ? HEX.red : col === 'amber' ? HEX.amber : HEX.teal));
s.addText('Each finding links to its clause, the measured value and the frames it came from.', { placeholder: 'takeaway' });

// 13b ── Testing and verification
s = slide('CONTENT');
s.addText('Testing and verification', { placeholder: 'title' });
card(s, 0.6, 1.35, 3.7, 4.9, HEX.soft, 'unittests');
stat(s, 0.85, 1.55, 3.3, '62 / 62', 'automated unit and integration tests pass', HEX.teal);
text(s, [
  { text: '12 test files: one per module', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Rules: bounds, ±4% band, space filter, 75% agreement', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Geometry: calibration, doors, leave-one-out', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Browser tests for the measuring page', options: { bullet: { indent: 14 } } },
], { x: 0.85, y: 3.25, w: 3.3, h: 2.9, fontSize: 14, paraSpaceAfter: 6 });
table(s, [
  ['Verification test', 'Result'],
  ['3D quality, 9 reconstructions', 'best 0.54%; VGGT 1.27% → VGGT-Ω 0.79%'],
  ['Measurement vs tape (12 estimates)', hl('2.7 cm mean error, all within 5%')],
  ['VLM checks, classroom door', '2 of 2 decided answers correct; 1 abstained'],
  ['Baseline: VLM alone vs pipeline', '4.8% vs 1.6% error on door height'],
  ['Standards check, borderline door', 'NOT ASSESSABLE, consistent with tape'],
  ['End to end in the app', '5.5 min, video to labelled 3D run'],
], { x: 4.6, y: 1.35, w: 8.1, colW: [3.7, 4.4], rowH: 0.62 });
s.addText('Each module is unit tested, and the whole pipeline is checked against tape and a baseline.', { placeholder: 'takeaway' });

// 14 ── Limitations
s = slide('CONTENT', 'Conclusion');
s.addText('Limitations we found', { placeholder: 'title' });
[['Scale needs one known size', 'The user must type one real size (e.g. door height); without it, size rules stay NOT ASSESSABLE.'],
 ['Same-colour frames', 'Black jamb + black door: the automatic outline gives only an upper bound.'],
 ['Duplicate objects', 'Views of one object are not always merged; counts are inflated.'],
 ['VLM sees the whole photo', 'Small cracks or thin wires can be missed; it judges size by eye, not in mm.'],
 ['Capture matters', 'Same room, two videos: 1.2% vs 4.3% error. Blur and fast turns matter more than the model.'],
 ['Small test set', 'One taped door and a handful of real defects; general accuracy claims need more rooms.']]
  .forEach(([h, b], i) => {
    const x = 0.6 + (i % 2) * 6.15, y = 1.35 + Math.floor(i / 2) * 1.75;
    card(s, x, y, 5.95, 1.55, i % 2 ? 'FFFFFF' : HEX.soft, `lim${i + 1}`);
    text(s, h, { x: x + 0.25, y: y + 0.15, w: 5.5, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
    text(s, b, { x: x + 0.25, y: y + 0.58, w: 5.5, h: 0.9, fontSize: 14 });
  });
s.addText('Decision support for a human reviewer, not a licensed inspection.', { placeholder: 'takeaway' });

// 15 ── Next steps
s = slide('CONTENT');
s.addText('Next steps (FYDP-II)', { placeholder: 'title' });
[['1', 'More ground truth', '5–6 rooms with 4–5 tape measurements each; staged faults (blocked exit, covered sign, cable across the floor).'],
 ['2', 'Room area and full height', 'Room height is now a lower bound from the floor plane; add the ceiling and walls for exact height and area.'],
 ['3', 'Zoomed defect checks', 'Crop each wall / door using its SAM outline before asking the VLM, so small defects are visible.'],
 ['4', 'Better object merging', 'Merge views of one object in 3D to fix inflated counts.'],
 ['5', 'Verify every limit', 'Check CDA and NSPIRE clauses against the official documents; mark each rule verified.']]
  .forEach(([n, h, b], i) => {
    const y = 1.35 + i * 1.02;
    s.addShape(pres.shapes.OVAL, { x: 0.6, y: y + 0.1, w: 0.6, h: 0.6, fill: { color: HEX.teal }, line: { color: HEX.teal }, objectName: `num${n}` });
    text(s, n, { x: 0.6, y: y + 0.1, w: 0.6, h: 0.6, fontSize: 18, bold: true, color: 'FFFFFF', align: 'center', valign: 'middle' });
    text(s, h, { x: 1.45, y: y + 0.05, w: 4.0, h: 0.7, fontSize: 17, bold: true, color: HEX.navy, valign: 'middle' });
    text(s, b, { x: 5.4, y: y + 0.05, w: 7.3, h: 0.7, fontSize: 14, valign: 'middle' });
  });
s.addText('The pipeline is complete end to end; FYDP-II is about evidence at scale.', { placeholder: 'takeaway' });

// 16 ── Questions
s = slide('DARK');
s.addText('Questions?', { placeholder: 'title' });
text(s, 'Live demo: upload → 3D map → set scale → assessment report', { x: 0.75, y: 3.65, w: 11.5, h: 0.5, fontSize: 20, italic: true, color: 'D6E4EA' });

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log('wrote', OUT);
})();
