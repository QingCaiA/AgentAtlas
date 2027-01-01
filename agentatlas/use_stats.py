"""Measured proof use, separately opt-in search impressions and reported outcomes."""
import json,sqlite3,re,uuid
from collections import Counter
from contextlib import closing
from .store import require,digest,dump,moment
from . import adapter
from .proof_calls import calls, matches, identity
from .method_view import edition,CATALOG
from .proof_tools import Tools,REVIEW
from .resources import safe

def key_of(t):
    return digest(dump([t['lean'],t['code_hash']]))

def path(store):return store.home/'usage-v1.sqlite'

def write_events(store,s,rows,event_id=None):
    """No query contents. A supplied id makes the entire local batch idempotent."""
    id=event_id or uuid.uuid4().hex
    require(re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',id),'事件编号不合法')
    payload=dump(rows)
    with closing(sqlite3.connect(path(store),timeout=10)) as db, db:
        db.execute('create table if not exists log(id text primary key,rev integer,snapshot text,stamp text,body text)')
        value=(s['rev'],s['import']['MA:library']['sha'],payload)
        cur=db.execute('insert or ignore into log values (?,?,?,?,?)',(id,*value[:2],moment(),payload))
        require(tuple(db.execute('select rev,snapshot,body from log where id=?',(id,)).fetchone())==value,'事件编号冲突')
        return dict(event=id,added=cur.rowcount*len(rows))

def record_lookup(store,api,res):
    seen=set();events=[]
    for card in res['results']:
        t=card.get('entry')
        if not t or t.get('risks') or key_of(t) in seen:continue
        seen.add(key_of(t))
        events.append(dict(kind='lookup',tool=t['lean'],hash=t['code_hash'],source=t['study']))
    if not events:return dict(added=0)
    return write_events(store,api.get(res['rev']).s,events)

def outcome(store,api,source,target,tool,kind,note,count=0,event_id=None):
    ix=api.get()
    require(target in ix.s['study'] and ix.check.check('e:MA:'+target)['status']=='active','目标研究不可用')
    require(kind in ('blocked','contribution','discharged') and safe(note) and len(note)<=360 and '\n' not in note,'请输入短的可索引理由')
    require((kind=='discharged' and 0<count<=10000) or (kind!='discharged' and count==0),'仅消除前提可填写正数')
    r=api.call('tools',rev=ix.s['rev'],id=source,q=tool,mode='lean',limit=20)
    entries=[x['entry'] for x in r['results'] if x.get('entry',{}).get('lean')==tool and not x['entry']['risks']]
    require(len(entries)==1 and entries[0]['study']==source,'来源需唯一有效公开声明')
    row=dict(kind=kind,tool=tool,hash=entries[0]['code_hash'],source=source,target=target,count=count,note=note)
    return write_events(store,ix.s,[row],event_id)

def records(store,ix,valid):
    if not path(store).is_file():return [],0
    s=ix.s; rows=[];skipped=0
    with closing(sqlite3.connect(path(store).as_uri()+'?mode=ro',uri=True)) as db:
        for event,rev,snap,stamp,body in db.execute('select * from log where rev<=? order by stamp,id',(s['rev'],)):
            for x in json.loads(body):
                if snap!=s['import']['MA:library']['sha'] or x['source'] not in valid or x.get('target',x['source']) not in valid:
                    skipped+=1
                    continue
                rows.append(dict(x,event=event,stamp=stamp))
    return rows,skipped

def evidence(store,ix,book):
    if not ix.s['import']:return dict(rows=[],warnings=[],excluded=[],valid=set(),methods=None)
    snap=ix.s['import']['MA:library']['sha']
    payload={}
    if book.version:
        obj=edition(store.home/CATALOG,snap)
        from .method_view import digest as method_digest
        require(method_digest(obj['payload'])==book.version,'方法版本变化，请重开工作台')
        payload=obj['payload']
    with closing(adapter.library(store,ix.s)) as db:
        tools=Tools(db,store.home/REVIEW,book,snap)
        found=calls(db,tools,payload,'',False)
        from .premise_effects import project,FILE
        reviewed=project(db,tools,payload,store.home/FILE,snap,'',found)
        from . import premise_audit
        applications=premise_audit.project(db,tools,payload,page=found)
        effects={}
        # Attribute only arguments linked to a specific upstream proof. Local
        # proofs remain separate from the contributions of upstream declarations.
        for x in applications['results']:
            for uid in {p['provider'] for p in x['discharged'] if p.get('provider')}:
                supplied=[{k:p[k] for k in ('name','type','argument')} for p in x['discharged'] if p.get('provider')==uid]
                effects.setdefault(uid,[]).append(dict(id=x['id'],caller=x['caller'],target=x['target'],
                    consumer=x['tool'],step=x['step']+'#'+str(x['occurrence']),discharged=supplied,
                    remaining=[p['name'] for p in x['remaining']]))
        for x in reviewed['results']:
            effects.setdefault(x['provider']['step'],[]).append(dict(
                id=x['id'],caller=x['caller'],target=x['target'],consumer=x['original']['tool'],
                step=x['original']['step'],discharged=x['discharged'],remaining=x['remaining']))
        valid={k for k,c in tools.cards.items() if c['kind'] not in ('design','audit','stale')}
        rows=[]
        for group in found['results']:
            for step in group['steps']:
                ref=step['source_ref'];site=step['site']
                src=db.execute('select distinct code_hash from decls d join files f using(study,path) where study=? and qualified=? and digest=? and line=?',
                    (step['source'],step['tool'],ref['sha'],ref['line'])).fetchall()
                require(len(src)==1,'声明定位不唯一')
                rows.append(dict(source=step['source'],tool=step['tool'],hash=src[0][0],
                    target=step['target'],caller=step['caller'],caller_hash=site['caller_hash'],
                    effects=effects.get(identity(step),[]),method=step['method'],at_entry=step['at_entry'],body=bool(step['body_check']),
                    site=dict(file=site['file'],line=site['line'],sha=site['sha']),
                    why=step.get('role',''),result=step.get('result','')))
    warnings=found['warnings']+[r for r in reviewed['warnings'] if r not in found['warnings']]
    warnings.extend(r for r in applications['warnings'] if r not in warnings)
    return dict(rows=rows,warnings=warnings,excluded=found['excluded'],valid=valid,methods=book.version)

def families(k):return set(re.findall(r'(?<![A-Za-z0-9])R\d+(?!\d)',k))

def summary(data,events,key='',q='',mode='',limit=20,offset=0):
    require(mode in ('','all','body','cross','blocked','manual','effects') and offset>=0,'筛选或偏移无效')
    groups={}
    for v in data['rows']+events:
        if key and not matches(key,v['source'],v.get('target','')):continue
        if q and not matches(q,v['tool'],v.get('caller',''),v.get('method',''),v['source'],v.get('target','')):continue
        ident=digest(dump([v['tool'],v['hash']]))
        g=groups.setdefault(ident,dict(id=ident,tool=v['tool'],hash=v['hash'],sites=[],events=[]))
        g['events' if 'kind' in v else 'sites'].append(v)
    result=[]
    for g in groups.values():
        sites=g['sites']
        cross=[v for v in sites if v['source']!=v['target']]
        other=[v for v in cross if families(v['source']) and families(v['target']) and not families(v['source'])&families(v['target'])]
        ev=g['events']
        counts=Counter(v['kind'] for v in ev)
        reviewed=[x for s in sites for x in s.get('effects',[])]
        slots={(x['step'],p['name']) for x in reviewed for p in x['discharged']}
        if mode=='effects' and not slots:continue
        g.update(reviewed_discharged=len(slots),sources=sorted({v['source'] for v in sites+ev}),targets=sorted({v['target'] for v in sites}),
            proof_sites=len(sites),body_sites=sum(x['body'] for x in sites),cross_study=len(cross),
            cross_topic=len(other),cross_body=sum(x['body'] for x in cross),
            target_proofs=len({(x['caller'],x['caller_hash']) for x in sites}),
            checked_entry_body=sum(x['at_entry'] and x['body'] for x in sites),
            lookups=counts['lookup'],reported_blocked=counts['blocked'],reported_contributions=counts['contribution'],
            reported_discharged=sum(v['count'] for v in ev if v['kind']=='discharged'))
        if mode=='body' and not g['body_sites'] or mode=='cross' and not cross:continue
        if mode=='blocked' and not g['reported_blocked'] or mode=='manual' and not ev:continue
        result.append(g)
    result.sort(key=lambda v:(-v['cross_body'],-v['body_sites'],-v['proof_sites'],v['id']))
    counts={k:sum(g[k] for g in result) for k in ['proof_sites','body_sites','cross_study','cross_topic','cross_body','checked_entry_body','lookups','reported_blocked','reported_contributions','reported_discharged','reviewed_discharged']}
    counts['distinct_targets']=len({(v['caller'],v['caller_hash']) for g in result for v in g['sites']})
    return dict(total=len(result),counts=counts,offset=offset,results=result[offset:offset+limit],
        methods=data['methods'],warnings=data['warnings'],excluded=len(data['excluded']),
        notice='按声明全名与正文摘要分组。复核消除仅归给实际提供该项证明的工具。同一行的不同应用分开，调用者自行完成的分支请查前提消除。自报与复核分列，不能推出因果或成功率。')
