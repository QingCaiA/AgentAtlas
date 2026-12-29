"""Conservative, version-bound evidence evaluation. Similarity never proves a claim."""
import re, unicodedata
from copy import deepcopy
from .store import require, dump, digest, KEY

def clean(s):
    return unicodedata.normalize('NFKC',s).replace('−','-').replace('–','-').strip()
def canonical(s):
    """Limited notation normalization. Case and inequality directions matter."""
    s=clean(s).replace('≤','<=').replace('≥','>=').replace('⇒','=>').replace('∧','&')
    s=re.sub(r'\b(?:forall|Forall)\b|对所有|对于任意','∀',s)
    s=re.sub(r'\bexists\b|存在','∃',s)
    s=re.sub(r'\s*([,+*/=<>:∃∀&()\[\]{}.-])\s*',r'\1',s)
    # Only rename a single binder in a simple non-nested quantified statement.
    m=re.fullmatch(r'([∀∃])([A-Za-z])([,:.].*)',s)
    if m and not re.search('[∀∃]',m[3]) and '@0' not in s:
        s=m[1]+'@0'+re.sub(r'(?<![A-Za-z0-9_])'+m[2]+r'(?![A-Za-z0-9_])','@0',m[3])
    s=s.replace('->','=>')
    if s.count('=>')==1 and not any(ch in s for ch in '()|∀∃'):
        lhs,rhs=s.split('=>')
        s='&'.join(sorted(lhs.split('&')))+'=>'+rhs
    return s
def text(v):
    return isinstance(v,str) and bool(v.strip())
def valid_id(v):
    return text(v) and KEY.fullmatch(v)
def reference(s,ref):
    kind,sep,key=ref.partition(':')
    require(sep and kind in ('c','e') and valid_id(key),'引用格式应为 c:主张 或 e:证据')
    return s['claim' if kind=='c' else 'evidence'].get(key)
def tokens(obj):
    return [r for g in obj.get('support',[]) for r in g]+obj.get('against',[])
def pinned(obj):
    return obj.get('_rev') if obj else None
def scope_ok(scope):
    return isinstance(scope,dict) and all(text(k) and text(v) for k,v in scope.items())
def validate(s):
    graph={}
    for k,e in s['evidence'].items():
        require(text(e.get('origin')) and text(e.get('excerpt')),'证据需要 origin 与 excerpt')
        require('root' not in e or text(e['root']),'来源根必须是文本')
        require(e.get('state') in ('active','revoked','pending'),'证据状态无效')
        require(isinstance(e.get('derived',[]),list),'derived 需要列表')
        require(all(valid_id(z) for z in e.get('derived',[])),'无效的上游证据编号')
        graph['e:'+k]=['e:'+t for t in e.get('derived',[])]
    for k,c in s['claim'].items():
        require('study' not in c or text(c['study']),'研究编号必须是文本')
        require(text(c.get('statement')) and scope_ok(c.get('scope',{})),'主张缺少 statement 或 scope')
        groups=c.get('support',[])
        require(isinstance(groups,list) and all(isinstance(g,list) and g for g in groups),'support 是非空引用组的列表')
        require(isinstance(c.get('against',[]),list),'against 须为列表')
        require(isinstance(c.get('gives',[]),list) and all(text(z) for z in c.get('gives',[])),'gives 须为名称列表')
        require(isinstance(c.get('resolves',[]),list) and all(valid_id(z) for z in c.get('resolves',[])),'resolves 须为问题编号列表')
        graph['c:'+k]=tokens(c)
    seen=set()
    def walk(n,stack):
        if n in seen:return
        require(n not in stack,'依赖有环 '+n)
        for r in graph.get(n,[]):
            require(isinstance(r,str),'引用必须为字符串')
            reference(s,r)
            walk(r,stack|{n})
        seen.add(n)
    for n in graph:walk(n,set())
    for k,v in s['route'].items():
        require('study' not in v or text(v['study']),'研究编号必须是文本')
        require(text(v.get('goal')) and isinstance(v.get('needs'),list) and v['needs'],'路线缺少目标或前提')
        for q in v['needs']:
            require(isinstance(q,dict) and text(q.get('cap')) and scope_ok(q.get('scope',{})) and text(q.get('query',q['cap'])),'前提的 cap、scope 或 query 无效')
            require(isinstance(q.get('any',[]),list) and all(text(n) for n in q.get('any',[])),'any 必须为可替代能力列表')
        require(isinstance(v.get('stop',[]),list),'stop 要求引用列表')
        for r in v.get('stop',[]): reference(s,r)
    for v in s['opinion'].values():
        require(text(v.get('author')) and text(v.get('note')) and text(v.get('target')),'意见需 author、note、target')
        if v.get('category')=='lesson':
            require(all(text(v.get(k)) for k in ('failure','reason','scope','source','next_step')),'经验需标明方法、原因、范围、来源与下一步')
            require(v.get('outcome') in ('方法受阻','命题被反驳','证明缺口','重复发现','核验异常'),'请分清失败对象')

