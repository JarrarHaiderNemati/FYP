import unittest
from vlm_photo_eval import score


class PhotoEvalTests(unittest.TestCase):
    def test_score_counts(self):
        rows = [dict(question='q', truth='yes', answer='yes'), dict(question='q', truth='yes', answer='no'),
                dict(question='q', truth='no', answer='yes'), dict(question='q', truth='no', answer='no'),
                dict(question='q', truth='no', answer='unclear')]
        t = score(rows)['total']
        self.assertEqual((t['tp'], t['fn'], t['fp'], t['tn'], t['unclear']), (1, 1, 1, 1, 1))
        self.assertEqual((t['accuracy_decided'], t['false_alarm_rate'], t['recall']), (.5, .5, .5))


if __name__ == '__main__':
    unittest.main()
