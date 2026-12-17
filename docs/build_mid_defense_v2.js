// Builds the FYDP Mid Defense deck (v2, 17 Dec 2026): objectives, methodology, architecture, progress.
// Numbers come from docs/deck_numbers.json (filled from outputs/ by the results scripts).
const path = require('path');
const fs = require('fs');
const pptxgen = require(process.env.PPTXGEN || 'pptxgenjs');
const { applyTheme } = require(process.env.APPLY_THEME);

const ROOT = path.resolve(__dirname, '..');
const FIG = (f) => path.join(ROOT, 'docs/figures', f);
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
text(s, 'From an ordinary phone video or photos to a PASS / FAIL / NOT ASSESSABLE report you can check', {
  x: 0.75, y: 3.65, w: 11.5, h: 0.5, fontSize: 20, italic: true, color: 'D6E4EA' });
text(s, [
  { text: 'Jarrar Haider Nemati (467291)  ·  Abdul Rafay (457174)  ·  Muhammad Nauman Hashir (460829)', options: { breakLine: true } },
  { text: 'Supervisor: Dr. Bilal Ali  ·  Co-Supervisor: Dr. Daud Abdullah Asif  ·  BESE-14-B  ·  NUST SEECS' },
], { x: 0.75, y: 5.3, w: 11.5, h: 0.9, fontSize: 16, color: 'FFFFFF', paraSpaceAfter: 6 });

// 2 ── Problem and objectives
s = slide('CONTENT');
s.addText('Problem and objectives', { placeholder: 'title' });
card(s, 0.6, 1.3, 12.1, 1.05, HEX.tint, 'problem');
text(s, [
  { text: 'Problem: ', options: { bold: true, color: HEX.navy } },
  { text: 'checking a room against building rules needs someone on site with a tape and a checklist. A phone video shows the room but gives no sizes and no verdicts, and an AI chatbot only guesses sizes.' },
], { x: 0.85, y: 1.42, w: 11.6, h: 0.85, fontSize: 15, valign: 'middle' });
table(s, [
  ['Objective', 'Status', 'Where we are'],
  ['1  Build a 3D model from phone video or photos', hl('Done'), 'VGGT-Ω on a laptop, about 2 min; 0.3–4.3% error on 11 runs'],
  ['2  Find objects and place them in 3D', hl('Done'), 'Grounding DINO + MobileSAM; doors found automatically'],
  ['3  Measure in metres from one known size', hl('Done'), 'Doors and objects within 0.6–5 cm of a tape'],
  ['4  Spot visible defects with an AI model', hl('Done'), 'Qwen2.5-VL: 91% correct on 46 photos, all 3 damp stains found'],
  ['5  Check against standards, give a verdict', hl('Done'), '14 checks: Building Code of Pakistan 2016 + HUD NSPIRE'],
  ['6  Evaluate at scale', hl('In progress', HEX.amber), '4 rooms taped, 8 places tested; staged faults next in FYDP-II'],
], { x: 0.6, y: 2.65, w: 12.1, colW: [4.4, 1.5, 6.2], rowH: 0.56, fontSize: 15 });
s.addText('Every module runs end to end today. FYDP-II is about testing it on more places.', { placeholder: 'takeaway' });

// 3 ── Methodology: how it works
s = slide('CONTENT', 'Methodology');
s.addText('Methodology: from a phone to a verdict in 7 steps', { placeholder: 'title' });
[['1', 'Capture', 'Phone video (30–90 s) or a set of photos'],
 ['2', 'Pick frames', 'The 36 sharpest, spread over the video'],
 ['3', 'Build 3D', 'VGGT-Ω gives cameras, depth and a 3D point per pixel'],
 ['4', 'Find objects', 'Grounding DINO finds them, MobileSAM outlines them'],
 ['5', 'Measure', 'One real size (e.g. a door) turns the model into metres'],
 ['6', 'Check defects', 'Qwen2.5-VL answers yes/no on 5 frames; 4 must agree'],
 ['7', 'Decide', 'Rule engine: PASS, FAIL or NOT ASSESSABLE with the source']]
  .forEach(([n, h, b], i) => {
    const x = 0.6 + i * 1.74;
    card(s, x, 1.45, 1.6, 3.3, i % 2 ? 'FFFFFF' : HEX.soft, `step${n}`);
    s.addShape(pres.shapes.OVAL, { x: x + 0.5, y: 1.62, w: 0.6, h: 0.6, fill: { color: HEX.teal }, line: { color: HEX.teal }, objectName: `stepnum${n}` });
    text(s, n, { x: x + 0.5, y: 1.62, w: 0.6, h: 0.6, fontSize: 18, bold: true, color: 'FFFFFF', align: 'center', valign: 'middle' });
    text(s, h, { x: x + 0.1, y: 2.35, w: 1.4, h: 0.4, fontSize: 16, bold: true, color: HEX.navy, align: 'center' });
    text(s, b, { x: x + 0.1, y: 2.8, w: 1.4, h: 1.85, fontSize: 12.5, align: 'center' });
  });
