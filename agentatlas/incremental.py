"""Local CLI only. Retain historical references, never copy an old proof into a new run."""
from pathlib import Path
from contextlib import closing
from collections import Counter
import json
from . import kernel as K
from .store import require,dump,digest
from .adapter import library,hashfile
from .discovery import Discovery


def environment(cfg):
    exe=Path(cfg['lean']).resolve(strict=True)
    root=exe.parent.parent
    dirs=[root/'lib'/'lean',*map(Path,cfg['packages'])]
    files={exe,K.DRIVER,Path(K.__file__),Path(__file__)}
    for d in dirs:
        require(d.is_dir(),'missing toolchain or package')
        files.update(p for p in d.rglob('*.olean*') if p.is_file())
    files.update(exe.parent.glob('*.dll'))
    return digest(dump([cfg,[(str(p),hashfile(p)) for p in sorted(files)]]))


def keys(store,ix,configs,select=None,limit=0):
    eng=Discovery(store,ix)
    rows=[r for r in eng.all if r['source']=='lean' and r['kind'] in K.LINKS and (not select or r['id'] in select)]
    require(limit>=0 and (not select or set(select)=={r['id'] for r in rows}),'检查范围无效')
    rows=rows[:limit or None]
    todo={r['id']:r for r in rows}
    markers={}
    with closing(library(store,ix.s)) as db:
        notes={}
        for a,b,doc in db.execute('select src,dst,doc from edges'):
            notes.setdefault(a,[]).append(digest(doc))
    for path in configs:
        if not todo:break
        cfg=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        cat=K.Catalog(store,ix,cfg)
        closures={}
        manifest,_,origin=K.make_manifest(eng,cat,list(todo.values()),closures)
        if not manifest['jobs']:continue
        env=environment(cfg)
        by_path={u['path']:u for u in manifest['units']}
        for job in manifest['jobs']:
            k=job['key']
            src=origin[k]
            dependencies=[by_path[str(p)] for p in sorted(closures[k])]
            stages=[dict(s,file=manifest['units'][s['file']]['path']) for s in job['stages']]
            evidence=[]
            for a in src:
                study=a['study']
                evidence.append([ix.s['study'][study],ix.check.check('e:MA:'+study)['status'],sorted(notes.get(study,[]))])
            markers[k]=digest(dump([env,src,stages,dependencies,evidence,todo[k]['links']]))
            del todo[k]
    return {r['id']:markers.get(r['id']) for r in rows}


def compare(current,old):
    rows=[]
    for key,value in current.items():
        prior=old.get(key,{})
        if not value:state='unavailable'
        elif not prior:state='new'
        elif value!=prior['key']:state='changed'
        elif prior['status']!='verified':state='retry'
        else:state='historical'
        rows.append(dict(id=key,key=value,action=state))
    return rows


def execute(store,ix,configs,output,baseline=None,plan=False,select=None,limit=0,timeout=1800):
    folder=Path(output).resolve()
    folder.mkdir(parents=True,exist_ok=True)
    require(not any(folder.iterdir()),'请用新的空目录')
    rev=ix.s['rev']
    old={}
    if baseline:
        base=K.read_receipt(baseline)
        require(base.get('schema')=='delta1' and not base['plan'] and base['rev']<=rev,'需要此前实际增量检查的 delta.json')
        require(store.read(base['rev'])['import']['MA:library']['sha']==base['snapshot'],'基线属于另一工作区')
        old={r['id']:r for r in base['results']}
    current=keys(store,ix,configs,select,limit)
    rows=compare(current,old)
    pending=[x['id'] for x in rows if x['action'] in ('new','changed','retry')]
    ran={}
    if pending and not plan:
        report=K.campaign(store,ix,configs,folder/'fresh',select=pending,timeout=timeout)['report']
        ran={r['id']:r for r in K.read_receipt(report)['results']}
        report_hash=hashfile(report)
        require(set(ran)==set(pending),'incomplete run')
        require(current==keys(store,ix,configs,select,limit),'运行期间环境或依赖改变')
    for row in rows:
        k=row['id']
        if row['action']=='historical':
            prior=old[k]
            row.update(status=prior['status'],checked_rev=prior['checked_rev'],report_sha=prior['report_sha'])
        elif k in ran:
            row.update(status=ran[k]['status'],checked_rev=rev,report_sha=report_hash)
        else:row.update(status='unavailable' if not current[k] else 'pending')
    head=dict(schema='delta1',rev=rev,snapshot=ix.s['import']['MA:library']['sha'],plan=plan,
              actions=dict(Counter(x['action'] for x in rows)),executed=len(ran),
              current_status=dict(Counter(x['status'] for x in ran.values())),
              baseline_sha=hashfile(baseline) if baseline else None,
              removed=sorted(set(old)-set(current)) if not select and not limit else [],
              notice='historical 仅保留历史核验版本和报告摘要。当前运行仅见 fresh，不自动绑定。')
    data=dict(**head,results=rows)
    target=folder/'delta.json'
    target.write_text(dump(dict(**data,receipt=digest(dump(data)))),encoding='utf8')
    return dict(**head,report=str(target))
