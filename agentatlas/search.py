"""Transparent lexical search and scope-first retrieval, no external embeddings."""
import math,re
from collections import Counter,defaultdict
from contextlib import closing
from . import adapter
from .logic import canonical,clean,Evaluate
from .linear import integer_key
from .store import require

def words(s):
    s=clean(s).casefold()
    tokens=re.findall(r'[a-z][a-z._0-9-]*|[0-9]+(?:/[0-9]+)?|[\u3400-\u9fff]+|>=|<=|≠|≥|≤',s)
    return Counter(y for t in tokens for y in ([t] if len(t)<2 or not '\u3400'<=t[0]<='\u9fff' else [t[i:i+2] for i in range(len(t)-1)]))
def masked(s):
    s=re.sub(r'https?://\S+|\]\([^\n)]*\)|\x60{3}.*?\x60{3}',' ',clean(s).lower(),flags=re.S)
    return re.sub(r'(?<![a-z0-9])(?:[fa]-[a-z0-9_-]+|r\d+[a-z]?(?:-\d+)?|20\d{6}|第\s*\d+\s*轮)(?![a-z0-9])',' ',s)
def grams(s):
    s=''.join(re.findall(r'[a-z0-9\u3400-\u9fff]',masked(s)))
    return Counter(s[i:i+2] for i in range(len(s)-1))
def bm25(q,docs):
    if not docs:return []
    keys=set(q);n=len(docs)
    sizes={k:sum(d.values()) for k,d in docs.items()}
    avg=sum(sizes.values())/n or 1
    hits={k:keys.intersection(d) for k,d in docs.items()}
    df=Counter(t for ks in hits.values() for t in ks)
    wt={w:math.log(1+(n-m+.5)/(m+.5)) for w,m in df.items()}
    def score(k):
        c=1.2*(.25+.75*sizes[k]/avg)
        return math.fsum(wt[t]*2.2*docs[k][t]/(docs[k][t]+c) for t in hits[k])
    return sorted(((k,score(k)) for k in docs if hits[k]),key=lambda z:(-z[1],z[0]))
def fuse(rankings,weights=None):
    parts=defaultdict(dict)
    for name,ls in rankings.items():
        for idx,key in enumerate(ls,1):parts[key][name]=idx
    scores={k:math.fsum((weights or {}).get(a,1)/(60+n) for a,n in d.items()) for k,d in parts.items()}
    return sorted(scores,key=lambda k:(-scores[k],k)),parts,scores

