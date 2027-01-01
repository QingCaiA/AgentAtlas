"""Read-only problem index. No live MathAtlas, conversation search or future revisions."""
import json,re
from collections import defaultdict,Counter
from contextlib import closing
from . import adapter
from .store import dump,digest,require

OPEN=re.compile(r'未(?:能|曾|完全|给出|证明|解决|证|定|明|排|断言|判|得|建立|覆盖|确定|处理|推进|知|分类|完成|推广|核|形式)|开放|待(?:证|定|解|判|核|补|验)|是否|能否|尚缺|仍缺|只证明|仅证')
META=re.compile('首创|外网|独立审|查新|外部|发表|评议|优先权|同行|文献|上传|人类|公开发布')
REVISION=re.compile('修订|纠正|更正|订正|勘误|撤回|撤销|取代|替代旧|漏报')
ACTIONS={
 'choice':'锁定同一对象和计数范围。先试较小值，分别寻找合法见证与排除证明。',
 'cases':'把必要候选逐项列出，寻找共用的排除条件。留下的行需另证存在性。',
 'order':'先对齐上下界的对象、量词和阈值定义。分别尝试改善两端，核对更强的历史界。',
 'scope':'保持其余前提和结论，先检查相反情形是否非空，再证明能否去掉限制或给出反例。',
 'open':'按原文恢复完整定义，分离必要条件与充分条件。优先找最小未覆盖情形。',
 'formal':'定位尚缺的依赖和目标类型，隔离重编后核对原题。',
 'idea':'核对最新进展及已有反例，先做可证伪的小范围检验。'}
STOP='失败样本只否定实际检验的断言。没有找到见证、有限试验及条件组合均不足以证明全称命题。'

def sentences(s):
    return [v.strip() for v in re.split('[。！？；\\n]+',s) if v.strip()]

def gaps(study):
    """Yield (kind, question, field, original, inferred). Never use project IDs as rules."""
    for line in sentences(study['summary']):
        alt=re.search(r'(?:最小|最大|最优|最少|至多|恰有|只能|只剩|仅剩|可能)[^，。]{0,28}?(\d+)\s*(?:或|或者)\s*(\d+)',line)
        if alt:
            yield 'choice',f'在原假设下，准确值是 {alt[1]} 还是 {alt[2]}？','summary',line,True
        if re.search(r'\d+\s*(?:行|支|组候选|个候选|类可能)',line) and re.search('限|余|剩|候选|缩|再|排除|必要|至多',line):
            yield 'cases','清单中哪些候选还能排除，哪些可以实现？','summary',line,True
        if re.search(r'(?:\^|次方|√)[^，、<>≤≥]{1,35}[<≤]\s*[a-zA-Z]\w*(?:\([^)]*\))?\s*[≤<][^，、]{0,30}(?:\^|次方|√)',line):
            yield 'order','两端能否达到同一增长阶？','summary',line,True
        guard=re.search(r'(?:若|仅当|只要|假设|其中|且|并且)([^，。]{2,45}?)(?:时|则|，)',line)
        if guard and '当且仅' not in line and not re.search('⇒|→|仅在',guard[1]) and re.search('至少|至多|不|无|恰|仅|唯一|没有|满足|小于|大于|[≥≤]',guard[1]):
            yield 'scope','去掉或放宽「'+guard[1]+'」后，原结论还成立吗？','summary',line,True
    for field in ('limits','summary'):
        for line in sentences(study[field]):
            # Keep adjacent mathematical clauses, drop separate priority / publication boilerplate.
            body='，'.join(c for c in line.split('，') if not META.search(c))
            if not OPEN.search(body):continue
            if field=='summary' and not re.search('尚未|仍未|未定|待证|开放|未解决|能否|是否|未证明|未判定',body):continue
            kind='formal' if re.search('形式化|Lean|重放|核验|总链接',body) else 'open'
            yield kind,'可否进一步判定或补全「'+body+'」？',field,line,False

