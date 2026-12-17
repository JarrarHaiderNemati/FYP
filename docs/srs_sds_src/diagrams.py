from PIL import Image, ImageDraw, ImageFont
F = lambda s, b=False: ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf' if b else '/System/Library/Fonts/Supplemental/Arial.ttf', s)
NAVY, TEAL, AMBER, GREY, LIGHT = (11,42,63), (14,140,140), (249,157,38), (90,100,110), (232,244,244)
def box(d, x, y, w, h, title, sub, fill=LIGHT, edge=TEAL, tc=NAVY):
    d.rounded_rectangle((x,y,x+w,y+h), 14, fill=fill, outline=edge, width=3)
    d.text((x+w/2, y+h/2-(14 if sub else 0)), title, font=F(24,True), fill=tc, anchor='mm')
    if sub: d.text((x+w/2, y+h/2+18), sub, font=F(18), fill=GREY if tc==NAVY else tc, anchor='mm')
def arrow(d, a, b, col=NAVY):
    d.line((a,b), fill=col, width=4)
    import math; ang = math.atan2(b[1]-a[1], b[0]-a[0])
    p = [b, (b[0]-16*math.cos(ang-0.4), b[1]-16*math.sin(ang-0.4)), (b[0]-16*math.cos(ang+0.4), b[1]-16*math.sin(ang+0.4))]
    d.polygon(p, fill=col)

# 1. Architecture
im = Image.new('RGB', (1800, 1000), 'white'); d = ImageDraw.Draw(im)
d.text((40, 30), 'System architecture: phone video or photos to an evidence-backed report', font=F(32, True), fill=NAVY)
layers = [('Presentation layer', 100), ('Processing pipeline', 290), ('Assessment layer', 470), ('Data / evidence store', 840)]
for name, y in layers: d.text((40, y), name, font=F(20, True), fill=TEAL)
box(d, 40, 130, 520, 110, 'Streamlit review app', 'upload  ·  3D map  ·  measure  ·  report', NAVY, NAVY, 'white')
box(d, 640, 130, 520, 110, 'Measurement page (HTML/JS)', 'click points  ·  known length', NAVY, NAVY, 'white')
box(d, 1240, 130, 520, 110, 'Report export', 'HTML  ·  JSON with citations', NAVY, NAVY, 'white')
W, Y = 260, 330
steps = [('Frame selection', 'sharpest 36 frames'), ('VGGT-Omega', 'cameras · depth · 3D points'), ('Detect + segment', 'Grounding DINO + SAM'),
         ('2D-to-3D grounding', 'masks lifted, views fused'), ('Calibration', 'one known size → metres'), ('Geometry', 'doors · height · distance')]
xs = [40 + i*(W+32) for i in range(6)]
for x, (t, s) in zip(xs, steps): box(d, x, Y, W, 120, t, s)
for i in range(5): arrow(d, (xs[i]+W, Y+60), (xs[i+1]-4, Y+60))
box(d, 40, 510, 520, 90, 'Qwen2.5-VL (via Ollama API)', '5 frames per question, ≥75% agreement')
arrow(d, (300, 450), (300, 496))
box(d, 640, 660, 520, 120, 'Rule engine', 'standards pack  ·  ±4% band  ·  space type', (255,244,228), AMBER)
box(d, 1240, 660, 520, 120, 'Verdict per rule', 'PASS · FAIL · NOT ASSESSABLE + frames', (255,244,228), AMBER)
arrow(d, (560, 545), (700, 656)); arrow(d, (xs[5]+W/2, 450), (1000, 656)); arrow(d, (1160, 720), (1236, 720))
box(d, 640, 520, 520, 90, 'Rule pack (JSON)', 'Building Code of Pakistan · HUD NSPIRE', 'white', GREY)
arrow(d, (900, 610), (900, 656), GREY)
arrow(d, (1500, 660), (1500, 244))
for i, (t, s) in enumerate([('Video + frames', 'inputs/uploads/'), ('predictions.npz + PLY', 'scene geometry'), ('instances.json', 'labelled objects'), ('measurements.json', 'metric results'), ('report.json/html', 'verdicts + evidence')]):
    box(d, 40 + i*350, 870, 330, 90, t, s, 'white', GREY)
