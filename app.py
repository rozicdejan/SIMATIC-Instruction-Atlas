from pathlib import Path
import re
import pandas as pd
import streamlit as st
import pymupdf as fitz
from extract import SOURCES,CPUS,LANGS,run,render_page
from review import (DATA,PASSES,MARKS,manual,current_digest,load,save,read_json,update_page,checks,validate_page,approve,coverage,publish_all,publication_valid,invalidate_publication,clear_source_cache,set_ignored,ignored_pages,edition_publication_valid,publish_edition)
from search import ranked,exact_command
from queries import parse_mnemonics,batch_results,citation,row_boxes,table_columns,MISSING,cpu_delta_rows,cpu_mark_value,SHARED_CPU
from readiness import readiness_rows,readiness_summary,next_unfinished,STATUS_ORDER

APP_VERSION='1.6.1'

st.set_page_config(page_title='SIMATIC | Instruction Atlas',page_icon='⚙️',layout='wide')
st.markdown('''<style>
.block-container{max-width:1550px;padding-top:1.5rem}.hero{padding:1.5rem 2rem;border-radius:16px;background:linear-gradient(115deg,#112c42,#115d65);color:white;margin-bottom:1.2rem}.hero h1{font-size:2rem;margin:0;color:white}.hero p{margin:.5rem 0 0;color:#d4eeee}.hero small{color:#8edcd7;letter-spacing:2px;font-weight:700}[data-testid="stMetric"]{border:1px solid #dce5e8;border-radius:12px;padding:12px;background:#fff}.stCaption{line-height:1.5}
</style><div class="hero"><small>ENGINEERING REFERENCE / PLC</small><h1>SIMATIC Instruction Atlas</h1><p>CPU compatibility · Instruction search · Version history · Three-pass source verification</p></div>''',unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def source_image(path,digest,p,boxes=()): return render_page(Path(path),p,boxes)

@st.cache_data(show_spinner=False)
def secondary_text(path,digest,p):
    with fitz.open(path) as doc: return doc[p-1].get_text(sort=True)

@st.cache_data(show_spinner=False)
def read_csv_rows(path,mtime):
    return pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig').to_dict('records')

def verified_rows(ed):
    p=DATA/f'instructions_{ed}.csv'
    return read_csv_rows(str(p),p.stat().st_mtime_ns) if p.exists() else []

@st.cache_data(show_spinner=False)
def draft_raw(ed,digest,draft_mtime):
    return [r for r in read_json(DATA/f'draft_{ed}.json',[]) if r['sha256']==digest]

def draft_page(ed,digest,page_no):
    p=DATA/f'draft_{ed}.json'
    rows=draft_raw(ed,digest,p.stat().st_mtime_ns if p.exists() else 0)
    return [r for r in rows if int(r['page'])==page_no]

@st.cache_data(show_spinner=False)
def draft_rows(ed,digest,draft_mtime,review_mtime):
    state=load(ed)
    rows=[r for r in draft_raw(ed,digest,draft_mtime) if str(r['page']) not in state['pages']]
    for reviewed in state['pages'].values():rows+=reviewed['rows']
    return rows

def draft_data(ed):
    digest=current_digest(ed)
    if not digest:return []
    draft=DATA/f'draft_{ed}.json'; review_state=DATA/f'review_{ed}.json'
    return draft_rows(ed,digest,
                      draft.stat().st_mtime_ns if draft.exists() else 0,
                      review_state.stat().st_mtime_ns if review_state.exists() else 0)

@st.cache_data(show_spinner=False)
def audit_rows(ed,digest,audit_mtime):
    return [a for a in read_json(DATA/f'audit_{ed}.json',[]) if a['sha256']==digest]

def audit_data(ed,digest):
    p=DATA/f'audit_{ed}.json'
    return audit_rows(ed,digest,p.stat().st_mtime_ns if p.exists() else 0)

def state_token():
    paths=[DATA/'publication.json',DATA/'instructions_all.csv']
    for ed in SOURCES:paths+=[DATA/f'review_{ed}.json',DATA/f'audit_{ed}.json',DATA/f'publication_{ed}.json',DATA/f'instructions_{ed}.csv',manual(ed)]
    return tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size) if p.exists() else (str(p),0,0) for p in paths)