def lineage(store,ix):
    s=ix.s
    if not s['import']:return []
    with closing(adapter.library(store,s)) as db:
        rows=db.execute("select src,dst,kind,doc from edges where kind in ('定理演化','研究承接') order by src,dst,kind")
        out=[]
        for a,b,t,d in rows:
            if a==b or a not in s['study'] or b not in s['study']:continue
            if any(ix.check.check('e:MA:'+k)['status']!='active' for k in (a,b)):continue
            doc=json.loads(d)
            v=s['study'][b]
            correction=bool(REVISION.search(v['title']+' '+v['status']+' '+doc.get('relation','')))
            label='证据修订待核' if correction and re.search('验收|证据|重放|日志',v['title']+v['status']) else '修订待核' if correction else t
            out.append(dict(src=a,dst=b,kind=t,label=label,reason=doc.get('relation',''),line=doc.get('line'),
                            revision=correction))
        return out


def history(edges,studies,key):
    links=[e for e in edges if key in (e['src'],e['dst'])]
    seen={key}
    queue=[key]
    alerts=[]
    while queue:
        u=queue.pop(0)
        for e in edges:
            if e['src']!=u or not e['revision'] or e['dst'] in seen:continue
            k=e['dst']
            seen.add(k)
            queue.append(k)
            v=studies[k]
            alerts.append(dict(id=k,via=u,title=v['title'],status=v['status'],verification=v['verification'],summary=v['summary']))
    return dict(relations=links,revisions=alerts,
                predecessors=sorted({e['src'] for e in links if e['dst']==key}),
                successors=sorted({e['dst'] for e in links if e['src']==key}))


def coverage_hint(kind,reason,status):
    """Only a review queue. No text rule can close a problem."""
    if kind=='choice' and re.search('判定为|唯一可能|最小值为|精确值',reason):return '核对精确值'
    if kind=='scope' and re.search('去掉|移除|去除|解除|不再需要|取消',reason):return '核对是否已移除该前提'
    if kind=='cases' and re.search('排除|缩至|只剩',reason):return '逐项核对剩余分支'
    if kind=='order' and re.search('精确阶|精确增长阶|上下界匹配',status+reason):return '核对是否同对象同阶'
    return '对照后续原文及未覆盖范围'


def lesson_type(statement):
    if re.search('子图|回传|反向|逆向',statement):return '方向与迁移'
    if re.search('共同|同一个|同时|同一|见证|相容',statement):return '共同见证'
    if re.search('窗口|边界|阈值|端点|范围',statement):return '适用范围'
    if re.search('唯一|充分|必要|推出',statement):return '逻辑条件'
    return '反例与限制'


def caution(trial):
    """Heuristic review prompts. Do not turn a keyword match into a refutation."""
    rules=[
        ('共同见证','存在|分别|各自','相同|共同|同一|合并|同时','分别量化的见证能否在同一构造内同时成立？检查资源和量词顺序。'),
        ('方向与迁移','子图|包含|嵌入|限制到','回传|上界|推出|迁移','写出映射与不等号方向，分开测试上界和下界。'),
        ('适用范围','枚举|样本|代入|有限搜索|数值','所有|任意|一般|全称','列出枚举范围以外的参数，补充全称证明或有限归约。'),
        ('逻辑条件','判据|充分|检验','失败|未通过|不触发|不存在','检验是否必要？未触发充分条件仍可能有其他构造。')]
    return [dict(kind=k,test=t) for k,a,b,t in rules if re.search(a,trial) and re.search(b,trial)]


def lessons(ix):
    s=ix.s
    for k,c in s['claim'].items():
        if c.get('category')!='case':continue
        if any(ix.check.check('e:'+v)['status']!='active' for v in [k,'MA:'+c['study']]):continue
        ev=s['evidence'][k]
        yield dict(id=k,study=c['study'],kind=lesson_type(c['statement']),outcome='已登记反例或边界',
                   statement=c['statement'],scope=c.get('scope'),witness=ev['excerpt'],anchor=ev.get('anchor'),
                   next_step='复现见证并逐条匹配前提，限制结论只作用于该断言。')
    for k,v in s['opinion'].items():
        if v.get('category')!='lesson':continue
        if s['evidence'].get(v['source'],{}).get('_rev')!=v.get('source_version'):continue
        if ix.check.check('e:'+v['source'])['status']!='active':continue
        if v['target'] in s['study'] and ix.check.check('e:MA:'+v['target'])['status']!='active':continue
        yield dict(id=k,study=v['target'],kind=v['failure'],outcome=v['outcome'],statement=v['note'],
                   scope=v['scope'],witness=v['reason'],anchor=v['source'],next_step=v['next_step'])


