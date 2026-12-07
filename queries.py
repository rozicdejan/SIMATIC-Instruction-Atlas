"""Pure query helpers for batch checks, citations and source highlighting.

No Streamlit imports here: these functions are unit-tested and reused by the app.
"""
import json
import re

from extract import SOURCES, CPUS, LANGS
from search import norm, command_tokens

POSITIVE = {'✓', '(✓)', '☑', '1500 only', 'T only'}
MISSING = 'Not listed in this edition'
SHARED_CPU = 'S7-1500 / G2 (shared)'


def cpu_column(ed, cpu):
    """Source column that carries a CPU's mark for this edition.

    2025 has no separate S7-1500 column; it uses the shared S7-1500/G2 column.
    The caller must keep the shared provenance visible.
    """
    cpus = SOURCES.get(ed, {}).get('cpus', [])
    if cpu in cpus:
        return cpu
    if cpu == 'S7-1500' and SHARED_CPU in cpus:
        return SHARED_CPU
    return None


def cpu_mark_value(row, ed, cpu):
    column = cpu_column(ed, cpu)
    return (row.get(column, '') if column else '', column)


def parse_mnemonics(text):
    """Parse one mnemonic per line or comma/semicolon separated values.

    Spaces inside a token are preserved (for example ``CMP >T``), while
    duplicates are removed case-insensitively. Inline ``#``/``//`` comments
    are ignored.
    """
    out = []
    seen = set()
    for line in str(text or '').splitlines():
        line = re.split(r'\s+#|\s+//', line, 1)[0]
        for token in re.split(r'[,;]+', line):
            token = token.strip().strip('"\'`')
            if not token:
                continue
            key = token.casefold()
            if key in seen:
                continue
            seen.add(key)
            out.append(token)
    return out


def citation(row):
    """One-line, copy-pasteable citation for a source row."""
    ed = str(row.get('edition', ''))
    src = SOURCES.get(ed, {})
    cpus = [f"{c}={row.get(c)}" for c in src.get('cpus', []) if row.get(c) in POSITIVE]
    langs = [l for l in LANGS if row.get(l) not in ('', '—', 'nn', None)]
    parts = [
        src.get('title', ed) or ed,
        f"PDF p. {row.get('page', '—')}",
        f"CPU: {', '.join(cpus) or '—'}",
        f"Languages: {', '.join(langs) or '—'}",
        f"Status: {row.get('review') or 'DRAFT'}",
    ]
    if str(row.get('notes', '')).strip():
        parts.append('Notes: ' + str(row['notes']).strip())
    return ' | '.join(parts)


def _exact_index(rows, editions):
    """Build a normalized exact-mnemonic index once per batch call."""
    index = {ed: {} for ed in editions}
    for row in rows:
        ed = row.get('edition')
        if ed not in index:
            continue
        keys = set()
        for lang in LANGS:
            value = norm(row.get(lang, ''))
            if not value:
                continue
            keys.add(value)
            keys.update(norm(token) for token in command_tokens(value))
        if row.get('kind') == 'data type':
            description = norm(row.get('description', ''))
            if description:
                keys.add(description)
        for key in keys:
            index[ed].setdefault(key, []).append(row)
    return index


def batch_results(rows, mnemonics, editions=None):
    """Exact-match compatibility rows for a list of mnemonics.

    Every input mnemonic produces one row per selected edition, including an
    explicit "not listed" placeholder. Absence is not proof of unsupported.
    """
    editions = list(editions or SOURCES)
    index = _exact_index(rows, editions)
    out = []
    for mnemonic in mnemonics:
        key = norm(mnemonic)
        for ed in editions:
            matches = index[ed].get(key, [])
            if matches:
                match = min(matches, key=lambda r: int(r.get('page') or 0))
                out.append(dict(match, input=mnemonic, citation=citation(match)))
            else:
                out.append({
                    'input': mnemonic,
                    'edition': ed,
                    'review': '—',
                    'description': MISSING,
                    'notes': 'Not listed is not proof of unsupported.',
                    'citation': f"{SOURCES.get(ed, {}).get('title', ed)} | not listed",
                })
    return out


def row_boxes(row, raw_rows=()):
    """Return PDF rectangles for a row, using stored draft geometry when available.

    Reviewed rows may no longer carry ``bbox``/``raw_cells`` because those
    columns are not part of the editable grid, so the matching raw draft row is
    used as a fallback.
    """
    boxes = []

    def add(value):
        if not value:
            return
        try:
            b = json.loads(value) if isinstance(value, str) else value
            b = tuple(round(float(v), 2) for v in b)
            if len(b) == 4:
                boxes.append(b)
        except (TypeError, ValueError, json.JSONDecodeError):
            return

    add(row.get('bbox'))
    raw = next((r for r in raw_rows
                if str(r.get('page')) == str(row.get('page'))
                and str(r.get('description', '')).strip() == str(row.get('description', '')).strip()), None)
    if raw:
        add(raw.get('bbox'))
        try:
            for cell in json.loads(raw.get('raw_cells') or '[]'):
                add(cell.get('bbox'))
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
    seen = set()
    unique = []
    for box in boxes:
        if box not in seen:
            seen.add(box)
            unique.append(box)
    return unique[:12]


def cpu_delta_rows(rows, source, target, editions=None, direction='source only'):
    """Rows where one CPU has a positive mark and the other does not.

    This is source evidence, not proof of unsupported status: a blank/— cell
    still needs interpretation against the original manual.
    """
    if source == target:
        return []
    editions = list(editions or SOURCES)
    want_source = direction in ('source only', 'both')
    want_target = direction in ('target only', 'both')
    out = []
    seen = set()
    for row in rows:
        ed = row.get('edition')
        if ed not in editions or ed not in SOURCES:
            continue
        source_col = cpu_column(ed, source)
        target_col = cpu_column(ed, target)
        if not source_col or not target_col or source_col == target_col:
            continue
        source_mark = row.get(source_col, '')
        target_mark = row.get(target_col, '')
        delta = None
        if want_source and source_mark in POSITIVE and target_mark not in POSITIVE:
            delta = 'Source only'
        elif want_target and target_mark in POSITIVE and source_mark not in POSITIVE:
            delta = 'Target only'
        if not delta:
            continue
        key = (ed, row.get('page'), row.get('description'), source_mark, target_mark, delta)
        if key in seen:
            continue
        seen.add(key)
        out.append(dict(row, delta=delta, citation=citation(row),
                        source_column=source_col, target_column=target_col,
                        shared='yes' if SHARED_CPU in (source_col, target_col) else ''))
    return sorted(out, key=lambda r: (r['edition'], int(r.get('page') or 0)))


def table_columns():
    return ['input', 'edition', 'review', 'description', 'group', *CPUS, *LANGS,
            'introduced_tia', 'notes', 'page']