@st.cache_data(show_spinner=False)
def publication_state(token): return publication_valid()

def current_publication(): return publication_state(state_token())

@st.cache_data(show_spinner=False)
def verified_state(token):
    return tuple(ed for ed in SOURCES if edition_publication_valid(ed))

def current_verified(): return set(verified_state(state_token()))

@st.cache_data(show_spinner=False)
def load_state(ed,digest,review_mtime): return load(ed)

def current_state(ed):
    digest=current_digest(ed); p=DATA/f'review_{ed}.json'
    return load_state(ed,digest,p.stat().st_mtime_ns if p.exists() else 0)

@st.cache_data(show_spinner=False)
def readiness_cached(token):
    states={key:current_state(key) for key in SOURCES}
    audits={key:audit_data(key,current_digest(key)) for key in SOURCES}
    return readiness_rows(list(SOURCES),states,audits)

def current_readiness(): return readiness_cached(state_token())

@st.cache_data(show_spinner=False)
def manual_check(ed,digest,size,mtime):
    p=manual(ed)
    if not p.exists():return dict(present=False,valid=False,pages=0,note='File not installed')
    try:
        with fitz.open(str(p)) as doc:
            pages=len(doc); cover=re.sub(r'\s+','',doc[0].get_text())
        expected=ed[5:]+'/'+ed[:4]
        if pages!=SOURCES[ed]['pages']:return dict(present=True,valid=False,pages=pages,note=f'Page count {pages} != {SOURCES[ed]["pages"]}')
        if expected not in cover:return dict(present=True,valid=False,pages=pages,note=f'Cover date {expected} not found')
        return dict(present=True,valid=True,pages=pages,note='Validated')
    except Exception as e:return dict(present=True,valid=False,pages=0,note=f'{type(e).__name__}: {e}')

def manual_status(ed):
    p=manual(ed); stt=p.stat() if p.exists() else None
    return manual_check(ed,current_digest(ed),stt.st_size if stt else 0,stt.st_mtime_ns if stt else 0)

def draft_count(ed,digest):
    p=DATA/f'draft_{ed}.json'
    return len(draft_raw(ed,digest,p.stat().st_mtime_ns if p.exists() else 0)) if digest else 0

def source_status_rows():
    out=[]
    for ed,s in SOURCES.items():
        status=manual_status(ed); digest=current_digest(ed); good,total=coverage(ed,current_state(ed))
        out.append({'edition':ed,'reference':s['title'],'file':manual(ed).name,'valid':status['valid'],
                    'verified':edition_publication_valid(ed),
                    'pdf':'✓' if status['valid'] else ('missing' if not status['present'] else 'invalid'),
                    'pages':status['pages'],'draft rows':draft_count(ed,digest),'3/3 pages':f'{len(good)}/{total}','good':len(good),'total':total})
    return out

def styled(df):
    def shade(v):
        if v=='✓':return 'background-color:#e4f3e8;color:#185739;font-weight:bold'
        if v in ('(✓)','☑','T only','1500 only','nn'):return 'background-color:#fff1c8;color:#7a5100'
        if v=='—':return 'color:#82919b;background-color:#f1f4f6'
        if str(v).startswith('?'):return 'background-color:#fce5e6;color:#9c2536'
        return ''
    cols=[c for c in CPUS if c in df.columns]
    return df.style.map(shade,subset=cols) if cols else df

def frame(rows,cols):return pd.DataFrame(rows).reindex(columns=cols).fillna('').astype(str)
def csv_bytes(df):return df.to_csv(index=False).encode('utf-8-sig')

def show_table(rows,cols):
    st.dataframe(styled(frame(rows,cols)),hide_index=True,width='stretch',height=min(620,75+35*len(rows)),column_config={'review':st.column_config.TextColumn('Verification'),'description':st.column_config.TextColumn('Instruction / description',width='large'),'notes':st.column_config.TextColumn('Comments / restrictions',width='large'),'page':'PDF page'})

