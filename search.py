"""Offline fuzzy ranking; exact comparison never uses fuzzy results as evidence."""
import re, unicodedata
from rapidfuzz import fuzz
from extract import LANGS

def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',str(s)).casefold().split())

def command_tokens(s):
    return re.findall(r'[A-Za-z_][A-Za-z0-9_]*',str(s))

def exact_command(row,query):
    q=norm(query)
    if not q: return False
    for lang in LANGS:
        v=norm(row.get(lang,''))
        if v==q or q in [norm(t) for t in command_tokens(v)]: return True
    return row.get('kind')=='data type' and norm(row.get('description',''))==q

def score(row,query):
    q=norm(query)
    if not q: return 100
    commands=' '.join(str(row.get(l,'')) for l in LANGS)
    fields=[commands,str(row.get('description','')),str(row.get('group','')),str(row.get('section','')),str(row.get('notes','')),str(row.get('version_evidence','')),str(row.get('page_notes',''))]
    hay=norm(' '.join(fields))
    if exact_command(row,q): return 100
    if q in norm(commands): return 97
    if q in hay: return 93
    words=q.split()
    if all(w in hay for w in words): return 89
    # Require each query token to match some source word; avoid high scores from one incidental substring.
    tokens=re.findall(r'\w+',hay)
    if not tokens:return 0
    term=min(max(fuzz.ratio(w,t) for t in tokens) for w in words)
    phrase=max(fuzz.token_set_ratio(q,norm(f)) for f in fields if f.strip()) if any(f.strip() for f in fields) else 0
    return round(.8*term+.2*phrase)

def ranked(rows,query,threshold=68):
    result=[(score(r,query),r) for r in rows]
    return sorted(((s,r) for s,r in result if s>=threshold),key=lambda x:-x[0])
