"""Fail-closed, page-level three-pass review and final publication."""
from pathlib import Path
from functools import lru_cache
import hashlib, json, os, tempfile, datetime
from extract import ROOT, SOURCES, FIELDS, CPUS, LANGS, sha, write_csv

DATA = ROOT/'data'
MARKS = {'✓','(✓)','☑','1500 only','T only','—','nn'}
EXTRA = ['reference_tia','reference_s7_1200_fw','reference_s7_1500_fw','reference_g2_fw','source_url','page_review_sha256','page_notes']
PASSES = [
 'PASS 1 — coverage: compare row count, order, sections and descriptions with the complete original page; add all missing rows.',
 'PASS 2 — cell accuracy: independently compare CPU glyphs, merged cells, languages, original colours, notes and version / firmware restrictions with the original page.',
 'PASS 3 — final reconciliation: independently compare every saved row against the original again; confirm page notes, scope and exact version claims. Resolve all discrepancies.'
]

def atomic_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def read_json(path,default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def canonical(obj): return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def manual(ed): return ROOT/'manuals'/SOURCES[ed]['filename']

@lru_cache(maxsize=8)
def _digest(path,size,mtime_ns): return sha(Path(path))

def clear_source_cache():
    # Force SHA-256 to be recomputed after a local PDF is replaced or revalidated.
    _digest.cache_clear()

def current_digest(ed):
    p=manual(ed)
    if not p.exists():return ''
    st=p.stat()
    return _digest(str(p),st.st_size,st.st_mtime_ns)

def load(ed):
    digest=current_digest(ed)
    state=read_json(DATA/f'review_{ed}.json',{})
    if not digest or state.get('source_sha256')!=digest:
        return {'source_sha256':digest,'pages':{}}
    return state

def save(ed,state): atomic_json(DATA/f'review_{ed}.json',state)

def revision(page): return canonical({'rows':page['rows'],'classification':page['classification'],'notes':page['notes']})

def checks(page):
    rev=revision(page)
    result=[]
    for i,rec in enumerate(page.get('passes',[]),1):
        if i>3 or rec.get('number')!=i or rec.get('revision')!=rev or not rec.get('reviewer','').strip(): break
        result.append(rec)
    return result

def normalize_rows(ed,p,rows,digest):
    out=[]
    for i,row in enumerate(rows,1):
        r={k:str(row.get(k,'') or '') for k in FIELDS}
        r.update(id=f'{ed}:p{p}:r{i}',edition=ed,page=str(p),row=str(i),sha256=digest,review='DRAFT')
        out.append(r)
    return out

def update_page(state,ed,p,rows,classification,notes):
    old=state['pages'].get(str(p),{})
    new={'rows':normalize_rows(ed,p,rows,state['source_sha256']),'classification':classification,'notes':notes.strip(),'passes':[],'ignored':False,'scope_reason':''}
    if old and revision(old)==revision(new): new['passes']=checks(old)
    state['pages'][str(p)]=new
    return new

def set_ignored(state,ed,pages,reason=''):
    """Exclude pages with no extracted rows from the 3-pass review.

    This is an explicit human decision, never an automatic approval of rows.
    Pages that contain extracted rows must be reviewed instead.
    """
    reason=reason.strip() or 'No instruction/data-type table on this page; marked out of scope.'
    for p in pages:
        page=state['pages'].get(str(p))
        if page and page.get('rows'):
            raise ValueError(f'Page {p} has extracted rows; review it instead of ignoring it.')
        if not page:
            page={'rows':[],'classification':'No relevant tables','notes':reason,'passes':[]}
        page['classification']='No relevant tables'
        if not page.get('notes'): page['notes']=reason
        page['ignored']=True
        page['scope_reason']=reason
        page['passes']=[]
        state['pages'][str(p)]=page
    return state

def ignored_pages(ed,state=None):
    state=state or load(ed)
    return [p for p in range(1,SOURCES[ed]['pages']+1)
            if state['pages'].get(str(p),{}).get('ignored')]

def validate_page(ed,page):
    if page.get('ignored'): return []
    errors=[]; rows=page['rows']; cls=page['classification']
    if cls not in ['Instruction / data tables','Other reference tables','No relevant tables']: errors.append('Select page classification.')
    if cls=='No relevant tables' and rows: errors.append('A non-table page cannot contain rows.')
    if cls!='No relevant tables' and not rows: errors.append('Table page must have at least one row.')
    if not page['notes'].strip(): errors.append('Record page scope / footnotes, or explicitly state none.')
    for i,r in enumerate(rows,1):
        if not r['description'].strip(): errors.append(f'Row {i}: description required.')
        if r['kind'] not in ['instruction','data type','other']: errors.append(f'Row {i}: invalid kind.')
        if r['kind'] in ['instruction','data type']:
            for cpu in SOURCES[ed]['cpus']:
                if r[cpu] not in MARKS: errors.append(f'Row {i}: unresolved or invalid {cpu} mark {r[cpu]!r}.')
            for cpu in set(CPUS)-set(SOURCES[ed]['cpus']):
                if r[cpu]: errors.append(f'Row {i}: {cpu} is outside this edition’s source schema.')
            if any(r[c] in {'(✓)','☑','1500 only','T only','nn'} for c in SOURCES[ed]['cpus']) and not (r['notes'].strip() or page['notes'].strip()): errors.append(f'Row {i}: explain restricted marks in row or page notes.')
        if any(str(r[c]).startswith('? ') or str(r[c])=='?' for c in LANGS): errors.append(f'Row {i}: unresolved language cell.')
        if r['kind']=='instruction' and not any(r[c].strip() for c in LANGS): errors.append(f'Row {i}: no language evidence (use — for explicitly blank source cells).')
        if any(r[c] for c in ['introduced_tia','introduced_s7_1200_fw','introduced_s7_1500_fw','introduced_g2_fw']) and not r['version_evidence'].strip(): errors.append(f'Row {i}: introduction claim requires explicit source evidence.')
    return errors

def approve(state,ed,p,number,reviewer):
    if state['source_sha256']!=current_digest(ed) or not state['source_sha256']: raise ValueError('Original PDF missing or changed.')
    page=state['pages'][str(p)]
    if page.get('ignored'): raise ValueError('Page is marked out of scope; return it to review scope first.')
    errors=validate_page(ed,page)
    if errors: raise ValueError('\n'.join(errors))
    old=checks(page)
    if number!=len(old)+1 or number>3: raise ValueError('Passes must be completed in order.')
    if not reviewer.strip(): raise ValueError('Reviewer name required.')
    page['passes']=old+[{'number':number,'reviewer':reviewer.strip(),'revision':revision(page),'utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}]
    return page

def coverage(ed,state=None):
    state=state or load(ed)
    total=SOURCES[ed]['pages']; good=[]
    if state.get('source_sha256') and state['source_sha256']==current_digest(ed):
        for p in range(1,total+1):
            page=state['pages'].get(str(p))
            if page and page.get('ignored'): good.append(p); continue
            if page and len(checks(page))==3 and not validate_page(ed,page): good.append(p)
    return good,total

def released_rows(ed):
    state=load(ed); good,total=coverage(ed,state)
    if len(good)!=total: return []
    src=SOURCES[ed]; out=[]
    for p in good:
        page=state['pages'][str(p)]
        for r in page['rows']:
            out.append(dict(r,review='3/3 REVIEWED',reference_tia=src['tia'],reference_s7_1200_fw=src['s7_1200_fw'],reference_s7_1500_fw=src['s7_1500_fw'],reference_g2_fw=src['g2_fw'],source_url=src['url']+f'#page={p}',page_review_sha256=revision(page),page_notes=page['notes']))
    return out

def publish_all():
    counts={ed:coverage(ed) for ed in SOURCES}
    missing={ed:total-len(good) for ed,(good,total) in counts.items() if len(good)!=total}
    if missing: raise ValueError('Publication blocked; pages missing 3 passes: '+str(missing))
    combined=[]; manifest={'editions':{},'files':{}}
    for ed in SOURCES:
        rows=released_rows(ed); combined+=rows
        if not rows: raise ValueError('No reviewed rows for '+ed)
        path=DATA/f'instructions_{ed}.csv'; write_csv(path,rows,FIELDS+EXTRA)
        manifest['files'][path.name]=sha(path)
        rec={'edition':ed,'source_sha256':current_digest(ed),'review_sha256':canonical(load(ed)),'rows':len(rows),'pages':SOURCES[ed]['pages'],'ignored_pages':ignored_pages(ed),'file':path.name,'file_sha256':sha(path)}
        manifest['editions'][ed]=rec
        atomic_json(DATA/f'publication_{ed}.json',rec)
    path=DATA/'instructions_all.csv'; write_csv(path,combined,FIELDS+EXTRA); manifest['files'][path.name]=sha(path)
    atomic_json(DATA/'publication.json',manifest)
    return path

def publication_valid():
    m=read_json(DATA/'publication.json',{})
    if set(m.get('editions',{}))!=set(SOURCES): return False
    for ed,rec in m['editions'].items():
        good,total=coverage(ed)
        if len(good)!=total or rec['source_sha256']!=current_digest(ed) or rec['review_sha256']!=canonical(load(ed)): return False
    required={'instructions_all.csv',*(f'instructions_{ed}.csv' for ed in SOURCES)}
    if set(m.get('files',{}))!=required: return False
    return all((DATA/n).exists() and sha(DATA/n)==v for n,v in m['files'].items())

def edition_publication_valid(ed):
    if publication_valid():
        return True
    m=read_json(DATA/f'publication_{ed}.json',{})
    if not m or m.get('edition')!=ed: return False
    good,total=coverage(ed)
    if len(good)!=total: return False
    if m.get('source_sha256')!=current_digest(ed): return False
    if m.get('review_sha256')!=canonical(load(ed)): return False
    path=DATA/f'instructions_{ed}.csv'
    return path.exists() and sha(path)==m.get('file_sha256')

def publish_edition(ed):
    good,total=coverage(ed)
    if len(good)!=total: raise ValueError(f'Publication blocked; {ed} has {len(good)}/{total} pages with 3 passes.')
    rows=released_rows(ed)
    if not rows: raise ValueError('No reviewed rows for '+ed)
    path=DATA/f'instructions_{ed}.csv'; write_csv(path,rows,FIELDS+EXTRA)
    manifest={'edition':ed,'source_sha256':current_digest(ed),'review_sha256':canonical(load(ed)),
              'rows':len(rows),'pages':SOURCES[ed]['pages'],'ignored_pages':ignored_pages(ed),
              'file':path.name,'file_sha256':sha(path)}
    atomic_json(DATA/f'publication_{ed}.json',manifest)
    return path

def invalidate_publication(ed=None):
    names=['publication.json','instructions_all.csv']
    if ed:
        names += [f'publication_{ed}.json',f'instructions_{ed}.csv']
    else:
        names += [f'publication_{e}.json' for e in SOURCES]+[f'instructions_{e}.csv' for e in SOURCES]
    for n in names:
        (DATA/n).unlink(missing_ok=True)