def source_evidence(r):
    st.code(citation(r),language=None)
    st.caption('Use the copy icon in the citation block. Highlighted geometry is stored draft evidence; verify it against the original page.')
    ed=r.get('edition')
    if ed not in SOURCES:return
    path=manual(ed)
    if not path.exists():return
    page=str(r.get('page',''))
    if not page.isdigit():return
    p=int(page); digest=current_digest(ed)
    raw=draft_page(ed,digest,p) if digest else []
    boxes=tuple(row_boxes(r,raw))
    st.image(source_image(str(path),digest,p,boxes),caption=f'Original PDF page {p} — selected row highlighted')

with st.sidebar:
    st.header('Instruction Atlas')
    page=st.radio('Workspace',['Instruction explorer','Batch compatibility check','CPU migration check','Compare versions','Import & 3-pass review','Manual library'],label_visibility='collapsed')
    if page in ('Instruction explorer','Batch compatibility check','CPU migration check','Compare versions'):
        verified=current_verified();published=len(verified)==len(SOURCES)
        if published:st.success('All editions verified.')
        elif verified:st.warning('Mixed mode — verified: '+', '.join(sorted(verified))+'; other editions draft.')
        else:st.warning('Draft mode — no verified release.')
    else:verified=set();published=False
    ed=st.selectbox('Reference edition',list(SOURCES),format_func=lambda x:SOURCES[x]['title'])
    src=SOURCES[ed]
    st.caption(f"STEP 7 {src['tia']} | S7-1200 FW {src['s7_1200_fw']} | S7-1500 FW {src['s7_1500_fw']}")
    st.link_button('Original Siemens PDF',src['url'])
    st.divider()
    st.caption(f'v{APP_VERSION} — Independent reference tool. Source marks are not a guarantee of CPU/firmware-specific execution. Do not use draft data for engineering decisions.')

if page=='Manual library':
    st.subheader('Original Siemens manuals')
    for key,s in SOURCES.items():
        with st.container(border=True):
            c1,c2=st.columns([2,1]); c1.markdown('**'+s['title']+'**'); c1.caption(f"{s['pages']} PDF pages · {s['document_id']} · 1200 FW {s['s7_1200_fw']} · 1500 FW {s['s7_1500_fw']} · G2 {s['g2_fw']}")
            c2.link_button('Download PDF',s['url']); p=manual(key); st.code('manuals/'+p.name,language=None)
            status=manual_status(key)
            if status['valid']: st.success(f'Installed and validated — {status["pages"]} pages, cover date matches.')
            elif status['present']: st.error('Present but invalid: '+status['note'])
            else: st.info('Not installed locally')
            if p.exists(): st.download_button('Download local PDF',p.read_bytes(),p.name,'application/pdf',key='manual'+key)
    st.stop()

