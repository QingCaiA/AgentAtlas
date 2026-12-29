"""Propose falsifiable questions, not approvals. Only explicit archived structure is used."""
from collections import Counter,defaultdict
from contextlib import closing
from itertools import combinations
import re
from . import adapter,signatures
from .store import digest,dump,require
from .discovery import Discovery

ADVICE='限定于当前本地快照。相似问题和反例是待核线索，未检到不表示首创。提问不会自动登记为成果或启动续研。'


def describe(r):
    return {k:r[k] for k in ('study','name','line','sha','file','signature','hash','copies')}


def propose(kind,title,question,targets,evidence,why,test,stop,**kw):
    rows=[describe(v) for v in evidence]
    ident=digest(dump([kind,targets,sorted(v['hash'] for v in evidence)]))[:16]
    return dict(id='Q-'+ident,kind=kind,title=title,question=question,targets=targets,evidence=rows,
                why=why,test=test,stop=stop,status='candidate',**kw)


def rules(engine,exclude=()):
    for r in engine.rows.values():
        if r['source']!='lean' or r['name'] in exclude:continue
        k=r['studies'][0]
        name,line,sha,file=r['origins'][k]
        yield dict(r,study=k,copies=r['studies'],line=line,sha=sha,file=file,name=name)


def steps(s):
    """Find positive integer offsets on a predicate parameter, never arbitrary constants."""
    # Locate input predicates using binder syntax, independent of theorem names.
    for m in re.finditer(r'\([\w\']+\s*:\s*([A-Z]\w+)\s+(\w+)\s+([a-z]\w*)\s*\)',s):
        pred,witness,parameter=m.groups()
        for offset in re.finditer(r'\(\s*'+re.escape(parameter)+r'\s*\+\s*([1-9]\d{0,6})\s*\)',s[m.end():]):
            tail=s[m.end():][:offset.start()]
            if ' : ' not in tail:continue
            yield (pred,int(offset[1]),parameter)


def repeat_cost(store,ix):
    """Infer a repeated cost from invocation locations, a sum, a supplier and an end user."""
    if not ix.s['import']:return
    with closing(adapter.library(store,ix.s)) as db:
        permitted={k for k in ix.s['study'] if ix.check.check('e:MA:'+k)['status']=='active'}
        rs={}
        costs=defaultdict(dict)
        data=db.execute("""select d.id,d.study,d.name,d.qualified,d.signature,d.line,f.digest,d.path,d.code_hash
            from decls d join files f using(study,path) where d.kind in ('theorem','lemma') order by d.id""")
        for i,k,short,name,sig,line,h,p,ch in data:
            if k not in permitted or sig.startswith('private '):continue
            rs[i]=dict(study=k,short=short,name=name,line=line,sha=h,file=adapter.name(p),signature=sig,
                       hash=ch,copies=[k],path=p)
            if '+' in sig:
                for label,inc,v in steps(sig):
                    costs[i][label]=(inc,v)
        uses=defaultdict(set)
        back=defaultdict(set)
        for a,b in db.execute('select a,b from name_hits'):
            if a in rs and b in rs:
                uses[a].add(b)
                if b in costs:back[b].add(a)
        seen=set()
        for parent in sorted(costs):
            r=rs[parent]
            if r['hash'] in seen:continue
            for label,(increase,var) in costs[parent].items():
                calls=[j for j in sorted(uses[parent]) if label in costs.get(j,{})]
                if not calls:continue
                end=db.execute('select min(line) from decls where study=? and path=? and line>?',
                               (r['study'],r['path'],r['line'])).fetchone()[0] or r['line']+90
                lines=adapter.blob(db,r['sha']).splitlines()[r['line']-1:end-1]
                proof='\n'.join(lines).split(':= by',1)
                if len(proof)!=2:continue
                proof=re.sub(r'/-.*?-/|--[^\n]*','',proof[1],flags=re.S)
                ledger=[]
                for j in calls:
                    word=rs[j]['short']
                    count=len(re.findall(r"(?<![\w'])"+re.escape(word)+r"(?![\w'])",proof))
                    if count:ledger.append((j,count,costs[j][label][0]))
                if sum(n*c for _,n,c in ledger)!=increase:continue
                for j,n,price in ledger:
                    if n<2:continue
                    once=increase-(n-1)*price
                    # Find a downstream stated numeral and the input theorem furnishing its start.
                    def constants(t):
                        return [int(z) for z in re.findall(r'\b'+re.escape(label)+r'\s+\w+\s+(\d+)\b',t['signature'])]
                    transfers=[]
                    for child in sorted(back[parent]):
                        for final in constants(rs[child]):
                            for seed in sorted(uses[child]):
                                if final-increase in constants(rs[seed]):
                                    transfers.append((seed,child,final-increase,final,final-increase+once))
                    if not transfers:continue
                    seed,child,before,after,want=transfers[0]
                    helpers=[i for i in sorted(uses[j]) if costs.get(i,{}).get(label,(None,))[0]==price
                             and '∀ ' in rs[i]['signature']]
                    refs=list(dict.fromkeys([parent,*[v[0] for v in ledger],*helpers,seed,child]))
                    use=rs[j]['short']
                    cut=rs[helpers[0]]['short'] if helpers else ''
                    premise=''
                    if helpers:
                        sig=rs[helpers[0]]['signature']
                        m=re.search(r'\(\w+ : (∀ .*)\) : ',sig)
                        if m:premise=m[1]
                    eq=' + '.join(f'{count}×{cost}' if count>1 else str(cost) for _,count,cost in ledger)
                    seen.add(r['hash'])
                    yield propose('repeat',f'{r["short"]} 的增量能否从 {increase} 降至 {once}？',
                        f'保留 {r["short"]} 的全部假设和最终构造。{use} 被调用 {n} 次，能否在最后一次操作后相对最初对象只验证一次 {cut or label} 的条件？',
                        dict(predicate=label,increment=increase,candidate_increment=once,base=before,current=after,target=want,
                             local_obligation=premise,formula=f'{eq} = {increase}'),
                        [rs[z] for z in refs],f'{rs[child]["short"]} 的 {label} 指标将由 {after} 变为 {want}，其他结论必须原样保留。',
                        '找出最后仍被选中、满足内部条件、最初却未选中的对象。先检验局部保持条件，再尝试证明完整改进。',
                        '局部保持失败只排除这条充分路线。检查是否已有无条件的同等或更强结果。',
                        ledger=[dict(theorem=rs[t]['name'],uses=count,cost=cost) for t,count,cost in ledger],
                        excerpt='\n'.join(lines[:24]))


