"""Machine audit for drafts, review state and source freshness.

This module never approves a page. It compares the data twice, reports
duplicates, unresolved cells, coverage gaps and source sizes, and writes
data/audit_report.json.
"""
import argparse
import json
import os
import shutil
import tempfile
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from extract import ROOT, SOURCES, LANGS, sha
from review import atomic_json, load, validate_page, ignored_pages

DATA = ROOT / 'data'
REPORT = DATA / 'audit_report.json'
RESTRICTED = {'(✓)', '☑', '1500 only', 'T only', 'nn'}


def canonical(obj):
    import hashlib
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def read_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def duplicate_keys(rows, cpus):
    counts = Counter()
    for row in rows:
        key = (row.get('page'), row.get('section', ''), row.get('group', ''),
               row.get('kind', ''), row.get('description', ''),
               tuple(row.get(c, '') for c in cpus),
               tuple(row.get(l, '') for l in LANGS))
        counts[key] += 1
    return [key for key, count in counts.items() if count > 1]


def unresolved_rows(rows, cpus):
    return [r for r in rows
            if any(str(r.get(c, '')).startswith('? ') or str(r.get(c, '')) == '?'
                   for c in cpus + LANGS)]


def restricted_without_row_notes(rows, cpus):
    return [r for r in rows
            if any(r.get(c) in RESTRICTED for c in cpus)
            and not str(r.get('notes', '')).strip()]


def audit_edition(ed, rows, audit, state):
    src = SOURCES[ed]
    cpus = src['cpus']
    dups = duplicate_keys(rows, cpus)
    unresolved = unresolved_rows(rows, cpus)
    restricted = restricted_without_row_notes(rows, cpus)
    no_cpu = [r for r in rows if all(r.get(c) == '—' for c in cpus)]
    audit_pages = {int(a.get('page', 0)) for a in audit}
    missing_audit = [p for p in range(1, src['pages'] + 1) if p not in audit_pages]
    empty = [int(a['page']) for a in audit
             if int(a['page']) >= src['first_table_page'] and int(a.get('rows') or 0) == 0]
    review_errors = {}
    for p, page in state.get('pages', {}).items():
        if page.get('ignored'):
            continue
        errors = validate_page(ed, page)
        if errors:
            review_errors[p] = errors[:3]
    errors = []
    if missing_audit:
        errors.append(f'{len(missing_audit)} source pages have no audit entry')
    if dups:
        errors.append(f'{len(dups)} exact duplicate row group(s)')
    warnings = []
    if unresolved:
        warnings.append(f'{len(unresolved)} unresolved CPU/language cell(s) need human interpretation')
    if restricted:
        warnings.append(f'{len(restricted)} restricted row(s) without row notes (page notes may cover this)')
    if no_cpu:
        warnings.append(f'{len(no_cpu)} row(s) without any CPU marker')
    if empty:
        warnings.append(f'{len(empty)} table-scope page(s) with zero extracted rows')
    if review_errors:
        warnings.append(f'{len(review_errors)} saved page(s) with validation errors')
    return {
        'rows': len(rows),
        'source_pages': src['pages'],
        'audit_pages': len(audit),
        'draft_pages': len({int(r['page']) for r in rows}),
        'ignored_pages': len(ignored_pages(ed, state)),
        'duplicates': len(dups),
        'unresolved': len(unresolved),
        'restricted_without_row_notes': len(restricted),
        'no_cpu': len(no_cpu),
        'empty_pages': empty,
        'review_error_pages': sorted(review_errors),
        'row_digest': canonical(rows),
        'audit_digest': sha(DATA / f'audit_{ed}.json') if (DATA / f'audit_{ed}.json').exists() else '',
        'errors': errors,
        'warnings': warnings,
    }


def audit_once():
    per_edition = {}
    errors = []
    warnings = []
    for ed in SOURCES:
        draft = read_json(DATA / f'draft_{ed}.json', [])
        audit = read_json(DATA / f'audit_{ed}.json', [])
        state = load(ed)
        result = audit_edition(ed, draft, audit, state)
        per_edition[ed] = result
        errors += [f'{ed}: {e}' for e in result['errors']]
        warnings += [f'{ed}: {w}' for w in result['warnings']]
    digest = canonical({ed: {'rows': r['row_digest'], 'audit': r['audit_digest']}
                        for ed, r in per_edition.items()})
    return {'digest': digest, 'per_edition': per_edition,
            'errors': errors, 'warnings': warnings}