if page in ['Instruction explorer','Batch compatibility check','CPU migration check','Compare versions']:
    if published:
        st.success('3/3 review recorded for every source page. Local PDF, review and CSV fingerprints match.')
    elif verified:
        st.warning('PARTIAL VERIFIED RELEASE — verified: '+', '.join(sorted(verified))+'; other editions are DRAFT. Do not mix verified and draft evidence without checking the Verification column.')
    else:
        st.error('DRAFT DATA — no verified release exists. Every row below is an unverified extraction; do not use it for engineering decisions.')
        st.caption('Draft rows are shown automatically. Complete Import & 3-pass review → Review readiness to publish a verified release.')
    rows=[]
    for key in SOURCES:rows+=verified_rows(key) if key in verified else draft_data(key)
    if not rows:st.info('No extracted rows yet. Add the original PDFs and run extraction in Import & 3-pass review.');st.stop()
    if page=='Instruction explorer':
        st.subheader('Find an instruction')
        q=st.text_input('Search command names, descriptions, categories, comments and firmware notes',placeholder='e.g. program alarm, modbus tcp, timmer, convert word')
        c1,c2,c3=st.columns(3)
        editions=c1.multiselect('Manual editions',list(SOURCES),default=[ed],format_func=lambda x:SOURCES[x]['title'])
        cpu=c2.selectbox('CPU source column',['All']+CPUS)
        marker=c3.selectbox('Source marker',['Any','✓','(✓)','☑','1500 only','T only','—','nn'])
        filtered=[r for r in rows if r['edition'] in editions]
        groups=sorted({r['group'] for r in filtered if r.get('group')})
        c1,c2,c3=st.columns(3); group=c1.selectbox('Instruction group',['All']+groups); lang=c2.selectbox('Search results with language cell',['All']+LANGS); threshold=c3.slider('Fuzzy match threshold',50,95,68)
        def cpu_mark(r,cpu):
            return cpu_mark_value(r,r['edition'],cpu)[0]
        filtered=[r for r in filtered if (group=='All' or r['group']==group) and (cpu=='All' or (cpu_mark(r,cpu) and (marker=='Any' or cpu_mark(r,cpu)==marker))) and (lang=='All' or r.get(lang) not in ('','—','nn',None))]
        found=[dict(r,match=s) for s,r in ranked(filtered,q,threshold)]
        st.metric('Matching rows',len(found)); st.caption('Exact mnemonic matches rank highest. Fuzzy results are suggestions only. CPU and language cells are separate source evidence, not a fully enumerated support matrix.')
        if cpu=='S7-1500' and '2025-02' in editions:
            st.caption('2025 S7-1500 values are sourced from the shared S7-1500/G2 column; this is not independent G2 evidence.')
        cpu_cols=CPUS if cpu=='All' else ([cpu,SHARED_CPU] if cpu=='S7-1500' else [cpu])
        cols=['edition','review','description','group',*cpu_cols,*LANGS,'introduced_tia','notes','page','match']
        if found:
            show_table(found,cols)
            verified_found=[r for r in found if r.get('edition') in verified]
            if verified_found:st.download_button('Export matching verified rows',csv_bytes(pd.DataFrame(verified_found)),'filtered_instructions.csv','text/csv')
            # List indices rather than assuming candidate IDs are unique after manual edits.
            k=st.selectbox('Inspect source row',range(len(found)),format_func=lambda i:f"{found[i]['edition']} · p{found[i]['page']} · {found[i]['description'][:95]}")
            r=found[k]; s=SOURCES[r['edition']];p=int(r['page']); st.link_button(f'Original PDF page {p}',s['url']+f'#page={p}');st.write(r['notes'] or 'No row notes recorded.')
            st.write('Introduction evidence:',r.get('version_evidence') or 'Not explicitly recorded.')
            source_evidence(r)
        else:st.info('No match. Lower the search threshold or remove filters.')
    elif page=='Batch compatibility check':
        st.subheader('Batch compatibility check')
        st.caption('Paste one mnemonic per line (comma/semicolon also works). Matching is exact; a missing row means “not listed”, not “unsupported”.')
        text=st.text_area('Instructions / mnemonics',height=150,placeholder='TON\nTOF\nProgram_Alarm\nMODBUS')
        editions=st.multiselect('Manual editions',list(SOURCES),default=list(SOURCES),format_func=lambda x:SOURCES[x]['title'])
        mnemonics=parse_mnemonics(text)
        if not mnemonics:st.info('Paste at least one mnemonic to build the matrix.');st.stop()
        if len(mnemonics)>100:st.warning('Only the first 100 mnemonics are checked.');mnemonics=mnemonics[:100]
        if not editions:st.info('Select at least one edition.');st.stop()
        out=batch_results(rows,mnemonics,editions)
        found={r['input'] for r in out if str(r.get('description'))!=MISSING}
        c1,c2,c3=st.columns(3);c1.metric('Mnemonics',len(mnemonics));c2.metric('Found in ≥1 edition',len(found));c3.metric('Result rows',len(out))
        show_table(out,table_columns())
        st.download_button('Export batch report with citations',csv_bytes(pd.DataFrame(out)),'batch_compatibility.csv','text/csv')
        k=st.selectbox('Inspect result',range(len(out)),format_func=lambda i:f"{out[i]['input']} · {out[i]['edition']} · {str(out[i].get('description',''))[:70]}")
        source_evidence(out[k])
    elif page=='CPU migration check':
        st.subheader('CPU migration check')
        st.caption('Rows with a positive source marker on one CPU and no positive marker on the other. Blank/— is not proof of unsupported; restricted marks stay visible.')
        c1,c2,c3=st.columns(3)
        source_cpu=c1.selectbox('Source CPU',CPUS)
        targets=[c for c in CPUS if c!=source_cpu]
        target_default='S7-1500' if 'S7-1500' in targets else targets[0]
        target_cpu=c2.selectbox('Target CPU',targets,index=targets.index(target_default))
        editions=c3.multiselect('Manual editions',list(SOURCES),default=list(SOURCES),format_func=lambda x:SOURCES[x]['title'])
        direction=st.radio('Direction',['Source only','Target only','Both'],horizontal=True)
        dmap={'Source only':'source only','Target only':'target only','Both':'both'}
        out=cpu_delta_rows(rows,source_cpu,target_cpu,editions,dmap[direction])
        source_only=sum(1 for r in out if r['delta']=='Source only');target_only=sum(1 for r in out if r['delta']=='Target only')
        c1,c2,c3=st.columns(3);c1.metric('Rows',len(out));c2.metric('Source only',source_only);c3.metric('Target only',target_only)
        if out:
            cols=['delta','edition','review','description','group',source_cpu,target_cpu,'shared','LAD','STL','SCL','notes','page']
            show_table(out,cols)
            if any(r.get('shared') for r in out):
                st.caption('Rows with shared=yes use the 2025 S7-1500/G2 column; this is not independent G2 evidence.')
            st.download_button('Export CPU migration report with citations',csv_bytes(pd.DataFrame(out)),'cpu_migration.csv','text/csv')
            k=st.selectbox('Inspect result',range(len(out)),format_func=lambda i:f"{out[i]['delta']} · {out[i]['edition']} · p{out[i].get('page')} · {str(out[i].get('description',''))[:60]}")
            source_evidence(out[k])
        else:st.info('No differences for this CPU pair/direction. This does not prove full compatibility.')
        st.caption('2025 uses a shared S7-1500 / G2 column; interpret it with source notes. A positive source marker includes ✓, (✓), ☑, 1500 only and T only.')
    else:
        st.subheader('Compare across manual versions')
        st.caption('Choose a fuzzy search result, then compare the exact mnemonic. Not listed ≠ unsupported. A publication date is not a release date.')
        q=st.text_input('Find command',value='Program_Alarm')
        matches=ranked(rows,q,68)[:100]; suggestions=[]
        from search import command_tokens
        for _,r in matches:
            for lang in LANGS:
                for token in command_tokens(r.get(lang,'')):
                    if token.casefold() not in ('nn','not','only','s7','see','or','and') and token not in suggestions:suggestions.append(token)
        selected=st.selectbox('Exact mnemonic to compare',[q]+[s for s in suggestions if s.casefold()!=q.casefold()]) if q.strip() else ''
        if not selected:st.stop()
        out=[]; allmatches=[]
        for key,s in SOURCES.items():
            m=[r for r in rows if r['edition']==key and exact_command(r,selected)]
            allmatches+=m
            if m:
                for r in m:out.append(dict(r,reference_tia=s['tia'],reference_s7_1200_fw=s['s7_1200_fw'],reference_s7_1500_fw=s['s7_1500_fw'],reference_g2_fw=s['g2_fw']))
            else:out.append(dict(edition=key,review='—',description='Not listed in reviewed edition' if key in verified else 'Not found in incomplete draft',reference_tia=s['tia']))
        show_table(out,['edition','review','reference_tia','description',*CPUS,'SCL','introduced_tia','introduced_s7_1200_fw','introduced_s7_1500_fw','introduced_g2_fw','version_evidence','notes','page'])
        for cpu in CPUS:
            present=[r for r in allmatches if r.get(cpu) in {'✓','(✓)','☑','1500 only','T only'}]
            if present:
                earliest=min(present,key=lambda r:r['edition']); s=SOURCES[earliest['edition']]
                st.write(f"**{cpu}:** earliest {'reviewed' if earliest['edition'] in verified else 'draft'} positive source marker {earliest['edition']} ({s['tia']} reference), {earliest[cpu]}. Exact introduction requires explicit evidence.")
        st.caption('2017 covers V15 baseline, 2021 V17, 2022 V18 and 2025 V20. These are snapshots; intermediate versions are not inferred. 2025 shared S7-1500/G2 markers must be interpreted using source notes; independent G2 support is not assumed.')
        if published:st.download_button('Export verified comparison',csv_bytes(pd.DataFrame(out)),'comparison.csv','text/csv')
    st.stop()

