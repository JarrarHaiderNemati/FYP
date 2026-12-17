"""Review app: phone video -> 3D map -> measurements -> PASS / FAIL / NOT ASSESSABLE.

Run:  .venv/bin/streamlit run app.py
Every number shown comes from the same scripts used on the command line
(diagnose_reconstruction, measure_geometry, rules, vlm_observe), so the app adds no
new maths: it only runs them and shows their evidence together.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


def _use_local_ollama():
    """If no VLM is configured and Ollama is running with Qwen2.5-VL, use it."""
    if os.environ.get('VLM_BASE_URL'):
        return
    import urllib.request
    try:
        with urllib.request.urlopen('http://localhost:11434/api/tags', timeout=1) as r:
            names = [m['name'] for m in json.load(r).get('models', [])]
    except Exception:
        return
    if 'qwen2.5vl:7b' in names:
        os.environ.update(VLM_BASE_URL='http://localhost:11434/v1', VLM_MODEL='qwen2.5vl:7b', VLM_API_KEY='ollama')


_use_local_ollama()

ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT / 'outputs'
UPLOADS = ROOT / 'inputs' / 'uploads'
RULE_PACKS = ROOT / 'rule_packs'
STATUS_COLOUR = {'PASS': '#1f8a4c', 'FAIL': '#c0392b', 'NOT ASSESSABLE': '#a07a12'}

st.set_page_config(page_title='3D Visual Compliance', layout='wide')


# ---------- helpers ----------
def runs():
    from diagnose_reconstruction import predictions_path
    found = [p for p in OUTPUTS.iterdir() if (p / 'scene.json').is_file() and predictions_path(p).is_file()] \
        if OUTPUTS.is_dir() else []
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


@st.cache_data(show_spinner='Scoring reconstruction quality…')
def quality(run_path, mtime):
    from diagnose_reconstruction import diagnose
    return diagnose(run_path)


@st.cache_data
def scene(run_path, mtime):
    return json.loads((Path(run_path) / 'scene.json').read_text())


@st.cache_data(show_spinner='Measuring every detected object…')
def object_size_table(run_path, mtime, metres_per_unit):
    from measure_geometry import load_run
    from room_geometry import object_sizes
    return object_sizes(load_run(run_path), metres_per_unit)


def frame_image(run, index):
    original = run / 'inputs' / f'{index:04d}.png'
    return original if original.is_file() else run / 'frames' / f'frame_{index:04d}.png'


def source_label(source):
    """'video.mov#t=12.3s' -> 't=12.3s'; a photo path -> its file name."""
    return 't=' + source.split('#t=')[-1] if '#t=' in source else Path(source).name


def thumbnails(run, indices, width, info):
    columns = st.columns(max(len(indices), 1))
    for column, i in zip(columns, indices):
        column.image(str(frame_image(run, i)), width=width, caption=source_label(info['frames'][i]['source']))


def verdict(error_pct):
    if error_pct is None:
        return 'unknown', '#888'
    if error_pct < 2:
        return 'Good — usable for measurement', STATUS_COLOUR['PASS']
    if error_pct < 5:
        return 'Usable — expect larger measurement error', STATUS_COLOUR['NOT ASSESSABLE']
    return 'Poor — re-capture recommended', STATUS_COLOUR['FAIL']


def badge(status):
    return (f'<span style="background:{STATUS_COLOUR.get(status, "#666")};color:white;padding:2px 8px;'
            f'border-radius:6px;font-weight:600">{status}</span>')


def latest_measurements(run):
    candidates = sorted(run.glob('metric_results*/measurements.json'), key=lambda p: p.stat().st_mtime)
    return candidates[-1] if candidates else None


# ---------- sidebar ----------
st.sidebar.title('3D Visual Compliance')
mode = st.sidebar.radio('Mode', ['Review a run', 'Process a new video'])

if mode == 'Process a new video':
    st.header('Process a new walkthrough video')
    st.markdown('Film with the **0.5× (wide) lens** indoors, phone upright, walking slowly around the room (not turning on the spot), '
                '30–60 s, nobody in the shot. Copy the original file — not via WhatsApp.')
    upload = st.file_uploader('Video file', type=['mov', 'mp4', 'm4v'])
    c1, c2, c3 = st.columns(3)
    frames = c1.slider('Frames to use', 12, 36, 36, help='36 sharpest frames is the tested setting (about 5 GB of memory).')
    space = c2.selectbox('Type of space', ['residential', 'commercial'],
                         help='Chooses which objects to look for and which rules apply.')
    name = c3.text_input('Run name', value=Path(upload.name).stem.lower().replace(' ', '_') if upload else '')
    if upload and name and st.button('Build 3D map and detect objects', type='primary'):
        output = OUTPUTS / name.strip().replace(' ', '_')
        if output.exists():
            st.error(f'{output.name} already exists — choose another run name.')
            st.stop()
        UPLOADS.mkdir(parents=True, exist_ok=True)
        video = UPLOADS / upload.name
        video.write_bytes(upload.getbuffer())
        command = [sys.executable, str(ROOT / 'pipeline_video.py'), str(video), '--output', str(output),
                   '--frames', str(frames), '--space', space]
        with st.status('Building the 3D map with VGGT-Omega, then finding objects (about 5 minutes)…', expanded=True) as status:
            log = st.empty()
            lines = []
            process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                if line.startswith('   Saved results to'):
                    continue
                lines.append(line.rstrip())
                log.code('\n'.join(lines[-15:]))
            if process.wait() == 0:
                st.session_state['run_name'] = output.name
                status.update(label='Done — switch to "Review a run"; the new run is selected', state='complete')
            else:
                status.update(label='Processing failed — see the log above', state='error')
    st.stop()

available = runs()
if not available:
    st.info('No runs yet. Use "Process a new video".')
    st.stop()
names = [p.name for p in available]
default = names.index(st.session_state['run_name']) if st.session_state.get('run_name') in names else 0
run = st.sidebar.selectbox('Run', available, index=default, format_func=lambda p: p.name)
space_file = run / 'space.txt'
run_space = space_file.read_text().strip() if space_file.is_file() else 'commercial'
mtime = (run / 'scene.json').stat().st_mtime
info = scene(str(run), mtime)
st.sidebar.caption(f'{len(info["frames"])} frames · source: {Path(info["frames"][0]["source"].split("#")[0]).name}')

tab_overview, tab_map, tab_measure, tab_assess = st.tabs(['Overview & quality', '3D map', 'Measurements', 'Assessment'])

# ---------- overview ----------
with tab_overview:
    st.subheader(run.name)
    picks = sorted({int(i * (len(info['frames']) - 1) / 7) for i in range(8)})
    thumbnails(run, picks, 140, info)
    q = quality(str(run), mtime)
    mv = q.get('multiview_consistency') or {}
    error = mv.get('median_rel_depth_error_pct')
    text, colour = verdict(error)
    st.markdown(f'### Reconstruction quality: <span style="color:{colour}">{text}</span>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('Multi-view error', f'{error}%' if error is not None else '—',
              help='Points from one frame reprojected into another; median relative depth difference. '
                   'Reference: official VGGT example 0.3%.')
    c2.metric('Frames', q['frames'])
    c3.metric('Real image area', f'{100 * (q["real_image_area_fraction"] or 0):.0f}%',
              help='Below 100% means padding (portrait video in pad mode).')
    c4.metric('Floor flatness', f'{q["dominant_plane"]["rms_residual_pct_of_scene"]}%')
    labels = [l['label'] for l in info.get('labels', []) if l['label'] != 'unlabelled']
    st.markdown('**Detected categories:** ' + (', '.join(labels) if labels else 'none'))

# ---------- 3D map ----------
with tab_map:
    choice = st.radio('View', ['Objects (instances)', 'Categories'], horizontal=True)
    viewer = run / ('grounding/viewer.html' if choice.startswith('Objects') else 'viewer.html')
    if viewer.is_file():
        st.caption('Drag to rotate, scroll to zoom. Units are relative until calibrated.')
        components.html(viewer.read_text(), height=760, scrolling=True)
    else:
        st.warning('No viewer for this run.')

# ---------- measurements ----------
with tab_measure:
    st.markdown('#### Set the scale with one known size')
    st.caption('The 3D model has the right shape but no units. Tell it the real size of one detected door and every '
               'measurement in the room is converted to metres.')
    auto_path = run / 'measurements' / 'automatic_doorways.json'
    doors = [r for r in json.loads(auto_path.read_text())['results']
             if r.get('status') == 'CANDIDATE' and r.get('height_relative')] if auto_path.is_file() else []
    if not doors:
        st.info('No door was measured automatically in this run; use the measurement page below instead.')
    else:
        q1, q2, q3 = st.columns([2, 1, 1])
        door = q1.selectbox('Door', doors, format_func=lambda r: f"{r['name']} ({r.get('consistent_views', 1)} views)")
        dimension = q2.radio('I know its', ['height', 'width'], horizontal=True)
        known = q3.number_input('Real size (cm)', min_value=30.0, max_value=400.0,
                                value=210.0 if dimension == 'height' else 90.0, step=1.0)
        views = [v for v in door['observations'] if v.get('status') == 'CANDIDATE'][:3]
        pictures = [run / 'measurements' / f"frame_{v['frame']:04d}_closed_{v.get('detection_indices', [0])[0]:02d}.png" for v in views]
        pictures = [str(p) for p in pictures if p.is_file()]
        if pictures:
            st.image(pictures, width=170, caption=['outline used'] * len(pictures))
        if st.button('Set scale and measure', type='primary'):
            from measure_geometry import export_report, load_run
            data = load_run(run)
            selections = dict(schema_version=1, scene_id=data['scene_id'], measurements=[],
                              reference_object=dict(id=door['id'], dimension=dimension, length_m=known / 100))
            target = run / f'metric_results_{time.strftime("%Y%m%d_%H%M%S")}'
            try:
                export_report(data, selections, target)
                st.success('Scale set. Measurements are now in metres.')
            except (ValueError, KeyError, TypeError) as error:
                st.error(f'Could not set the scale: {error}')
    ids_file = run / 'grounding/instance_ids.npy'
    with st.expander('No door, or want another reference? Set the scale from any detected object', expanded=not doors):
        objects = [r for r in object_size_table(str(run), ids_file.stat().st_mtime if ids_file.is_file() else 0, None)
                   if r['views'] >= 2] if ids_file.is_file() else []
        if not objects:
            st.info('No object was seen in two or more views.')
        else:
            o1, o2, o3 = st.columns([2, 1, 1])
            chosen = o1.selectbox('Object', objects, key='ref_object',
                                  format_func=lambda r: f"{r['label']} #{r['id']} ({r['views']} views)")
            dim = o2.radio('I know its', ['width', 'depth', 'height'], horizontal=True, key='ref_dim')
            size_cm = o3.number_input('Real size (cm)', min_value=5.0, max_value=1000.0, value=100.0, step=1.0, key='ref_cm')
            ev = next(i for i in json.loads((run / 'grounding/instances.json').read_text())['instances']
                      if i['id'] == chosen['id'])['evidence']
            pics = [e['source'] for e in ev if Path(e['source']).is_file()][:3]
            if pics:
                st.image(pics, width=150, caption=[f'{chosen["label"]} #{chosen["id"]}'] * len(pics))
            st.caption('Width = longer side seen from above, depth = shorter side, height = floor direction. '
                       'Pick a flat or box-shaped object that was filmed from several sides; measure it with a tape.')
            if st.button('Set scale from this object', type='primary'):
                from measure_geometry import export_report, load_run
                data = load_run(run)
                selections = dict(schema_version=1, scene_id=data['scene_id'], measurements=[],
                                  reference_object=dict(instance_id=chosen['id'], dimension=dim, length_m=size_cm / 100))
                target = run / f'metric_results_{time.strftime("%Y%m%d_%H%M%S")}'
                try:
                    export_report(data, selections, target)
                    st.success('Scale set. Measurements are now in metres.')
                except (ValueError, KeyError, TypeError) as error:
                    st.error(f'Could not set the scale: {error}')
    st.divider()
    st.markdown('#### Measure anything else (optional)')
    page = run / 'measurements' / 'index.html'
    st.markdown('**1. Calibrate and pick points.** Open the measurement page, set one known length '
                '(e.g. a door width from a tape), add other measurements with their tape readings, '
                'then click **Download selections**.')
    if page.is_file() and st.button('Open measurement page in browser'):
        import webbrowser
        webbrowser.open(page.as_uri())
    st.markdown('**2. Upload the downloaded selections** to compute verified results.')
    selections = st.file_uploader('measurement_selections.json', type=['json'], key=f'sel_{run.name}')
    if selections is not None and st.button('Compute measurements', type='primary'):
        from measure_geometry import export_report, load_run
        target = run / f'metric_results_{time.strftime("%Y%m%d_%H%M%S")}'
        try:
            export_report(load_run(run), json.loads(selections.getvalue()), target)
            (target / 'selections_source.json').write_text(selections.getvalue().decode())
            st.success(f'Saved {target.relative_to(ROOT)}')
        except (ValueError, KeyError, TypeError) as error:
            st.error(f'Could not compute: {error}')
    path = latest_measurements(run)
    if path:
        report = json.loads(path.read_text())
        cal = report.get('calibration')
        if cal:
            st.markdown(f'Calibrated with **{cal["name"]} = {cal["length_m"]} m** '
                        f'({cal["metres_per_unit"]:.3f} m per model unit). Source: `{path.parent.name}`')
        rows = []
        for m in report['measurements']:
            row = {'Measurement': m['name'], 'Estimate': f'{m["value"]:.3f} {m["unit"]}' if m['value'] is not None else '—',
                   'Tape': m.get('ground_truth_m', m.get('ground_truth_degrees', '—')), 'Status': m['status']}
            if 'absolute_error' in m:
                row['Error'] = f'{100 * m["absolute_error"]:.1f} cm ({m["percent_error"]:.1f}%)' if m['unit'] == 'm' \
                    else f'{m["absolute_error"]:.1f}°'
            rows.append(row)
        if rows:
            st.markdown('#### Measurements')
            st.dataframe(rows, use_container_width=True, hide_index=True)
        auto = [r for r in (report.get('automatic_doorways') or {}).get('results', []) if r.get('width_m')]
        if auto:
            st.markdown('#### Automatic door sizes')
            st.dataframe([{'Object': r['name'], 'Width (m)': round(r['width_m'], 3),
                           'Height (m)': round(r['height_m'], 3) if r.get('height_m') else '—',
                           'Views agreeing': r.get('consistent_views', '—')} for r in auto],
                         use_container_width=True, hide_index=True)
            st.caption('Automatic door sizes follow the segmented outline; on dark doors that is usually the outer frame.')
        if cal:
            st.markdown('#### Approximate size of every detected object')
            ids_file = run / 'grounding/instance_ids.npy'
            sizes = object_size_table(str(run), ids_file.stat().st_mtime if ids_file.is_file() else 0,
                                      cal['metres_per_unit'])
            show_all = st.checkbox('Also show objects seen in only one view', value=False)
            shown = [r for r in sizes if show_all or r['views'] >= 2]
            if shown:
                st.dataframe([{'Object': f"{r['label']} #{r['id']}", 'Width (m)': round(r['width_m'], 2),
                               'Depth (m)': round(r['depth_m'], 2), 'Height (m)': round(r['height_m'], 2),
                               'Seen in views': r['views'], 'Reliability': r['reliability']} for r in shown],
                             use_container_width=True, hide_index=True)
                st.caption('Box around each object\'s 3D points, aligned with the floor (1st–99th percentile). '
                           'Approximate: objects seen from one side look too thin, and one real object can be split '
                           'into several pieces. Use the door sizes above or the measurement page for exact checks.')
            else:
                st.info('No object was seen in two or more views.')
        overlays = sorted((path.parent).glob('frame_*_*.png'))[:6]
        if overlays:
            st.image([str(p) for p in overlays], width=220, caption=[p.stem for p in overlays])
    else:
        st.info('No calibrated measurements for this run yet.')

# ---------- assessment ----------
with tab_assess:
    from rules import evaluate_rules, html_report
    packs = sorted(RULE_PACKS.glob('*.json'))
    a1, a2 = st.columns([3, 1])
    preferred = ([i for i, p in enumerate(packs) if p.stem == 'defense_bcp_nspire']
                 or [i for i, p in enumerate(packs) if p.stem == 'standards_v1'])
    pack_path = a1.selectbox('Rule pack', packs, index=preferred[0] if preferred else 0,
                             format_func=lambda p: json.loads(p.read_text()).get('name', p.stem))
    space = a2.selectbox('Type of space', ['residential', 'commercial'], index=0 if run_space == 'residential' else 1)
    pack = json.loads(pack_path.read_text())
    if pack.get('note'):
        st.caption(pack['note'])
    found_obs = sorted(run.glob('vlm_observations*.json'), key=lambda p: p.stat().st_mtime)
    obs_path = found_obs[-1] if found_obs else run / 'vlm_observations.json'
    configured = bool(os.environ.get('VLM_BASE_URL') and os.environ.get('VLM_MODEL'))
    c1, c2 = st.columns([3, 1])
    if obs_path.is_file():
        c1.success(f'Visual observations loaded ({json.loads(obs_path.read_text()).get("model", "VLM")}).')
    elif configured:
        if c2.button('Run Qwen-VL checks'):
            from vlm_observe import observe, openai_client
            with st.spinner('Asking the VLM about the source frames…'):
                result = observe(run, pack.get('questions', {}), openai_client(
                    os.environ['VLM_BASE_URL'], os.environ.get('VLM_API_KEY'), os.environ['VLM_MODEL']))
                result['model'] = os.environ['VLM_MODEL']
                obs_path.write_text(json.dumps(result, indent=2))
            st.rerun()
        c1.info('Qwen-VL endpoint configured; visual checks not run yet.')
    else:
        c1.warning('No Qwen-VL endpoint configured (VLM_BASE_URL, VLM_MODEL), so visual checks are NOT ASSESSABLE. '
                   'Set them in the terminal before starting the app.')
    measurements = json.loads(latest_measurements(run).read_text()) if latest_measurements(run) else {}
    with st.expander('Inspection parameters: what is checked, the limit and the standard', expanded=False):
        param_rows = []
        for r in pack.get('rules', []):
            if r.get('type') not in ('measurement', 'observation'):
                continue
            applies = r.get('applies_to') or ['residential', 'commercial']
            param_rows.append({'Parameter': r['text'],
                               'How it is checked': 'Measured in 3D' if r['type'] == 'measurement' else 'Visual (Qwen-VL, 5 views, 75% agree)',
                               'Standard': f"{r.get('standard', '')} {r.get('clause', '')}".strip()[:70],
                               'Severity': r.get('severity', '—'),
                               'Applies to': ', '.join(applies),
                               'In this space': 'yes' if space in applies else 'no',
                               'Limit verified': 'yes' if r.get('verified', True) else 'to verify'})
        st.dataframe(param_rows, use_container_width=True, hide_index=True)
        st.caption(f"Decision rule: PASS / FAIL only when the value is clearly on one side of the limit "
                   f"(outside ±{pack.get('relative_uncertainty', .04):.0%}) or at least 75% of the views agree; "
                   "otherwise NOT ASSESSABLE. Missing evidence is never a PASS.")
    observations = json.loads(obs_path.read_text()) if obs_path.is_file() else None
    report = evaluate_rules(pack, measurements, observations, space=space)
    s = report['summary']
    st.markdown(f'### {s["PASS"]} PASS · {s["FAIL"]} FAIL · {s["NOT ASSESSABLE"]} NOT ASSESSABLE')
    for f in report['findings']:
        with st.container(border=True):
            st.markdown(f'{badge(f["status"])} &nbsp; **{f["text"]}**', unsafe_allow_html=True)
            if f.get('standard'):
                cite = f"{f['standard']} {f.get('clause', '')}".strip() + ('' if f.get('verified', True) else ' (limit to verify)')
                rating = {'1': 'condition 1 — no repair', '2': 'condition 2 — repair', '3': 'condition 3 — serious / urgent'}.get(
                    f.get('condition_rating'), 'not inspected')
                st.caption(f'{cite} · {rating}' + (f" · severity: {f['severity']}" if f.get('severity') else ''))
            st.write(f['reason'])
            if f.get('other_matching_objects_not_judged'):
                st.caption('Not judged by this rule: ' + ', '.join(map(str, f['other_matching_objects_not_judged'])))
            frames = [i for i in f.get('source_frames', []) if i < len(info['frames'])][:4]
            if frames:
                thumbnails(run, frames, 160, info)
            for line in f.get('explanations', [])[:3]:
                st.caption(line)
    if report.get('not_applicable'):
        st.caption('Not applicable to a ' + space + ' space: ' + ', '.join(r['id'] for r in report['not_applicable']))
    st.download_button('Download report (HTML)', html_report(report, run), file_name=f'{run.name}_assessment.html',
                       mime='text/html')
    st.download_button('Download report (JSON)', json.dumps(report, indent=2), file_name=f'{run.name}_assessment.json',
                       mime='application/json')
    st.caption(report['disclaimer'])