class Evaluate:
    def __init__(self,s):
        self.s=s
        self.done={}
        self.catalog={}
        for k,c in s['claim'].items():
            for g in c.get('gives',[]): self.catalog.setdefault(g,set()).add(k)
    def check(self,r):
        if r in self.done:return self.done[r]
        obj=reference(self.s,r)
        roots=set()
        active=[]
        issues=[]
        if obj is None:
            status='missing'
        elif r.startswith('e:'):
            status=obj['state']
            for t in obj.get('derived',[]):
                e=self.check('e:'+t)
                par=self.s['evidence'].get(t)
                if e['status']!='active' or obj.get('pins',{}).get(t)!=pinned(par):
                    issues.append('e:'+t)
                roots.update(e['roots'])
            if issues and status=='active':status='stale'
            if self.s['mask'].get(r[2:],{}).get('disabled'):status='revoked'
            if not obj.get('derived'):roots.add(obj.get('root') or obj['origin'])
        else:
            approval=self.s['review'].get(r[2:],{})
            valid=approval.get('version')==obj['_rev']
            for group in obj.get('support',[]):
                failed=[]
                for x in group:
                    if self.check(x)['status']!='active' or approval.get('pins',{}).get(x)!=pinned(reference(self.s,x)):
                        failed.append(x)
                if not failed:
                    active.append(group)
                    for x in group:roots.update(self.check(x)['roots'])
                else:issues.extend(failed)
            opposing=[x for x in obj.get('against',[]) if self.check(x)['status']=='active']
            if opposing:
                issues.extend(opposing)
                status='conflict' if active and valid else 'opposed'
            elif not valid:status='stale' if approval else 'pending'
            elif approval['decision']=='reject':status='rejected'
            elif approval['decision']=='hold':status='pending'
            elif active:status='active'
            else:status='blocked'
        res=dict(status=status,roots=sorted(roots) if status=='active' else [],paths=active,issues=sorted(set(issues)))
        self.done[r]=res
        return res
    def route(self,k):
        r=self.s['route'][k]
        requirements=[]
        for q in r['needs']:
            match=set()
            for key in [q['cap']]+q.get('any',[]):match.update(self.catalog.get(key,set()))
            ok=[];unready=[];outside=[]
            for cid in sorted(match):
                c=self.s['claim'][cid]
                if c.get('scope',{})!=q.get('scope',{}):outside.append(cid)
                elif self.check('c:'+cid)['status']=='active':ok.append(cid)
                else:unready.append(cid)
            requirements.append({**q,'matched':ok,'pending':unready,'different_scope':outside})
        missing=[q['cap'] for q in requirements if not q['matched']]
        stop=[r for r in r.get('stop',[]) if self.check(r)['status']=='active']
        state='stopped' if stop else 'ready' if not missing else 'blocked'
        return dict(id=k,goal=r['goal'],state=state,missing=missing,needs=requirements,stop=stop,study=r.get('study',''))
    def routes(self):
        return {k:self.route(k) for k in self.s['route']}