st.subheader('Three-pass source review')
status=source_status_rows()
with st.expander('Source import status',expanded=True):
    view=pd.DataFrame([{'edition · file':f"{r['edition']} · {r['file']} · {'VERIFIED' if r['verified'] else 'DRAFT'}",'pdf':r['pdf'],'pages':r['pages'],'draft rows':r['draft rows'],'3/3 pages':r['3/3 pages']} for r in status])
    st.table(view)
    missing=[r['edition'] for r in status if not r['valid']]
    if missing:st.warning('Source PDFs missing or invalid: '+', '.join(missing)+'. Upload them below.')
    else:st.success('All four source PDFs are installed and validated.')
    ready=[r for r in status if r['good']==r['total'] and not r['verified']]
    if ready:
        st.caption('Ready to publish as verified:')
        for r in ready:
            if st.button(f"Publish verified {r['edition']}",key='pub'+r['edition']):
                try:publish_edition(r['edition']);st.success(f"{r['edition']} verified CSV published.");st.rerun()
                except Exception as e:st.error(str(e))
    st.caption('Source PDFs are local snapshots in manuals/. Nothing is downloaded from Siemens. Replacing a PDF changes its SHA-256 and invalidates review/publication.')
    if st.button('Revalidate local PDFs / clear caches'):
        clear_source_cache(); st.cache_data.clear(); st.rerun()
