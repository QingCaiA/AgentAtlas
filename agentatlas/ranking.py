"""Transparent, versioned, deterministic portfolio selection. No learned outcomes."""
import re
from collections import Counter,defaultdict
from contextlib import closing
from .adapter import library
from .store import digest,dump,require

MAXIMA={'推进价值':24,'可突破性':20,'依赖与复用':16,'可核验性':16,'历史区分度':14,'成本可控性':10}
BASE={'choice':17,'order':20,'cases':16,'scope':15,'idea':14,'open':13,'formal':4,
      'trade':15,'witness':17,'repeat':16}
EASE={'choice':15,'order':10,'cases':14,'scope':11,'idea':10,'open':7,'formal':6,
      'trade':12,'witness':9,'repeat':14}
FAMILY=re.compile(r'(?<![A-Za-z0-9])R\d{1,3}(?!\d)')
TERMS=re.compile('分类|充要|最优|最小|最大|一般|精确|统一|阈值|推广|存在性|增长阶|上下界|必要条件|等价|猜想')
TESTABLE=re.compile(r'[\d=<>≥≤≠∣∀∃]|构造|判据|有限|反例|枚举|删除|去掉|排除')
WIDE=re.compile('一般|任意|全部|普遍|全域|任一|无条件|所有')
PROOF=re.compile('Lean|重放|内核|公理')
COSTLY=re.compile('穷举|大规模|大内存|集群|指数级|外部依赖|超时|大型')
STOP=re.compile('已被推翻|命题为假|已有反例否定|已撤回|已作废|已解决全部')
THRESHOLD=0.68


def grams(text):
    clean=re.sub(r'[^\u3400-\u9fffA-Za-z0-9=<>≤≥∣≠]', '',text)
    return {clean[i:i+3] for i in range(len(clean)-2)}


def similarity(a,b):
    return len(a&b)/max(1,len(a|b))


def context(board):
    s=board.studies
    counts={}
    if s:
        with closing(library(board.ix_store,board.ix.s)) as db:
            counts=dict(db.execute("select study,count(distinct code_hash) from decls where kind in ('lemma','theorem') group by study"))
    graph=defaultdict(set)
    for e in board.edges:
        if not e['revision'] and e['kind']=='定理演化':
            graph[e['src']].add(e['dst'])
            graph[e['dst']].add(e['src'])
    return dict(theorems=counts,neighbors=graph,cases=Counter(x['study'] for x in board.failures),
                cards=s,hist=board.history)


def describe(row,ctx):
    k=row['study']
    v=ctx['cards'][k]
    ids=set(row.get('copies',[]))|{k}
    families={f for i in ids for f in FAMILY.findall(i)}
    other=ctx['neighbors'][k]-ids
    checks=ctx['hist'][k]
    quote=row['quote']
    goal=row['question']
    problem=goal+' '+quote
    n=ctx['theorems'].get(k,0)
    parent=any(ctx['theorems'].get(p,0)>0 for p in checks['predecessors'])
    features=dict(connected=len(other),copies=len(ids),theorems=n,parent_formal=parent,
                  cases=ctx['cases'][k],broad=bool(WIDE.search(problem)),
                  important=bool(TERMS.search(problem)),concrete=bool(TESTABLE.search(problem)),
                  boundary=bool(re.search('仅|只|假设|若|当|条件|限制|范围|必要|前提|至少|至多|取值|未证',problem)),
                  proof_record=bool(PROOF.search(v['verification']+v['status'])),
                  compound=quote.count('、')>=3 or len(quote)>155,
                  costly=bool(COSTLY.search(problem)),explicit=row['source'] in ('limits','idea'),
                  cross=len(families)>1 or len(ids)>1)
    reasons=[]
    if row['status']!='candidate':reasons.append('状态需排除或复核 · '+row['status'])
    if checks['revisions']:reasons.append('原记录有修订待核')
    if row['kind']=='formal':reasons.append('仅核验或补链接')
    if STOP.search(problem):reasons.append('已有负面或解决提示')
    if row['kind']=='scope' and row['source']=='summary':
        # Suppress broken antecedents and weakening an existential example.
        guard=goal.partition('「')[2].partition('」')[0]
        if not guard.strip() or len(guard)>32 or re.search('推导|证明|推出|结论|给出|得到|⇒|→|等价',guard):
            reasons.append('条件片段含结论或截断风险')
        if re.search(r'\d+\s*点\s*\d+\s*边|给出.*例|构造.*例|存在.*且',quote):
            reasons.append('可能只放宽了存在见证')
    if row['kind']=='open' and not re.search('未|开放|待证|待解|待定|尚缺|能否|是否',quote):
        reasons.append('没有明确的开放标记')
    if not quote.strip():reasons.append('缺少原文定位')
    return features,reasons,ids,families