def shared_witness(rs):
    """Expose the quantifier mistake of identifying two different existential witnesses."""
    grouped=defaultdict(list)
    for r in rs:
        m=re.match(r'^∃ (\w+) : ([^,]+), (.*)',r['conclusion'])
        if not m or '→' not in m[2]:continue
        tail=re.sub(r'(?<!\w)'+re.escape(m[1])+r'(?!\w)','@',m[3])
        pos=tail.find('→ ∀',tail.find('∀ '))
        if pos<50 or tail[:pos].count('@')<2:continue
        prefix=tail[:pos]
        if not ('∃' in prefix and '∀' in prefix):continue
        heads=re.findall(r"([A-Z][\w.]+)\s+@",prefix)
        if not heads:continue
        shape=(m[2],re.sub(r'\s+','',prefix))
        grouped[shape].append((r,tail[pos+2:].strip(),heads[-1]))
    for (typ,prefix),group in grouped.items():
        if len(group)>32:continue
        for (a,u,h),(b,v,h2) in combinations(group,2):
            if h!=h2 or u==v or a['hash']==b['hash']:continue
            # Guard against recording a pair where one body explicitly covers both tails.
            if any(u in t and v in t for _,t,_ in group):continue
            left=a['name'].split('.')[-1];right=b['name'].split('.')[-1]
            card=propose('witness',f'{left} 与 {right} 能共用一个见证吗？',
                f'分别存在类型为 {typ} 的见证，且两边都要求对每个满足 {h} 的实现成立。两组参数约束同时可行时，是否能选同一个见证，使两个后续性质同时成立？',
                dict(witness_type=typ,shared_test=h,shared_prefix=prefix,left_tail=u,right_tail=v,
                     left_requirements=a['premises'],right_requirements=b['premises']),
                [a,b],'可把两个分别成立的存在命题改造成对同一个实现的联合保证。不同来源中的同名定义也要核对。',
                '先找共同参数区间并检查非空。固定一组见证后检验两侧。若需不交，第二次应用须额外排除第一份使用的资源。',
                '两份各自的见证不同不足以证否。反例需排除全部合法共同见证，或找出两套约束互斥。')
            if '↔' in u and '↔' in v and u.split('↔')[0]==v.split('↔')[0]:
                card.update(status='compatibility',warning='同一性质带有两套充要条件。先检查右端同时成立的参数范围。')
            yield card


