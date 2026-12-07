"""Add-on for SIMATIC Instruction Atlas V1. Local PDF -> draft MD; reviewed CSV -> verified MD."""
from pathlib import Path
import argparse, csv, hashlib, json, re, shutil, tempfile

ROOT=Path(__file__).resolve().parent
SOURCES=json.loads((ROOT/'sources.json').read_text(encoding='utf-8'))
VERSIONS={'2017-12':'V15','2021-05':'V17','2022-11':'V18','2025-02':'V20'}
LANGS=['LAD','FBD','STL','SCL','CFC']
OUT=ROOT/'manuals'/'markdown'


def cell(value):
    s=str(value if value is not None else '').strip()
    return s.replace('\\','\\\\').replace('|','\\|').replace('<','&lt;').replace('>','&gt;').replace('\r','').replace('\n',' / ')


def table(headers, rows):
    return '\n'.join(['| '+' | '.join(map(cell,headers))+' |','| '+' | '.join(['---']*len(headers))+' |',*['| '+' | '.join(map(cell,r))+' |' for r in rows]])+'\n'


def fence(s):
    n=max([2]+[len(m.group()) for m in re.finditer(r'`+',s)])+1
    f='`'*n
    return f+'text\n'+s+'\n'+f+'\n'


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def source_path(ed):
    name=SOURCES[ed]['filename']
    candidates=[ROOT/'manuals'/name,ROOT/'manuals'/'pdf'/name]
    found=[p for p in candidates if p.is_file()]
    if len(found)>1 and sha(found[0])!=sha(found[1]): raise ValueError(f'Conflicting copies of {name}')
    if not found: raise FileNotFoundError(name)
    return found[0]