card(s, 0.6, 5.0, 12.1, 1.45, HEX.tint, 'roles');
text(s, [
  { text: 'Who does what: ', options: { bold: true, color: HEX.navy } },
  { text: 'geometry produces every number, the detector says which points are which object, the AI model only describes what it sees, and fixed rules make the decision. We trained no new models; all run free and offline on our laptop.' },
], { x: 0.85, y: 5.1, w: 11.6, h: 1.25, fontSize: 15, valign: 'middle' });
s.addText('No stitching needed: the 3D model is built from all frames in one pass.', { placeholder: 'takeaway' });

// 4 ── Methodology: parameters
s = slide('CONTENT');
s.addText('What we check: 14 parameters and their sources', { placeholder: 'title' });
table(s, [
  ['Measured in 3D', 'Limit', 'Source'],
  ['Door clear width', '≥ 810 mm', 'BCP 2016 · 10.9.1.4.2'],
  ['Door height', '≥ 2030 mm', 'ADA 2010 · 307.4'],
  ['Headroom', '≥ 2285 mm', 'BCP 2016 · 10.5.1'],
  ['Escape route width', '≥ 915 mm', 'BCP 2016 · 10.10.5.3.1'],
  ['Stairs: width, riser, tread', '1.0 m, ≤ 190, ≥ 250 mm', 'BCP 2016 · 10.16'],
], { x: 0.6, y: 1.35, w: 5.9, colW: [2.4, 1.6, 1.9], rowH: 0.5, fontSize: 13 });
table(s, [
  ['Checked by the AI model', 'Source', 'Severity'],
  ['Exposed wiring', 'HUD NSPIRE', 'Life-threatening'],
  ['Exit or escape route blocked', 'BCP 2016 · 4.2.3.1.1', 'Life-threatening'],
  ['Damp, stains, mould', 'HUD NSPIRE', 'Moderate'],
  ['Wall holes or cracks', 'HUD NSPIRE', 'Moderate'],
  ['Ceiling damage', 'HUD NSPIRE', 'Moderate'],
  ['Trip hazards', 'HUD NSPIRE', 'Moderate'],
  ['Door damage', 'HUD NSPIRE', 'Low'],
  ['Exit sign, fire extinguisher', 'BCP 2016 · 10.15, 9.6', 'Commercial only'],
], { x: 6.8, y: 1.35, w: 5.9, colW: [2.5, 1.9, 1.5], rowH: 0.5, fontSize: 13 });
text(s, 'BCP 2016 = Building Code of Pakistan, Fire Safety Provisions. Pakistan has no national code for visible defects like damp or cracks, so for those we use HUD NSPIRE, the U.S. government\'s inspection standard. Rules for houses and other buildings are kept apart.',
  { x: 0.6, y: 4.6, w: 5.9, h: 1.9, fontSize: 13, color: HEX.muted });
s.addText('Pakistani code wherever it has a rule; an international standard where it does not.', { placeholder: 'takeaway' });

// 5 ── Methodology: decision logic
s = slide('CONTENT');
s.addText('How a verdict is decided', { placeholder: 'title' });
[['PASS', HEX.teal, 'Clearly meets the limit, or at least 4 of 5 frames agree there is no defect.'],
 ['FAIL', HEX.red, 'Clearly breaks the limit, or at least 4 of 5 frames show the defect. Rated 2 (repair) or 3 (urgent).'],
 ['NOT ASSESSABLE', HEX.amber, 'Within 4% of the limit, object not seen, or the frames disagree. A person decides.']]
  .forEach(([h, col, b], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.4, 3.9, 2.4, 'FFFFFF', `verdict${i + 1}`);
    text(s, h, { x: x + 0.25, y: 1.6, w: 3.4, h: 0.55, fontSize: 24, bold: true, color: col });
    text(s, b, { x: x + 0.25, y: 2.25, w: 3.4, h: 1.5, fontSize: 15 });
  });
