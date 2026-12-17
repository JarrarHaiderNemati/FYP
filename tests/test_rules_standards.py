import json
import unittest
from pathlib import Path

from rules import evaluate_rules, html_report

ROOT = Path(__file__).resolve().parents[1]
DOUBLE = dict(id='d', name='Closed double door 1', kind='closed door', leaves=2, width_m=1.94, height_m=2.13)
NARROW = dict(id='n', name='Closed double door 2', kind='closed door', leaves=2, width_m=1.60, height_m=2.13)


def obs(**answers):
    return dict(answers={k: dict(answer=v, agreement=1.0, frames=[0], sources=['x']) for k, v in answers.items()})


class StandardsRuleTests(unittest.TestCase):
    def test_per_leaf_clear_width_and_citation(self):
        rule = dict(id='w', type='measurement', source='automatic', kind='closed door', field='width_m',
                    per_leaf=True, subtract_m=0.06, op='>=', limit=0.815, select='largest',
                    standard='ADA 2010 Standards', clause='404.2.3')
        ok = evaluate_rules(dict(rules=[rule]), dict(automatic_doorways=dict(results=[DOUBLE])))['findings'][0]
        self.assertEqual(ok['status'], 'PASS')
        self.assertAlmostEqual(ok['value'], 1.94 / 2 - 0.06, places=3)
        self.assertEqual((ok['clause'], ok['condition_rating']), ('404.2.3', '1'))
        bad = evaluate_rules(dict(rules=[rule]), dict(automatic_doorways=dict(results=[NARROW])))['findings'][0]
        self.assertEqual(bad['status'], 'FAIL')   # 0.80 - 0.06 = 0.74 < 0.815

    def test_severity_sets_condition_rating(self):
        rules = [dict(id='wire', type='observation', question='w', pass_if='no', severity='Life-Threatening'),
                 dict(id='trip', type='observation', question='t', pass_if='no', severity='Moderate'),
                 dict(id='unclear', type='observation', question='u', pass_if='no')]
        report = evaluate_rules(dict(rules=rules), {}, obs(w='yes', t='yes', u='unclear'))
        ratings = {f['id']: f['condition_rating'] for f in report['findings']}
        self.assertEqual(ratings, {'wire': '3', 'trip': '2', 'unclear': 'NI'})

    def test_space_type_filters_rules_and_groups(self):
        rules = [dict(id='res', type='observation', question='q', pass_if='no', applies_to=['residential']),
                 dict(id='any', type='observation', question='q', pass_if='no'),
                 dict(id='grp', type='all', rules=['res', 'any']),
                 dict(id='only_res', type='all', rules=['res'])]
        report = evaluate_rules(dict(rules=rules), {}, obs(q='no'), space='commercial')
        status = {f['id']: f['status'] for f in report['findings']}
        self.assertEqual(status, {'any': 'PASS', 'grp': 'PASS', 'only_res': 'NOT ASSESSABLE'})
        self.assertEqual([n['id'] for n in report['not_applicable']], ['res'])
        self.assertIn('Not applicable', html_report(report))

    def test_upper_bound_only_decides_when_both_bounds_agree(self):
        def run(width):
            door = dict(DOUBLE, width_m=width)
            rule = dict(id='w', type='measurement', source='automatic', kind='closed door', field='width_m',
                        per_leaf=True, subtract_m=0.06, op='>=', limit=0.815, bound='upper', bound_allowance_m=0.12)
            return evaluate_rules(dict(rules=[rule]), dict(automatic_doorways=dict(results=[door])))['findings'][0]
        self.assertEqual(run(1.94)['status'], 'NOT ASSESSABLE')   # 0.79..0.91 straddles 0.815
        self.assertEqual(run(2.30)['status'], 'PASS')             # lower bound 0.97 clears it
        self.assertEqual(run(1.50)['status'], 'FAIL')             # even upper bound 0.69 misses it
        self.assertAlmostEqual(run(1.94)['lower_bound'], 0.79, places=3)

    def test_manual_prefix_and_divide(self):
        rule = dict(id='m', type='measurement', source='manual', name_prefix='door width (leaves',
                    divide_by=2, subtract_m=0.06, op='>=', limit=0.815)
        measurements = dict(measurements=[dict(name='door width (leaves, frame 12)', value=2.0)])
        f = evaluate_rules(dict(rules=[rule]), measurements)['findings'][0]
        self.assertEqual(f['status'], 'PASS')
        self.assertAlmostEqual(f['value'], 0.94, places=3)

    def test_shipped_standards_pack_is_valid(self):
        pack = json.loads((ROOT / 'rule_packs/standards_v1.json').read_text())
        for rule in pack['rules']:
            if rule['type'] == 'observation':
                self.assertIn(rule['question'], pack['questions'])
            if rule['type'] != 'all':
                self.assertTrue(rule.get('standard'), rule['id'])
        report = evaluate_rules(pack, {}, None, space='residential')
        self.assertEqual(report['summary']['PASS'], 0)   # no evidence never passes

    def test_shipped_pakistan_pack_is_valid(self):
        pack = json.loads((ROOT / 'rule_packs/pakistan_bcp2016.json').read_text())
        ids = {r['id'] for r in pack['rules']}
        for rule in pack['rules']:
            if rule['type'] == 'observation':
                self.assertIn(rule['question'], pack['questions'])
            if rule['type'] == 'all':
                self.assertTrue(set(rule['rules']) <= ids, rule['id'])
            else:
                self.assertIn('Building Code of Pakistan', rule['standard'])
                self.assertTrue(rule.get('clause'), rule['id'])
        for space in ('residential', 'commercial'):
            self.assertEqual(evaluate_rules(pack, {}, None, space=space)['summary']['PASS'], 0)
        # door 0.87 m leaf minus 60 mm stop = 0.81 m: inside the 4% band, so not decided
        door = dict(measurements=[dict(name='door width (leaves, frame 3)', value=1.74)])
        rule = next(r for r in pack['rules'] if r['id'] == 'bcp_door_width_leaf')
        self.assertEqual(evaluate_rules(dict(rules=[rule]), door)['findings'][0]['status'], 'NOT ASSESSABLE')
        riser = dict(measurements=[dict(name='riser height', value=0.25)])
        rule = next(r for r in pack['rules'] if r['id'] == 'bcp_riser_house')
        self.assertEqual(evaluate_rules(dict(rules=[rule]), riser)['findings'][0]['status'], 'FAIL')

    def test_shipped_defense_pack_is_valid(self):
        pack = json.loads((ROOT / 'rule_packs/defense_bcp_nspire.json').read_text())
        ids = {r['id'] for r in pack['rules']}
        for rule in pack['rules']:
            if rule['type'] == 'observation':
                self.assertIn(rule['question'], pack['questions'])
            if rule['type'] == 'all':
                self.assertTrue(set(rule['rules']) <= ids, rule['id'])
            else:
                self.assertTrue(rule.get('standard') and rule.get('clause'), rule['id'])
        for space in ('residential', 'commercial'):
            self.assertEqual(evaluate_rules(pack, {}, None, space=space)['summary']['PASS'], 0)
        # the visual checks answered "no" pass; a damp stain fails
        obs = dict(answers={q: dict(answer='no', agreement=1.0) for q in pack['questions']})
        obs['answers']['moisture_stain'] = dict(answer='yes', agreement=1.0)
        found = {f['id']: f['status'] for f in evaluate_rules(pack, {}, obs, space='residential')['findings']}
        self.assertEqual(found['nspire_exposed_wiring'], 'PASS')
        self.assertEqual(found['moisture_free'], 'FAIL')



class LowerBoundTests(unittest.TestCase):
    def test_lower_bound_passes_but_never_fails(self):
        rule = dict(id='h', type='measurement', source='manual', name_prefix='room height', op='>=', limit=2.59)
        def run(v):
            m = dict(measurements=[dict(name='room height (automatic)', value=v, bound='lower')])
            return evaluate_rules(dict(rules=[rule]), m)['findings'][0]['status']
        self.assertEqual(run(3.0), 'PASS')
        self.assertEqual(run(2.1), 'NOT ASSESSABLE')


if __name__ == '__main__':
    unittest.main()
