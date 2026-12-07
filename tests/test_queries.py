import unittest

import queries


def sample_rows():
    return [
        {'edition': '2021-05', 'page': '10', 'description': 'On delay timer',
         'SCL': 'TON', 'LAD': 'TON', 'S7-1200': '✓', 'review': 'DRAFT',
         'notes': '', 'group': 'Timers', 'introduced_tia': 'V17'},
        {'edition': '2021-05', 'page': '11', 'description': 'Off delay timer',
         'SCL': 'TOF', 'S7-1200': '(✓)', 'review': 'DRAFT',
         'notes': 'restricted', 'group': 'Timers', 'introduced_tia': ''},
        {'edition': '2025-02', 'page': '20', 'description': 'Generate program alarm',
         'SCL': 'Program_Alarm', 'S7-1500 / G2 (shared)': '✓',
         'review': '3/3 REVIEWED', 'notes': '', 'group': 'Alarms',
         'introduced_tia': 'V20'},
    ]


class ParseMnemonicsTests(unittest.TestCase):
    def test_lines_commas_and_semicolons(self):
        text = 'TON\nTOF, TON; Program_Alarm'
        self.assertEqual(queries.parse_mnemonics(text),
                         ['TON', 'TOF', 'Program_Alarm'])

    def test_dedupe_is_case_insensitive(self):
        self.assertEqual(queries.parse_mnemonics('ton\nTON\nToN'), ['ton'])

    def test_comments_and_quotes_are_removed(self):
        self.assertEqual(queries.parse_mnemonics('"TON" // timer\nTOF # off delay'),
                         ['TON', 'TOF'])

    def test_spaces_inside_a_mnemonic_are_preserved(self):
        self.assertEqual(queries.parse_mnemonics('CMP >T'), ['CMP >T'])

    def test_empty_input(self):
        self.assertEqual(queries.parse_mnemonics('  \n '), [])


class CitationTests(unittest.TestCase):
    def test_citation_contains_source_facts(self):
        text = queries.citation(sample_rows()[0])
        self.assertIn('May 2021', text)
        self.assertIn('PDF p. 10', text)
        self.assertIn('S7-1200', text)
        self.assertIn('SCL', text)
        self.assertIn('DRAFT', text)

    def test_citation_includes_restrictions(self):
        text = queries.citation(sample_rows()[1])
        self.assertIn('Notes: restricted', text)
        self.assertIn('(✓)', text)

    def test_missing_row_citation(self):
        rows = queries.batch_results(sample_rows(), ['NOPE'], ['2021-05'])
        self.assertEqual(len(rows), 1)
        self.assertIn('not listed', rows[0]['citation'])


class BatchTests(unittest.TestCase):
    def test_one_row_per_edition_including_missing(self):
        result = queries.batch_results(sample_rows(), ['TON', 'Program_Alarm'], ['2021-05', '2025-02'])
        self.assertEqual(len(result), 4)
        ton = [r for r in result if r['input'] == 'TON']
        self.assertEqual(ton[0]['description'], 'On delay timer')
        self.assertEqual(ton[1]['description'], queries.MISSING)

    def test_exact_match_not_fuzzy(self):
        result = queries.batch_results(sample_rows(), ['TO'], ['2021-05'])
        self.assertEqual(result[0]['description'], queries.MISSING)

    def test_edition_filter_is_respected(self):
        result = queries.batch_results(sample_rows(), ['TON'], ['2025-02'])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['description'], queries.MISSING)

    def test_data_type_matching_still_works(self):
        rows = sample_rows() + [
            {'edition': '2025-02', 'page': '5', 'kind': 'data type',
             'description': 'BOOL', 'review': 'DRAFT'},
        ]
        result = queries.batch_results(rows, ['BOOL'], ['2025-02'])
        self.assertEqual(result[0]['description'], 'BOOL')

    def test_table_columns_include_cpu_and_language_evidence(self):
        cols = queries.table_columns()
        self.assertIn('input', cols)
        self.assertIn('S7-1200', cols)
        self.assertIn('SCL', cols)


class RowBoxesTests(unittest.TestCase):
    def test_row_bbox_and_raw_cells_are_deduplicated(self):
        row = {'page': '10', 'description': 'Test', 'bbox': '[1,2,3,4]'}
        raw = [{
            'page': 10, 'description': 'Test', 'bbox': '[1,2,3,4]',
            'raw_cells': '[{"bbox":[5,6,7,8]},{"bbox":[5,6,7,8]}]',
        }]
        self.assertEqual(queries.row_boxes(row, raw),
                         [(1.0, 2.0, 3.0, 4.0), (5.0, 6.0, 7.0, 8.0)])

    def test_invalid_geometry_is_ignored(self):
        self.assertEqual(queries.row_boxes({'bbox': 'not json'}), [])
        self.assertEqual(queries.row_boxes({}), [])


if __name__ == '__main__':
    unittest.main()
