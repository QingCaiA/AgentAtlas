"""Local, owner-only service shared by CLI and loopback UI."""
from threading import RLock
from collections import Counter
from . import adapter, extract, discovery
from .logic import apply
from .search import Index,masked
from .store import require,digest,dump

def view(study,brief=True):
    result={a:study.get(a) for a in ('title','study','status','summary','limits','verification','reported','file','doc','_rev')}
    result['omitted']=[]
    if brief:
        for f,n in [('summary',170),('limits',350),('verification',350)]:
            if len(result[f] or '')>n:
                result[f]=result[f][:n]+'…'
                result['omitted'].append(f)
    result['can_expand']=bool(result['omitted'])
    return result

class Service:
    def agenda(self,ix):
        from .agenda import Agenda
        with self.lock:
            from .candidate_review import FILE
            path=self.store.home/FILE
            try:token=digest(path.read_bytes()) if path.is_file() else None
            except OSError:token='unavailable'
            if not hasattr(ix,'agenda') or getattr(ix,'review_sha',None)!=token:
                self.call('questions',rev=ix.s['rev'],limit=0)
                ix.agenda=Agenda(self.store,ix,ix.frontier)
                ix.review_sha=token
            return ix.agenda

    def __init__(self,store):
        self.store=store
        self.cache={}
        self.lock=RLock()
    def datasets(self,ix):
        from .resources import build
        with self.lock:
            if not hasattr(ix,'datasets'):ix.datasets=build(self.store,ix)
            return ix.datasets
    def risk(self,ix,key,trial,limit,offset=0,mode=''):
        from .route_risk import search
        return dict(rev=ix.s['rev'],**search(self.datasets(ix),key,trial,limit,offset,mode))
    def get(self,rev=None,at=None):
        with self.lock:
            if not at and rev is not None and int(rev) in self.cache:return self.cache[int(rev)]
            if rev is None and not at:
                from contextlib import closing
                with closing(self.store.connect()) as db:rev=db.execute('select coalesce(max(seq),0) from events').fetchone()[0]
                if rev in self.cache:return self.cache[rev]
            s=self.store.read(rev,at)
            idx=Index(self.store,s)
            if len(self.cache)>=3:self.cache.pop(next(iter(self.cache)))
            self.cache[s['rev']]=idx
            return idx
    def call(self,op,**args):
        a=args
        if op=='apply':
            from .harvest import after_write
            return after_write(self.store,apply(self.store,a['changes'],a['actor'],a['reason'],int(a['base'])))
        if op=='verify':return self.store.verify()
        ix=self.get(a.get('rev'),a.get('at'))
        s=ix.s;rev=s['rev']
        q=a.get('q','')
        key=a.get('id','')
        limit=int(a.get('limit',6))
        require(0<=limit<=200,'limit 范围 0–200')
        if op=='lemmas':
            from .mm_lemmas import synthesize,catalogue
            scope=a.get('scope')
            return dict(rev=rev,**(synthesize(scope) if scope is not None else catalogue(key or q)))
        if op=='proofpaths':
            from .proof_match import dispatch
            mode=a.get('mode')
            if not mode:return dict(rev=rev,**dispatch(key or q,a.get('scope')))
            require(a.get('scope') is None,'试算 scope 请省略 mode')
            from .proof_calls import page
            from .methods import book
            from contextlib import closing,nullcontext
            with self.lock:
                catalog=book(self.store,ix)
            snapshot=s['import'].get('MA:library',{}).get('sha')
            with closing(adapter.library(self.store,s)) if s['import'] else nullcontext(None) as db:
                result=page(db,self.store.home,catalog,snapshot,mode,key or q,limit,int(a.get('offset',0)))
                return dict(rev=rev,snapshot=snapshot,**result)
        if op=='modules':
            from .mathmodules_bridge import search
            query=(key or q).strip()
            return dict(search(query,s['study'].get(query.upper()),a.get('mode',''),limit,a.get('offset',0)),rev=rev)
        if op=='tools':
            from .methods import book
            from .proof_tools import Tools,REVIEW
            from contextlib import closing,nullcontext
            require(not a.get('trial') and not a.get('advice') and not a.get('target'),
                    '工具视图不读取试读或意见，迁移核对用 methods --target')
            with closing(adapter.library(self.store,s)) if s['import'] else nullcontext(None) as db:
                with self.lock:
                    if not hasattr(ix,'proof_tools'):
                        ix.proof_tools=Tools(db,self.store.home/REVIEW,book(self.store,ix),
                                             s['import'].get('MA:library',{}).get('sha'))
                    index=ix.proof_tools
                result=index.page(db,key,q,a.get('mode',''),limit,int(a.get('offset',0)))
                return dict(rev=rev,snapshot=s['import'].get('MA:library',{}).get('sha'),**result)
        if op=='methods':
            from .methods import book,checks
            require(not a.get('trial') and not a.get('advice'),'方法查询不读取试读文本或意见')
            with self.lock:
                catalog=book(self.store,ix)
            result=catalog.page(key,q,a.get('mode',''),limit,int(a.get('offset',0)),a.get('target',''))
            if a.get('mode') not in ('leads','steps'):
                result['conditional_checks']=checks(self.store,ix,catalog,key,a.get('target',''),result['results'])
            return dict(rev=rev,snapshot=s['import'].get('MA:library',{}).get('sha'),**result)
        if op=='risk':
            return self.risk(ix,key,a.get('trial') or q,limit,int(a.get('offset',0)),a.get('mode',''))
        if op=='use-stats':
            from . import use_stats
            from .methods import book
            with self.lock:
                from .premise_effects import FILE
                path=self.store.home/FILE
                try:token=digest(path.read_bytes()) if path.is_file() else None
                except OSError:token='unavailable'
                if not hasattr(ix,'use_data') or getattr(ix,'effect_sha',None)!=token:
                    ix.use_data=use_stats.evidence(self.store,ix,book(self.store,ix))
                    ix.effect_sha=token
            events,skipped=use_stats.records(self.store,ix,ix.use_data['valid'])
            return dict(rev=rev,snapshot=s['import'].get('MA:library',{}).get('sha'),ignored_events=skipped,
                **use_stats.summary(ix.use_data,events,key,q,a.get('mode',''),limit,int(a.get('offset',0))))
        if op in ('dossier','reviewpack','screen'):
            from .research_flow import dossier,gate
            board=self.agenda(ix)
            if op=='screen':
                rows=board.select(key,q)
                return dict(rev=rev,total=len(rows),results=[gate(board,r) for r in rows[:limit]])
            if op=='dossier':
                report=dossier(board,key,limit)
                report.pop('receipt')
                focus=report['focus'] or next(iter(report['candidates']),None)
                current=report['current'][0]
                trial=(focus['delta'] if focus else current['summary']+' '+current['limits'])
                report['risk']=self.risk(ix,report['topic'],trial[:16000] or current['title'],4)
                report['receipt']=digest(dump(report))
                return report
            from .review_pack import packet
            return packet(board,key)
        if op=='rank':
            from .ranking import preview
            return preview(self.agenda(ix),key,q,limit,int(a.get('offset',0)),a.get('mode',''))
        if op=='resources':
            from .resources import page
            return page(self.datasets(ix),s,a.get('mode') or 'history',key,q,limit,int(a.get('offset',0)),a.get('status',''))
        if op in ('tree','lessons','brief','evolution','agenda','resume') or (op=='questions' and a.get('mode')=='agenda'):
            board=self.agenda(ix)
            mode=a.get('mode','')
            offset=int(a.get('offset',0))
            require(offset>=0,'偏移量需非负')
            if op=='tree':return board.tree(key)
            if op=='brief':return board.brief(key,mode or 'explore',a.get('advice') is True)
            if op=='lessons':
                from .agenda import matches,caution
                trial=a.get('trial','')
                require(isinstance(trial,str) and len(trial)<=16000,'试读内容过长')
                prompts=caution(trial)
                rows=[v for v in board.failures if (matches(v['study'],key) or v['id']==key)
                      and q.casefold() in dump(v).casefold() and mode in ('','all',v['outcome'],v['kind'])]
                if trial:rows=[v for v in rows if v['kind'] in {p['kind'] for p in prompts}]
                return dict(rev=rev,total=len(rows),results=rows[offset:offset+limit],prompts=prompts,
                            notice='匹配只提示要复查的方向，不判定命题真伪。')
            if op=='resume':return board.resume(key,limit)
            if op=='evolution':
                before=int(a.get('before',rev-1))
                require(0<=before<rev,'请输入较早版本')
                return board.delta(self.agenda(self.get(before)),key)
            return board.page(key,q,'' if op=='questions' else mode,limit,offset)
        def mapping(v):
            return {**v,'current':v['versions']==[s['claim'].get(v['left'],{}).get('_rev'),s['claim'].get(v['right'],{}).get('_rev')]}
        def claim(k):
            obj=s['claim'][k]
            return dict(**obj,id=k,check=ix.check.check('c:'+k),review=s['review'].get(k))
        def proof(k):
            return dict(**s['evidence'][k],id=k,check=ix.check.check('e:'+k),mask=s['mask'].get(k))
        if op=='extract':
            pos=int(a.get('offset',0))
            mode=a.get('mode','all')
            require(pos>=0 and mode in ('all','explicit','flagged','iff','statement','conditional'),'拆解筛选或偏移无效')
            require(not (key and q),'只选研究编号或试读文本之一')
            sha=a.get('sha')
            require(not sha or key,'指定文件摘要需要研究编号')
            if key:
                v=s['study'][key]
                require(ix.check.check('e:MA:'+key)['status']=='active','来源已被本地停用')
                body,file=ix.body[key],v['file']
                if sha and sha!=v['doc']:
                    from contextlib import closing
                    meta=adapter.source(self.store,s,key,sha,1,1)
                    file=meta['file']
                    require(file.lower().endswith(('.md','.markdown','.txt','.tex')),'仅支持文本原件')
                    with closing(adapter.library(self.store,s)) as db:body=adapter.blob(db,sha)
                found=list(extract.extract(body,key,sha or v['doc'],file,v['_rev']))
            elif q:
                found=list(extract.extract(q,'',file='试读文本'))
            else:found=list(discovery.prose(ix))
            def keep(x):
                return (mode=='all' or (mode=='explicit' and not x['flags']) or
                        (mode=='flagged' and x['flags']) or (mode=='conditional' and x['relation']!='statement')
                        or mode==x['relation'])
            matches=[x for x in found if keep(x)]
            for x in matches[pos:pos+limit]:
                if not x['study']:continue
                rec=s['study'][x['study']]
                x.update(limits=rec['limits'],verification=rec['verification'],
                         reported_status=rec['status'],registered=x['id'] in s['claim'])
                if not x['registered']:x['draft']=extract.draft(x,rec)
            return dict(rev=rev,parser=extract.VERSION,offset=pos,total=len(matches),raw_count=len(found),
                        results=matches[pos:pos+limit],notice='定理段和句内关系可重叠。上文、全文限定和证明前置条件需逐项核对。')
        if op in ('checks','questions'):
            from . import kernel,frontier
            with self.lock:
                if op=='checks':
                    return kernel.summary(kernel.saved(self.store,ix),key,a.get('status',''),limit)
                if not hasattr(ix,'discovery'):ix.discovery=discovery.Discovery(self.store,ix)
                if not hasattr(ix,'frontier'):ix.frontier=frontier.collect(self.store,ix,ix.discovery)
            result=frontier.view(ix.frontier,rev,key,q,limit,a.get('mode',''))
            if (key or q) and not a.get('mode') and limit:
                board=self.agenda(ix)
                result['agenda_preview']=[r for r in board.select(key,q) if r['source']!='lean'][:limit]
                if key in board.studies:result['recent']=board.resume(key,limit)
                from .research_flow import gate
                result['screening']=[dict(id=r['id'],state=r['state'],reasons=r['reasons'],
                    follow=[v['id'] for v in r['follow']]) for r in (gate(board,t) for t in result['agenda_preview'])]
                if not a.get('rev') and not a.get('at') and key in s['study']:
                    from .mathmodules_bridge import preview
                    from .store import HOME
                    if self.store.home==HOME.resolve():
                        ext=preview(key,s['study'][key],limit)
                        from .proofpaths import hint
                        briefpaths=hint(key)
                        if briefpaths:
                            if not ext:ext={}
                            ext['proofpaths']=briefpaths
                            from .mm_lemmas import hint as lemma_hint
                            brief=lemma_hint(key)
                            if brief:ext['lemmas']=brief
                        if ext:result['_external']=ext
            return result
        if op=='discover':
            if a.get('trial'):
                require(not key and not q,'试读不与编号和关键词混合')
                require(len(a['trial'])<=16000,'试读材料限 16000 个字符')
                draft=list(extract.extract(a['trial'],'@trial',file='试读文本'))
                require(len(draft)<=80,'请将试读材料拆为 80 个关系以内')
                engine=discovery.Discovery(self.store,ix,draft,raw=([],{},{},list(discovery.prose(ix))))
                out=engine.query('@trial','',a.get('mode',''),limit,int(a.get('offset',0)))
                out['trial_count']=len(draft)
                return out
            with self.lock:
                if not hasattr(ix,'discovery'):ix.discovery=discovery.Discovery(self.store,ix)
                engine=ix.discovery
            result=engine.query(key,q,a.get('mode',''),limit,int(a.get('offset',0)))
            from .methods import annotate
            with self.lock:
                annotate(self.store,ix,result,key)
            return result
        if op=='overview':
            return dict(rev=rev,stamp=s['stamp'],snapshot=s['import'].get('MA:library'),
                claims=dict(Counter(ix.check.check('c:'+k)['status'] for k in s['claim'])),
                counts={k:len(s[k]) for k in ['claim','route','study','evidence','mapping','opinion']},
                routes=list(ix.check.routes().values()),events=self.store.log(rev),alerts=self.store.alerts(rev))
        if op=='search':
            return dict(rev=rev,results=[dict(**v,**view(s['study'][v['id']],not a.get('full'))) for v in ix.find(q,limit,a.get('mode','fused'))])
        if op=='intake':
            require(key in s['study'],'请指定这个快照已有的研究编号')
            require(ix.check.check('e:MA:'+key)['status']=='active','来源已被本地停用')
            require(limit>=1,'至少显示一项')
            hand=self.call('handoff',rev=rev,id=key,limit=5)
            links=self.call('discover',rev=rev,id=key,limit=limit)
            suggestions=self.call('watch',rev=rev)
            samples=self.call('extract',rev=rev,id=key,limit=limit)
            fields=('id','line','end_line','relation','guard','premises','conclusion','flags')
            data=dict(rev=rev,snapshot=s['import']['MA:library']['sha'],target=hand['target'],
                lineage=hand['lineage'],
                registered_parents=hand['registered_parents'],missing_in_search=hand['missing_before'],
                unavailable=hand['not_available'],related_cases=[v['id'] for v in hand['counterexamples']],
                original_links=[e for e in suggestions['updates'] if e['to_id']==key],
                route_hints=[e for e in suggestions['suggestions'] if e['candidate']==key],
                extraction_count=samples['total'],omitted_extractions=max(0,samples['total']-limit),
                extractions=[{f:t[f] for f in fields} for t in samples['results']],
                connection_count=links['total'],omitted_connections=max(0,links['total']-limit),
                connections=[{'id':t['id'],'kind':t['kind'],'projects':[v['study'] for v in t['steps']],
                              'reason':t['reason']} for t in links['results']],
                notice='登记前项与扫描候选分列。定理段可与句内结果重复，仍须复核全部限定。提醒只针对最近一次导入。')
            return dict(**data,receipt=digest(dump(data)))
        if op=='study':
            return dict(rev=rev,record=s['study'][key],edges=adapter.related(self.store,s,key),
                claims=[claim(k) for k,v in s['claim'].items() if v.get('study')==key],
                routes=[k for k,v in s['route'].items() if v.get('study')==key])
        if op=='handoff':
            from .agenda import lineage,history
            item=s['study'][key]
            links=adapter.related(self.store,s,key)
            parents=sorted({e['src'] for e in links if e['dst']==key and e['kind']=='定理演化' and e['src']!=key})
            outbound=sorted({e['dst'] for e in links if e['src']==key and e['kind']=='定理演化'})
            require(1<=limit<=200,'候选数须为正数')
            query=masked(item['title']+' '+item['summary'])[:450]
            order=[v['id'] for v in ix.find(query,limit,exclude=key)] if query else []
            selected=a.get('delivered',order)
            require(isinstance(selected,list) and all(k in s['study'] for k in selected),'已提供的编号不在此版本')
            missing=[k for k in parents if k not in selected]
            def entry(k):
                v=s['study'][k]
                return dict(id=k,reported_status=v['status'],statement=v['summary'],scope=v['limits'],
                            verification=v['verification'],document=v['doc'],revision=v['_rev'])
            supplement=[k for k in missing if k in s['study']]
            seen=set(parents+[key])
            cases=[]
            for cid,c in s['claim'].items():
                if c.get('study') in seen and c.get('category')=='case':
                    ev=s['evidence'][cid]
                    usable=ix.check.check('e:'+cid)['status']=='active'
                    cases.append(dict(id=cid,claim_tested=c['statement'],scope=c['scope'],
                        witness=ev['excerpt'] if usable else None,usable=usable,verification=ev.get('verification')))
            def authorized(k):
                return ix.check.check('e:MA:'+k)['status']=='active'
            def hand(k):
                if not authorized(k):return dict(id=k,excluded='来源已被本地停用')
                rec=entry(k)
                if k.endswith('-NEXT') or k.startswith('A-XFER'):
                    rec.pop('statement')
                    rec['excluded']='候选建议在意见视图中提供'
                return rec
            out=dict(version=rev,visible_at=s['stamp'],target=hand(key),query_candidates=order,
                lineage=history(lineage(self.store,ix),s['study'],key),
                supplied=selected,registered_parents=parents,missing_before=missing,added=supplement,
                parents=[hand(k) for k in parents if k in s['study']],
                not_available=[k for k in parents if k not in s['study'] or not authorized(k)],
                followups=outbound,counterexamples=cases,
                boundary='前项覆盖只用于文献交接。方向和调度关系不证明数学蕴含。原始报告并非盲评净化材料。')
            if a.get('advice') is True:
                out['opinions']=[o for o in s['opinion'].values() if o['target'] in {'MA:'+k for k in seen} or
                    s['route'].get(o['target'],{}).get('study') in seen]
            return dict(**out,receipt=digest(dump(out)))
        if op=='source':return adapter.source(self.store,s,key,a.get('sha'),int(a.get('line',1)),limit)
        if op=='files':return adapter.files(self.store,s,key,q,limit)
        if op=='lean':return adapter.declarations(self.store,s,q,key,limit)
        if op=='claims':
            return [claim(k) for k,v in sorted(s['claim'].items(),key=lambda a:(a[0].startswith('MA:'),-a[1]['_rev'],a[0])) if (not q or q.casefold() in (k+' '+v['statement']).casefold())
                and (not a.get('status') or ix.check.check('c:'+k)['status']==a['status'])][:limit]
        if op=='claim':
            c=claim(key)
            def upstream(ref,seen):
                if ref in seen:return
                seen.add(ref)
                typ,k=ref.split(':',1)
                if typ=='e' and k in s['evidence']:
                    for p in s['evidence'][k].get('derived',[]):upstream('e:'+p,seen)
                if typ=='c' and k in s['claim']:
                    v=s['claim'][k]
                    for p in [x for g in v.get('support',[]) for x in g]+v.get('against',[]):upstream(p,seen)
            refs=set();upstream('c:'+key,refs)
            return dict(rev=rev,claim=c,proofs=[proof(r[2:]) for r in sorted(refs) if r.startswith('e:') and r[2:] in s['evidence']],
                parents=[claim(r[2:]) for r in sorted(refs) if r.startswith('c:') and r[2:]!=key and r[2:] in s['claim']],
                mappings=[mapping(v) for v in s['mapping'].values() if key in (v['left'],v['right'])])
        if op=='evidence':return proof(key)
        if op=='routes':return list(ix.check.routes().values())
        if op=='watch':
            # Only use edges as notifications. No automatic inference or promotion.
            last=s['import'].get('MA:library',{}).get('_rev',0)
            if not last:return dict(snapshot_rev=0,updates=[],suggestions=[])
            old=self.store.read(last-1)
            changed={k for k,v in s['study'].items() if old['study'].get(k)!=v}
            updates=[];suggestions=[]
            if old['study']:
                for child in sorted(changed):
                    hit={}
                    for edge in adapter.related(self.store,s,child):
                        parent=edge['src']
                        if edge['dst']==child and parent in old['study'] and edge['kind']!='调度':
                            hit.setdefault(parent,set()).add(edge['kind'])
                    for parent,kinds in hit.items():
                        updates.append(dict(from_id=parent,to_id=child,kinds=sorted(kinds),
                            before=old['study'][parent]['status'],after=s['study'][child]['status']))
                for rk,r in ix.check.routes().items():
                    if r['state']!='blocked' or rk not in old['route']:continue
                    for need in r['needs']:
                        if need['matched']:continue
                        for rank,row in enumerate(ix.find(need.get('query',need['cap']),5,exclude=r['study']),1):
                            if row['id'] in changed:
                                suggestions.append(dict(route=rk,cap=need['cap'],candidate=row['id'],rank=rank))
            return dict(snapshot_rev=last,changes=len(changed),updates=updates,suggestions=suggestions)
        if op=='gaps':return ix.gaps(key,limit)
        if op=='coverage':return ix.coverage(key,a.get('delivered',[]))
        if op=='match':
            c=s['claim'][key] if key else {}
            require(q or c,'请输入要比较的表述')
            return ix.match(q or c['statement'],a.get('scope',c.get('scope',{})),key,limit)
        if op=='packet':
            result=ix.packet(key,a.get('advice') is True,limit)
            return dict(**result,receipt=digest(dump(result)))
        if op=='opinions':return {k:o for k,o in s['opinion'].items() if not key or o['target']==key}
        if op=='change':
            old=self.get(int(a['before']))
            require(old.s['rev']<=rev,'对照版本不能晚于当前版本')
            diffs={}
            for t in ('study','claim','evidence','route','opinion','mapping','review','mask'):
                x=old.s[t];y=s[t]
                diffs[t]=dict(added=sorted(y.keys()-x.keys()),removed=sorted(x.keys()-y.keys()),
                              edited=sorted(k for k in x.keys()&y.keys() if x[k]!=y[k]))
            return dict(before=old.s['rev'],rev=rev,objects=diffs,alerts=[v for v in self.store.alerts(rev) if v['seq']>old.s['rev']],
                consequences=[dict(id=k,prior=old.check.check('c:'+k)['status'],current=ix.check.check('c:'+k)['status'])
                    for k in sorted(s['claim'].keys()&old.s['claim'].keys()) if old.check.check('c:'+k)!=ix.check.check('c:'+k)])
        raise ValueError('未知操作')