im.save('arch.png')

# 2. Use case
im = Image.new('RGB', (1500, 900), 'white'); d = ImageDraw.Draw(im)
d.text((40, 30), 'Use cases', font=F(32, True), fill=NAVY)
def actor(x, y, name):
    d.ellipse((x-22, y-90, x+22, y-46), outline=NAVY, width=4); d.line((x, y-46, x, y+10), fill=NAVY, width=4)
    d.line((x-40, y-20, x+40, y-20), fill=NAVY, width=4); d.line((x, y+10, x-30, y+60), fill=NAVY, width=4); d.line((x, y+10, x+30, y+60), fill=NAVY, width=4)
    d.text((x, y+90), name, font=F(22, True), fill=NAVY, anchor='mm')
d.rounded_rectangle((330, 90, 1170, 870), 20, outline=TEAL, width=3); d.text((750, 120), '3D Visual Compliance system', font=F(22, True), fill=TEAL, anchor='mm')
ucs = ['UC1 Upload video or photos', 'UC2 View 3D map and objects', 'UC3 Set scale with known size', 'UC4 Measure a distance',
       'UC5 Run standards assessment', 'UC6 Review evidence frames', 'UC7 Download report', 'UC8 Edit rule pack']
pos = []
for i, u in enumerate(ucs):
    y = 180 + i*85; d.ellipse((440, y-32, 1060, y+32), fill=LIGHT, outline=TEAL, width=3); d.text((750, y), u, font=F(21), fill=NAVY, anchor='mm'); pos.append(y)
actor(150, 380, 'Inspector / owner'); actor(1350, 600, 'Administrator')
for y in pos[:7]: d.line((195, 360, 440, y), fill=GREY, width=2)
d.line((1305, 580, 1060, pos[7]), fill=GREY, width=2); d.line((1305, 580, 1060, pos[4]), fill=GREY, width=2)
im.save('usecase.png')

# 3. Sequence of one assessment
im = Image.new('RGB', (1700, 1000), 'white'); d = ImageDraw.Draw(im)
d.text((40, 30), 'Sequence: video or photos in, report out', font=F(32, True), fill=NAVY)
lanes = ['User', 'Streamlit app', 'pipeline_video.py', 'VGGT-Omega', 'Grounding', 'Geometry', 'Rule engine']
lx = [110 + i*245 for i in range(7)]
for x, n in zip(lx, lanes):
    box(d, x-110, 90, 220, 60, n, None, NAVY, NAVY, 'white'); d.line((x, 150, x, 960), fill=(180,190,200), width=2)
msgs = [(0,1,'upload video, space type'), (1,2,'run pipeline'), (2,2,'pick 36 sharpest frames'), (2,3,'frames'), (3,2,'cameras, depth, points'),
        (2,4,'frames + 3D points'), (4,1,'labelled 3D objects, doors'), (0,1,'door height = 210 cm'), (1,5,'calibrate + measure'),
        (5,1,'measurements in metres'), (1,6,'evaluate standards pack'), (6,1,'PASS / FAIL / NOT ASSESSABLE'), (1,0,'report with evidence frames')]
for i, (a, b, t) in enumerate(msgs):
    y = 195 + i*58
    if a == b:
        d.line((lx[a], y, lx[a]+60, y, lx[a]+60, y+24, lx[a]+4, y+24), fill=NAVY, width=3); d.text((lx[a]+70, y+12), t, font=F(18), fill=GREY, anchor='lm')
    else:
        arrow(d, (lx[a], y), (lx[b], y), TEAL if b > a else AMBER); d.text(((lx[a]+lx[b])/2, y-14), t, font=F(18), fill=NAVY, anchor='mm')
im.save('sequence.png')