card(s, 0.6, 4.1, 12.1, 2.3, HEX.soft, 'whycard');
text(s, 'Why these thresholds', { x: 0.85, y: 4.25, w: 11.6, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
text(s, [
  { text: '4% margin: our measurements are 1–4% off, so anything closer to the limit than that cannot be called', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: '4 of 5 frames must agree, so one wrong AI answer can never become a verdict', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Missing evidence is never a PASS. Example: on the courtyard video the AI mistook a stone pattern for cracks in 2 frames, so the result was NOT ASSESSABLE, not a false FAIL', options: { bullet: { indent: 14 } } },
], { x: 0.85, y: 4.7, w: 11.6, h: 1.65, fontSize: 15, paraSpaceAfter: 3 });
s.addText('The system is allowed to say "I can\'t tell". A wrong PASS costs more.', { placeholder: 'takeaway' });

// 6 ── Architecture
s = slide('CONTENT', 'System architecture');
s.addText('System architecture', { placeholder: 'title' });
s.addImage({ path: FIG('system_arch_notitle.png'), x: 0.6, y: 1.3, w: 9.2, h: 9.2 * 930 / 1800, altText: 'Architecture: Streamlit app on top, processing pipeline from frame selection to geometry, AI model and rule engine, file-based evidence store' });
[['Presentation', 'Streamlit web app: upload, 3D map, set scale, report'],
 ['Pipeline', 'One command: video or photo folder → labelled 3D run'],
 ['Models', 'VGGT-Ω, Grounding DINO, MobileSAM, Qwen2.5-VL (all local)'],
 ['Data', 'Each run is a folder of files; rules are JSON files']]
  .forEach(([a, b], i) => {
    const y = 1.3 + i * 1.28;
    card(s, 10.05, y, 2.65, 1.15, i % 2 ? 'FFFFFF' : HEX.soft, `layer${i + 1}`);
    text(s, a, { x: 10.2, y: y + 0.1, w: 2.4, h: 0.35, fontSize: 14, bold: true, color: HEX.navy });
    text(s, b, { x: 10.2, y: y + 0.45, w: 2.4, h: 0.65, fontSize: 11 });
  });
s.addText('Stages only share files, so each one can be tested, re-run or swapped on its own.', { placeholder: 'takeaway' });

// 7 ── Progress: since the proposal
s = slide('CONTENT', 'Implementation progress');
s.addText('What changed since the proposal', { placeholder: 'title' });
table(s, [
  ['Proposal (October)', 'Now', 'Why'],
  ['VGGT-Ω on a paid cloud GPU', hl('Runs free on a MacBook Air M4, about 2 min'), 'No paid service needed'],
  ['Long video split into windows', hl('One pass over 36 sharp frames'), 'Windows drifted to different scales'],
  ['Video only', hl('Video or a folder of photos'), 'Photos gave a better 3D model outdoors'],
  ['A few demo rules', hl('14 checks from BCP 2016 and HUD NSPIRE'), 'Every verdict names its source'],
  ['Selected dimensions only', hl('Sizes of every detected object'), 'Scale can be set from any object'],
  ['Accuracy unknown', hl('Tested against tape on 12 objects in 4 rooms'), 'Real numbers to show'],
], { x: 0.6, y: 1.4, w: 12.1, colW: [3.6, 4.9, 3.6], rowH: 0.62 });
s.addText('The plan held. What did not work was replaced, for measured reasons.', { placeholder: 'takeaway' });

// 8 ── Progress: MVS
s = slide('CONTENT');
s.addText('Working MVS: video in, report out', { placeholder: 'title' });
[['app_process_crop.png', '1  Upload the video', 'Frames → 3D → objects in one step (about 5 min)'],
 ['app_measure_crop.png', '2  Type one real size', 'e.g. door height 211 cm → everything in metres'],
 ['app_assess_crop.png', '3  Read the report', 'Verdict, source and evidence frames for each rule']]
  .forEach(([f, h, b], i) => {
    const x = 0.6 + i * 4.1;
    s.addImage({ path: FIG(f), x, y: 1.35, w: 3.9, h: 3.9 * 690 / 1010, altText: h });
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.35, w: 3.9, h: 3.9 * 690 / 1010, fill: { type: 'none' }, line: { color: HEX.line, width: 0.75 }, objectName: `frame${i + 1}` });
    text(s, h, { x, y: 4.2, w: 3.9, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
    text(s, b, { x, y: 4.6, w: 3.9, h: 0.7, fontSize: 14 });
  });
card(s, 0.6, 5.5, 12.1, 0.95, HEX.tint, 'mvsresult');
text(s, [
  { text: 'Tried on: ', options: { bold: true, color: HEX.navy } },
  { text: 'a classroom, 3 rooms of our house, a friend\'s sitting room, an outdoor courtyard (photos and video) and an Instagram apartment tour. Live demo follows.' },
], { x: 0.85, y: 5.6, w: 11.6, h: 0.75, fontSize: 15, valign: 'middle' });
s.addText('A non-technical user goes from a phone video to a report in about five clicks.', { placeholder: 'takeaway' });

// 9 ── Progress: test data
s = slide('CONTENT');
s.addText('Where we tested it', { placeholder: 'title' });
table(s, [
  ['Place', 'Input', '3D error', 'Used to test'],
  ['Classroom (commercial)', '2 videos', '0.79–1.51%', 'Door measured with tape, rules'],
  ['Drawing room (house)', 'Video + 15 photos', '0.54%', 'Door, table, painting taped; defects'],
  ['Upper lounge (house)', '0.5x and 1x videos + 13 photos', '2.08–3.08%', 'Table, sofa, paintings taped; damp'],
  ['Our bedroom (house)', '2 videos + 18 photos', '1.23–4.25%', 'Objects, defects'],
  ['Dolphin courtyard (outdoor)', '44 photos and an 87 s video', '1.08% / 1.84%', 'Photos vs video'],
  ['NYC apartment (Instagram)', '28 s clip with cuts and text', '0.88%', 'A messy internet video'],
  ['Friend\'s sitting room', '15.7 s video, another phone', '0.28%', 'Table, mirror, sofa taped'],
], { x: 0.6, y: 1.35, w: 8.6, colW: [2.6, 2.4, 1.4, 2.2], rowH: 0.6, fontSize: 13 });
s.addImage({ path: FIG('courtyard_photo.jpg'), x: 9.5, y: 1.35, w: 1.55, h: 1.55 * 1280 / 960, altText: 'Courtyard photo with bollards and steps' });
s.addImage({ path: FIG('insta_frame.jpg'), x: 11.15, y: 1.35, w: 1.55 * 1280 / 960 * 720 / 1280, h: 1.55 * 1280 / 960, altText: 'Frame from the Instagram apartment video' });
text(s, 'Courtyard photo and Instagram frame', { x: 9.5, y: 3.5, w: 3.2, h: 0.3, fontSize: 11, color: HEX.muted });
card(s, 9.5, 3.95, 3.2, 2.45, HEX.tint, 'photosvideo');
text(s, 'Photos vs video, same courtyard', { x: 9.65, y: 4.05, w: 2.9, h: 0.4, fontSize: 14, bold: true, color: HEX.navy });
text(s, 'Photos: 1.08% error, 84% of objects seen from 2+ angles.\nVideo: 1.84% and 53%.\nDeliberate photos from different spots work best.', { x: 9.65, y: 4.5, w: 2.9, h: 1.85, fontSize: 12.5 });
s.addText('Under 2% is "Good". Blurry or fast videos were the only ones above 3%.', { placeholder: 'takeaway' });


// 9b ── Results in every room
const ROOMS = {
  drawing: ['Drawing room (house)', 'ph_drawing.jpg', 384 / 688, 'r3d_drawing.png', [['3D error', '0.54%  ·  Good'], ['Objects', '93 (43 seen from 2+ angles)'], ['Verdicts', '6 PASS · 0 FAIL · 13 N/A'], ['Tape', 'door 4.7 cm, table 2.2 cm off']]],
  lounge: ['Upper lounge (house)', 'ph_lounge.jpg', 384 / 688, 'r3d_lounge.png', [['3D error', '2.08%  ·  Usable'], ['Objects', '117 (46 seen from 2+ angles)'], ['Verdicts', '7 PASS · 0 FAIL · 12 N/A'], ['Found', 'real damp stain by the stairs']]],
  bedroom: ['Our bedroom (house)', 'ph_bedroom.jpg', 384 / 688, 'r3d_bedroom.png', [['3D error', '1.23%  ·  Good'], ['Objects', '87 (45 seen from 2+ angles)'], ['Verdicts', '4 PASS · 0 FAIL · 15 N/A'], ['AI unsure', 'switch board looked like wiring']]],
  friend: ['Friend\'s sitting room', 'ph_friend.jpg', 384 / 688, 'r3d_friend.png', [['3D error', '0.28%  ·  Good (best)'], ['Objects', '38 (31 seen from 2+ angles)'], ['Verdicts', '9 PASS · 0 FAIL · 10 N/A'], ['Tape', 'table 0.6 cm, mirror 3.4 cm off']]],
  classroom: ['Classroom (commercial)', 'ph_classroom.jpg', 384 / 688, 'r3d_classroom.png', [['3D error', '1.51%  ·  Good'], ['Objects', '126 (58 seen from 2+ angles)'], ['Verdicts', '7 PASS · 2 FAIL · 13 N/A'], ['FAIL', 'no fire extinguisher in view']]],
  courtyard: ['Dolphin courtyard (outdoor)', 'ph_courtyard.jpg', 448 / 592, 'r3d_courtyard.png', [['3D error', '1.08% photos · 1.84% video'], ['Objects', '127 (107 seen from 2+ angles)'], ['Verdicts', '7 PASS · 2 FAIL · 13 N/A'], ['FAIL', 'no exit sign (outdoors)']]],
  nyc: ['Instagram apartment (NYC)', 'ph_nyc.jpg', 384 / 688, 'r3d_nyc.png', [['3D error', '0.88%  ·  Good'], ['Objects', '129 (72 seen from 2+ angles)'], ['Verdicts', '7 PASS · 0 FAIL · 12 N/A'], ['Sizes', 'none: no real size known']]],
};
function roomCard(s, key, x) {
  const [title, photo, ratio, r3d, rows] = ROOMS[key];
  const y = 1.3, w = 2.95;
  card(s, x, y, w, 5.25, HEX.soft, `room_${key}`);
  const ph = 2.35, pw = ph * ratio;
  s.addImage({ path: FIG(photo), x: x + 0.12, y: y + 0.12, w: pw, h: ph, altText: title + ' photo' });
  const tw = w - pw - 0.32, th = tw * 700 / 900;
  s.addImage({ path: FIG(r3d), x: x + pw + 0.2, y: y + 0.12 + (ph - th) / 2, w: tw, h: th, altText: title + ' 3D model' });
  text(s, title, { x: x + 0.15, y: y + 2.58, w: w - 0.3, h: 0.35, fontSize: 14, bold: true, color: HEX.navy });
  rows.forEach(([k, v], i) => {
    text(s, k, { x: x + 0.15, y: y + 3.0 + i * 0.55, w: w - 0.3, h: 0.25, fontSize: 10.5, color: HEX.muted });
    text(s, v, { x: x + 0.15, y: y + 3.22 + i * 0.55, w: w - 0.3, h: 0.32, fontSize: 12.5, bold: i === 0, color: k === 'FAIL' ? HEX.red : HEX.ink });
  });
}
s = slide('CONTENT');
s.addText('Results in every room (1 of 2): homes', { placeholder: 'title' });
['drawing', 'lounge', 'bedroom', 'friend'].forEach((k, i) => roomCard(s, k, 0.6 + i * 3.05));
s.addText('Left: one of the 36 frames. Right: the 3D model built from them, seen from above.', { placeholder: 'takeaway' });

s = slide('CONTENT');
s.addText('Results in every room (2 of 2): other places', { placeholder: 'title' });
['classroom', 'courtyard', 'nyc'].forEach((k, i) => roomCard(s, k, 0.6 + i * 3.05));
card(s, 9.75, 1.3, 2.95, 5.25, HEX.tint, 'roomsummary');
text(s, 'What the results show', { x: 9.9, y: 1.45, w: 2.65, h: 0.4, fontSize: 14, bold: true, color: HEX.navy });
text(s, [
  { text: 'All 8 places gave a Good or Usable 3D model', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: 'N/A means "not seen, or no real size given". The system never guesses', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: 'In our bedroom the AI half-thought a switch board was bare wiring; the 4-of-5 rule turned it into N/A, not a false FAIL', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: 'FAILs to confirm by a person: no fire extinguisher seen in the classroom, no exit sign in the courtyard', options: { bullet: { indent: 12 } } },
], { x: 9.9, y: 1.95, w: 2.65, h: 4.5, fontSize: 12.5, paraSpaceAfter: 8 });
s.addText('Homes, a classroom, outdoors and an internet video: the same pipeline, no changes.', { placeholder: 'takeaway' });

// 9c ── New room test
s = slide('CONTENT');
s.addText('A room we had never seen: friend\'s sitting room', { placeholder: 'title' });
s.addImage({ path: FIG('ph_friend.jpg'), x: 0.6, y: 1.35, w: 2.4, h: 2.4 / (384 / 688), altText: 'Friend sitting room: sofas, round tables and a round mirror' });
s.addImage({ path: FIG('r3d_friend.png'), x: 3.2, y: 1.35, w: 4.2, h: 4.2 * 700 / 900, altText: '3D model of the friend sitting room seen from above' });
text(s, 'The white hole on the wall is the mirror: it reflects, so no 3D points are placed there.', { x: 3.2, y: 4.7, w: 4.2, h: 0.6, fontSize: 11, color: HEX.muted });
table(s, [
  ['Scale from sofa (33 in)', 'Tape', 'System', 'Off by'],
  ['Round table width', '17 in', '16.8 in', hl('0.6 cm')],
  ['Round mirror width', '35 in', '36.3 in', hl('3.4 cm')],
  ['Round table height', '22 in', '18.4 in', { text: '9.1 cm (legs cut off)', options: { color: HEX.red, fill: { color: 'FFFFFF' } } }],
], { x: 7.7, y: 1.35, w: 5.0, colW: [1.9, 0.8, 0.9, 1.4], rowH: 0.5, fontSize: 12 });
card(s, 7.7, 3.6, 5.0, 2.85, HEX.soft, 'friendfacts');
text(s, [
  { text: 'Filmed by a friend on another phone, 15.7 s', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: '3D error 0.28%, our best result', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: 'Whichever object sets the scale, widths stay within 0.6–4.6 cm', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: 'AI checks: no damp, cracks, wiring or trip hazards (4–5 of 5 frames agree)', options: { bullet: { indent: 12 }, breakLine: true } },
  { text: 'Result: 9 PASS · 0 FAIL · 10 NOT ASSESSABLE', options: { bullet: { indent: 12 } } },
], { x: 7.9, y: 3.75, w: 4.65, h: 2.6, fontSize: 13, paraSpaceAfter: 6 });
s.addText('It works on a new room without any changes. Objects cut off by the frame edge measure short.', { placeholder: 'takeaway' });

// 10 ── Progress: measurement vs tape
s = slide('CONTENT');
s.addText('Measurements against a tape measure', { placeholder: 'title' });
table(s, [
  ['Object', 'Tape', 'System', 'Off by'],
  ['Classroom door (12 estimates)', '1.75 × 2.10 m', 'leave-one-out', hl('2.7 cm avg')],
  ['Drawing room door width', '40 in', '38.1 in', hl('4.7 cm')],
  ['Drawing room coffee table width', '36 in', '35.1 in', hl('2.2 cm')],
  ['Drawing room painting', '22 × 25 in', '20.6 × 23.5 in', hl('3.6, 3.8 cm')],
  ['Lounge console table height', '29 in', '28.4 in', hl('1.5 cm')],
  ['Lounge paintings', '19 × 30 in', '16.9 × 27.5 in', '5.4, 6.4 cm'],
  ['Coffee table height', '18 in', '20.4 in', { text: '6.1 cm (vases)', options: { color: HEX.red, fill: { color: 'FFFFFF' } } }],
  ['Lounge small sofa', '40 × 22 in', '33.7 × 26.1 in', { text: '16, 10 cm (far, hidden)', options: { color: HEX.red, fill: { color: HEX.soft } } }],
  ['Friend: round table width', '17 in', '16.8 in', hl('0.6 cm')],
  ['Friend: round mirror width', '35 in', '36.3 in', hl('3.4 cm')],
], { x: 0.6, y: 1.35, w: 7.9, colW: [3.1, 1.5, 1.6, 1.7], rowH: 0.43, fontSize: 12.5 });
s.addImage({ path: FIG('measure_picture_frame_56.jpg'), x: 8.85, y: 1.35, w: 2.0, h: 2.0 * 740 / 500, altText: 'Painting outlined by the system in the drawing room' });
card(s, 11.0, 1.35, 1.7, 2.96, HEX.soft, 'onesize');
text(s, 'Only one real size is needed per room: door height 83 in (drawing room), sofa 33 in (friend). The rest are measured.', { x: 11.1, y: 1.45, w: 1.5, h: 2.8, fontSize: 12 });
card(s, 8.85, 4.5, 3.85, 1.95, HEX.tint, 'lesson');
text(s, 'What we learned', { x: 9.0, y: 4.6, w: 3.6, h: 0.35, fontSize: 14, bold: true, color: HEX.navy });
text(s, 'Clearly seen objects: 0.6–5 cm. Errors grow when an object is far, partly hidden or has things on top. The 1x lens saw too little, so we now film with 0.5x.', { x: 9.0, y: 4.95, w: 3.6, h: 1.45, fontSize: 12 });
s.addText('One known size turns a phone video into a ruler accurate to a few centimetres.', { placeholder: 'takeaway' });

// 11 ── Progress: AI defect checks
s = slide('CONTENT');
s.addText('Visible defects: how well the AI model does', { placeholder: 'title' });
s.addImage({ path: FIG('defect_damp_lounge.jpg'), x: 0.6, y: 1.35, w: 3.0, h: 4.0, sizing: { type: 'cover', w: 3.0, h: 4.0 }, altText: 'Damp stains on the lounge wall by the stairs' });
text(s, 'Real damp stain in our lounge: found', { x: 0.6, y: 5.42, w: 3.0, h: 0.3, fontSize: 11, color: HEX.muted });
stat(s, 3.95, 1.35, 2.6, '91%', '252 questions on\n46 house photos', HEX.teal);
stat(s, 3.95, 3.15, 2.6, '3 / 3', 'real damp stains found,\nnone missed', HEX.teal);
table(s, [
  ['Check', 'Correct'],
  ['Ceiling damage', '100%'], ['Wall holes or cracks', '96%'], ['Damp or stains', '91%'], ['Door damage', '91%'],
  ['Trip hazard', '91%'], ['Exposed wiring', '83%'], [{ text: 'Door blocked', options: { color: HEX.red } }, { text: '67%', options: { color: HEX.red } }],
], { x: 6.9, y: 1.35, w: 5.8, colW: [3.8, 2.0], rowH: 0.48, fontSize: 14 });
text(s, '23 false alarms in 252 questions (mostly wiring). These are cut further by the 4-of-5 rule on video.', { x: 6.9, y: 5.35, w: 5.8, h: 0.7, fontSize: 12.5, color: HEX.muted });
s.addText('It catches real defects; "door blocked" is the weakest check and needs 3D help next.', { placeholder: 'takeaway' });

// 12 ── Progress: baseline
s = slide('CONTENT');
s.addText('Does the 3D part matter? AI alone vs our pipeline', { placeholder: 'title' });
card(s, 0.6, 1.4, 5.9, 3.0, HEX.soft, 'vlmonly');
text(s, 'AI model alone (Qwen2.5-VL), told the door width', { x: 0.85, y: 1.55, w: 5.4, h: 0.5, fontSize: 16, bold: true, color: HEX.navy });
stat(s, 0.85, 2.15, 5.4, '2.00 m', 'door height in every frame: 10 cm off', HEX.red);
text(s, '"A standard door is around 2 m." It remembers a typical size. It does not measure.', { x: 0.85, y: 3.7, w: 5.4, h: 0.6, fontSize: 13, italic: true });
card(s, 6.8, 1.4, 5.9, 3.0, HEX.tint, 'ours');
text(s, 'Our pipeline: 3D model + the same one size', { x: 7.05, y: 1.55, w: 5.4, h: 0.5, fontSize: 16, bold: true, color: HEX.navy });
stat(s, 7.05, 2.15, 5.4, '2.066 m', 'tape 2.10 m: 3.4 cm off', HEX.teal);
text(s, 'Measured from the 3D geometry, with the frames as evidence.', { x: 7.05, y: 3.7, w: 5.4, h: 0.6, fontSize: 13, italic: true });
text(s, [
  { text: 'Against a 2.00 m rule, the AI\'s guess sits right on the limit and cannot support a decision. The measurement can.', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'A door is the AI\'s easiest case. For tables, paintings and sofas it has no "standard size" to fall back on.', options: { bullet: { indent: 14 } } },
], { x: 0.6, y: 4.75, w: 12.1, h: 1.3, fontSize: 15, paraSpaceAfter: 4 });
s.addText('AI models describe; geometry measures. Compliance needs both.', { placeholder: 'takeaway' });

// 13 ── Progress: testing
s = slide('CONTENT');
s.addText('Testing and verification of the modules', { placeholder: 'title' });
card(s, 0.6, 1.35, 3.7, 4.9, HEX.soft, 'unittests');
stat(s, 0.85, 1.55, 3.3, '66 / 66', 'automated tests pass', HEX.teal);
text(s, [
  { text: '13 test files, one per module', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Rules: 4% margin, max/min values, 4-of-5 agreement, all 3 rule sets', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Geometry: scale, doors, object boxes', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Input: video frames and photo folders', options: { bullet: { indent: 14 }, breakLine: true } },
  { text: 'Browser tests for the measuring page', options: { bullet: { indent: 14 } } },
], { x: 0.85, y: 3.2, w: 3.3, h: 3.0, fontSize: 13.5, paraSpaceAfter: 5 });
table(s, [
  ['Test against real data', 'Result'],
  ['3D model quality, 11 runs', '0.3–4.3% error, all Good or Usable'],
  ['Measurements vs tape, 12 objects', hl('0.6–5 cm when clearly seen')],
  ['AI defect checks, 46 photos', hl('91% correct, 3 of 3 damp found')],
  ['AI alone vs our pipeline', '10 cm vs 3.4 cm on door height'],
  ['Borderline classroom door', 'NOT ASSESSABLE, matches the tape'],
  ['New room, new phone (friend)', '0.28% error; widths 0.6–4.6 cm off'],
], { x: 4.6, y: 1.35, w: 8.1, colW: [3.7, 4.4], rowH: 0.62 });
s.addText('Each module is unit tested, and the whole system is checked against tape and labelled photos.', { placeholder: 'takeaway' });

// 14 ── Limitations
s = slide('CONTENT', 'Conclusion');
s.addText('Limitations we found', { placeholder: 'title' });
[['Needs one real size', 'Without one known measurement, size rules stay NOT ASSESSABLE (e.g. the Instagram video).'],
 ['Far or hidden objects', 'The sofa was 10–16 cm off: seen from far away and partly blocked.'],
 ['Some wrong labels', 'A hanging light was called a "ceiling fan"; one object can be split into several.'],
 ['Door blocked check is weak', 'Only 67% correct; judging "blocked" from a photo is hard.'],
 ['Filming matters', 'Blurry or fast videos gave 3–4% error; the 1x lens saw too little.'],
 ['Mirrors, glass, no faults yet', 'Mirrors leave holes in the 3D model. No room had a real defect, so FAIL needs staged faults.']]
  .forEach(([h, b], i) => {
    const x = 0.6 + (i % 2) * 6.15, y = 1.35 + Math.floor(i / 2) * 1.75;
    card(s, x, y, 5.95, 1.55, i % 2 ? 'FFFFFF' : HEX.soft, `lim${i + 1}`);
    text(s, h, { x: x + 0.25, y: y + 0.15, w: 5.5, h: 0.4, fontSize: 17, bold: true, color: HEX.navy });
    text(s, b, { x: x + 0.25, y: y + 0.58, w: 5.5, h: 0.9, fontSize: 14 });
  });
s.addText('Decision support for a person, not a licensed inspection.', { placeholder: 'takeaway' });

// 15 ── Next steps
s = slide('CONTENT');
s.addText('Next steps (FYDP-II)', { placeholder: 'title' });
[['1', 'More rooms, staged faults', 'Tape 4–5 sizes in 5–6 more rooms; film a blocked door, a covered exit sign, a cable across the floor.'],
 ['2', 'Score object detection', 'Hand-label about 20 frames per room to get precision and recall.'],
 ['3', 'More parameters', 'Room area, kitchen and bath size, window area, ventilation, smoke alarm, guardrails.'],
 ['4', 'Better defect checks', 'Zoom into each wall and door before asking the AI, and use 3D distance for "blocked".'],
 ['5', 'Automatic scale', 'Use a phone with LiDAR, or a standard-size object, so no tape is needed.']]
  .forEach(([n, h, b], i) => {
    const y = 1.35 + i * 1.02;
    s.addShape(pres.shapes.OVAL, { x: 0.6, y: y + 0.1, w: 0.6, h: 0.6, fill: { color: HEX.teal }, line: { color: HEX.teal }, objectName: `num${n}` });
    text(s, n, { x: 0.6, y: y + 0.1, w: 0.6, h: 0.6, fontSize: 18, bold: true, color: 'FFFFFF', align: 'center', valign: 'middle' });
    text(s, h, { x: 1.45, y: y + 0.05, w: 4.0, h: 0.7, fontSize: 17, bold: true, color: HEX.navy, valign: 'middle' });
    text(s, b, { x: 5.4, y: y + 0.05, w: 7.3, h: 0.7, fontSize: 14, valign: 'middle' });
  });
s.addText('The system works end to end. FYDP-II is about proving it on more places.', { placeholder: 'takeaway' });

// 16 ── Questions
s = slide('DARK');
s.addText('Thank you. Questions?', { placeholder: 'title' });
text(s, 'Live demo: drawing room → 3D map → set scale → assessment report', { x: 0.75, y: 3.65, w: 11.5, h: 0.5, fontSize: 20, italic: true, color: 'D6E4EA' });

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log('wrote', OUT);
})();
