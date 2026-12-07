"""Automatic review-readiness checks.

These functions never approve a page. They only report what a human reviewer
still has to do: save the page, fix validation errors, or complete pass 1/2/3.
"""
from extract import SOURCES
from review import checks, validate_page, coverage

STATUS_ORDER = [
    '3/3 done',
    'Out of scope',
    'Ready for pass 3',
    'Ready for pass 2',
    'Ready for pass 1',
    'Fix validation errors',
    'Not started',
]


def page_readiness(ed, page_no, page, audit_row=None):
    """Describe one source page without changing any review state."""
    audit_row = audit_row or {}
    if page and page.get('ignored'):
        return {
            'edition': ed, 'page': page_no, 'passes': 0,
            'rows': len(page.get('rows') or []), 'status': 'Out of scope',
            'classification': page.get('classification', 'No relevant tables'),
            'issues': page.get('scope_reason') or 'Marked out of scope.',
        }
    passes = len(checks(page)) if page else 0
    rows = len(page['rows']) if page else int(audit_row.get('rows') or 0)
    errors = validate_page(ed, page) if page else []
    note = str(audit_row.get('notes') or '').strip()
    issues = list(errors[:3])
    if note and not note.startswith('Not an instruction table'):
        issues.append('Extractor: ' + note)
    if page:
        if errors:
            status = 'Fix validation errors'
        elif passes == 3:
            status = '3/3 done'
        elif passes == 2:
            status = 'Ready for pass 3'
        elif passes == 1:
            status = 'Ready for pass 2'
        else:
            status = 'Ready for pass 1'
    else:
        status = 'Not started'
    return {
        'edition': ed,
        'page': page_no,
        'passes': passes,
        'rows': rows,
        'status': status,
        'classification': (page or {}).get('classification', ''),
        'issues': '; '.join(issues)[:500],
    }


def readiness_rows(editions, states, audits):
    """Return readiness rows for every source page in the selected editions."""
    out = []
    for ed in editions:
        state = states.get(ed) or {'pages': {}}
        audit_by_page = {int(a.get('page', 0)): a for a in audits.get(ed, [])}
        for p in range(1, SOURCES[ed]['pages'] + 1):
            out.append(page_readiness(ed, p, state['pages'].get(str(p)), audit_by_page.get(p)))
    return out


def readiness_summary(rows):
    counts = {status: 0 for status in STATUS_ORDER}
    for row in rows:
        counts[row['status']] = counts.get(row['status'], 0) + 1
    return {'total': len(rows), 'done': counts.get('3/3 done', 0),
            'ignored': counts.get('Out of scope', 0), 'counts': counts}


def next_unfinished(ed, state, current):
    """Next page in this edition that does not yet have a valid 3/3 review."""
    good, total = coverage(ed, state)
    pending = [p for p in range(1, total + 1) if p not in good]
    if not pending:
        return None
    return next((p for p in pending if p > current), pending[0])
