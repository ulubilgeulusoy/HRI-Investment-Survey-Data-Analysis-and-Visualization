import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from reliability import analyze, correlation_p, load_csv


def items(count):
    return [dict(index=i, label='item{}'.format(i), reverse=False, minimum=0, maximum=100,
                 weight=1, half='A' if i % 2 == 0 else 'B') for i in range(count)]


class ReliabilityTests(unittest.TestCase):
    def test_identical_items(self):
        result = analyze([[str(i)]*4 for i in range(1, 7)], items(4))
        self.assertAlmostEqual(result['alpha'], 1)
        self.assertAlmostEqual(result['spearman_brown'], 1)
        self.assertAlmostEqual(result['average_inter_item_r'], 1)
        self.assertEqual(result['items'][0]['corrected_p'], 0)

    def test_alpha_known_covariance(self):
        # Three mutually orthogonal centered columns: alpha = zero.
        result = analyze([['1', '1', '1'], ['1', '3', '3'],
                          ['3', '1', '3'], ['3', '3', '1']], items(3))
        self.assertAlmostEqual(result['alpha'], 0)
        self.assertAlmostEqual(result['items'][0]['item_total_r'], 1/math.sqrt(3))
        self.assertAlmostEqual(result['items'][0]['corrected_r'], 0)

    def test_pearson_p_values(self):
        self.assertAlmostEqual(correlation_p(0.5, 10), 0.14111328125, places=11)
        self.assertAlmostEqual(correlation_p(-0.5, 10), 0.14111328125, places=11)
        self.assertAlmostEqual(correlation_p(0.5, 3), 2/3, places=11)
        self.assertEqual(correlation_p(0, 12), 1)
        self.assertIsNone(correlation_p(None, 12))

    def test_reverse_and_weighted_score(self):
        selected = items(2)
        selected[1].update(reverse=True, weight=3)
        result = analyze([['10', '90'], ['20', '80'], ['30', '70']], selected, 'weighted mean')
        self.assertEqual(result['totals'], [10, 20, 30])
        self.assertAlmostEqual(result['alpha'], 1)

    def test_missing_and_constants(self):
        rows = [['1', '2'], ['2', '2'], ['3', '2'], ['', '2']]
        result = analyze(rows, items(2))
        self.assertEqual(result['excluded'], 1)
        self.assertIsNone(result['items'][1]['corrected_r'])
        imputed = analyze(rows, items(2), missing='item mean')
        self.assertEqual(imputed['n'], 4)
        self.assertEqual(imputed['matrix'][-1], [2, 2])

    def test_bad_values_and_sample(self):
        with self.assertRaises(ValueError):
            analyze([['NaN', '1']]*3, items(2))
        with self.assertRaises(ValueError):
            analyze([['101', '1']]*3, items(2))
        with self.assertRaises(ValueError):
            analyze([['1', '1']]*2, items(2))

    def test_text_mapping_and_custom_split(self):
        selected = items(2)
        result = analyze([['low', 'low'], ['middle', 'middle'], ['high', 'high']], selected,
                         split='custom', text_map={'low': 1, 'middle': 2, 'high': 3})
        self.assertEqual(result['totals'], [1, 2, 3])
        selected[1]['half'] = 'A'
        with self.assertRaises(ValueError):
            analyze([['1', '1']]*3, selected, split='custom')

    def test_csv_layouts(self):
        for content, expected in [('a,b\n1,2\n3,4\n', 2),
                                  ('a,b\nQuestion A,Question B\n"{""ImportId"":""a""}",id\n1,2\n', 1)]:
            fd, path = tempfile.mkstemp(suffix='.csv')
            os.close(fd)
            try:
                with open(path, 'w', encoding='utf-8') as handle:
                    handle.write(content)
                self.assertEqual(len(load_csv(path)[2]), expected)
            finally:
                os.unlink(path)


if __name__ == '__main__':
    unittest.main()