allgood=sum(r['good'] for r in status); alltotal=sum(r['total'] for r in status)
if alltotal:st.progress(allgood/alltotal,text=f'{allgood}/{alltotal} pages reviewed or out of scope')
if st.button('Publish all final CSVs',type='primary',disabled=allgood!=alltotal):
    try:publish_all();st.success('All final CSVs and verification manifest written locally.');st.rerun()
    except Exception as e:st.error(str(e))
if current_publication():
    st.download_button('Download complete verified CSV',(DATA/'instructions_all.csv').read_bytes(),'instructions_all.csv','text/csv')
for key in SOURCES:
    if edition_publication_valid(key):
        st.download_button('Download verified '+key,(DATA/f'instructions_{key}.csv').read_bytes(),f'instructions_{key}.csv','text/csv',key='download'+key)
states={key:current_state(key) for key in SOURCES}
readiness=current_readiness()
summary=readiness_summary(readiness)
st.subheader('Review readiness')
c1,c2,c3,c4=st.columns(4);c1.metric('Source pages',summary['total']);c2.metric('3/3 done',summary['done']);c3.metric('Out of scope',summary['ignored']);c4.metric('Remaining',summary['total']-summary['done']-summary['ignored'])
counts=pd.DataFrame([{'status':s,'pages':summary['counts'].get(s,0)} for s in STATUS_ORDER])
st.table(counts)
st.caption('This dashboard only reports readiness; it does not approve pages. A page needs three recorded passes before the release can be published.')
with st.expander('Pages needing attention',expanded=False):
    issues=[r for r in readiness if r['status'] not in ('3/3 done','Out of scope')]
    st.dataframe(pd.DataFrame(issues),hide_index=True,width='stretch',height=400)
    st.download_button('Download readiness report',csv_bytes(pd.DataFrame(readiness)),'review_readiness.csv','text/csv')
