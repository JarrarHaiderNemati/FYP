import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from automatic_doorways import estimate_opening, find_doorways, calibrated_automatic
from measure_geometry import load_run, prepare_page, export_report


def fixture():
    y, x = np.indices((160, 120))
    xyz = np.stack([x * .02, y * .02 + x * .003, np.full(x.shape, 2.)], axis=-1)
    # A 0.82-unit inner jamb gap, with deeper background inside the aperture.
    xyz[20:140, 40:80, 2] = 3
    mask = np.zeros(x.shape, bool)
    mask[20:140, 35:85] = True
    mask[25:140, 40:80] = False
    return mask, xyz, np.ones(x.shape, bool)


class AutomaticDoorwayTests(unittest.TestCase):
    def test_inner_edges_and_perpendicular_width(self):
        mask, xyz, valid = fixture()
        result = estimate_opening(mask, xyz, valid, np.zeros(3))
        self.assertEqual(result['status'], 'CANDIDATE', result)
        self.assertAlmostEqual(result['width_relative'], .82, places=8)
        # Same image row is sheared in world height: endpoint Euclidean distance
        # would overestimate width. The perpendicular jamb separation stays .82.
        self.assertGreater(np.linalg.norm(xyz[70, 80] - xyz[70, 39]), .82)
        self.assertEqual(result['edge_mode'], 'inner frame edges')

    def test_filled_opening_rim_and_rotated_scene(self):
        mask, xyz, valid = fixture()
        mask[20:140, 40:80] = True
        result = estimate_opening(mask, xyz, valid, np.zeros(3))
        self.assertEqual(result['status'], 'CANDIDATE', result)
        self.assertAlmostEqual(result['width_relative'], 1.02)
        theta=.6
        rotation=np.array([[np.cos(theta), 0, np.sin(theta)], [0,1,0], [-np.sin(theta),0,np.cos(theta)]])
        shifted=xyz @ rotation.T + np.array([4,3,2])
        rotated=estimate_opening(mask, shifted, valid, np.array([4,3,2]))
        self.assertEqual(rotated['status'], 'CANDIDATE', rotated)
        self.assertAlmostEqual(rotated['width_relative'], result['width_relative'])

    def test_closed_obstructed_missing_pose_and_invalid_geometry_refused(self):
        mask, xyz, valid = fixture()
        closed=xyz.copy();closed[...,2]=2
        self.assertEqual(estimate_opening(mask,closed,valid,np.zeros(3))['status'], 'NOT ASSESSABLE')
        self.assertIn('Camera pose',estimate_opening(mask,xyz,valid)['reason'])
        valid[:]=False
        self.assertEqual(estimate_opening(mask,xyz,valid,np.zeros(3))['status'], 'NOT ASSESSABLE')

    def test_crop_padding_and_irregular_edges_refused(self):
        mask, xyz, valid = fixture()
        self.assertIn('boundary', estimate_opening(mask,xyz,valid,np.zeros(3),padding=(35,0,0,0))['reason'])
        irregular=mask.copy()
        for y in range(40,120,2):
            irregular[y,40:50]=True
        self.assertEqual(estimate_opening(irregular,xyz,valid,np.zeros(3))['status'], 'NOT ASSESSABLE')

    def make_run(self, root, label='door frame', second_factor=None):
        mask, xyz, valid = fixture()
        clouds=[xyz] if second_factor is None else [xyz,xyz*np.array([second_factor,1,1])]
        frames=[];evidence=[]
        for i in range(len(clouds)):
            directory=root/f'frame_{i}';directory.mkdir()
            Image.new('RGB',(120,160),(128,128,128)).save(directory/'rgb.png')
            Image.fromarray(mask.astype('uint8')*255).save(directory/'mask.png')
            (directory/'detections.json').write_text(json.dumps(dict(detections=[dict(label=label,
                confidence=.9,mask_score=.95,mask='mask.png',box_xyxy=[35,20,85,140])])))
            frames.append(dict(source=f'fixture_{i}.png',image=f'frame_{i}/rgb.png',
                detections=f'frame_{i}/detections.json',transform=dict(original_size=[120,160],
                resized_size=[120,160],crop_xyxy=[0,0,120,160],padding_ltrb=[0,0,0,0])))
            evidence.append(dict(frame=i,mask=f'frame_{i}/mask.png'))
        ext=np.concatenate([np.eye(3),np.zeros((3,1))],axis=1)
        np.savez(root/'predictions.npz',world_points=np.array(clouds),
            world_points_conf=np.ones((len(clouds),160,120)),images=np.full((len(clouds),3,160,120),128/255),
            extrinsic=np.stack([ext]*len(clouds)))
        (root/'scene.json').write_text(json.dumps(dict(predictions='predictions.npz',
            frames=frames,confidence_percentile=0)))
        (root/'grounding').mkdir()
        (root/'grounding/instances.json').write_text(json.dumps(dict(instances=[dict(id=1,evidence=evidence)])))
        return load_run(root)

    def test_saved_scene_automatic_calibration_overlay_and_report(self):
        with tempfile.TemporaryDirectory() as name:
            data=self.make_run(Path(name),second_factor=1.01)
            automatic=find_doorways(data)
            self.assertEqual(len(automatic['results']),1)
            self.assertEqual(automatic['results'][0]['consistent_views'],2)
            unscaled=calibrated_automatic(automatic,None)
            self.assertEqual(unscaled['results'][0]['status'],'NOT ASSESSABLE')
            # Reference is outside the opening and is distinct from measured width.
            selections=dict(schema_version=1,scene_id=data['scene_id'],reference=dict(
                points=[dict(frame=0,x=5,y=5),dict(frame=0,x=15,y=5)],length_m=.4),measurements=[])
            report=export_report(data,selections,Path(name)/'report')
            result=report['automatic_doorways']['results'][0]
            expected=.82*1.005*(.4/np.hypot(.2,.03))
            self.assertAlmostEqual(result['width_m'],expected)
            self.assertEqual(result['status'],'ESTIMATED')
            self.assertTrue((Path(name)/'report/frame_0000_door_00.png').is_file())
            page=prepare_page(data).read_text()
            self.assertIn('Automatic doorway widths',page)
            self.assertIn('edge_pixels',page)

    def test_cross_view_disagreement_and_door_leaf_labels_refused(self):
        with tempfile.TemporaryDirectory() as name:
            data=self.make_run(Path(name),second_factor=1.3)
            result=find_doorways(data)['results'][0]
            self.assertEqual(result['status'],'NOT ASSESSABLE')
            self.assertIn('disagree',result['reason'])
        with tempfile.TemporaryDirectory() as name:
            data=self.make_run(Path(name),label='door')
            result=find_doorways(data)['results'][0]
            self.assertEqual(result['status'],'NOT ASSESSABLE')
            self.assertIn('door leaf',result['reason'])


if __name__=='__main__':
    unittest.main()