def remote_check(full=False):
    result = {}
    for ed, src in SOURCES.items():
        local = ROOT / 'manuals' / src['filename']
        item = {'local_size': local.stat().st_size if local.exists() else 0,
                'local_sha256': sha(local) if local.exists() else ''}
        try:
            req = urllib.request.Request(src['url'], method='HEAD')
            with urllib.request.urlopen(req, timeout=20) as response:
                item['status'] = response.status
                item['remote_size'] = int(response.headers.get('content-length') or 0)
                item['last_modified'] = response.headers.get('last-modified')
            item['same_size'] = item['remote_size'] == item['local_size']
            if full and local.exists():
                fd, tmp = tempfile.mkstemp(suffix='.pdf')
                try:
                    with os.fdopen(fd, 'wb') as out, urllib.request.urlopen(src['url'], timeout=120) as response:
                        shutil.copyfileobj(response, out)
                    item['remote_sha256'] = sha(Path(tmp))
                    item['same_sha256'] = item['remote_sha256'] == item['local_sha256']
                finally:
                    Path(tmp).unlink(missing_ok=True)
        except Exception as e:
            item['error'] = f'{type(e).__name__}: {e}'
        result[ed] = item
    return result


def diff_reports(previous, current):
    old = previous.get('per_edition', {})
    new = current.get('per_edition', {})
    changes = {}
    for ed in sorted(set(old) | set(new)):
        if ed not in old:
            changes[ed] = {'status': 'new'}
        elif ed not in new:
            changes[ed] = {'status': 'removed'}
        elif old[ed].get('row_digest') != new[ed].get('row_digest'):
            changes[ed] = {
                'status': 'changed',
                'rows_before': old[ed].get('rows'),
                'rows_after': new[ed].get('rows'),
                'duplicates': new[ed].get('duplicates'),
                'unresolved': new[ed].get('unresolved'),
            }
        else:
            changes[ed] = {'status': 'unchanged'}
    return changes


def run_audit(check_remote=False, full_remote=False):
    first = audit_once()
    second = audit_once()
    report = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'stable': first['digest'] == second['digest'],
        'digest': first['digest'],
        'errors': first['errors'],
        'warnings': first['warnings'],
        'per_edition': first['per_edition'],
        'changes_since_last_run': diff_reports(read_json(REPORT, {}), first),
    }
    if check_remote:
        report['remote'] = remote_check(full_remote)
        for ed, item in report['remote'].items():
            if item.get('same_size') is False:
                report['warnings'].append(f'{ed}: local PDF size differs from the official URL')
            if item.get('same_sha256') is False:
                report['warnings'].append(f'{ed}: local PDF SHA-256 differs from the official URL')
    atomic_json(REPORT, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-remote', action='store_true',
                        help='HEAD-check the official Siemens PDF sizes')
    parser.add_argument('--full-remote', action='store_true',
                        help='download official PDFs to a temp file and compare SHA-256')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    report = run_audit(args.check_remote or args.full_remote, args.full_remote)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"stable={report['stable']} errors={len(report['errors'])} warnings={len(report['warnings'])}")
        for ed, r in report['per_edition'].items():
            print(f"  {ed}: rows={r['rows']} dup={r['duplicates']} unresolved={r['unresolved']} "
                  f"no_cpu={r['no_cpu']} empty={len(r['empty_pages'])} ignored={r['ignored_pages']}")
        for e in report['errors'][:20]:
            print('  ERROR', e)
        for w in report['warnings'][:20]:
            print('  WARN ', w)
        if 'remote' in report:
            for ed, r in report['remote'].items():
                print(f"  remote {ed}: {r}")
    raise SystemExit(1 if (not report['stable'] or report['errors']) else 0)


if __name__ == '__main__':
    main()