candidates=[r for r in readiness if r['rows']==0 and r['status'] not in ('3/3 done','Out of scope')]
with st.expander('Pages without instruction tables (auto-detect)',expanded=False):
    st.caption('Only pages with zero extracted rows are listed. Front matter is preselected; inspect any other page before ignoring it. Pages with extracted rows cannot be ignored.')
    if candidates:
        cand=pd.DataFrame(candidates)
        cand['ignore']=[bool(r['page']<SOURCES[r['edition']]['first_table_page'] and r['passes']==0) for r in candidates]
        edited=st.data_editor(cand[['ignore','edition','page','rows','passes','status','issues']],hide_index=True,width='stretch',height=300,column_config={'ignore':st.column_config.CheckboxColumn('Ignore')},key='scope-detect')
        if st.button('Mark selected pages as out of scope'):
            selected=[(row['edition'],int(row['page'])) for _,row in edited.iterrows() if bool(row['ignore'])]
            if not selected:st.info('Select at least one page.')
            else:
                touched=set()
                for ed2,p in selected:
                    try:set_ignored(states[ed2],ed2,[p],'Auto-detected: page has no extracted instruction/data-type rows; excluded from 3-pass review.')
                    except ValueError as e:st.error(str(e))
                    touched.add(ed2)
                for ed2 in touched:
                    save(ed2,states[ed2]);invalidate_publication(ed2)
                st.rerun()
    else:st.success('No zero-row pages remain in the review queue.')
audit_report=read_json(DATA/'audit_report.json',{})
st.subheader('Machine audit')
if audit_report:
    c1,c2,c3=st.columns(3);c1.metric('Stable','yes' if audit_report.get('stable') else 'no');c2.metric('Errors',len(audit_report.get('errors',[])));c3.metric('Warnings',len(audit_report.get('warnings',[])))
    st.caption('Machine audit checks duplicates, unresolved cells, coverage and source sizes. It does not approve pages; human 3-pass review is still required.')
    with st.expander('Latest machine audit details'):st.json(audit_report)
else:st.info('No machine audit report yet. Run the audit below.')
with st.expander('Run machine audit (no approval)',expanded=False):
    remote=st.checkbox('Also check official Siemens PDF sizes (network)')
    if st.button('Run machine audit twice'):
        from audit_data import run_audit
        try:
            report=run_audit(remote)
            st.success(f"Audit complete: stable={report['stable']}, errors={len(report['errors'])}, warnings={len(report['warnings'])}")
            st.rerun()
        except Exception as e:st.error(f'{type(e).__name__}: {e}')
path=manual(ed);st.code('manuals/'+path.name,language=None)
if not path.exists():
    up=st.file_uploader('Add original Siemens PDF',type=['pdf'],key=ed)
    if up is not None and st.button('Save original PDF'):
        b=up.getvalue()
        try:
            with fitz.open(stream=b,filetype='pdf') as d:
                if len(d)!=src['pages'] or ed[5:]+'/'+ed[:4] not in ''.join(d[0].get_text().split()):raise ValueError('Wrong PDF edition or page count.')
            path.write_bytes(b);invalidate_publication(ed);st.rerun()
        except Exception as e:st.error(str(e))
    st.stop()
digest=current_digest(ed);st.caption('PDF SHA-256: '+digest)
if st.button('Extract draft tables (geometry-based)'):
    try:
        with st.spinner('Extracting source cells and audit evidence…'):n,pc=run(ed)
        st.success(f'{n} candidate rows, {pc} page audit entries. Review required.');st.rerun()
    except Exception as e:st.error(str(e))
audit=audit_data(ed,digest)
if not audit:st.warning('Run extraction first to validate the edition and produce a page audit.');st.stop()
with st.expander('All-page extraction audit'):st.dataframe(pd.DataFrame(audit),hide_index=True,width='stretch',height=400)
state=current_state(ed);good,total=coverage(ed,state)
jump=st.session_state.pop('jump'+ed,None)
if jump is not None:st.session_state['reviewpage'+ed]=jump
target=next_unfinished(ed,state,st.session_state.get('reviewpage'+ed,1))
if target and st.button(f'Jump to next unfinished page (p{target})'):
    st.session_state['reviewpage'+ed]=target;st.rerun()
def page_label(p):
    page=state['pages'].get(str(p))
    if page and page.get('ignored'):return f'{p:03} — out of scope'
    if p in good:return f'{p:03} — 3/3 OK'
    if page:return f'{p:03} — {len(checks(page))}/3'
    return f'{p:03} — Pending'