class Index:
    def __init__(self,store,s):
        self.s=s;self.check=Evaluate(s)
        self.body={}
        if s['import']:
            with closing(adapter.library(store,s)) as c:
                self.body={k:adapter.blob(c,v['doc']) for k,v in s['study'].items()}
        self.head={k:words(t[:2400]) for k,t in self.body.items()}
        self.short={k:words(t[:600]) for k,t in self.body.items()}
        self.meta={k:words(' '.join([v['title']]*2+[v['summary'],v['limits'],' '.join(v['tags'])])) for k,v in s['study'].items()}
        self.claims={k:words(v['statement']+' '+' '.join(v.get('scope',{}).values())) for k,v in s['claim'].items()}
        self.extra={}
        for k,v in s['claim'].items():
            if v.get('study') and v.get('category')!='survey':
                self.extra.setdefault(v['study'],Counter()).update(self.claims[k])
    def find(self,q,n=10,mode='fused',exclude=''):
        require(1<=n<=200 and mode in ('fused','head','meta','full','legacy','case'),'查询参数错误')
        docs=self.s['study']
        if not q.strip():
            recent=sorted(docs,key=lambda k:(docs[k]['_rev'],docs[k].get('reported') or '',k),reverse=True)
            return [{'id':k,'ranks':{}} for k in recent if k!=exclude][:n]
        ts=words(q)
        options={'meta':self.meta,'head':self.head,'short':self.short}
        if mode=='full':options['full']={k:words(v) for k,v in self.body.items()}
        if mode in ('legacy','case'):options['case']=self.extra
        entries={a:[k for k,_ in bm25(ts,b) if k!=exclude] for a,b in options.items() if mode in ('fused','legacy') or mode==a}
        order,parts,score=fuse(entries,{'meta':.55,'head':.30,'short':.15} if mode=='fused' else None)
        exact=next((k for k in docs if k.casefold()==q.strip().casefold() and k!=exclude),None)
        if exact:order=[exact]+[k for k in order if k!=exact]
        return [dict(id=k,ranks=parts[k],score=round(score.get(k,0),6),exact=k==exact) for k in order[:n]]
    def match(self,statement,scope=None,exclude='',n=8):
        """Only a comparison proposal. No implication or proof inferred."""
        ref=canonical(statement)
        lhs=integer_key(statement,scope)
        score=dict(bm25(words(statement),self.claims))
        out=[]
        for k,v in self.s['claim'].items():
            if k==exclude:continue
            affine=lhs is not None and lhs==integer_key(v['statement'],v.get('scope'))
            same=canonical(v['statement'])==ref or affine
            if not same and k not in score:continue
            delta=None if scope is None else scope!=v.get('scope',{})
            label='scope_mismatch' if delta else 'integer_equivalent' if affine else 'same_form' if same else 'similar'
            out.append(dict(id=k,study=v.get('study'),statement=v['statement'],scope=v.get('scope',{}),match=label,
                            normalized_equal=same,score=round(score.get(k,0),4),status=self.check.check('c:'+k)['status']))
        return sorted(out,key=lambda x:(not x['normalized_equal'],-x['score'],x['id']))[:n]
    def gaps(self,k,n=5):
        r=self.check.route(k)
        for q in r['needs']:
            query=q.get('query',q['cap'])
            q['suggestions']=[] if q['matched'] else [dict(**row,title=self.s['study'][row['id']]['title']) for row in self.find(query,n,exclude=r['study'])]
            q['claim_suggestions']=[] if q['matched'] else self.match(query,q.get('scope',{}),n=n)
        return r
    def coverage(self,k,packet):
        r=self.check.route(k)
        delivered=set(packet)
        missing=[q['cap'] for q in r['needs'] if not delivered.intersection(q['matched'])]
        return dict(route=k,total=len(r['needs']),missing=missing,complete=not missing and not r['stop'],opposition=r['stop'])
    def packet(self,k,advice=False,limit=6):
        """Only approved claims and explicit evidence. Never merge suggestions into facts."""
        require(0<=limit<=100,'上限不在范围内')
        r=self.check.route(k)
        chosen=[];seen=set();omitted=set();records={};refs={}
        for q in r['needs']:
            for cid in q['matched']:
                if cid not in chosen:chosen.append(cid)
        def visit(ref):
            if ref in seen:return
            seen.add(ref)
            if len(records)+len(refs)>=limit:
                omitted.add(ref);return
            typ,i=ref.split(':',1)
            if typ=='e':
                ev=self.s['evidence'][i]
                refs[i]={a:ev[a] for a in ('origin','excerpt','sha','anchor','level','line','locator','_rev','derived') if a in ev}
                if ev.get('level')=='source':
                    refs[i].pop('excerpt',None)
                    refs[i]['locator']='材料身份指针，原文预览默认隔离'
                for p in ev.get('derived',[]):visit('e:'+p)
            else:
                v=self.s['claim'][i];check=self.check.check(ref)
                records[i]=dict(statement=v['statement'],scope=v.get('scope',{}),version=v['_rev'],valid_paths=check['paths'],
                    audit=self.s['review'][i]['decision'],review_revision=self.s['review'][i]['_rev'],evidence_roots=check['roots'])
                for group in check['paths']:
                    for child in group:visit(child)
        for stop in r['stop']:visit(stop)
        conflicts={cid:self.check.check('c:'+cid)['status'] for q in r['needs'] for cid in q['pending'] if self.check.check('c:'+cid)['status'] in ('opposed','conflict')}
        for cid in conflicts:
            for ref in self.s['claim'][cid].get('against',[]):
                if self.check.check(ref)['status']=='active':visit(ref)
        for cid in chosen:visit('c:'+cid)
        out=dict(version=self.s['rev'],visible_at=self.s['stamp'],mode='advice' if advice else 'evidence',
            route=k,goal=r['goal'],conditions=[{a:v for a,v in q.items() if a in ('cap','any','scope')} for q in r['needs']],
            missing=r['missing'],opposition=r['stop'],conflicts=conflicts,claims=records,evidence=refs,omitted=sorted(omitted),
            complete=not omitted and not r['missing'] and not r['stop'] and not conflicts)
        if advice:
            out['opinions']=[dict(author=x['author'],note=x['note'],revision=x['_rev']) for x in self.s['opinion'].values() if x['target'] in [k,*records]]
        return out