def commit(store,state,items,actor,reason):
    require(items and isinstance(items,list),'需要操作数组')
    require(text(actor) and text(reason),'请提供操作者与原因')
    nxt={k:v.copy() if isinstance(v,dict) else v for k,v in state.items()}
    changes={}
    def write(t,k,v):
        require((t,k) not in changes,'一笔事务中同一对象只能改一次')
        v={**v,'_rev':state['rev']+1}
        changes[t,k]=v
        if v.get('_removed'):nxt[t].pop(k,None)
        else:nxt[t][k]=v
    def changed(t,k,v):
        old=nxt[t].get(k,{})
        if {a:b for a,b in old.items() if a!='_rev'}!=v:write(t,k,v)
    for op in items:
        t=op['kind'];k=op['key']
        require(valid_id(k),'无效记录编号')
        action=op.get('action','put')
        v=deepcopy(op.get('value',{}))
        require(isinstance(v,dict) and not any(a.startswith('_') for a in v),'非法字段')
        internal=op.get('_import',False)
        if not internal:
            if t=='opinion' and v.get('category')=='lesson':
                require(v.get('source') in state['evidence'] and v.get('target') in state['study'],'经验须关联已存研究和证据')
                v=dict(v,source_version=state['evidence'][v['source']]['_rev'])
            require(not {'id','check','review','mask'} & v.keys(),'请勿使用系统字段')
            require(action=='put' or (action=='revoke' and t=='evidence'),'无效操作')
            require(not (t=='evidence' and v.get('level') in ('source','source-span','reported-counterexample')),'无权手工伪造快照级别')
        # Only the local snapshot importer can update records in its own namespace.
        require(internal or (not k.startswith('MA:') or t in ('review','mask')),'导入记录只读，可复制为独立主张')
        if t=='mask':
            require(k in nxt['evidence'] and isinstance(v.get('disabled'),bool),'本地停用需要证据 ID 和 disabled')
            changed('mask',k,dict(disabled=v['disabled'],actor=actor,reason=reason))
            continue
        if t=='cite':
            from .adapter import source
            a=source(store,state,v['study'],v.get('sha'),v.get('line',1),v.get('limit',1))
            excerpt='\n'.join(a['lines'])
            require(excerpt.strip(),'不可引用空行')
            # Version-bound copies, never arbitrary paths or client-supplied excerpts.
            locator=f"{a['study']}/{a['file']}#L{a['line']}"
            v=dict(origin=locator,study=a['study'],line=a['line'],anchor=a['sha'],root=a['sha'],
                level='source-span',excerpt=excerpt,sha=digest(excerpt),state='active',
                derived=['MA:'+a['study']],pins={'MA:'+a['study']:state['evidence']['MA:'+a['study']]['_rev']})
            changed('evidence',k,v)
            continue
        if t in ('review','mapping'):continue
        if t in ('study','import'):require(internal,'仅能从快照导入')
        else:require(t in ('claim','evidence','route','opinion'),'不支持的类型')
        if action=='remove':
            require(internal,'保留变更历史，请用撤销或拒绝')
            write(t,k,{'_removed':True})
            continue
        if action=='revoke':
            require(t=='evidence' and k in nxt[t],'只能撤销已有证据')
            v={**nxt[t][k],'state':'revoked'}
            v.pop('_rev',None)
        else:require(action=='put','不支持的动作')
        if t=='evidence' and action=='put':
            v.setdefault('state','pending')
            if not internal:
                require('anchor' not in v and 'snapshot' not in v,'快照证据由系统创建')
                v['pins']={x:pinned(nxt['evidence'].get(x)) for x in v.get('derived',[])}
                require(all(v['pins'].values()),'衍生材料必须先登记上游证据')
            v['sha']=digest(v['excerpt'])
        changed(t,k,v)
    validate(nxt)
    for op in items:
        t=op['kind'];k=op['key'];v=op.get('value',{})
        if t=='review':
            obj=nxt['claim'][k]
            require(obj.get('category') not in ('survey','case') or v['decision']!='approve','摘要和反例不可整体升为定理，请提取新主张')
            require(v.get('decision') in ('approve','reject','hold'),'审核结果无效')
            if v['decision']=='approve':
                require(obj.get('support') and text(v.get('basis')),'通过须注明依据和支持路径')
                require(all(reference(nxt,x) is not None for x in tokens(obj)),'先补齐引用对象')
            write(t,k,dict(decision=v['decision'],basis=v.get('basis',reason),actor=actor,version=obj['_rev'],
                         pins={r:pinned(reference(nxt,r)) for r in tokens(obj)}))
        elif t=='mapping':
            a,b=v['left'],v['right']
            require(a!=b and text(v.get('basis')) and v['relation'] in ('equivalent','distinct','narrower','related','unresolved'),'对照记录无效')
            x,y=nxt['claim'][a],nxt['claim'][b]
            write(t,k,dict(left=a,right=b,basis=v['basis'],relation=v['relation'],actor=actor,versions=[x['_rev'],y['_rev']]))
    if not changes:return dict(rev=state['rev'],changes=0,alerts=[])
    before=Evaluate(state).routes()
    after=Evaluate(nxt)
    for k,v in changes.items():
        if k[0]=='review' and v['decision']=='approve':
            require(after.check('c:'+k[1])['status']=='active','存在反驳或无完整有效的支持路径，暂不能通过')
    alerts=[(k,before.get(k,{}).get('state','new'),v['state']) for k,v in after.routes().items() if v['state']!=before.get(k,{}).get('state')]
    rev=store.append(state['rev'],changes,actor,reason,alerts)
    return dict(rev=rev,changes=len(changes),alerts=alerts)

def apply(store,ops,actor,reason,base):
    s=store.read()
    require(s['rev']==base,'修订号已变化，请刷新')
    require(all(isinstance(row,dict) and '_import' not in row for row in ops),'拒绝保留操作')
    return commit(store,s,ops,actor,reason)
