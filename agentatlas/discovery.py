"""Find checkable connections. No edge from here enters the evidence evaluator."""
from collections import Counter, defaultdict
from itertools import combinations
import re
from . import extract, signatures
from .store import require, digest, dump

NOTICE = ('扫描只比较原文与签名，不读取历史演化边，也不调用 Lean。'
          '请逐项核对全局假设、隐式参数和剩余前提。独立复核记录另列。')
KINDS = ('shape','alternative','bridge','join','chain','parallel','blocked')


def prose(ix):
    for k,body in ix.body.items():
        v=ix.s['study'][k]
        if ix.check.check('e:MA:'+k)['status']!='active' or not body.strip():continue
        if k.endswith('-NEXT') or k.startswith('A-XFER'): continue
        yield from extract.extract(body,k,v['doc'],v['file'],v['_rev'])


def as_rule(x):
    # Keep a guard among unresolved conditions, never as a free conclusion.
    needs=([x['guard']] if x['guard'] else [])+x['premises']
    shape=dump([x['relation'],sorted(needs),x['conclusion']])
    return dict(x,studies=(x['study'],),name=x['file'],hash=x['sha'],important=0,
                premises=needs,outputs=[x['conclusion']],shape=shape,signature=x['quote'])


def fingerprint(defs,rule,head):
    """One common qualified name + declaration digest, per copy, where available."""
    result=set()
    for study in rule['studies']:
        options=defs.get(study,{}).get(head,set())
        if not options:return set()
        if len(options)>1:
            # Prefer a unique enclosing namespace. Never pick a random short name.
            full=rule['origins'][study][0].split('.')[:-1]
            options={(q,h) for q,h in options if q.split('.')[:-1]==full[:len(q.split('.'))-1]}
        if len(options)!=1:return set()
        result.update(options)
    return result


def compare(defs,a,b,heads):
    checks=[]
    for h in sorted(heads):
        x,y=fingerprint(defs,a,h),fingerprint(defs,b,h)
        ok=len(x)==len(y)==1 and x==y
        status='same' if ok else 'conflict' if x and y and not x&y else 'unknown'
        checks.append(dict(symbol=h,status=status,left=sorted(x),right=sorted(y)))
    return checks


def overlap(a,b):
    return a['hash']==b['hash'] or not set(a['studies']).isdisjoint(b['studies'])


def tokens(t):
    # Number-sensitive, case-sensitive. Used only in the separate analogy lane.
    words=re.findall(r'\\[a-zA-Z]+|[A-Za-z_]+|\d+|[\u3400-\u9fff]+|<=|>=|≠|≤|≥|[=><]',t)
    return {v for w in words for v in
            ([w[i:i+2] for i in range(len(w)-1)] if len(w)>1 and '\u3400'<=w[0]<='\u9fff' else [w])}


def equal_parts(a,b):
    common=Counter(a)&Counter(b)
    return dict(both=list(common.elements()),left=list((Counter(a)-common).elements()),
                right=list((Counter(b)-common).elements()))


def lean_variables(r):
    return {n:t for _,names,t in r['binds'] for n in names}


def conflict(steps):
    # Obvious local contradictions only. Absence of these conflicts proves nothing.
    exprs={p.strip() for r in steps for p in [*r['premises'],*r['outputs']]}
    for p in exprs:
        if p.startswith('¬') and p[1:].strip() in exprs: return '存在表面否定冲突'
    return ''


def definitions_for_shape(a):
    # Compare application heads and named operators, including within compound types.
    return set(re.findall(r"(?<![\w'.])([A-Za-z][\w'.]{2,})(?= )",
                          ' ; '.join(a['premises']+[a['conclusion']]))) - signatures.SKIP


def eligible_prose(r):
    return not r['flags'] and len(r['conclusion'])<=400