def points(kind,f,near):
    # Count each feature at most once. No topic, file name, date, or outcome bonus.
    return {
        '推进价值':min(24,BASE.get(kind,10)+4*f['important']+3*f['broad']),
        '可突破性':max(0,min(20,EASE.get(kind,7)+3*f['concrete']+2*f['boundary']-4*f['compound'])),
        '依赖与复用':min(16,3*min(f['connected'],3)+4*f['cross']+3*f['parent_formal']),
        '可核验性':min(16,6*(f['theorems']>0)+3*f['parent_formal']+3*f['proof_record']
                     +2*(f['cases']>0)+2*f['concrete']),
        '历史区分度':max(0,11+3*f['explicit']-round(10*near)),
        '成本可控性':max(0,10-3*f['broad']-3*f['compound']-2*f['costly']
                        -2*(not f['theorems'] and not f['parent_formal']))}


def rank(rows,ctx,count=5,screen=None):
    records=[]
    require(len({x['id'] for x in rows})==len(rows),'重复问题编号')
    texts={r['id']:grams(r['quote']) for r in rows}
    sets={}
    for x in rows:
        key=x['id']
        f,reasons,ids,families=describe(x,ctx)
        review=screen(x) if screen else None
        if review:reasons.extend(r for r in review['reasons'] if r not in reasons)
        sets[key]=(ids,families)
        sim,neighbor=max(((similarity(texts[key],g),k) for k,g in texts.items() if k!=key),default=(0,''))
        scores=points(x['kind'],f,sim)
        records.append(dict(id=key,study=x['study'],title=ctx['cards'][x['study']]['title'],
                        kind=x['kind'],origin=x['origin'],status=x['status'],question=x['question'],
                        quote=x['quote'],features=f,parts=scores,score=sum(scores.values()),
                        nearest=neighbor if sim else None,overlap=round(sim,4),families=sorted(families),
                        blocked=reasons,eligible=not reasons,selection=None))
        if review:records[-1]['assessment']=review
    records.sort(key=lambda r:(-r['score'],-r['parts']['推进价值'],-r['parts']['可核验性'],r['id']))
    chosen=[]
    eligible=0
    for i,item in enumerate(records,1):
        item['rank']=i
        if not item['eligible']:continue
        eligible+=1
        item['eligible_rank']=eligible
        key=item['id']
        ids,families=sets[key]
        for prior in chosen:
            pids,pfamilies=sets[prior]
            if ids&pids or families&pfamilies or similarity(texts[key],texts[prior])>=THRESHOLD:
                item['blocked'].append('与已选项同源、同题号或高度重叠 · '+prior)
                break
        if item['blocked']:continue
        if len(chosen)>=count:
            item['blocked'].append('名额已满')
            continue
        chosen.append(key)
        item['selection']=len(chosen)
    return dict(total=len(records),eligible=eligible,selected=chosen,ranking=records)


def evaluate(board):
    return rank(board.rows,context(board))


def preview(board,key,q,limit,offset=0,mode=''):
    require(offset>=0 and mode in ('','all','selected','eligible','excluded'),'查询范围无效')
    from .research_flow import gate
    output=rank(board.rows,context(board),screen=lambda r:gate(board,r))
    rows=[r for r in output.pop('ranking') if (not key or key in (r['id'],r['study']) or key in r['families'])
          and (not q or q.casefold() in dump(r).casefold())
          and (mode in ('','all') or (mode=='selected' and r['selection'])
          or (mode=='eligible' and r['eligible']) or (mode=='excluded' and not r['eligible']))]
    return dict(**output,rev=board.rev,filtered=len(rows),maxima=MAXIMA,results=rows[offset:offset+limit],
                notice='工作台先筛题意与后继。排序是待验证建议。冻结实验沿用原协议，结果以封存件为准。')