def matches(k,key):
    return not key or k==key or key in k.split('-')


class Agenda:
    def __init__(self,store,ix,questions):
        self.ix=ix
        self.ix_store=store
        s=ix.s
        self.rev=s['rev']
        self.sha=s['import'].get('MA:library',{}).get('sha')
        self.studies={k:v for k,v in s['study'].items() if ix.check.check('e:MA:'+k)['status']=='active'}
        self.edges=lineage(store,ix)
        self.history={k:history(self.edges,self.studies,k) for k in self.studies}
        self.failures=list(lessons(ix))
        self.rows=[]
        self.by_id={}
        resolved=defaultdict(list)
        for k,c in s['claim'].items():
            if ix.check.check('c:'+k)['status']=='active':
                for z in c.get('resolves',[]):resolved[z].append(k)

        def add(k,kind,title,field,quote,inferred,original=None):
            v=self.studies[k]
            ident=original or 'G-'+digest(dump([k,kind,title,field,quote,v['doc']]))[:16]
            if ident in self.by_id:return
            follow=[e for e in self.history[k]['relations'] if e['src']==k and
                    (not e['revision'] or e['kind']=='定理演化')]
            successors=sorted({e['dst'] for e in follow})
            checks=[dict(study=e['dst'],basis=e['reason'],test=coverage_hint(kind,e['reason'],
                    self.studies[e['dst']]['status'])) for e in follow]
            status='local_result' if resolved[ident] else 'check_successor' if successors else 'candidate'
            row=dict(id=ident,study=k,kind=kind,question=title,source=field,quote=quote,
                     origin='推导候选' if inferred else '已提出' if field=='idea' else '原文明示',
                     status=status,claims=resolved[ident],successors=successors,doc=v['doc'],
                     method=ACTIONS[kind],stop=STOP,coverage=checks)
            self.rows.append(row)
            self.by_id[ident]=row
        for k,v in self.studies.items():
            if k.startswith('A-XFER') or k.endswith('-NEXT'):continue
            for candidate in gaps(v):add(k,*candidate)
        if self.sha:
            from .candidate_review import Review,FILE
            with closing(adapter.library(store,s)) as db:
                review=Review(db,store.home/FILE,self.edges,self.studies,self.rev)
                for name,r in s['route'].items():
                    if name.startswith('MA:') and name[3:] in review.ideas and r.get('study') in self.studies:
                        add(r['study'],'idea',r['goal'],'idea',r['goal'],False,name)
                for row in self.rows:
                    f=row['freshness']=review.assess(row)
                    if f['stale'] or f['state']=='narrowed':
                        row['status']=f['state']
                    elif row['status']=='candidate' and f['state']!='current':
                        row['status']='check_successor'
        # Collapse identical formal targets only for display. Retain each provenance and review.
        groups={}
        for x in questions:
            copies=sorted({k for e in x['evidence'] for k in e['copies']})
            if not copies or any(k not in self.studies for k in copies):continue
            t=x['targets']
            key=dump([x['kind'],t.get('goal'),t.get('required'),t.get('witness_type'),
                      x['status'],x['evidence'][0]['hash']]) if t.get('goal') else x['id']
            if key in groups:
                g=groups[key]
                g['alternatives'].append(dict(id=x['id'],title=x['title'],status=x['status']))
                g['copies']=sorted(set(g['copies']+copies))
                self.by_id[x['id']]=dict(g,id=x['id'],question=x['title'],study=x['evidence'][-1]['study'],
                                         doc=self.studies[x['evidence'][-1]['study']]['doc'],method=x['test'],stop=x['stop'])
                continue
            study=x['evidence'][-1]['study']
            row=dict(id=x['id'],study=study,kind=x['kind'],question=x['title'],source='lean',
                     quote=t.get('goal') or x['question'],origin='证明结构',status=x['status'],
                     doc=self.studies[study]['doc'],method=x['test'],stop=x['stop'],claims=resolved[x['id']],
                     copies=copies,alternatives=[],declarations=[e['name'] for e in x['evidence']])
            groups[key]=row
            self.rows.append(row)
            self.by_id[x['id']]=row
        self.rows.sort(key=lambda x:(x.get('freshness',{}).get('stale',False),x['status']!='candidate',-self.studies[x['study']]['_rev'],
                                     x['study'],x['id']))

    def select(self,key='',q='',mode=''):
        from .candidate_review import matches_mode
        if 'MA:'+key in self.by_id:key='MA:'+key
        exact=self.by_id.get(key)
        def keep(r):
            if key and not exact and not any(matches(k,key) for k in r.get('copies',[r['study']])):return False
            if q and q.casefold() not in (dump(r)+self.studies[r['study']]['title']).casefold():return False
            return matches_mode(r,mode) or mode in (r['status'],r['kind'],r['source']) or (
                mode=='derived' and r['origin']=='推导候选')
        return [r for r in ([exact] if exact else self.rows) if keep(r)]

    def page(self,key,q,mode,limit,offset):
        rows=self.select(key,q,mode)
        return dict(rev=self.rev,snapshot=self.sha,total=len(rows),counts=dict(Counter(r['kind'] for r in rows)),
                    results=rows[offset:offset+limit],freshness_counts=dict(Counter(r['freshness']['state'] for r in rows if 'freshness' in r)),
                    notice='已解决和被否定只针对原问题。范围缩小仍有余项，疑似过期须复核。')

    def tree(self,key):
        require(key,'需要题号或研究编号')
        nodes={k for k in self.studies if matches(k,key)}
        require(nodes,'本版本未找到有效来源')
        # Include descendants with unrelated IDs; edges preserve multiple parents.
        children=defaultdict(set)
        for e in self.edges:children[e['src']].add(e['dst'])
        queue=list(nodes)
        while queue:
            new=children[queue.pop()]-nodes
            nodes.update(new)
            queue.extend(new)
        order=sorted(nodes,key=lambda k:(-self.studies[k]['_rev'],k))
        grouped=defaultdict(list)
        for r in self.rows:grouped[r['study']].append(r['id'])
        return dict(rev=self.rev,snapshot=self.sha,root=key,branches=[
            dict(id=k,revision=self.studies[k]['_rev'],title=self.studies[k]['title'],status=self.studies[k]['status'],
                 summary=self.studies[k]['summary'],limits=self.studies[k]['limits'],questions=grouped[k],
                 **self.history[k]) for k in order],
            notice='关系可能含比较和多个父项。单凭关系无法解决问题。另查已审主张与绑定原件的候选复核。')

    def resume(self,key,limit):
        tree=self.tree(key)
        branches={r['id']:r for r in tree['branches']}
        newest=[k for k in branches if k.startswith('A-') and not k.startswith('A-XFER')]
        primary=list(dict.fromkeys([key,*newest,*branches]))[:limit]
        alerts={r['id']:r for k in branches for r in self.history[k]['revisions']}
        from .research_flow import add_context
        return add_context(self,dict(rev=self.rev,snapshot=self.sha,topic=key,revisions=list(alerts.values()),
                    studies=[branches[k] for k in primary],
                    omitted=len(branches)-len(primary),total=len(branches),
                    gaps=[q for q in self.rows if q['study'] in branches and q['status']=='candidate'][:limit],
                    notice='保留原题，优先显示近期增量。修订须核对范围。完整前项和分支见 tree。'))

    def backlinks(self,key):
        """Archived document references beyond the principal report. Not entailments."""
        roots={v for v in key.split('-') if re.fullmatch(r'R\d{1,3}',v)}
        if not roots:return []
        titles=' '.join(self.studies[k]['title'] for k in roots|{key} if k in self.studies)
        terms=set(re.findall(r'(?=([\u3400-\u9fff]{3}))',titles))
        refs=re.compile(r'(?<![0-9A-Za-z])R(\d{1,3})(?!\d)|第\s*(\d{1,3})\s*轮')
        hits={}
        with closing(adapter.library(self.ix_store,self.ix.s)) as db:
            for k,p,sha in db.execute("select study,path,digest from files where category='document' order by study,path"):
                if k not in self.studies or k==key or k in roots or not p.lower().endswith(('.md','.txt')):continue
                body=adapter.blob(db,sha)
                if not roots.intersection('R'+(a or b).zfill(2) for a,b in refs.findall(body)):continue
                overlaps=sorted(t for t in terms if t in body)
                if not overlaps:continue
                choices=[]
                for i,line in enumerate(body.splitlines(),1):
                    if len(line)>1800:continue
                    score=min(3,sum(t in line for t in overlaps))
                    if re.search('上界|下界|最优|更强|订正|反例|推广',line):score+=2
                    if re.search('上界|下界|最优|阈值',line) and re.search(r'\^|≤|≥|\\le|\\ge',line):score+=3
                    if re.search('上界|下界|最优|阈值',line) and re.search(r'\d{2,}\s*[(a-zA-Z]',line):score+=2
                    if re.search('直接应用|可直接|同一|传回|改进|得到|已给出',line):score+=1
                    if re.search('定理|证明|结论|已给|已有|可直接',line):score+=1
                    if score>=2:choices.append((score,-i,line))
                if not choices:continue
                score,neg,line=max(choices)
                priority=(len(overlaps),score)
                if k not in hits or priority>hits[k][0]:
                    hits[k]=(priority,dict(study=k,file=adapter.name(p),sha=sha,line=-neg,
                                other_lines=[-pos for _,pos,_ in sorted(choices,reverse=True)[1:4]],
                                shared=overlaps[:6],excerpt=re.sub(r'!?\[([^\]]*)\]\([^)]*\)',r'\1',line)[:600]))
        return [x[1] for x in sorted(hits.values(),key=lambda v:v[0],reverse=True)[:6]]

    def delta(self,previous,key):
        old={r['id']:r for r in previous.select(key)}
        new={r['id']:r for r in self.select(key)}
        updates=[]
        for k in sorted(old.keys()|new.keys()):
            a,b=old.get(k),new.get(k)
            if a==b:continue
            state='new' if not a else 'not_visible' if not b else 'changed'
            updates.append(dict(id=k,change=state,question=(b or a)['question'],
                                prior=a and a['status'],current=b and b['status'],
                                successors=b and b.get('successors',[]),coverage=b and b.get('coverage',[]),freshness=b and b.get('freshness')))
        edges=[e for e in self.edges if e not in previous.edges and
               (matches(e['src'],key) or matches(e['dst'],key))]
        return dict(before=previous.rev,rev=self.rev,updates=updates,edges=edges,
                    notice='新增后续需复核覆盖程度。问题不再出现不代表解决。')

    def brief(self,key,role,advice=False):
        require(role in ('explore','proof','audit','counter','synthesis'),'不支持的任务类型')
        row=self.by_id.get(key) or self.by_id.get('MA:'+key)
        k=row['study'] if row else key
        require(k in self.studies,'请指定有效的研究或问题编号')
        v=self.studies[k]
        h=self.history[k]
        refs=list(dict.fromkeys([k,*h['predecessors'],*h['successors']]))
        problems=[row] if row else self.select(k)
        focus=problems[0] if problems else None
        target=focus['question'] if focus else v['title']
        out=dict(rev=self.rev,snapshot=self.sha,study=k,role=role,target=target,title=v['title'],
                 given=v['summary'],limits=v['limits'],verification=v['verification'],doc=v['doc'],
                 predecessors=h['predecessors'],successors=h['successors'],revisions=h['revisions'],
                 questions=[{f:r[f] for f in ('id','question','source','quote','status','origin')} for r in problems],
                 references=[dict(id=u,title=self.studies[u]['title'],summary=self.studies[u]['summary'],
                                  scope=self.studies[u]['limits'],doc=self.studies[u]['doc']) for u in refs if u!=k],
                 cases=[c for c in self.failures if c['study'] in refs and c['outcome']=='已登记反例或边界'],
                 stop=focus['stop'] if focus and role!='audit' else STOP)
        if role!='audit':out['backlinks']=self.backlinks(k)
        if focus and focus.get('declarations'):out['declarations']=focus['declarations']
        if focus and role!='audit':out['coverage']=focus.get('coverage',[])
        out['task']={
            'explore':'先独立重述对象与量词，检查后续，再提出可证伪的中间问题。',
            'proof':'逐项对齐声明、参数和见证，给出缺失引理并检查传递公理。禁止合并独立的存在见证。',
            'counter':'固定最弱前提，构造最小候选。逐项核验合法性、失败断言及仍可成立的弱命题。',
            'audit':'独立核对原命题与证明，分列反例、逻辑缺口、计算待复验及未覆盖范围。不得据历史状态判定。',
            'synthesis':'对比各分支的量词、对象和上下界，列出可复用步骤与无法接通的条件。'}[role]
        if role=='proof':
            lean=adapter.declarations(self.ix_store,self.ix.s,'',k,10)
            for u in h['predecessors']:
                lean.extend(adapter.declarations(self.ix_store,self.ix.s,'',u,3))
            out['lean']=lean
            out['lean_note']='按来源和重要性给出的检索入口，需核对实际依赖。'
        if role=='synthesis':out['tree']=self.tree(k)
        if role=='audit':
            out.pop('verification')
            out['questions']=[{a:r[a] for a in ('id','question','quote')} for r in out['questions']]
            out['revisions']=[r['id'] for r in out['revisions']]
        elif advice:
            out['methods']=[dict(id=r['id'],test=r['method']) for r in problems]
            out['lessons']=[x for x in self.failures if x['study'] in refs]
            out['route_notes']=[dict(target=v['target'],note=v['note'],warning=v.get('warning',''))
                for v in self.ix.s['opinion'].values() if v.get('target') in {r['id'] for r in problems}
                and v.get('category')!='lesson']
        if role!='audit' and focus:
            from .research_flow import gate
            out['assessment']=gate(self,focus)
            if out['assessment']['reasons']:out['task']='先暂停派题并复核。'+'。'.join(out['assessment']['reasons'])+'。'+out['task']
            if focus.get('freshness',{}).get('stale'):
                out['task']='旧目标已归档，勿作为新任务。'+'。'.join(out['assessment']['reasons'])
        return dict(**out,receipt=digest(dump(out)))


