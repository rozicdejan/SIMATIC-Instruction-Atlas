import unittest
from unittest.mock import patch

import readiness
import review
from extract import SOURCES


def valid_row():
    return {
        'kind': 'instruction', 'description': 'Test instruction',
        'S7-300': '✓', 'S7-400': '✓', 'S7-1200': '✓', 'S7-1500': '✓',
        'LAD': 'TEST', 'FBD': '', 'STL': '', 'SCL': '', 'CFC': '',
        'notes': '', 'introduced_tia': '', 'introduced_s7_1200_fw': '',
        'introduced_s7_1500_fw': '', 'introduced_g2_fw': '',
        'version_evidence': '',
    }


class PageReadinessTests(unittest.TestCase):
    def test_unsaved_page_is_not_started(self):
        row = readiness.page_readiness('2017-12', 10, None, {'rows': 3, 'notes': ''})
        self.assertEqual(row['status'], 'Not started')
        self.assertEqual(row['rows'], 3)
        self.assertEqual(row['passes'], 0)

    def test_invalid_page_is_flagged(self):
        page = {
            'rows': [dict(valid_row(), description='', kind='bad')],
            'classification': 'Instruction / data tables',
            'notes': '',
            'passes': [],
        }
        row = readiness.page_readiness('2017-12', 10, page, {'notes': 'Extractor warning'})
        self.assertEqual(row['status'], 'Fix validation errors')
        self.assertIn('description required', row['issues'])
        self.assertIn('Extractor warning', row['issues'])

    def test_ignored_page_is_out_of_scope(self):
        page = {
            'rows': [], 'classification': 'No relevant tables',
            'notes': 'No table', 'passes': [], 'ignored': True,
            'scope_reason': 'No instruction table',
        }
        row = readiness.page_readiness('2017-12', 1, page)
        self.assertEqual(row['status'], 'Out of scope')
        summary = readiness.readiness_summary([row])
        self.assertEqual(summary['ignored'], 1)
        self.assertEqual(summary['done'], 0)

    def test_valid_page_without_passes_is_ready_for_pass_1(self):
        page = {
            'rows': [], 'classification': 'No relevant tables',
            'notes': 'No tables on this page.', 'passes': [],
        }
        row = readiness.page_readiness('2017-12', 1, page)
        self.assertEqual(row['status'], 'Ready for pass 1')
        self.assertEqual(row['passes'], 0)

    def test_pass_counts_map_to_statuses(self):
        state = {'source_sha256': 'abc', 'pages': {}}
        page = review.update_page(state, '2017-12', 10, [valid_row()],
                                  'Instruction / data tables', 'No footnotes')
        for count, expected in [(1, 'Ready for pass 2'),
                                (2, 'Ready for pass 3'),
                                (3, '3/3 done')]:
            page['passes'] = [
                {'number': i, 'reviewer': 'T', 'revision': review.revision(page), 'utc': 'x'}
                for i in range(1, count + 1)
            ]
            row = readiness.page_readiness('2017-12', 10, page)
            self.assertEqual(row['status'], expected)
            self.assertEqual(row['passes'], count)


class ReadinessRowsTests(unittest.TestCase):
    def test_every_source_page_is_reported(self):
        rows = readiness.readiness_rows(['2017-12'], {'2017-12': {'pages': {}}}, {'2017-12': []})
        self.assertEqual(len(rows), SOURCES['2017-12']['pages'])
        self.assertEqual(rows[0]['status'], 'Not started')
        summary = readiness.readiness_summary(rows)
        self.assertEqual(summary['total'], 88)
        self.assertEqual(summary['done'], 0)
        self.assertEqual(summary['counts']['Not started'], 88)

    def test_next_unfinished_wraps_and_respects_current(self):
        state = {'source_sha256': 'abc', 'pages': {}}
        with patch.object(review, 'current_digest', return_value='abc'):
            self.assertEqual(readiness.next_unfinished('2017-12', state, 0), 1)
            self.assertEqual(readiness.next_unfinished('2017-12', state, 10), 11)
            self.assertEqual(readiness.next_unfinished('2017-12', state, 88), 1)

    def test_status_order_contains_all_states(self):
        self.assertIn('3/3 done', readiness.STATUS_ORDER)
        self.assertIn('Fix validation errors', readiness.STATUS_ORDER)


if __name__ == '__main__':
    unittest.main()
