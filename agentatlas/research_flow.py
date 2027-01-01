"""Local research handover. Read one immutable, active AgentAtlas snapshot only."""
import re
from collections import deque
from contextlib import closing
from . import adapter
from .store import dump,digest,require

# A warning in a scope note is not a new target. Never infer that a theorem is proved.
NEGATIVE=re.compile(r'勿称|勿把|不能宣称|不得称|不应称|不可称|并非全部|不要误|不代表|不等于')
UNRESOLVED=re.compile(r'尚未|仍未|未(?:解|证|得|定|决|排|覆盖|去|分类|知|处理|判)|尚缺|仍缺|开放|待证|待定|能否')
TOKEN=re.compile(r'[A-Za-z][A-Za-z0-9_]+|[\u3400-\u9fff]+|\d+')
def terms(s):
    s=re.sub('最大公约数|最大公因数',' gcd ',s)
    for size,label in [('一','单'),('两','双'),('三','三')]:
        s=re.sub('恰(?:好)?(?:整除|命中)[^，。？]{0,14}中(?:的)?'+size+'个','恰'+label+'命中',s)
    return {g for t in TOKEN.findall(s.casefold()) for g in
            ([t] if t.isascii() else [t[j:j+2] for j in range(len(t)-1)])} - set('能否 是否 判定 一般 原文 问题 证明 结论'.split())

def coverage(board,row):
    """Direct references and transitive theorem links. Do not count lineage as implication."""
    source=row['study']
    words=terms(row['quote']+' '+row['question'])
    seen={source}
    todo=deque([(source,0)])
    matches=[]
    while todo:
        parent,d=todo.popleft()
        for edge in board.history[parent]['relations']:
            k=edge['dst']
            if edge['src']!=parent or k in seen or k not in board.studies:continue
            if not edge['revision'] and edge['kind']!='定理演化':continue
            seen.add(k)
            todo.append((k,d+1))
            v=board.studies[k]
            overlap=sorted(words & terms(v['title']+v['summary']+edge['reason']))
            matches.append(dict(id=k,via=parent,depth=d+1,overlap=overlap[:10],hits=len(overlap),
                        revision=edge['revision'],title=v['title'],basis=edge['reason'],rev=v['_rev']))
    matches.sort(key=lambda x:(-x['hits'],-x['rev'],x['depth'],x['id']))
    return matches

def gate(board,row):
    kind=row['kind']
    quote=row['quote'].strip()
    question=row['question']
    src=board.studies[row['study']]
    reasons=[]
    if kind=='open':
        if (NEGATIVE.search(quote) and not UNRESOLVED.search(quote)) or (
            re.match(r'^(?:仅?限|适用范围|只在|只判)',quote) and not UNRESOLVED.search(quote)):
            reasons.append('范围说明未指定新增对象或更强结论')
        elif not UNRESOLVED.search(quote) and not re.search('是否|待解|待判|未知',quote):
            reasons.append('没有可定位的待解命题')
    if kind=='scope':
        cond=question.partition('「')[2].partition('」')[0].strip()
        if not cond or re.match(r'^(?:内有|则|中有|可得|存在|又有|推出|其|并有)',cond):
            reasons.append('截断条件或把结论当作前提')
        if re.fullmatch(r'[\w₀-₉]+\s*[≥≤<>]=?\s*\d+',cond) or re.search(r'(?:=o\(|=\s*O\()',cond):
            reasons.append('单个数值门槛或渐近窗口，需写明新增区间和意义')
    if kind=='cases' and not re.search('未|剩|候选|可能|待|尚',quote):reasons.append('缺少尚待判定的分支')
    if not quote or not question.strip() or not src['summary'].strip():reasons.append('缺少前作或目标陈述')
    if row.get('claims') or row['status']=='local_result':reasons.append('有已登记解决主张，先查原件')
    f=row.get('freshness',{})
    if f and f['state']!='current':
        from .candidate_review import describe
        reasons.append(describe(f))
    follow=coverage(board,row)
    if f.get('successor'):
        follow.sort(key=lambda x:x['id']!=f['successor'])
    if follow or row.get('successors') or row['status']=='check_successor':
        reasons.append('有后继，逐条对齐对象、前提与量词')
    if row['status']!='candidate' and not reasons:reasons.append('状态需复核 · '+row['status'])
    return dict(id=row['id'],study=row['study'],state='stale' if f.get('stale') else 'review' if reasons else 'candidate',freshness=f,
        reasons=reasons,previous=src['summary'],bounds=src['limits'],delta=question,
        check=row.get('method','核对新增条件'),stop=row.get('stop',''),follow_count=len(follow),
        follow=follow[:4],all_follow_ids=[x['id'] for x in follow],
        resolved_by=row.get('claims',[]),verified=False)

def add_context(board,out):
    """Keep pagination intact. Supply the missing direct parents of visible corrections."""
    seen={x['id'] for x in out['studies']}
    extra={}
    for x in out['studies']:
        if not (any(e['revision'] and e['dst']==x['id'] for e in x['relations']) or
                '修订' in x['status'] or '修订' in x['title']):continue
        for k in x['predecessors']:
            if k not in seen and k in board.studies:
                v=board.studies[k]
                extra.setdefault(k,dict(id=k,title=v['title'],limits=v['limits'],doc=v['doc'],used_by=[]))['used_by'].append(x['id'])
    out['parent_context']=list(extra.values())
    out['next_command']='query dossier --id '+out['topic']+' --markdown'
    return out