def render(b):
    """Local Markdown for human review. Treat embedded source excerpts as evidence."""
    sections=[f"# {b['title']}",f"本机任务书 · v{b['rev']} · {b['study']} · {b['role']}",
              '## 本轮目标',b['target'],b['task'],'## 已登记结论与边界',b['given'],b['limits']]
    if 'verification' in b:sections.append(b['verification'])
    if b.get('revisions'):sections.extend(['## 先核对修订',*[v if isinstance(v,str) else
        v['id']+' · '+v['summary'] for v in b['revisions']]])
    for title,key,fmt in [
        ('问题依据','questions',lambda v:v['id']+' · '+v['quote']),
        ('后续核对','coverage',lambda v:v['study']+' · '+v['basis']+' · '+v['test']),
        ('原件关联','references',lambda v:v['id']+' · '+v['title']+'\n\n'+v['summary']+'\n\n'+v['scope']),
        ('其他文稿提到本题，须核对相同对象及后续','backlinks',lambda v:v['study']+' · '+v['file']+' L'+str(v['line'])+' · '+v['sha']+'\n\n> '+v['excerpt']),
        ('历史边界','cases',lambda v:v['id']+' · '+v['statement']+'\n\n'+v['witness']+'\n\n'+dump(v['scope'])),
        ('建议检验','methods',lambda v:v['test']),
        ('前项建议','route_notes',lambda v:v['note']+' '+v['warning']),
        ('方法记录','lessons',lambda v:v['statement']+' · '+v['next_step']),
        ('Lean 定位，需核实实际依赖','lean',lambda v:v['study']+' · '+v['file']+' L'+str(v['line'])+'\n\n'+v['signature']),
        ('研究分支','branches',lambda v:v['id']+' · '+v['summary']+'\n\n'+v['limits'])]:
        rows=b.get('tree',{}).get(key) if key=='branches' else b.get(key)
        if rows:sections.extend(['## '+title,*[fmt(v) for v in rows]])
    sections.extend(['## 验收与停止条件',b['stop'],
        '逐项区分证明、有限实验、模型意见和待补前提。记录原件、声明位置及可复算步骤。先复核修订，再作结论。',
        '主文档摘要 '+b['doc'],'源快照 '+b['snapshot'],'任务数据摘要 '+b['receipt']])
    return '\n\n'.join(sections)
