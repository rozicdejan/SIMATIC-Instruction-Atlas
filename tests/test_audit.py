import unittest

from audit_data import duplicate_keys, unresolved_rows, restricted_without_row_notes


class AuditHelperTests(unittest.TestCase):
    def row(self, **kw):
        base = {'page': 1, 'section': '', 'group': 'G', 'kind': 'instruction',
                'description': 'TON', 'S7-1200': '✓', 'LAD': 'TON',
                'FBD': '', 'STL': '', 'SCL': '', 'CFC': '', 'notes': ''}
        base.update(kw)
        return base

    def test_duplicate_keys(self):
        rows = [self.row(), self.row(), self.row(description='TOF')]
        self.assertEqual(len(duplicate_keys(rows, ['S7-1200'])), 1)

    def test_unresolved_flags_only_real_markers(self):
        rows = [self.row(SCL='?='), self.row(SCL='? missing cell'),
                self.row(SCL='?'), self.row(SCL='TON')]
        self.assertEqual(len(unresolved_rows(rows, ['S7-1200'])), 2)

    def test_restricted_marks_without_notes(self):
        rows = [self.row(**{'S7-1200': 'nn'}), self.row(**{'S7-1200': 'nn', 'notes': 'explained'}),
                self.row(**{'S7-1200': '✓'})]
        self.assertEqual(len(restricted_without_row_notes(rows, ['S7-1200'])), 1)


if __name__ == '__main__':
    unittest.main()
