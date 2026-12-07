import unittest

import queries


def rows():
    return [
        {'edition': '2021-05', 'page': '10', 'description': 'A',
         'S7-300': '✓', 'S7-1200': '—', 'review': 'DRAFT'},
        {'edition': '2021-05', 'page': '11', 'description': 'B',
         'S7-300': '—', 'S7-1200': '✓', 'review': 'DRAFT'},
        {'edition': '2021-05', 'page': '12', 'description': 'C',
         'S7-300': '(✓)', 'S7-1200': '—', 'review': 'DRAFT'},
    ]


class CpuDeltaTests(unittest.TestCase):
    def test_source_only(self):
        out = queries.cpu_delta_rows(rows(), 'S7-300', 'S7-1200', ['2021-05'], 'source only')
        self.assertEqual([r['description'] for r in out], ['A', 'C'])

    def test_target_only(self):
        out = queries.cpu_delta_rows(rows(), 'S7-300', 'S7-1200', ['2021-05'], 'target only')
        self.assertEqual([r['description'] for r in out], ['B'])

    def test_both_directions(self):
        out = queries.cpu_delta_rows(rows(), 'S7-300', 'S7-1200', ['2021-05'], 'both')
        self.assertEqual({r['description'] for r in out}, {'A', 'B', 'C'})

    def test_restricted_mark_is_still_positive(self):
        out = queries.cpu_delta_rows(rows(), 'S7-300', 'S7-1200', ['2021-05'], 'source only')
        self.assertIn('C', [r['description'] for r in out])

    def test_same_cpu_returns_empty(self):
        self.assertEqual(queries.cpu_delta_rows(rows(), 'S7-300', 'S7-300'), [])

    def test_missing_column_is_skipped(self):
        out = queries.cpu_delta_rows(
            [{'edition': '2025-02', 'page': '10', 'description': 'A',
              'S7-400': '✓', 'S7-1200': '—'}],
            'S7-400', 'S7-1200', ['2025-02'], 'source only')
        self.assertEqual(out, [])

    def test_shared_1500_column_is_used_for_2025(self):
        rows = [{'edition': '2025-02', 'page': '18', 'description': 'SR',
                 'S7-1200': '—', 'S7-1500 / G2 (shared)': '✓'}]
        out = queries.cpu_delta_rows(rows, 'S7-1500', 'S7-1200', ['2025-02'], 'source only')
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['shared'], 'yes')

    def test_same_shared_column_is_skipped(self):
        rows = [{'edition': '2025-02', 'page': '18', 'description': 'SR',
                 'S7-1200': '—', 'S7-1500 / G2 (shared)': '✓'}]
        self.assertEqual(queries.cpu_delta_rows(rows, 'S7-1500', queries.SHARED_CPU, ['2025-02'], 'both'), [])

    def test_duplicate_rows_are_collapsed(self):
        row = rows()[0]
        out = queries.cpu_delta_rows([row, dict(row)], 'S7-300', 'S7-1200', ['2021-05'], 'source only')
        self.assertEqual(len(out), 1)


if __name__ == '__main__':
    unittest.main()
