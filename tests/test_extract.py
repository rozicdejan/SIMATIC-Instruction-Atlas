import unittest

import extract


class HeaderDetectionTests(unittest.TestCase):
    def test_exact_labels(self):
        self.assertEqual(extract.header_role('Description'), 'instruction')
        self.assertEqual(extract.header_role('Data type'), 'data type')

    def test_merged_headers_seen_in_source_pdfs(self):
        self.assertEqual(
            extract.header_role('ctions Extended instructions / 2G / 0021-7S / Description'),
            'instruction')
        self.assertEqual(
            extract.header_role('Overview of d / 003-7S / 0021-7S 0051-7S / 2G / Data type'),
            'data type')

    def test_case_spacing_and_punctuation_are_normalised(self):
        self.assertEqual(extract.header_role('  dE-sCrIpTiOn  '), 'instruction')
        self.assertEqual(extract.header_role('D A T A   T Y P E'), 'data type')
        self.assertEqual(extract.header_role('DATA\nTYPE'), 'data type')

    def test_data_type_wins_when_both_labels_are_present(self):
        self.assertEqual(extract.header_role('Data type / Description'), 'data type')

    def test_non_headers_are_ignored(self):
        self.assertIsNone(extract.header_role('Value range'))
        self.assertIsNone(extract.header_role('Examples, comments'))
        self.assertIsNone(extract.header_role(''))
        self.assertIsNone(extract.header_role(None))

    def test_cpu_mark_glyphs_survive_source_encoding(self):
        self.assertEqual(extract.cpu_mark('✓'), '✓')
        self.assertEqual(extract.cpu_mark('✔'), '✓')
        self.assertEqual(extract.cpu_mark('√'), '✓')
        self.assertEqual(extract.cpu_mark('(✓)'), '(✓)')
        self.assertEqual(extract.cpu_mark('☑'), '☑')
        self.assertEqual(extract.cpu_mark('🗹'), '☑')
        self.assertEqual(extract.cpu_mark('—'), '—')
        self.assertEqual(extract.cpu_mark('nn'), 'nn')
        self.assertEqual(extract.cpu_mark('1500'), '1500 only')
        self.assertEqual(extract.cpu_mark('T'), 'T only')
        self.assertEqual(extract.cpu_mark('?'), '? ?')

    def test_header_column_returns_first_matching_cell(self):
        self.assertEqual(
            extract.header_column(['Section', 'Merged / Description', 'LAD', 'SCL']),
            (1, 'instruction'))
        self.assertEqual(
            extract.header_column(['Section', 'Data type', 'Bit length']),
            (1, 'data type'))
        self.assertIsNone(extract.header_column(['Value range', 'Examples']))

    def test_header_in_first_column_is_supported(self):
        # 2017 places the description header in the first cell, with the CPU
        # columns to its left; the caller must not reject index 0.
        self.assertEqual(
            extract.header_column(['Description', 'LAD/FBD', 'STL', 'SCL']),
            (0, 'instruction'))
        self.assertEqual(
            extract.header_column(['Data type', 'Description']),
            (0, 'data type'))


if __name__ == '__main__':
    unittest.main()
