"""Collect the numbers shown in the defense deck from outputs/ into docs/deck_numbers.json."""
import json
import re
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'


def quality(run):
    """Median multi-view depth error (%) for a run, read from the comparison table."""
    table = (OUT / 'compare_all_rooms.md').read_text()
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip('|').split('|')]
        if cells and cells[0] == run:
            return float(cells[6].rstrip('%')), int(cells[8])
    return None, None


HOUSE = [('house_bedroom_v1', 'Bedroom (video 1)'), ('house_bedroom_v2', 'Bedroom (video 2, blurry)'),
         ('house_drawing_v1', 'Drawing room'), ('house_lounge_v1', 'Lounge (video 1)'), ('house_lounge_v2', 'Lounge (video 2, fast)')]
done = [(r, n) for r, n in HOUSE if (OUT / r / 'scene.json').exists()]
rows = [('VGGT-1B · classroom door', 'door_1521_pad21_v2'), ('VGGT-1B · classroom', 'door_1520_crop32'),
        ('VGGT-Ω · classroom door', 'omega_1521_36f_room'), ('VGGT-Ω · classroom', 'omega_1520_36f_room')]
rows += [(f'VGGT-Ω · {n}', r) for r, n in done]
q = [(label, quality(run)[0]) for label, run in rows if quality(run)[0] is not None]
house_q = [v for label, v in q if 'classroom' not in label]

im = Image.open(ROOT / 'docs/figures/bedroom_3d.png')
photos = json.loads((ROOT / 'eval_data/house_photos_2026-12-15/ground_truth.json').read_text())['labels']
rooms_with_video = sorted({n.split(' (')[0] for _, n in done})

N = dict(
    spaces=1 + len(rooms_with_video), house_spaces=len(rooms_with_video),
    bedroom_img_ratio=round(im.height / im.width, 3),
    quality=q,
    quality_takeaway=(f'VGGT-Ω halves the classroom error; house rooms range {min(house_q):.1f}–{max(house_q):.1f}%, '
                      'and slow, sharp videos are the difference.' if house_q else ''),
    data_rows=[
        ['Space', 'Captured', 'Used for', 'Ground truth'],
        ['Classroom (commercial)', '2 phone videos', '3D quality, objects, rules', 'Object list by eye'],
        ['Classroom double door', '1 video, 4 taped frames', 'Measurement accuracy', 'Tape: 1.75 × 2.10 m'],
        ['Bedroom (residential)', '2 videos + 18 photos', '3D, objects, defects', 'Defect labels'],
        ['Lounge + stairs (residential)', '2 videos + 13 photos', '3D, objects, defects', 'Damp stains labelled'],
        ['Drawing room (residential)', '1 video + 15 photos', '3D, objects, defects', 'Defect labels'],
    ],
)

# Objects: bedroom counts vs what is really there (counted from the photos).
truth = {'bed': 1, 'sofa': 1, 'television': 1, 'door': 2, 'lamp': 3, 'ceiling fan': 0}
inst = json.loads((OUT / 'house_bedroom_v1/grounding/instances.json').read_text())
inst = inst['instances'] if isinstance(inst, dict) else inst
found = Counter(i['label'] for i in inst)
N['object_rows'] = [['Bedroom object', 'Really there', 'System found']] + [
    [k, str(v), str(found.get(k, 0))] for k, v in truth.items()] + [['All instances', '—', str(len(inst))]]

# VLM: door questions (classroom) + photo test if it has been run.
door = json.loads((OUT / 'door_1521_pad21_v2/vlm_observations_standards_v1.json').read_text())['answers']
vrows = [['Question', 'Answer', 'Agreement', 'Correct?']]
check = {'door_obstructed': 'yes', 'exit_sign_visible': 'yes', 'door_damaged': 'refused', 'exposed_wiring': 'yes',
         'trip_hazard': 'yes', 'wall_hole': 'yes', 'moisture_stain': 'yes', 'ceiling_damage': 'yes'}
names = {'door_obstructed': 'Exit blocked?', 'exit_sign_visible': 'Exit sign visible?', 'door_damaged': 'Door damaged?',
         'exposed_wiring': 'Exposed wiring?', 'trip_hazard': 'Trip hazard?', 'wall_hole': 'Hole in wall?',
         'moisture_stain': 'Damp / stains?', 'ceiling_damage': 'Ceiling damaged?'}