page_no=st.selectbox('Source page (cover = 1)',range(1,total+1),format_func=page_label,key='reviewpage'+ed)
raw=draft_page(ed,digest,page_no)
old=state['pages'].get(str(page_no)); current=old['rows'] if old else raw
c1,c2=st.columns([3,2]);c1.image(source_image(str(path),digest,page_no),caption='Original source image — inspect the full page, including footnotes, colors and merged cells.')
with c2:
    st.markdown('**Independent text evidence (PyMuPDF)**');st.text_area('Source text — geometry and colors may be lost',secondary_text(str(path),digest,page_no),height=360,disabled=True,key='source'+ed+str(page_no));st.caption('Candidate extraction uses pdfplumber. Neither extraction engine independently proves visual accuracy.')
    st.write('Extractor audit:',next((a['notes'] for a in audit if int(a['page'])==page_no),''))
    with st.expander('Raw candidate cell geometry / colour evidence'):st.json([{'description':r['description'],'raw_cells':r['raw_cells']} for r in raw],expanded=False)
classes=['Instruction / data tables','Other reference tables','No relevant tables']
editable=['kind','section','group','description',*src['cpus'],*LANGS,'notes','introduced_tia','introduced_s7_1200_fw','introduced_s7_1500_fw','introduced_g2_fw','version_evidence']
# Keep invisible raw evidence only in the immutable draft JSON; edited rows are reconstructed from the visible grid.
base=frame(current,editable)
if base.empty:base=pd.DataFrame(columns=editable,dtype=str)
revision_key=str(len(checks(old))) if old else 'new'
with st.form(f'edit-{ed}-{page_no}-{revision_key}'):
    cls=st.selectbox('Page classification',classes,index=classes.index(old['classification']) if old else (0 if raw else 2))
    notes=st.text_area('Page scope / footnotes / legend references (required)',old['notes'] if old else '')
    edit=st.data_editor(base,num_rows='dynamic',hide_index=True,width='stretch',column_config={'kind':st.column_config.SelectboxColumn(options=['instruction','data type','other'],required=True),'description':st.column_config.TextColumn(width='large'),**{cpu:st.column_config.SelectboxColumn(cpu,options=sorted(MARKS)) for cpu in src['cpus']}},key='grid'+ed+str(page_no)+revision_key)
    saved=st.form_submit_button('Save page corrections (changes reset all three passes)')
if saved:
    records=edit.fillna('').astype(str).to_dict('records')
    # Drop fully empty grid placeholders, but never silently remove partially filled rows.
    records=[r for r in records if any(v.strip() for v in r.values())]
    new=update_page(state,ed,page_no,records,cls,notes);save(ed,state);invalidate_publication(ed);st.rerun()
if old and old.get('ignored'):
    st.info('This page is marked out of scope (no extracted instruction/data-type rows). It does not need three passes. Save corrections above to return it to the normal review flow.')
elif old:
    done=checks(old);errors=validate_page(ed,old)
    st.markdown('**Review status**')
    for i,desc in enumerate(PASSES,1):
        st.write(('✅ ' if i<=len(done) else '○ ')+desc)
        if i<=len(done):st.caption(done[i-1]['reviewer']+' · '+done[i-1]['utc'])
    if errors:st.error('\n'.join(errors[:25]))
    if len(done)<3:
        with st.form('approve'+ed+str(page_no)+str(len(done))):
            reviewer=st.text_input('Reviewer name')
            agree=st.checkbox(PASSES[len(done)]+' I compared against the original PDF, not merely the previous extraction.')
            ok=st.form_submit_button(f'Approve pass {len(done)+1}',disabled=bool(errors))
        if ok:
            if not agree:st.error('Perform and confirm the independent comparison first.')
            else:
                try:
                    approve(state,ed,page_no,len(done)+1,reviewer);save(ed,state);invalidate_publication(ed)
                    if len(checks(state['pages'][str(page_no)]))==3:
                        nxt=next_unfinished(ed,state,page_no)
                        if nxt:st.session_state['jump'+ed]=nxt
                    st.rerun()
                except ValueError as e:st.error(str(e))
    else:st.success('3/3 review recorded for this exact page revision.')
else:st.info('Save the page, correct or add all missing rows, then perform three distinct reviews.')


