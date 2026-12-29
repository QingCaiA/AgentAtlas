"""Syntactic comparison of explicit Lean binder blocks, no elaboration or proof search."""
from collections import defaultdict
from contextlib import closing
import re
from . import adapter
from .store import digest, dump

PAIRS = {'(':')','[':']','{':'}','⦃':'⦄','⟨':'⟩'}
CLOSE = set(PAIRS.values())
NAME = re.compile(r"(?<![\w'.])([^\W\d][\w']*)(?![\w'])")
START = re.compile(r"^.*?\b(?:theorem|lemma)\s+([^\s:({\[]+)\s*")
SKIP = {'True','False','Prop','Type','Finset','Fintype','Decidable','Inhabited','Nonempty',
        'LinearOrder','DecidableEq','Classical','DecidablePred','Subsingleton','Nat','Int',
        'NeZero','IsEmpty','Nontrivial','Set','Finite','Fact','IsTrue','IsFalse'}


def block_end(t, pos):
    stack = []
    for j in range(pos,len(t)):
        c=t[j]
        if c in PAIRS: stack.append(PAIRS[c])
        elif c in CLOSE:
            if not stack or stack.pop()!=c: return None
            if not stack: return j
    return None


def signature(t):
    """Keep all explicit arguments. A binder may carry data instead of a hypothesis."""
    m=START.match(t)
    if not m or '…' in t or '--' in t or '"' in t: return
    i=m.end()
    binds=[]
    while i<len(t) and t[i] in '([{⦃':
        j=block_end(t,i)
        if j is None: return
        group=t[i+1:j].strip()
        names, sep, typ=group.partition(':')
        if not sep and t[i]=='[': names,typ='',group
        elif not sep or not re.fullmatch(r"[\w'\s]+",names): return
        if not typ.strip() or ':=' in typ: return
        binds.append((t[i],names.split(),typ.strip()))
        i=j+1
        while i<len(t) and t[i].isspace(): i+=1
    if i>=len(t) or t[i]!=':': return
    result=t[i+1:].strip()
    if not result or ':=' in result or ' where ' in result: return
    stack=[]
    for c in result:
        if c in PAIRS: stack.append(PAIRS[c])
        elif c in CLOSE and (not stack or stack.pop()!=c): return
    if stack:return
    return binds,result


def shape(binds,result):
    """Rename only explicit binders, simultaneously in types and result. Fail closed on shadowing."""
    names={}
    parts=[]
    if re.search(r'∀|∃|λ|↦|=>|\b(?:fun|let|match|by)\b|[#«»]',result):return
    def rename(v):
        return NAME.sub(lambda m:names.get(m[0],m[0]),v)
    for bracket,ids,typ in binds:
        if re.search(r'∀|∃|λ|↦|=>|\b(?:fun|let|match|by)\b|[#«»]',typ): return
        parts.append([bracket,len(ids),rename(typ)])
        for name in ids:
            if name in names or name=='_': return
            names[name]='#'+str(len(names))
    return dump([parts,rename(result)])


def atom(t):
    """Limited positive predicate applications, including exact argument order."""
    if len(t)>160: return
    m=re.fullmatch(r"([A-Z][\w'.]{2,})((?: (?:[\w'.]+|\([\w'. ]+\)))+)",t)
    if not m or m[1] in SKIP or m[1].split('.')[-1] in SKIP: return
    return m[1]


def conjuncts(t):
    # Only split a top-level conjunction with no competing binder/connective.
    if re.search(r'[→↔∨∀∃,:]|=>|↦|\b(?:let|fun|if|match|by)\b',t): return [t]
    level=0
    start=0
    result=[]
    for i,c in enumerate(t):
        if c in PAIRS:level+=1
        if c in CLOSE:level-=1
        if c=='∧' and level==0:
            result.append(t[start:i].strip())
            start=i+1
    return result+[t[start:].strip()]


def scan(store,ix):
    code={}
    defs=defaultdict(lambda:defaultdict(set))
    stats=dict(declarations=0,hidden=0,private=0,distinct_code=0,parsed=0)
    if not ix.s['import']: return [],defs,stats
    with closing(adapter.library(store,ix.s)) as db:
        live={k for k in ix.s['study'] if ix.check.check('e:MA:'+k)['status']=='active'}
        for study,qual,name,h in db.execute(
            "select study,qualified,name,code_hash from decls where kind not in ('theorem','lemma')"):
            if study in live:
                for word in {qual,name,name.split('.')[-1]}:
                    defs[study][word].add((qual,h))
        sql="""select d.study,d.qualified,d.line,d.signature,d.code_hash,d.important,f.digest,f.path
               from decls d join files f on f.study=d.study and f.path=d.path
               where d.kind in ('theorem','lemma') order by d.study,d.qualified,d.path,d.line"""
        for study,name,ln,sig,h,important,sha,p in db.execute(sql):
            stats['declarations']+=1
            if study not in live:
                stats['hidden']+=1
                continue
            if re.search(r'\bprivate\b',sig.split('theorem ')[0].split('lemma ')[0]):
                stats['private']+=1
                continue
            if h not in code: code[h]=[sig,{},0]
            code[h][1].setdefault(study,(name,ln,sha,adapter.name(p)))
            code[h][2]=max(code[h][2],important)
    stats['distinct_code']=len(code)
    entries=[]
    for h,(sig,loc,important) in code.items():
        pair=signature(sig)
        if not pair:continue
        binds,result=pair
        stats['parsed']+=1
        # Only predicate applications can bridge. Retain ALL other arguments as obligations.
        entries.append(dict(id='L-'+h[:18],source='lean',origins=loc,studies=tuple(loc),
                            name=next(iter(loc.values()))[0],hash=h,signature=sig,
                            premises=[typ for _,_,typ in binds],binds=binds,
                            conclusion=result,outputs=conjuncts(result),
                            shape=shape(binds,result),important=important))
    return entries,defs,stats