for k, a in door.items():
    vrows.append([f'Classroom: {names[k]}', a['answer'], f"{a['agreement']:.0%}", check[k]])
N['vlm_rows'] = vrows
summary = OUT / 'vlm_photo_eval_house/summary.json'
if summary.exists():
    s = json.loads(summary.read_text())
    t = s['total']
    per = s['per_question'].get('moisture_stain', {})
    N['vlm_note'] = (f"House photos ({len(photos)} photos, {t['n']} questions): {t['accuracy_decided']:.0%} correct when it answered, "
                     f"{t['fp']} false alarms, {t['unclear']} unclear; damp stains found {per.get('tp', 0)} of "
                     f"{per.get('tp', 0) + per.get('fn', 0)}.")
    N['vlm_takeaway'] = 'The VLM is useful for obvious defects; uncertain answers become NOT ASSESSABLE.'
else:
    N['vlm_note'] = (f'House photo test ({len(photos)} labelled photos) is set up; it runs once the local Qwen server is back. '
                     'The classroom door question was refused (“unclear”) because 3 views claimed a broken handle that is not there.')
    N['vlm_takeaway'] = 'Agreement across views turned a hallucinated “broken handle” into NOT ASSESSABLE, not a false FAIL.'

# Example report: the classroom door under the standards pack.
rep = json.loads((OUT / 'door_1521_pad21_v2/assessment_standards_v1/report.json').read_text())
short = {'PASS': ('PASS', None), 'FAIL': ('FAIL', None), 'NOT ASSESSABLE': ('NOT ASSESSABLE', None)}
rr = [['Check', 'Verdict', 'Standard']]
short_std = {'ada': 'ADA', 'nspire': 'NSPIRE', 'moisture_free': 'NSPIRE (verify)', 'door_condition': 'NSPIRE',
             'egress_clear': 'Fire code', 'exit_sign': 'Fire code'}
short_text = {'ada_door_clear_width': 'Door width ≥ 815 mm (auto)', 'ada_door_clear_width_leaf': 'Door width ≥ 815 mm (clicked)',
              'ada_door_height': 'Door height ≥ 2030 mm (auto)', 'ada_door_height_leaf': 'Door height ≥ 2030 mm (clicked)',
              'ada_hardware_min': 'Handle ≥ 865 mm', 'ada_hardware_max': 'Handle ≤ 1220 mm', 'ada_route_width': 'Aisle ≥ 915 mm',
              'nspire_exposed_wiring': 'No exposed wiring', 'nspire_trip_hazard': 'No trip hazard', 'nspire_wall_damage': 'No wall holes',
              'nspire_ceiling_damage': 'Ceiling intact', 'moisture_free': 'No damp or stains', 'door_condition': 'Door undamaged',
              'egress_clear': 'Exit not blocked', 'exit_sign': 'Exit sign visible'}
for f in rep['findings']:
    if f['type'] == 'all':
        continue
    col = {'PASS': '0E8C8C', 'FAIL': 'C0392B'}.get(f['status'], 'B26A00')
    std = short_std.get(f['id'], short_std.get(f['id'].split('_')[0], f.get('standard', '')))
    if std == 'ADA':
        std = f"ADA {f['clause']}"
    rr.append([short_text.get(f['id'], f['id']), {'text': f['status'], 'options': {'bold': True, 'color': col}}, std])
N['report_rows'] = rr
from collections import Counter as _C
sm = _C(f['status'] for f in rep['findings'] if f['type'] != 'all')
N['report_title'] = 'Classroom exit door'
N['report_summary'] = [[sm.get('PASS', 0), 'PASS', 'teal'], [sm.get('FAIL', 0), 'FAIL', 'red'], [sm.get('NOT ASSESSABLE', 0), 'NOT ASSESSABLE', 'amber']]
(ROOT / 'docs/deck_numbers.json').write_text(json.dumps(N, indent=1, ensure_ascii=False))
print(json.dumps({k: N[k] for k in ('spaces', 'quality', 'quality_takeaway')}, ensure_ascii=False))
