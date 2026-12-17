"""UML 2.5 / DFD diagrams for the SDS (PIL)."""
import math
from PIL import Image, ImageDraw, ImageFont

def F(s, b=False, i=False):
    name = 'Arial Bold Italic' if b and i else 'Arial Bold' if b else 'Arial Italic' if i else 'Arial'
    return ImageFont.truetype(f'/System/Library/Fonts/Supplemental/{name}.ttf', s)
NAVY, TEAL, AMBER, GREY, LIGHT, INK = (11, 42, 63), (14, 140, 140), (230, 140, 20), (110, 120, 130), (232, 244, 244), (20, 30, 40)

class C:
    def __init__(s, w, h, title):
        s.im = Image.new('RGB', (w, h), 'white'); s.d = ImageDraw.Draw(s.im)
        s.d.text((30, 22), title, font=F(30, True), fill=NAVY)
    def text(s, xy, t, size=20, b=False, fill=INK, anchor='mm', i=False):
        lines = t.split('\n'); lh = size + 5; y0 = xy[1] - (len(lines) - 1) * lh / 2
        for k, line in enumerate(lines):
            s.d.text((xy[0], y0 + k * lh), line, font=F(size, b, i), fill=fill, anchor=anchor)
    def rbox(s, x, y, w, h, t, fill=LIGHT, edge=TEAL, size=20, b=True, r=16, tc=INK, width=3):
        s.d.rounded_rectangle((x, y, x + w, y + h), r, fill=fill, outline=edge, width=width); s.text((x + w / 2, y + h / 2), t, size, b, tc)
        return (x, y, w, h)
    def box(s, x, y, w, h, t, fill='white', edge=NAVY, size=20, b=True, tc=INK):
        s.d.rectangle((x, y, x + w, y + h), fill=fill, outline=edge, width=3); s.text((x + w / 2, y + h / 2), t, size, b, tc)
        return (x, y, w, h)
    def line(s, pts, col=NAVY, w=3, dash=False, head=True, label=None, lpos=.5, lsize=17, loff=(0, -14)):
        segs = list(zip(pts[:-1], pts[1:]))
        for a, b in segs:
            if dash:
                L = math.dist(a, b); n = max(1, int(L // 14))
                for k in range(0, n, 2):
                    p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n); q = (a[0] + (b[0] - a[0]) * min(k + 1, n) / n, a[1] + (b[1] - a[1]) * min(k + 1, n) / n)
                    s.d.line((p, q), fill=col, width=w)
            else:
                s.d.line((a, b), fill=col, width=w)
        if head:
            a, b = segs[-1]; ang = math.atan2(b[1] - a[1], b[0] - a[0])
            if dash:  # open arrow head for returns
                for sgn in (-1, 1): s.d.line((b, (b[0] - 16 * math.cos(ang + sgn * .45), b[1] - 16 * math.sin(ang + sgn * .45))), fill=col, width=w)
            else:
                s.d.polygon([b, (b[0] - 17 * math.cos(ang - .4), b[1] - 17 * math.sin(ang - .4)), (b[0] - 17 * math.cos(ang + .4), b[1] - 17 * math.sin(ang + .4))], fill=col)
        if label:
            # label at fraction of the total length
            total = sum(math.dist(a, b) for a, b in segs); target = total * lpos
            for a, b in segs:
                L = math.dist(a, b)
                if target <= L:
                    p = (a[0] + (b[0] - a[0]) * target / L, a[1] + (b[1] - a[1]) * target / L); break
                target -= L
            s.text((p[0] + loff[0], p[1] + loff[1]), label, lsize, False, GREY if col == GREY else INK)
    def save(s, f): s.im.save(f)

# ---------- 1. Box-and-line ----------
c = C(1700, 960, 'Box-and-line diagram')
U = c.box(40, 420, 200, 110, 'User\n(inspector)', LIGHT)
A = c.rbox(360, 420, 260, 110, 'Review app\n(Streamlit)', NAVY, NAVY, tc='white')
c.rbox(780, 110, 320, 100, 'Video / photo pipeline\n(pipeline_video.py)')
c.rbox(780, 300, 320, 100, 'Measurement\n(measure / room geometry)')
c.rbox(780, 490, 320, 100, 'Visual checks\n(vlm_observe.py)')
c.rbox(780, 680, 320, 100, 'Rule engine\n(rules.py)', (255, 244, 228), AMBER)
c.rbox(1240, 60, 400, 250, '', 'white', GREY); c.text((1440, 88), 'Pre-trained models', 20, True, GREY)
for k, t in enumerate(['VGGT-Omega (3D)', 'Grounding DINO (detect)', 'MobileSAM (outline)']): c.rbox(1270, 115 + k * 62, 340, 50, t, LIGHT, TEAL, 18)
c.rbox(1240, 490, 400, 100, 'VLM server\n(Qwen2.5-VL via Ollama)')
c.box(1240, 690, 400, 100, 'Run folder + rule packs\n(JSON, NPZ, PLY, images)', 'white', GREY)
c.line([(240, 470), (356, 470)], label='video, size', lsize=16); c.line([(360, 500), (244, 500)], label='report', lsize=16, loff=(0, 18))
for y in (160, 350, 540, 730):
    c.line([(700, 475), (700, y), (776, y)])
c.line([(620, 475), (700, 475)], head=False)
c.line([(1100, 160), (1236, 160)], label='frames')
c.line([(1100, 525), (1236, 525)], label='frame + question'); c.line([(1236, 560), (1104, 560)], dash=True, label='answer', loff=(0, 18))
c.line([(1100, 730), (1236, 730)], col=GREY, label='read / write')
c.line([(940, 210), (940, 296)], col=GREY, label='run folder', loff=(60, 0))
c.text((850, 900), 'Solid arrow: call / data flow.  Dashed arrow: reply.  Every module reads and writes the run folder.', 18, False, GREY)
c.save('d_boxline.png')

# ---------- 2. Layered architecture with module mapping ----------
c = C(1800, 1180, 'Layered architecture: modules mapped to layers')
layers = [
    ('Presentation layer', NAVY, ['app.py  (Streamlit review app)', 'Measurement page  (HTML / JavaScript)', 'Report  (report.html / report.json)']),
    ('Application layer (orchestration)', TEAL, ['pipeline_video.py  (video → labelled 3D run)', 'integrate_3d.py  (reconstruct + label + fuse)']),
    ('Service layer (core processing)', TEAL, ['extract_frames_fps.py', 'import_omega.py', 'detect_segment.py', 'ground_objects.py', 'diagnose_reconstruction.py',
                                               'closed_doors.py', 'measure_geometry.py', 'room_geometry.py', 'vlm_observe.py', 'rules.py']),
    ('Model layer (pre-trained networks)', AMBER, ['VGGT-Omega / VGGT-1B', 'Grounding DINO', 'MobileSAM', 'Qwen2.5-VL-7B (Ollama)']),
    ('Data layer (file store)', GREY, ['outputs/<run>/  frames, scene.json, predictions.npz, instances.json, measurements.json, report.json', 'rule_packs/*.json  (default: defense_bcp_nspire.json)']),
]
y = 90
for k, (name, col, mods) in enumerate(layers):
    rows = math.ceil(len(mods) / 5) if k == 2 else 1
    h = 70 + rows * 80
    c.d.rounded_rectangle((40, y, 1760, y + h), 18, fill=(247, 250, 251), outline=col, width=4)
    c.text((60, y + 26), name, 22, True, col, 'lm')
    if k == 2:
        for j, m in enumerate(mods): c.rbox(60 + (j % 5) * 340, y + 52 + (j // 5) * 80, 320, 62, m, LIGHT, TEAL, 18, False)
    else:
        n = len(mods); w = (1680 - (n - 1) * 20) / n
        for j, m in enumerate(mods): c.rbox(60 + j * (w + 20), y + 52, w, 62, m, LIGHT if col != NAVY else (225, 232, 240), col, 18, False)
    if k < len(layers) - 1: c.line([(900, y + h + 2), (900, y + h + 34)], w=4)
    y += h + 36
c.text((900, y + 10), 'Each layer calls only the layer below it; layers exchange data through the files of the data layer.', 18, False, GREY)
c.save('d_layered.png')

# ---------- 3. Activity diagram (swimlanes) ----------
c = C(1700, 1750, 'Activity diagram: assess a room from a video')
lanes = ['User', 'Review app', 'Processing pipeline', 'Rule engine']; LW = 410; X0 = 40
for k, n in enumerate(lanes):
    c.d.rectangle((X0 + k * LW, 80, X0 + (k + 1) * LW, 1720), outline=NAVY, width=2)
    c.d.rectangle((X0 + k * LW, 80, X0 + (k + 1) * LW, 130), fill=(225, 232, 240), outline=NAVY, width=2); c.text((X0 + k * LW + LW / 2, 105), n, 22, True, NAVY)
cx = lambda k: X0 + k * LW + LW / 2
def act(k, y, t, w=330, h=70): return c.rbox(cx(k) - w / 2, y, w, h, t, LIGHT, TEAL, 19, False, 30)
def diamond(k, y, label=None):
    x = cx(k); c.d.polygon([(x, y), (x + 34, y + 34), (x, y + 68), (x - 34, y + 34)], fill='white', outline=NAVY, width=3)
    if label: c.text((x + 48, y + 34), label, 17, False, GREY, 'lm', True)
    return (x, y)
c.d.ellipse((cx(0) - 18, 150, cx(0) + 18, 186), fill=INK)
act(0, 220, 'Record video or\ntake photos'); c.line([(cx(0), 186), (cx(0), 216)])
act(0, 340, 'Upload, choose\nspace type'); c.line([(cx(0), 290), (cx(0), 336)])
act(1, 340, 'Save upload, start\npipeline'); c.line([(cx(0) + 165, 375), (cx(1) - 169, 375)])
act(2, 340, 'Pick 36 sharpest\nframes'); c.line([(cx(1) + 165, 375), (cx(2) - 169, 375)])
act(2, 460, 'Reconstruct 3D\n(VGGT-Omega)'); c.line([(cx(2), 410), (cx(2), 456)])
act(2, 580, 'Detect, outline and\nground objects in 3D'); c.line([(cx(2), 530), (cx(2), 576)])
act(1, 700, 'Show 3D map and\nquality rating'); c.line([(cx(2), 650), (cx(2), 735), (cx(1) + 169, 735)])
diamond(1, 820, '[quality]'); c.line([(cx(1), 770), (cx(1), 816)])
c.line([(cx(1) - 34, 854), (60, 854), (60, 255), (cx(0) - 169, 255)], label='[Poor] re-film', lpos=.08)
act(0, 940, 'Enter one known size\n(e.g. door 210 cm)'); c.line([(cx(1), 888), (cx(1), 910), (cx(0), 910), (cx(0), 936)], label='[Good / Usable]', lpos=.3)
act(1, 1060, 'Calibrate and\nmeasure in metres'); c.line([(cx(0), 1010), (cx(0), 1095), (cx(1) - 169, 1095)])
act(1, 1180, 'Collect VLM\nobservations'); c.line([(cx(1), 1130), (cx(1), 1176)])
act(3, 1180, 'Evaluate each rule\n(space type filter)'); c.line([(cx(1) + 165, 1215), (cx(3) - 169, 1215)])
diamond(3, 1300); c.line([(cx(3), 1250), (cx(3), 1296)])
c.rbox(cx(3) - 195, 1410, 180, 70, 'Mark NOT\nASSESSABLE', LIGHT, TEAL, 18, False, 30); c.rbox(cx(3) + 15, 1410, 180, 70, 'Mark PASS\nor FAIL', LIGHT, TEAL, 18, False, 30)
c.line([(cx(3) - 34, 1334), (cx(3) - 105, 1334), (cx(3) - 105, 1406)], label='[unclear]', lpos=.2, lsize=15)
c.line([(cx(3) + 34, 1334), (cx(3) + 105, 1334), (cx(3) + 105, 1406)], label='[clear]', lpos=.2, lsize=15)
c.d.polygon([(cx(3), 1500), (cx(3) + 30, 1530), (cx(3), 1560), (cx(3) - 30, 1530)], fill='white', outline=NAVY, width=3)
c.line([(cx(3) - 105, 1480), (cx(3) - 105, 1530), (cx(3) - 32, 1530)]); c.line([(cx(3) + 105, 1480), (cx(3) + 105, 1530), (cx(3) + 32, 1530)])
act(1, 1590, 'Show report with\ncitations and frames'); c.line([(cx(3), 1560), (cx(3), 1625), (cx(1) + 169, 1625)])
act(0, 1590, 'Review evidence,\ndownload report'); c.line([(cx(1) - 165, 1625), (cx(0) + 169, 1625)])
c.d.ellipse((cx(0) - 22, 1678, cx(0) + 22, 1722), outline=INK, width=3); c.d.ellipse((cx(0) - 13, 1687, cx(0) + 13, 1713), fill=INK)
c.line([(cx(0), 1660), (cx(0), 1676)])
c.save('d_activity.png')

# ---------- DFD helpers (Gane-Sarson) ----------
def proc(c, x, y, w, h, num, t):
    c.d.rounded_rectangle((x, y, x + w, y + h), 18, fill=LIGHT, outline=TEAL, width=3)
    c.d.line((x, y + 40, x + w, y + 40), fill=TEAL, width=2); c.text((x + w / 2, y + 20), num, 18, True, TEAL); c.text((x + w / 2, y + 40 + (h - 40) / 2), t, 19, True)
    return (x, y, w, h)
def ent(c, x, y, w, h, t):
    c.d.rectangle((x + 8, y + 8, x + w + 8, y + h + 8), fill=(200, 208, 215)); c.d.rectangle((x, y, x + w, y + h), fill='white', outline=NAVY, width=3); c.text((x + w / 2, y + h / 2), t, 20, True)
def store(c, x, y, w, t):
    c.d.rectangle((x, y, x + w, y + 46), fill=(250, 250, 250)); c.d.line((x, y, x + w, y), fill=GREY, width=3); c.d.line((x, y + 46, x + w, y + 46), fill=GREY, width=3)
    c.d.line((x, y, x, y + 46), fill=GREY, width=3); c.d.line((x + 52, y, x + 52, y + 46), fill=GREY, width=2)
    k, name = t.split(' ', 1); c.text((x + 26, y + 23), k, 18, True, GREY); c.text((x + 62, y + 23), name, 18, False, INK, 'lm')

# ---------- 4. DFD context ----------
c = C(1600, 700, 'Data flow diagram: context diagram')
proc(c, 580, 180, 460, 380, '0', '3D Visual Compliance\nAssessment System')
ent(c, 60, 300, 260, 110, 'Inspector /\nproperty owner'); ent(c, 1300, 200, 250, 100, 'VLM service'); ent(c, 1300, 440, 250, 100, 'Administrator')
c.line([(320, 320), (576, 320)], label='video or photos'); c.line([(320, 380), (576, 380)], label='known size, space type')
c.line([(576, 470), (190, 470), (190, 414)], label='3D map, measurements, report', lpos=.4)
c.line([(1040, 230), (1296, 230)], label='frames + question'); c.line([(1296, 280), (1044, 280)], label='yes / no answers')
c.line([(1296, 490), (1044, 490)], label='rule pack (limits, citations)')
c.save('d_dfd0.png')

# ---------- 5. DFD level 0 ----------
c = C(1800, 1350, 'Data flow diagram: level 0')
ent(c, 40, 160, 230, 100, 'Inspector'); ent(c, 1530, 760, 230, 100, 'VLM service'); ent(c, 1530, 1150, 230, 100, 'Administrator')
proc(c, 360, 130, 280, 150, '1.0', 'Select\nframes'); proc(c, 760, 130, 280, 150, '2.0', 'Reconstruct\n3D scene'); proc(c, 1160, 130, 300, 150, '3.0', 'Detect and\nground objects')
proc(c, 360, 560, 280, 150, '4.0', 'Calibrate and\nmeasure'); proc(c, 1160, 560, 300, 150, '5.0', 'Check visual\ncondition'); proc(c, 760, 920, 280, 150, '6.0', 'Assess\ncompliance')
proc(c, 360, 1150, 280, 150, '7.0', 'Present\nreport')
store(c, 380, 380, 240, 'D1 Frames'); store(c, 780, 380, 260, 'D2 Scene geometry'); store(c, 1180, 380, 280, 'D3 Object instances')
store(c, 380, 820, 260, 'D4 Measurements'); store(c, 1180, 820, 280, 'D5 Observations'); store(c, 1180, 1180, 260, 'D6 Rule pack'); store(c, 780, 1250, 240, 'D7 Reports')
c.line([(270, 200), (356, 200)], label='video / photos')
c.line([(500, 280), (500, 376)], label='frames', loff=(40, 0))
c.line([(620, 403), (700, 403), (700, 205), (756, 205)], label='frames', lpos=.55, loff=(-36, 0))
c.line([(900, 280), (900, 376)], label='cameras, depth,\npoints', loff=(75, 0))
c.line([(1040, 403), (1100, 403), (1100, 205), (1156, 205)], label='points', lpos=.55, loff=(-36, 0))
c.line([(1310, 280), (1310, 376)], label='masks', loff=(40, 0))
c.line([(820, 426), (820, 600), (644, 600)], label='3D points', lpos=.8)
c.line([(1220, 426), (1220, 500), (740, 500), (740, 650), (644, 650)], label='doors, floor', lpos=.4)
c.line([(400, 426), (400, 470), (330, 470), (330, 620), (356, 620)], col=GREY, label='door images', lpos=.55, loff=(-70, 0))
c.line([(155, 260), (155, 680), (356, 680)], label='known size', lpos=.85)
c.line([(500, 710), (500, 816)], label='metric values', loff=(65, 0))
c.line([(1400, 426), (1400, 556)], label='objects per frame', loff=(90, 0))
c.line([(1460, 610), (1645, 610), (1645, 756)], label='frames + question', lpos=.4)
c.line([(1530, 820), (1490, 820), (1490, 680), (1464, 680)], label='answers', lpos=.15, loff=(0, 18))
c.line([(1310, 710), (1310, 816)], label='answers +\nagreement', loff=(-75, 0))
c.line([(640, 843), (700, 843), (700, 960), (756, 960)], label='measurements', lpos=.15)
c.line([(1180, 843), (1100, 843), (1100, 960), (1044, 960)], label='observations', lpos=.15)
c.line([(1180, 1203), (1100, 1203), (1100, 1030), (1044, 1030)], label='rules', lpos=.2)
c.line([(1530, 1200), (1444, 1200)], label='rules')
c.line([(115, 260), (115, 1010), (756, 1010)], label='space type', lpos=.85)
c.line([(900, 1070), (900, 1246)], label='findings', loff=(50, 0)); c.line([(780, 1273), (644, 1273)], label='report')
c.line([(360, 1225), (75, 1225), (75, 264)], label='3D map, report', lpos=.12)
c.save('d_dfd1.png')

# ---------- 6. DFD level 1: process 6.0 ----------
c = C(1750, 980, '                                                                 ')
c.text((30, 22), 'Data flow diagram: level 1 for process 6.0 "Assess compliance"', 24, True, NAVY, 'la')
if 0: c = C(1750, 980, 'Data flow diagram: level 1 for process 6.0 "Assess compliance"')
ent(c, 40, 120, 230, 100, 'Inspector')
store(c, 40, 420, 260, 'D6 Rule pack'); store(c, 40, 620, 260, 'D4 Measurements'); store(c, 40, 820, 260, 'D5 Observations')
c.d.rectangle((380, 90, 1700, 960), outline=TEAL, width=2); c.text((1040, 112), 'Process 6.0', 18, True, TEAL)
a = proc(c, 430, 160, 300, 140, '6.1', 'Filter rules by\nspace type'); b = proc(c, 820, 420, 320, 140, '6.2', 'Evaluate\nmeasurement rules')
e = proc(c, 820, 700, 320, 140, '6.3', 'Evaluate\nobservation rules'); g = proc(c, 1260, 420, 300, 140, '6.4', 'Combine\ngroup rules'); h = proc(c, 1260, 160, 300, 140, '6.5', 'Build report')
store(c, 1300, 800, 240, 'D7 Reports')
c.line([(270, 190), (426, 190)], label='space type'); c.line([(300, 440), (580, 440), (580, 304)], label='rules', lpos=.3)
c.line([(730, 260), (980, 260), (980, 416)], label='applicable rules', lpos=.35); c.line([(730, 280), (780, 280), (780, 770), (816, 770)])
c.line([(300, 645), (700, 645), (700, 500), (816, 500)], label='measurements', lpos=.3); c.line([(300, 845), (700, 845), (700, 800), (816, 800)], label='observations', lpos=.3)
c.line([(1140, 490), (1256, 490)], label='findings'); c.line([(1140, 770), (1200, 770), (1200, 530), (1256, 530)], label='findings', lpos=.2)
c.line([(1410, 420), (1410, 304)], label='all findings', loff=(70, 0)); c.line([(1410, 300), (1410, 300)], head=False)
c.line([(1560, 230), (1640, 230), (1640, 822), (1544, 822)], label='report.json\n/ html', lpos=.78, loff=(-60, 0))
c.line([(1410, 160), (1410, 60), (155, 60), (155, 116)], label='report with evidence', lpos=.4)
c.save('d_dfd2.png')

# ---------- 7. State machine of a run ----------
c = C(2000, 760, 'State machine diagram: life of a run')
st = lambda x, y, t, w=220: c.rbox(x, y, w, 80, t, LIGHT, TEAL, 20, True, 22)
c.d.ellipse((40, 200, 76, 236), fill=INK)
xs = [130, 520, 910, 1300]
for x, t in zip(xs, ['Uploaded', 'Frames\nselected', 'Reconstructed', 'Labelled']): st(x, 178, t)
c.rbox(1690, 178, 260, 80, 'Ready for review', (225, 232, 240), NAVY, 20, True, 22)
c.line([(76, 218), (126, 218)])
for x0, x1, t in [(350, 516, 'frames\nextracted'), (740, 906, 'VGGT-Omega\nfinished'), (1130, 1296, 'objects\ngrounded'), (1520, 1686, 'quality\nrated')]:
    c.line([(x0, 218), (x1, 218)], label=t, lsize=16, loff=(0, -26))
st(1300, 470, 'Calibrated'); st(910, 470, 'Assessed')
c.line([(1820, 258), (1820, 510), (1524, 510)], label='known size entered', lpos=.62)
c.line([(1300, 510), (1134, 510)], label='rules\nevaluated', lsize=16, loff=(0, -26))
c.line([(1370, 550), (1370, 600), (1450, 600), (1450, 554)], label='new size', lpos=.5, loff=(0, 18))
c.line([(980, 550), (980, 600), (1060, 600), (1060, 554)], label='change pack / space', lpos=.5, loff=(0, 18))
RED = (192, 57, 43)
for x in (240, 630, 1020): c.line([(x, 258), (x, 340)], col=RED, head=False)
c.line([(240, 340), (1020, 340)], col=RED, head=False)
c.line([(240, 340), (240, 466)], col=RED); c.text((520, 362), '[error] unreadable video, out of memory', 17, False, RED)
st(130, 470, 'Failed')
c.d.ellipse((230, 650, 270, 690), outline=INK, width=3); c.d.ellipse((239, 659, 261, 681), fill=INK)
c.line([(240, 550), (240, 646)], label='run deleted', loff=(70, 0))
c.d.ellipse((600, 490, 640, 530), outline=INK, width=3); c.d.ellipse((609, 499, 631, 521), fill=INK)
c.line([(910, 510), (644, 510)], label='session ends', loff=(0, -16))
c.save('d_state.png')

# ---------- 8. Sequence diagram (UML 2.5) ----------
c = C(1750, 1080, 'Sequence diagram: process a video and assess it')
names = [':User', ':ReviewApp', ':pipeline_video', ':VGGT-Omega', ':Grounding', ':measure_geometry', ':rules']
lx = [120 + i * 252 for i in range(7)]
for i, (x, n) in enumerate(zip(lx, names)):
    if i == 0:
        d = c.d; d.ellipse((x - 16, 70, x + 16, 102), outline=NAVY, width=3); d.line((x, 102, x, 135), fill=NAVY, width=3); d.line((x - 24, 115, x + 24, 115), fill=NAVY, width=3)
        d.line((x, 135, x - 18, 158), fill=NAVY, width=3); d.line((x, 135, x + 18, 158), fill=NAVY, width=3); c.text((x, 172), 'Inspector', 18, True)
    else:
        c.box(x - 115, 95, 230, 60, n, (225, 232, 240), NAVY, 18)
    c.line([(x, 185 if i == 0 else 155), (x, 1050)], col=(170, 180, 190), w=2, dash=True, head=False)
def act_bar(i, y0, y1): c.d.rectangle((lx[i] - 8, y0, lx[i] + 8, y1), fill='white', outline=NAVY, width=2)
act_bar(1, 215, 1020); act_bar(2, 270, 600); act_bar(3, 370, 440); act_bar(4, 490, 560); act_bar(5, 720, 790); act_bar(6, 860, 930)
msgs = [(0, 1, 220, 'upload(video, space)'), (1, 2, 275, 'run(video, frames=36)'), (2, 2, 315, 'extract()  sharpest frames'),
        (2, 3, 375, 'reconstruct(frames)'), (3, 2, 435, 'cameras, depth, points', 1), (2, 4, 495, 'detect_ground(frames, prompts)'), (4, 2, 555, 'instances, doors', 1),
        (2, 1, 595, 'run folder', 1), (0, 1, 670, 'set_scale(door, 210 cm)'), (1, 5, 725, 'export_report(run, reference)'), (5, 1, 785, 'measurements (m)', 1),
        (0, 1, 820, 'open Assessment'), (1, 6, 865, 'evaluate_rules(pack, meas, obs, space)'), (6, 1, 925, 'findings', 1), (1, 0, 1000, 'report + evidence frames', 1)]
for m in msgs:
    a, b, y, t = m[:4]; ret = len(m) > 4
    if a == b:
        x = lx[a] + 8; c.line([(x, y - 12), (x + 50, y - 12), (x + 50, y + 12), (x + 4, y + 12)]); c.text((x + 60, y), t, 17, False, INK, 'lm')
    else:
        xa = lx[a] + (8 if b > a else -8); xb = lx[b] + (-9 if b > a else 9)
        c.line([(xa, y), (xb, y)], dash=ret, label=t, lsize=17)
c.save('d_sequence.png')
print('ok')
