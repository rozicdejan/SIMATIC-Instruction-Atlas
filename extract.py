"""Conservative geometry-based draft extraction. Never promotes a row to reviewed."""
from pathlib import Path
import argparse, csv, hashlib, json, re
import pdfplumber
import pymupdf as fitz

ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
CPUS = ['S7-300','S7-400','S7-1200','S7-1500','S7-1500 / G2 (shared)']
LANGS = ['LAD','FBD','STL','SCL','CFC']
FIELDS = ['id','edition','page','table','row','section','group','kind','description',*CPUS,*LANGS,'notes','introduced_tia','introduced_s7_1200_fw','introduced_s7_1500_fw','introduced_g2_fw','version_evidence','raw_cells','bbox','sha256','review']
AUDIT = ['edition','page','rows','status','sha256','notes']

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''): h.update(part)
    return h.hexdigest()

def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    tmp.replace(path)

def text_at(page,b,inset=0):
    # A tight crop can bleed the previous row's descenders into this cell, which
    # interleaves both lines. A small top inset removes them without clipping the
    # first line of genuinely multi-line cells.
    if inset: b=(b[0],b[1]+inset,b[2],b[3]-.2)
    return (page.crop(b).extract_text(x_tolerance=1.5,y_tolerance=2) or '').strip()

def row_text(page,b): return text_at(page,b,2.0)

def norm(s): return re.sub(r'[^A-Z0-9]','',s.upper())

def header_role(value):
    # Real headers merge the column label with rotated CPU labels and section
    # titles, so match the label as a substring after normalisation.
    key=norm(str(value or ''))
    if 'DATATYPE' in key: return 'data type'
    if 'DESCRIPTION' in key: return 'instruction'
    return None

def header_column(values):
    # Return the first header cell as (index, kind); None when the row has no header.
    for i,value in enumerate(values):
        kind=header_role(value)
        if kind: return i,kind
    return None

def cpu_mark(raw):
    t=re.sub(r'\s+','',raw)
    if not t: return '—'
    if t in ('—','–','-'): return '—'
    if t=='nn': return 'nn'
    if t in ('✓','✔','√'): return '✓'
    if t in ('(✓)','(✔)','(√)'): return '(✓)'
    if t in ('☑','🗹'): return '☑'
    if t=='1500': return '1500 only'
    if t=='T': return 'T only'
    return '? '+raw

def in_box(c,b):
    return b[0] <= (c['x0']+c['x1'])/2 < b[2] and b[1] <= (c['top']+c['bottom'])/2 < b[3]

def cell_chars(page,b): return [c for c in page.chars if in_box(c,b)]

def header_cpu_ok(page,box,cpus):
    # Rotated labels may be emitted in either direction by PDF text extraction.
    a,y,b,z=box; step=(b-a)/len(cpus)
    for i,cpu in enumerate(cpus):
        chars=cell_chars(page,(a+i*step,y,a+(i+1)*step,z))
        expected=['S71200G2','S71500'] if 'shared' in cpu else [norm(cpu)]
        # Labels within a shared slot can be arranged in two vertical lines.
        cols=[]
        for c in sorted(chars,key=lambda c:(c['x0'],c['top'])):
            if not cols or abs(c['x0']-cols[-1][0]['x0'])>3: cols.append([])
            cols[-1].append(c)
        candidates=[norm(''.join(c['text'] for c in chars))]
        for col in cols:
            s=''.join(c['text'] for c in sorted(col,key=lambda c:c['top']))
            candidates += [norm(s),norm(s[::-1])]
        if not all(any(e in s for s in candidates) for e in expected): return False
    return True

def style_info(page,b):
    # Preserve source colour evidence; do not infer availability from colour.
    chars=cell_chars(page,b)
    colors=sorted(set(str(c.get('non_stroking_color')) for c in chars))
    fills=[]
    for r in page.rects:
        if not r.get('fill'): continue
        x=max(0,min(r['x1'],b[2])-max(r['x0'],b[0])); y=max(0,min(r['bottom'],b[3])-max(r['top'],b[1]))
        if x*y > .12*(b[2]-b[0])*(b[3]-b[1]): fills.append(str(r.get('non_stroking_color')))
    return {'text_colors':colors,'fills':sorted(set(fills)), 'fonts':sorted(set(str(c.get('fontname')) for c in chars))}

def cpu_raw(page,b):
    # Select glyphs by centre rather than clipping glyphs at artificial boundaries.
    chars=cell_chars(page,b)
    return ''.join(c['text'] for c in sorted(chars,key=lambda c:(round(c['top'],1),c['x0'])))