def put(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(s,encoding='utf-8')


def metadata(ed,digest,status):
    s=SOURCES[ed]
    return f'# SIMATIC comparison — {ed}\n\n**{status}**\n\n- Manual reference: {s["tia"]} ({s["document_id"]})\n- PDF SHA-256: `{digest}`\n- [Original Siemens PDF]({s["url"]})\n- General manual firmware baselines: S7-1200 {s["s7_1200_fw"]}; S7-1500 {s["s7_1500_fw"]}; G2 {s["g2_fw"]}. These are not per-instruction minimum versions.\n\n'


def commit_dir(stage, target):
    # Never mix stale and new pages. Existing export is replaced only after successful generation.
    backup=target.with_name(target.name+'.old')
    if backup.exists(): raise RuntimeError(f'Remove or recover interrupted export: {backup}')
    if target.exists(): target.rename(backup)
    try: stage.rename(target)
    except Exception:
        if backup.exists(): backup.rename(target)
        raise
    if backup.exists(): shutil.rmtree(backup)


def draft(ed, images=False):
    import pdfplumber, pymupdf as fitz
    path=source_path(ed); s=SOURCES[ed]; digest=sha(path)
    OUT.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.draft-',dir=OUT)); pages=[]
    try:
        with pdfplumber.open(path) as pdf, fitz.open(path) as doc:
            if len(pdf.pages)!=s['pages'] or len(doc)!=s['pages']: raise ValueError('Unexpected page count')
            cover=doc[0].get_text()
            if ed[5:]+'/'+ed[:4] not in re.sub(r'\s+','',cover): raise ValueError('Unexpected cover date')
            for i,p in enumerate(pdf.pages,1):
                url=s['url']+f'#page={i}'
                md=f'# PDF page {i} — {ed}\n\n**DRAFT — NOT VERIFIED; NOT FOR COMPATIBILITY DECISIONS.**\n\n[Original page]({url}) · PDF SHA-256: `{digest}`\n\n'
                if images:
                    pic=f'page-{i:03}.png'; (stage/'images').mkdir(exist_ok=True)
                    doc[i-1].get_pixmap(matrix=fitz.Matrix(1.7,1.7)).save(str(stage/'images'/pic))
                    md+=f'![Original page](images/{pic})\n\n'
                md+='## Detected table geometry (uninterpreted)\n\nColumn numbers are geometric slots, not CPU assignments. An empty cell is not a negative support claim. Merged cells, rotated headers, symbols, and colours require inspection.\n\n'
                try:
                    ts=p.find_tables({'vertical_strategy':'lines','horizontal_strategy':'lines','snap_tolerance':3,'join_tolerance':4,'intersection_tolerance':4,'edge_min_length':3})
                    for j,t in enumerate(ts,1):
                        vals=t.extract(x_tolerance=1.5,y_tolerance=2)
                        width=max((len(r) for r in vals),default=0)
                        if not width: continue
                        md+=f'### Detected table {j}\n\n'+table(['Slot '+str(k) for k in range(1,width+1)],[[('[no separate cell]' if v is None else v) for v in r]+['[no separate cell]']*(width-len(r)) for r in vals])+'\n'
                    if not ts: md+='No tables detected. This does not prove the page has no tables.\n\n'
                except Exception as e: md+=f'Table extraction error: {type(e).__name__}. Inspect original page.\n\n'
                # Preserve native text and independent extraction, plus all page glyph style/location evidence.
                md+='## Native page text (PyMuPDF)\n\n'+fence(doc[i-1].get_text(sort=True))+'\n## Independent page text (pdfplumber)\n\n'+fence(p.extract_text() or '')
                evidence=[{k:c.get(k) for k in ['text','x0','x1','top','bottom','fontname','non_stroking_color','upright']} for c in p.chars]
                fills=[{k:r.get(k) for k in ['x0','x1','top','bottom','fill','non_stroking_color']} for r in p.rects if r.get('fill')]
                put(stage/'evidence'/f'page-{i:03}.json',json.dumps({'glyphs':evidence,'filled_rectangles':fills},ensure_ascii=False,indent=1,default=str))
                md+=f'\n[Raw glyph and colour evidence](evidence/page-{i:03}.json)\n'
                name=f'page-{i:03}.md'; put(stage/name,md); pages.append(name); p.close()
        put(stage/'INDEX.md',metadata(ed,digest,'DRAFT — 0/3 REVIEWED')+'## Pages\n\n'+'\n'.join(f'- [{n}]({n})' for n in pages)+'\n')
        target=OUT/'DRAFT'/VERSIONS[ed]; target.parent.mkdir(parents=True,exist_ok=True); commit_dir(stage,target)
        return target
    finally:
        if stage.exists(): shutil.rmtree(stage)


def verified():
    import review
    # Reuse Atlas approval state and source/CSV fingerprints, not manually supplied trust flags.
    if not review.publication_valid(): raise RuntimeError('No valid Atlas 3/3 CSV publication. Complete review and publish CSV first.')
    OUT.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.verified-',dir=OUT))
    try:
        for ed,s in SOURCES.items():
            path=ROOT/'data'/f'instructions_{ed}.csv'
            with path.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
            if not rows or any(r['review']!='3/3 REVIEWED' or r['edition']!=ed for r in rows): raise ValueError('Invalid reviewed rows')
            folder=stage/VERSIONS[ed]; folder.mkdir()
            bypage={}
            for r in rows: bypage.setdefault(int(r['page']),[]).append(r)
            digest=review.current_digest(ed)
            index=metadata(ed,digest,'3/3 REVIEWED — approvals recorded in Atlas; not a Siemens certification.')
            index+='## Search by instruction or description\n\n'
            for p,items in sorted(bypage.items()):
                filename=f'page-{p:03}.md'; names=[]
                md=metadata(ed,digest,'3/3 REVIEWED')+f'## PDF page {p}\n\n[Source page]({s["url"]}#page={p})\n\n'
                md+='Page notes: '+cell(items[0].get('page_notes',''))+'\n\n'
                for r in items:
                    names.append(' / '.join(dict.fromkeys(r[l] for l in LANGS if r.get(l) not in ('','—','nn',None))) or r['description'])
                headers=['Row ID','Section','Group','Kind','Description',*s['cpus'],*LANGS,'Notes','Introduced TIA','Minimum FW S7-1200 (explicit)','Minimum FW S7-1500 (explicit)','Minimum FW G2 (explicit)','Version evidence']
                keys=['id','section','group','kind','description',*s['cpus'],*LANGS,'notes','introduced_tia','introduced_s7_1200_fw','introduced_s7_1500_fw','introduced_g2_fw','version_evidence']
                md+=table(headers,[[r.get(k,'') for k in keys] for r in items])
                md+='\nEmpty version fields mean not explicitly recorded, not zero or unrestricted. Blank source CPU markers are retained as —; CPUs outside the edition are not covered. Shared columns must not be interpreted as independent CPU support.\n'
                put(folder/filename,md)
                index+=f'- [PDF page {p}]({filename}): '+cell('; '.join(names))+'\n'
            put(folder/'INDEX.md',index)
        put(stage/'INDEX.md','# Reviewed Siemens comparison references\n\n'+ '\n'.join(f'- [{v}]({v}/INDEX.md)' for v in VERSIONS.values())+'\n\nThe original Siemens PDF and Atlas review manifest are authoritative. Revalidate publication after changes.\n')
        # Recheck source and CSV state after export to detect concurrent edits.
        if not review.publication_valid(): raise RuntimeError('Publication changed during export')
        commit_dir(stage,OUT/'VERIFIED')
    finally:
        if stage.exists(): shutil.rmtree(stage)
    return OUT/'VERIFIED'


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('mode',choices=['draft','verified']); p.add_argument('--edition',choices=[*SOURCES,'all'],default='all'); p.add_argument('--images',action='store_true'); a=p.parse_args()
    if a.mode=='verified': print(verified()); return
    failed=[]
    for ed in SOURCES if a.edition=='all' else [a.edition]:
        try: print(draft(ed,a.images))
        except Exception as e: failed.append(ed); print(f'{ed}: {e}')
    if failed: raise SystemExit(1)

if __name__=='__main__': main()