class Discovery:
    def __init__(self, store, ix, extra=(), *, raw=None):
        self.ix=ix
        if raw is None:
            lean,defs,stats=signatures.scan(store,ix)
            prose_rows=list(prose(ix))
        else:
            lean,defs,stats,prose_rows=raw
        self.stats=dict(stats)
        self.rows={}
        self.all=[]
        self.truncated=[]
        self.stats['prose']=len(prose_rows)
        self.stats['prose_studies']=len({v['study'] for v in prose_rows})
        self.stats['prose_flagged']=sum(bool(t['flags']) for t in prose_rows)
        self.stats['labelled_blocks']=sum(t['relation']=='statement' for t in prose_rows)
        self.stats['deferred']=Counter()
        self.build(lean,defs,'lean')
        self.build([as_rule(x) for x in [*prose_rows,*extra] if x['relation']!='statement'],{},'prose')
        self.all.sort(key=lambda r:(r['rank'],r['id']))
        # Present distinct links first so a ubiquitous predicate cannot fill the first page.
        seen=Counter()
        for row in self.all:
            signature=(row['kind'],tuple(x['condition'] for x in row['links']))
            seen[signature]+=1
            row['position_in_group']=seen[signature]
        for row in self.all:
            signature=(row['kind'],tuple(x['condition'] for x in row['links']))
            row['group_size']=seen[signature]
        self.all.sort(key=lambda r:(r['position_in_group'],r['rank'],r['id']))
        self.stats['counts']=dict(Counter(x['kind'] for x in self.all))
        self.stats['deferred']=dict(self.stats['deferred'])

    def add(self,kind,steps,links=(),checks=(),reason='',score=0,common=None):
        ids=[r['id'] for r in steps]
        if len(set(ids))<len(ids):return
        problem=conflict(steps)
        if problem:
            kind='blocked'
            reason=problem
        data=dict(kind=kind,source=steps[0]['source'],ids=ids,links=list(links),
                  definition_checks=list(checks),reason=reason,common=common)
        key='D-'+digest(dump(data))[:16]
        # The display rank is a reading order, never a probability of validity.
        weight={'chain':0,'shape':1,'join':2,'bridge':3,'alternative':4,'parallel':5,'blocked':6}
        data.update(id=key,rank=(weight[kind],score,-sum(r['important'] for r in steps)))
        self.all.append(data)

    def build(self,rules,defs,source):
        formal=source=='lean'
        groups=defaultdict(list)
        providers=defaultdict(list)
        wants=defaultdict(list)
        for r in rules:
            self.rows[r['id']]=r
            if not formal and not eligible_prose(r):continue
            if r['shape'] and r['conclusion'] not in ('False','True') and len(r['signature'])>=18:
                groups[r['shape']].append(r)
            for pool,parts in [(providers,r['outputs']),(wants,r['premises'])]:
                for p in dict.fromkeys(parts):
                    if (signatures.atom(p) if formal else 3<=len(p)<=180):pool[p].append(r)
        for group in groups.values():
            if len(group)>60:
                self.truncated.append('同构组超过 60 项')
                continue
            for a,b in combinations(group,2):
                if overlap(a,b) or (formal and a['signature']==b['signature']): continue
                checks=[]
                if formal:
                    heads=definitions_for_shape(a)
                    heads={h for h in heads if any(h in defs.get(s,{}) for s in a['studies']+b['studies'])}
                    checks=compare(defs,a,b,heads)
                blocked=any(t['status']=='conflict' for t in checks)
                msg='同形但定义或命名空间不同' if blocked else '显式参数与结论同形' if formal else '句内条件与结论相同，待核全文范围'
                self.add('blocked' if blocked else 'shape',[a,b],checks=checks,reason=msg,
                         score=0 if checks and all(v['status']=='same' for v in checks) else 1)
        edges=defaultdict(list)
        for p,left in providers.items():
            right=[(b,p) for b in wants[p]]
            # A short name and its qualified spelling may refer to the same predicate.
            # Check both declaration identities against the local catalog before linking.
            if formal:
                h=signatures.atom(p)
                suffix=p[len(h):]
                names={q for a in left for q,_ in fingerprint(defs,a,h)}
                for alias in sorted((names|{h.split('.')[-1]})-{h}):
                    right.extend((b,alias+suffix) for b in wants.get(alias+suffix,[]))
            if len(left)>100 or len(left)*len(right)>10000:
                self.truncated.append('高频条件 '+p[:70])
                continue
            head=signatures.atom(p) if formal else ''
            for a,b in combinations(left,2):
                if overlap(a,b) or a['conclusion']!=p or b['conclusion']!=p:continue
                different=equal_parts(a['premises'],b['premises'])
                if not different['left'] and not different['right']:continue
                checks=compare(defs,a,b,[head]) if formal else []
                if any(x['status']!='same' for x in checks):
                    self.stats['deferred']['alternative_definition']+=1
                    continue
                self.add('alternative',[a,b],checks=checks,common=different,reason='结论相同，列出各自多出的条件')
            for a in left:
                for b,need in right:
                    if overlap(a,b) or p in a['premises'] or need in b['outputs']: continue
                    checks=compare(defs,a,b,[head]) if formal else []
                    if formal and p!=need:
                        other=signatures.atom(need)
                        x,y=fingerprint(defs,a,head),fingerprint(defs,b,other)
                        if not (len(x)==1 and x==y):continue
                        checks=[dict(symbol=head+' ↔ '+other,status='same',left=sorted(x),right=sorted(y))]
                    if any(x['status']!='same' for x in checks):
                        self.stats['deferred']['bridge_'+checks[0]['status']]+=1
                        continue
                    if formal:
                        av,bv=lean_variables(a),lean_variables(b)
                        args=set(signatures.NAME.findall(p))
                        if head in av or head in bv or any(av[n]!=bv[n] for n in args&av.keys()&bv.keys()):
                            self.stats['deferred']['incompatible_binder']+=1
                            continue
                    if conflict([a,b]) or set(a['premises'])&set(b['outputs']):
                        self.stats['deferred']['cycle_or_negative']+=1
                        continue
                    link=dict(provider=a['id'],consumer=b['id'],condition=need,projected=a['conclusion']!=p)
                    if p!=need:link['supplied_as']=p
                    self.add('bridge',[a,b],[link],checks,reason='前一声明的结论对应后一项的显式前提',
                             score=len(left)*len(right))
                    edges[b['id']].append((a,link,checks))
        # AND joins and two-link paths require three nonoverlapping source groups.
        for k,options in edges.items():
            b=self.rows[k]
            if len(options)>60:
                self.truncated.append(k+' 超过 60 条入边')
                continue
            for (a,x,ca),(z,y,cz) in combinations(options,2):
                if x['condition']==y['condition'] or overlap(a,z):continue
                if set(a['outputs'])&set(z['premises']) or set(z['outputs'])&set(a['premises']): continue
                self.add('join',[a,z,b],[x,y],ca+cz,reason='两个来源分别对应目标的不同前提')
            for a,x,ca in options:
                for z,y,cz in edges.get(a['id'],[]):
                    if overlap(z,b) or set(b['outputs'])&set(z['premises']):continue
                    self.add('chain',[z,a,b],[y,x],cz+ca,reason='连续两次结论与前提匹配，仍需补查其余条件')
        if not formal:self.analogies(rules)

    def analogies(self,rules):
        paired=[(r,tokens(' '.join(r['premises'])),tokens(r['conclusion'])) for r in rules
                if '上文含保留意见' not in r['flags'] and len(r['quote'])<800]
        for (a,la,ra),(b,lb,rb) in combinations(paired,2):
            if overlap(a,b) or a['shape']==b['shape']:continue
            l=la&lb
            if len(l)<3:continue
            r=ra&rb
            if len(r)<2 or len(l|r)<8:continue
            score=(len(l)/len(la|lb)+len(r)/len(ra|rb))/2
            if score<.37:continue
            self.add('parallel',[a,b],reason='条件与结论有共同术语，核对参数变化及否定词',
                     score=-round(score,5),common={'premise_terms':sorted(l),'result_terms':sorted(r),
                     'left_only':sorted((la|ra)-(lb|rb)),'right_only':sorted((lb|rb)-(la|ra))})

    def present(self,r,focus):
        d=self.ix.s['study']
        k=focus if focus in r['studies'] else r['studies'][0]
        out=dict(id=r['id'],study=k,copies=r['studies'],premises=r['premises'],
                 conclusion=r['conclusion'],signature=r['signature'],
                 limits=d.get(k,{}).get('limits',''),verification=d.get(k,{}).get('verification',''))
        if r['source']=='prose':
            return dict(**out,file=r['file'],line=r['line'],end_line=r['end_line'],sha=r['sha'],
                        name=r['section'] or '原文',flags=r['flags'],context=r['context'],relation=r['relation'])
        name,line,sha,file=r['origins'][k]
        return dict(**out,file=file,sha=sha,line=line,name=name,code_hash=r['hash'],binders=r['binds'])

    def result(self,rec,focus):
        steps=[self.present(self.rows[i],focus) for i in rec['ids']]
        for r in steps:
            linked=Counter(v['condition'] for v in rec['links'] if v['consumer']==r['id'])
            r['remaining']=list((Counter(r['premises'])-linked).elements())
        collisions=[]
        if rec['source']=='lean':
            by_id={r['id']:r for r in steps}
            def letters(t):
                return {x for x in signatures.NAME.findall(t) if len(x)==1}
            for link in rec['links']:
                a,b=[by_id[link[k]] for k in ('provider','consumer')]
                def free_names(r):
                    return letters(' '.join([*r['premises'],r['conclusion']]))
                extra=(free_names(a)&free_names(b))-letters(link['condition'])
                if extra:
                    collisions.append(dict(left=a['study'],right=b['study'],symbols=sorted(extra)))
        notes=[o for o in self.ix.s.get('opinion',{}).values() if o['target']==rec['id']]
        snapshot=self.ix.s.get('import',{}).get('MA:library',{}).get('sha')
        return dict(**{a:b for a,b in rec.items() if a!='rank'},steps=steps,status='candidate' if
                    rec['kind']!='blocked' else 'blocked',proof=False,check_separately=collisions,
                    opinion_count=len(notes),same_snapshot_notes=sum(o.get('snapshot')==snapshot for o in notes))

    def query(self,key='',q='',mode='',limit=12,offset=0):
        require(mode in ('','all','lean','prose',*KINDS),'未知的关联类型')
        require(offset>=0,'起始位置无效')
        def accept(r):
            if mode not in ('','all',r['kind'],r['source']):return False
            rows=[self.rows[v] for v in r['ids']]
            if key and not (r['id']==key or any(key in x['studies'] or key==x['id'] for x in rows)):return False
            return not q or any(q.casefold() in (' '.join(x['studies'])+' '+x['name']+' '+x['signature']).casefold() for x in rows)
        filtered=[r for r in self.all if accept(r)]
        results=[self.result(r,key) for r in filtered[offset:offset+limit]]
        return dict(rev=self.ix.s['rev'],total=len(filtered),offset=offset,results=results,
                    counts=dict(Counter(r['kind'] for r in filtered)),stats=self.stats,
                    truncated=self.truncated,notice=NOTICE)