def extract_pdf(path,edition):
    src=SOURCES[edition]; digest=sha(path); out=[]; audit=[]
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages)!=src['pages']: raise ValueError(f'Expected {src["pages"]} pages, got {len(pdf.pages)}. Wrong edition?')
        first=pdf.pages[0].extract_text() or ''
        date=edition[5:]+'/'+edition[:4]
        if date not in re.sub(r'\s+','',first): raise ValueError('Cover edition date does not match expected '+date)
        # Keep every page in audit, even pages without recognised tables.
        last_group=''; last_section=''
        for pageno,page in enumerate(pdf.pages,1):
            result=[]; issues=[]
            if pageno<src['first_table_page']:
                audit.append(dict(edition=edition,page=pageno,rows=0,status='front matter / review scope',sha256=digest,notes='Not an instruction table; inspect if required.')); continue
            try:
                tables=page.find_tables({'vertical_strategy':'lines','horizontal_strategy':'lines','snap_tolerance':3,'join_tolerance':4,'intersection_tolerance':4,'edge_min_length':3})
                top=text_at(page,(0,0,page.width,min(65,page.height)))
                # Tab headings appear together; active colour is not assumed from text order.
                section=last_section
                for ti,table in enumerate(tables,1):
                    layout=None; group=last_group
                    for ri,row in enumerate(table.rows,1):
                        cells=sorted([c for c in row.cells if c],key=lambda c:c[0]);
                        if not cells: continue
                        vals=[text_at(page,c) for c in cells]
                        rowtop=min(c[1] for c in cells); rowbottom=max(c[3] for c in cells)
                        # Use actual header cells; no hardcoded absolute x positions.
                        # Only look for a header before the table layout is known, so a
                        # body cell containing "description" cannot reset the layout.
                        role=header_column(vals) if layout is None else None
                        if role is not None:
                            desc_idx,kind=role
                            if kind=='data type' and edition in ('2021-05','2022-11'):
                                issues.append('Shared S7-300/400 data type marks: manual review required; no guessed CPU mapping'); layout=None; continue
                            # Some editions put the CPU columns to the left of the
                            # description header (description is the first cell).
                            cbox=(table.bbox[0],rowtop,cells[desc_idx][0],rowbottom)
                            if cbox[2]<=cbox[0]+1:
                                issues.append(f'Table {ti}: no CPU column strip left of the description header'); layout=None; continue
                            if not header_cpu_ok(page,cbox,src['cpus']):
                                issues.append(f'Table {ti}: CPU header could not be validated'); layout=None; continue
                            slots=[]
                            for cell,value in zip(cells[desc_idx+1:],vals[desc_idx+1:]):
                                if kind=='data type': names=[value.replace('\n',' ')]
                                else: names=[l for l in LANGS if re.search(r'\b'+l+r'\b',value)]
                                if names: slots.append((cell,names))
                            if not slots or (kind=='instruction' and not any('SCL' in n for _,n in slots)):
                                issues.append(f'Table {ti}: incomplete language header'); layout=None; continue
                            layout=(cbox,cells[desc_idx],slots,kind); continue
                        if layout is None: continue
                        cbox,descbox,slots,kind=layout
                        # Horizontal row band from table row anchors, not spanning cells.
                        y0=rowtop
                        later=[c[1] for c in table.cells if c[1]>y0+1]
                        y1=min(later,default=rowbottom)
                        if y1<=y0: continue
                        mid=(y0+y1)/2
                        band=[c for c in table.cells if c[1]<=mid<c[3]]
                        band=sorted(set(band),key=lambda c:c[0])
                        def covering(x): return next((c for c in band if c[0]<=x<c[2]),None)
                        dcell=covering((descbox[0]+descbox[2])/2)
                        if not dcell: issues.append(f'Table {ti} row {ri}: description cell missing'); continue
                        desc=row_text(page,dcell)
                        if not desc: issues.append(f'Table {ti} row {ri}: empty description'); continue
                        # Section bands span description and language columns. In some
                        # editions they occupy only the description cell and are bold;
                        # preserve either form as group context, never as a data row.
                        right=[c for c in band if c[0]>=descbox[2]-1]
                        heading=dcell[2]>descbox[2]+3
                        if not heading and not any(row_text(page,c).strip() for c in right):
                            heading=any('BOLD' in f.upper() for f in style_info(page,dcell)['fonts'])
                        if heading:
                            group=desc; last_group=desc; continue
                        data=dict.fromkeys(FIELDS,''); data.update(id=f'{edition}:p{pageno}:t{ti}:r{ri}',edition=edition,page=pageno,table=ti,row=ri,section=section,group=group,kind=kind,description=desc,sha256=digest,review='DRAFT',bbox=json.dumps([table.bbox[0],y0,table.bbox[2],y1]))
                        a,_,b,_=cbox; step=(b-a)/len(src['cpus']); evidence=[]; notes=[]
                        for i,cpu in enumerate(src['cpus']):
                            cb=(a+step*i,y0,a+step*(i+1),y1); raw=cpu_raw(page,cb); data[cpu]=cpu_mark(raw)
                            evidence.append(dict(column=cpu,text=raw,bbox=cb,**style_info(page,cb)))
                            if data[cpu].startswith('?'): notes.append('Unrecognised CPU glyph: '+cpu)
                        for hb,names in slots:
                            if kind=='data type':
                                c=covering((hb[0]+hb[2])/2)
                                if c: notes.append(names[0]+': '+row_text(page,c))
                                continue
                            # Shared language columns: use a cell only if geometry covers its centre.
                            # If a merged header has a split body, divide its horizontal span.
                            # Header LAD/FBD/STL does not imply equal physical subdivisions: flag for review.
                            matches=[c for c in band if c[2]>hb[0]+2 and c[0]<hb[2]-2]
                            if len(names)>1 and len(matches)>=len(names):
                                # A merged LAD/FBD header can have one body cell per language.
                                for name,match in zip(names,sorted(matches,key=lambda c:c[0])):
                                    data[name]=row_text(page,match) or '—'
                            elif len(names)>1 and len(matches)>1:
                                for name in names: data[name]='? split cell; see source'
                                notes.append('Combined language header has split body cells')
                            else:
                                c=covering((hb[0]+hb[2])/2)
                                val=row_text(page,c) if c else '? missing cell'
                                for name in names: data[name]=val or '—'
                        for c in band:
                            evidence.append(dict(text=row_text(page,c),bbox=c,**style_info(page,c)))
                        if all(data[c]=='—' for c in src['cpus']): notes.append('No extracted CPU glyph; inspect image for missing marks or section heading')
                        if 'shared' in src['cpus'][-1]: notes.append('S7-1500/G2 source column is shared; inspect CPU-specific restrictions')
                        data['notes']='; '.join(notes); data['raw_cells']=json.dumps(evidence,ensure_ascii=False); result.append(data)
                if not result: issues.append('No instruction/data-type rows recognised; inspect full page (appendix, nonstandard layout or extraction failure).')
            except Exception as e:
                issues.append(f'{type(e).__name__}: {e}')
            if result:
                seen=set(); unique=[]
                for r in result:
                    key=(r.get('section',''),r.get('group',''),r.get('kind',''),r.get('description',''),
                         tuple(r.get(c,'') for c in src['cpus']),tuple(r.get(l,'') for l in LANGS))
                    if key in seen: continue
                    seen.add(key); unique.append(r)
                if len(unique)!=len(result):
                    issues.append(f'Removed {len(result)-len(unique)} exact duplicate row(s)')
                result=unique
            out.extend(result)
            audit.append(dict(edition=edition,page=pageno,rows=len(result),status='needs review',sha256=digest,notes='; '.join(issues)))
            page.close()
    return out,audit

def run(edition):
    src=SOURCES[edition]; path=ROOT/'manuals'/src['filename']
    if not path.exists(): raise FileNotFoundError(path)
    rows,audit=extract_pdf(path,edition)
    from review import atomic_json
    atomic_json(ROOT/'data'/f'draft_{edition}.json',rows)
    atomic_json(ROOT/'data'/f'audit_{edition}.json',audit)
    return len(rows),len(audit)

def render_page(path,page_no,boxes=()):
    with fitz.open(path) as doc:
        page=doc[page_no-1]
        for b in boxes:
            page.draw_rect(fitz.Rect(b),color=(0,.6,.7),width=.7,overlay=True)
        return page.get_pixmap(matrix=fitz.Matrix(1.6,1.6)).tobytes('png')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('edition',choices=[*SOURCES,'all']); args=p.parse_args()
    for ed in SOURCES if args.edition=='all' else [args.edition]:
        try: print(ed,run(ed))
        except FileNotFoundError as e: print('Missing manual:',e)