def bound_variants(rs,retain=()):
    """Transfer an observed bound to a wider scope, or trade output guarantees for a bound."""
    buckets=defaultdict(list)
    for r in rs:
        m=re.fullmatch(r'∃ (\w+) : ([^,]+), (.+) ∧ ([A-Z]\w*) (\w+) (\d+)',r['conclusion'])
        if not m or m[1]!=m[5] or '∧' not in m[3]:continue
        ns=r['name'].rsplit('.',1)[0]
        buckets[ns,m[2],m[4]].append((r,m[3],int(m[6])))
    for (ns,typ,head),group in buckets.items():
        for (a,x,lo),(b,y,hi) in combinations(sorted(group,key=lambda t:t[2]),2):
            if lo>=hi or a['conclusion'].split(' : ')[0]!=b['conclusion'].split(' : ')[0]:continue
            A,B=set(a['premises']),set(b['premises'])
            if not B.issubset(A):continue
            if x==y and A>B:kind='scope'
            elif x!=y and A==B:kind='trade'
            else:continue
            diff=sorted(A-B)
            if len(diff)>1:continue
            target=b['conclusion'][:-len(str(hi))]+str(lo)
            matching=[z for z,_,_ in group if z['conclusion']==target and set(z['premises'])<=B]
            if matching and not retain:continue
            card=propose(kind,f'{head} 能否由 {hi} 改为 {lo}？',
                ('去掉额外前提 '+'、'.join(diff)+'，' if diff else '保留后一条声明中对同一个见证的所有限制，')+
                f'能否取得前一条中的 {head} 参数 {lo}？',
                dict(witness_type=typ,current=hi,target=lo,removed=diff,required=sorted(B),goal=target),
                [a,b],'两条声明分别给出了所需的数值和适用范围。参数的优劣方向须先核实。',
                '先验证缺失条件是否由剩余条件推出，再查能否复用同一见证，不能把两个存在量词合并。',
                '单个见证失败不足以否定存在性。核对所有后继结果、外部文献和已有方向。')
            if matching:
                # Preserve the original two-source ID. A new declaration is an
                # extra citation. Only an active review can resolve this card.
                if card['id'] not in retain:continue
                card.update(status='prior_alert',warning='已收录与目标相符的声明，见下方来源。核对结果以有效的本机审核记录为准。')
                card['evidence'].extend(describe(z) for z in matching)
            yield card


def collect(store,ix,engine=None):
    d=engine or Discovery(store,ix)
    rs=list(rules(d))
    retain={q for claim in ix.s['claim'].values() for q in claim.get('resolves',[])}
    rows=[*repeat_cost(store,ix),*shared_witness(rs),*bound_variants(rs,retain)]
    # A direct call in a sibling proof lowers priority. It need not establish the
    # stronger uniform quantifiers, so do not automatically mark the problem solved.
    if ix.s['import']:
        with closing(adapter.library(store,ix.s)) as db:
            for row in rows:
                if row['kind']!='witness':continue
                for a,b in [row['evidence'],list(reversed(row['evidence']))]:
                    if not set(a['copies'])&set(b['copies']):continue
                    body=adapter.blob(db,a['sha']).splitlines()
                    text='\n'.join(body[a['line']-1:a['line']+48])
                    chunk=re.split(r'(?m)^\s*(?:theorem |lemma |def |end )',text,2)
                    part=chunk[1] if len(chunk)>1 else text
                    proof=part.split(':= by',1)[-1]
                    if re.search(r'(?<![\w.])'+re.escape(b['name'].split('.')[-1])+r'\s',proof):
                        row.update(status='prior_alert',warning='一侧证明已出现另一侧的名称，先复核原证明的参数选择。')
    unique={}
    for item in rows:
        key=item['id']
        if key in unique:continue
        projects={p for r in item['evidence'] for p in r['copies']}
        item['related_cases']=[k for k,r in ix.s['claim'].items() if r.get('category')=='case' and r.get('study') in projects]
        item['related_routes']=[k for k,r in ix.s['route'].items() if r.get('study') in projects]
        # A nearby idea is an alert, not a novelty verdict.
        numbers=[str(item['targets'][k]+j) for k in ['target'] if k in item['targets'] for j in (0,1)]
        item['prior_alerts']=[k for k,r in ix.s['route'].items()
            if any(re.search(r'(?<!\d)'+n+r'(?!\d)',r['goal']) for n in numbers)]
        if item['prior_alerts']:item['status']='prior_alert'
        item['reviews']=[]
        for k,v in ix.s['claim'].items():
            if key not in v.get('resolves',[]):continue
            state=ix.check.check('c:'+k)['status']
            item['reviews'].append(dict(claim=k,status=state))
            if state=='active':item['status']='local_result'
        unique[key]=item
    return list(unique.values())


def view(rows,rev,key='',q='',limit=20,mode=''):
    def keep(x):
        if key and x['id']!=key and not any(key in t.split('-') or key==t for y in x['evidence'] for t in y['copies']):return False
        if mode and mode not in ('all',x['kind'],x['status']):return False
        return not q or q.casefold() in dump(x).casefold()
    chosen=[r for r in rows if keep(r)]
    if key or q:
        chosen.sort(key=lambda r:r['status']!='local_result')
    return dict(rev=rev,total=len(chosen),counts=dict(Counter(x['kind'] for x in chosen)),
                results=chosen[:limit],notice=ADVICE)