def dossier(board,key,limit=5):
    require(1<=limit<=30,'简报条数限 1–30')
    task=board.by_id.get(key) or board.by_id.get('MA:'+key)
    start=task['study'] if task else key
    require(start in board.studies,'找不到有效研究或问题，请检查版本与停用状态')
    # Prefer matching project IDs over neighbouring studies connected by comparison.
    family=[k for k in board.studies if k==start or start in k.split('-')]
    if start.startswith('A-') or start.startswith('F-'):
        family.extend(c['id'] for c in board.tree(start)['branches'])
    related=board.history[start]
    nearby=related['successors']+[v['id'] for v in related['revisions']]
    ordered=sorted(set(family+nearby),key=lambda k:(-board.studies[k]['_rev'],k))
    current=list(dict.fromkeys([start,*ordered[:limit]]))
    direct=list(dict.fromkeys(v for k in current for v in board.history[k]['predecessors'] if v not in current))
    ids=current+direct
    def card(k):
        v=board.studies[k]
        h=board.history[k]
        return dict(id=k,summary=v['summary'],title=v['title'],limits=v['limits'],doc=v['doc'],file=v['file'],
                    verification=v['verification'],status=v['status'],parents=h['predecessors'],
                    corrections=[e['reason'] for e in h['relations'] if e['dst']==k and e['revision']])
    topic=next((k for k in start.split('-') if re.fullmatch(r'R\d{1,3}',k) and k in board.studies),start)
    if topic not in ids:ids.append(topic)
    qs=([task] if task else [])+[r for r in board.rows if r['study'] in ids and r!=task]
    gates=[gate(board,r) for r in qs]
    group=lambda state:[r for r in gates if r['state']==state][:limit]
    result=dict(rev=board.rev,snapshot=board.sha,topic=topic,study=start,key=key,
        original=card(topic),current=[card(k) for k in current],parents=[card(k) for k in direct],
        focus=gates[0] if task else None,candidates=group('candidate'),review=group('review'),archived=group('stale'),
        cases=[r for r in board.failures if r['study'] in ids and r['outcome']=='已登记反例或边界'][:limit],
        lean=[],references=[],questions=board.studies[topic].get('questions',[]),
        notice='原记录、修订与未决候选分列。后继关系不证明覆盖。引用前核对原文、定义、量词和剩余前提。')
    if board.sha:
        with closing(adapter.library(board.ix_store,board.ix.s)) as db:
            import json
            for k in ids:
                source=json.loads(db.execute('select doc from studies where id=?',(k,)).fetchone()[0])
                for ref in source.get('external_refs',[]):
                    result['references'].append(dict(study=k,reference=ref))
                for line in re.split('[。\n]',source.get('limits','')+'。'+source.get('verification','')):
                    if re.search(r'arXiv|外部(?:输入|假设|分类|定理)|引自|依赖.*定理',line):
                        result['references'].append(dict(study=k,reference=line))
                result['lean'].extend(entries(db,k,2))
    result['receipt']=digest(dump(result))
    return result

def entries(db,k,n):
    return [dict(study=k,file=adapter.name(p),line=line,name=name,signature=sig,sha=sha,code_hash=h)
        for p,line,name,sig,sha,h in db.execute("""select d.path,d.line,d.qualified,d.signature,f.digest,d.code_hash
        from decls d join files f using(study,path) where study=? and kind in ('theorem','lemma')
        order by d.important desc,d.qualified,d.path,d.line limit ?""",(k,n))]

def render(d):
    lines=['# 研究接手 · '+d['key'],'v'+str(d['rev'])+' · '+d['snapshot'],d['notice']]
    def block(name,items):
        lines.append('## '+name)
        lines.extend(items or ['本次范围未查到，须回查原件。'])
    def show(c):
        return '### '+c['id']+'　'+c['title']+'\n\n'+c['summary']+'\n\n**边界**　'+c['limits']+'\n\n**核验**　'+c['verification']+'\n\n'+'\n\n'.join(c['corrections'])+'\n\n'+c['file']+' · '+c['doc']
    block('原题与登记范围',[show(d['original'])]+[q.get('question','') for q in d['questions']])
    block('焦点、近期结果与更正',[show(c) for c in d['current'] if c['id']!=d['topic']])
    block('补读的直接前作',[show(c) for c in d['parents'] if c['id']!=d['topic']])
    def prompt(r):
        return r['id']+'　'+r['delta']+'\n\n'+('、'.join(r['reasons']) or r['check'])+'\n\n'+r['stop']+'\n\n'+'\n'.join(t['id']+' '+t['title'] for t in r['follow'])
    if d['focus']:block('指定问题',[prompt(d['focus'])])
    block('候选与下一项检验',[prompt(r) for r in d['candidates']])
    block('先核对后继或澄清题意',[prompt(r) for r in d['review']])
    if d.get('archived'):block('已归档旧目标',[prompt(r) for r in d['archived']])
    block('反例与边界',[r['id']+'　'+r['statement']+'\n\n'+str(r['scope']) for r in d['cases']])
    if 'risk' in d:
        block('相似失败路线 · 核实条件再决定是否重试', [d['risk']['notice']]+[
            r['study']+' · '+r['id']+' · '+r['outcome']+'\n\n'+r['statement']+'\n\n'+str(r['scope'])+'\n\n'+r['action']+' '+r['restart']
            for r in d['risk']['results']])
    block('Lean 定位，须核对实际依赖',[x['study']+' '+x['file']+' L'+str(x['line'])+'　'+x['signature'] for x in d['lean']])
    block('外部依赖线索',[x['study']+'　'+str(x['reference']) for x in d['references']])
    lines.append('简报摘要 '+d['receipt'])
    return '\n\n'.join(lines)
