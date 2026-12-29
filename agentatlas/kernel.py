"""Offline Lean checks. Explicit local program and trusted object roots, CLI only."""
from pathlib import Path
from collections import defaultdict,Counter
from contextlib import closing
import json,os,subprocess,re,time
from .adapter import hashfile, library, blob
from .store import require,digest,dump
from .discovery import Discovery

DRIVER=Path(__file__).with_name('Verifier.lean')
LINKS=('chain','join','bridge')
BASE={'Init','Std','Lean','Mathlib','Batteries','Aesop','Qq'}


class Catalog:
    """Use verified project paths only. A .olean needs separate local trust."""
    def __init__(self,store,ix,cfg):
        self.roots=defaultdict(list)
        self.cache={}
        self.checked={}
        self.origin={}
        self.external=set()
        self.version=cfg.get('version','4.19.0')
        self.extra=cfg.get('extra',[])
        with closing(library(store,ix.s)) as db:
            imports=defaultdict(list)
            for k,p,name in db.execute('select study,path,module from imports'):
                imports[k,p].append(name)
            for k,entries in cfg['projects'].items():
                if k not in ix.s['study']:continue
                for e in entries:
                    src=Path(e['source']).resolve()
                    roots=[Path(p).resolve() for p in e['objects']]
                    key=k+'-'+digest(str(src))[:10]
                    mods={}
                    for p,h in db.execute("select path,digest from files where study=? and path like '%.lean'",(k,)):
                        path=Path(p).resolve()
                        if not path.is_relative_to(src):continue
                        rel=path.relative_to(src)
                        mod='.'.join(rel.with_suffix('').parts)
                        binary=next((r/rel.with_suffix('.olean') for r in roots if (r/rel.with_suffix('.olean')).is_file()),None)
                        if binary and any(binary.resolve().is_relative_to(r) for r in roots):
                            deps=imports[k,p]
                            if not deps:
                                deps=re.findall(r'(?m)^\s*import\s+([.\w]+)',blob(db,h))
                            mods[mod]=(path,h,binary.resolve(),deps)
                    self.roots[k].append((key,mods))

    def resolve(self,mod,mods,group,stack=()):
        k=(group,mod)
        if k in self.cache:return self.cache[k]
        require(mod not in stack,'cyclic module import')
        require(mod in mods,'unavailable object '+group+' / '+mod)
        p,h,obj,deps=mods[mod]
        with obj.open('rb') as f:
            require(f.read(40).startswith(b'olean\x02\x01'+self.version.encode()+b'\0'),'different toolchain '+group)
        if p not in self.checked:self.checked[p]=hashfile(p)
        require(self.checked[p]==h,'source has changed '+str(p))
        result={obj}
        self.origin[obj]=dict(path=str(obj),moduleId=mod,source_sha=h)
        for dep in deps:
            if dep.split('.')[0] not in BASE:
                result.update(self.resolve(dep,mods,group,(*stack,mod)))
            else:self.external.add(dep)
        self.cache[k]=result
        return result

    def locate(self,rule):
        failures=[]
        for study,(name,ln,h,f) in rule['origins'].items():
            for group,mods in self.roots[study]:
                for mod,(path,sha,obj,deps) in mods.items():
                    if sha!=h:continue
                    try:
                        targets=self.resolve(mod,mods,group)
                        return group,obj,targets,study,name
                    except (ValueError,OSError) as ex:failures.append(str(ex))
        raise ValueError('; '.join(failures[:2]) or 'missing trusted build for '+rule['name'])


def projection(parts,needle):
    require(parts.count(needle)==1,'non-unique conjunction component')
    j=parts.index(needle)
    return 'R'*j+('L' if j+1<len(parts) else '')


def make_manifest(engine,catalog,records,closures=None):
    resources={}
    pools=defaultdict(set)
    jobs=[]
    pending=[]
    audit={}
    def index(p):
        if p not in resources:resources[p]=len(resources)
        return resources[p]
    for rec in records:
        ids=rec['ids']
        try:
            stages=[]
            source=[]
            dependencies=[]
            for i,rid in enumerate(ids):
                rule=engine.rows[rid]
                group,obj,targets,k,name=catalog.locate(rule)
                slots=[]
                for e in rec['links']:
                    if e['consumer']!=rid:continue
                    components=engine.rows[e['provider']]['outputs']
                    proj=projection(components,e.get('supplied_as',e['condition'])) if e['projected'] else ''
                    names=[n for _,ns,t in rule['binds'] if t==e['condition'] for n in ns]
                    require(len(names)==1 and names[0]!='_','non-unique binder')
                    head=e['condition'].split()[0]
                    pairs=[p['left'][0][0] for p in rec['definition_checks'] if p['status']=='same' and
                           (p['symbol']==head or p['symbol'].endswith(' ↔ '+head))]
                    require(len(set(pairs))==1,'ambiguous predicate')
                    provider=ids.index(e['provider'])
                    require(provider<i,'bad order')
                    slots.append(dict(fromStep=provider,binder=names[0],head=pairs[0],projection=proj))
                source.append(dict(study=k,decl=name,line=rule['origins'][k][1],
                                   sha=rule['origins'][k][2],code_hash=rule['hash']))
                dependencies.append((group,obj,targets))
                stages.append(dict(decl=name,pool=group,slots=slots))
            for stage,(group,obj,targets) in zip(stages,dependencies):
                stage['file']=index(obj)
                pools[group].update(index(p) for p in sorted(targets))
            jobs.append(dict(key=rec['id'],stages=stages))
            audit[rec['id']]=source
            if closures is not None:
                closures[rec['id']]=set().union(*(files for _,_,files in dependencies))
        except (ValueError,OSError) as e:
            pending.append(dict(id=rec['id'],status='unavailable',detail=str(e)))
    units=[]
    for p,i in resources.items():
        units.append(dict(**catalog.origin[p],sha256=hashfile(p)))
    for item in catalog.extra:
        groups=[key for key in pools if item.get('pool','') in key]
        if not groups:continue
        path=Path(item['path']).resolve(strict=True)
        require(hashfile(path)==item['sha256'],'untrusted supplemental module')
        for group in groups:pools[group].add(len(units))
        units.append(dict(path=str(path),moduleId=item['moduleId'],sha256=item['sha256']))
    return dict(units=units,pools=[[k,sorted(v)] for k,v in sorted(pools.items())],jobs=jobs),pending,audit


def parse_output(text,err,code,jobs):
    require(code==0 and not err.strip(),'Lean exit/stderr '+str(code)+' '+err[-400:])
    lines=[v for v in text.splitlines() if v.strip()]
    # Exact known deprecation, emitted by the 4.36 compatibility driver.
    if lines and re.fullmatch(r'.*Verifier436\.lean:\d+:\d+: warning: .Lean.Environment.replay. has been deprecated: Use .Lean.Kernel.Environment.replay. instead',lines[0]):
        require(lines[1:6]==['Note: The updated constant has a different type:',
            '  Std.HashMap Name ConstantInfo → Kernel.Environment → IO Kernel.Environment',
            'instead of','  Std.HashMap Name ConstantInfo → Environment → IO Environment',
            'Note: The updated constant is in a different namespace. Dot notation may need to be changed (e.g., from `.replay` to `Kernel.Environment.replay x`).'],
            'unknown compiler warning')
        lines=lines[6:]
    require(all(v.startswith('AA ') for v in lines),'unrecognized Lean diagnostic')
    events=[json.loads(v[3:]) for v in lines]
    require(events and events[0].get('jobs')==len(jobs) and events[-1].get('finished')==len(jobs),'incomplete Lean run')
    results=events[1:-1]
    require([r.get('id') for r in results]==[j['key'] for j in jobs],'unexpected event or missing dependency')
    require(all(r.get('status') in ('verified','composition','dependencies','replay') for r in results),'unexpected status')
    return results


def invoke(cfg,manifest,out,timeout):
    """No shell, no inbound web route, no execution of snippets from the research library."""
    path=out/'manifest.json'
    path.write_text(dump(manifest),encoding='utf8')
    exe=Path(cfg['lean']).resolve(strict=True)
    packages=[str(Path(p).resolve(strict=True)) for p in cfg['packages']]
    env=dict(os.environ,LEAN_PATH=os.pathsep.join(packages),LEAN_NUM_THREADS='1')
    version=subprocess.run([exe,'--version'],capture_output=True,timeout=15,check=True).stdout.decode().strip()
    target=cfg.get('version','4.19.0')
    require(target in ('4.19.0','4.36.0') and 'version '+target+',' in version,'unexpected Lean version')
    driver=DRIVER
    if target=='4.36.0':
        driver=out/'Verifier436.lean'
        code=DRIVER.read_text(encoding='utf8').replace('env.addDeclCore 0 decl','env.addDeclCore 0 4096 decl')
        # 4.36 can attempt to realise pretty-printing extensions when displaying
        # dependent propositions. Fall back to the kernel expression representation.
        code=code.replace('def compose (job', 'def showAtlasExpr (e : Expr) : MetaM Format := do\n  return Format.text (toString e)\n\ndef compose (job')
        driver.write_text(code.replace('← ppExpr','← showAtlasExpr'),encoding='utf8')
    cmd=[exe,'-j1','--run',driver,path.resolve()]
    identity=hashfile(driver)
    log=out/'lean.log'
    err=out/'stderr.log'
    with log.open('wb') as f,err.open('wb') as e:
        try:
            process=subprocess.run(cmd,cwd=out,stdout=f,stderr=e,timeout=timeout,env=env)
            code=process.returncode
        except subprocess.TimeoutExpired:
            code='timeout'
    results=parse_output(log.read_text(encoding='utf8'),err.read_text(encoding='utf8'),code,manifest['jobs'])
    require(all(hashfile(p['path'])==p['sha256'] for p in manifest['units']),'objects changed during verification')
    require(identity==hashfile(driver),'verification driver changed')
    return results,dict(version=version,exit=code,driver=identity,manifest=hashfile(path),
                        log=hashfile(log),stderr=hashfile(err),objects=len(manifest['units']))


def run(store,ix,config,out,select=None,limit=0,timeout=900,plan=False):
    start=time.monotonic()
    cfg=json.loads(Path(config).read_text(encoding='utf-8-sig'))
    out=Path(out).resolve()
    out.mkdir(exist_ok=True,parents=True)
    d=Discovery(store,ix)
    rows=[r for r in d.all if r['kind'] in LINKS and r['source']=='lean' and (not select or r['id'] in select)]
    if limit:rows=rows[:limit]
    require(rows and limit>=0 and timeout>0,'no selected Lean candidates')
    cat=Catalog(store,ix,cfg)
    data,failures,origin=make_manifest(d,cat,rows)
    (out/'manifest.json').write_text(dump(data),encoding='utf8')
    (out/'pending.json').write_text(dump(failures),encoding='utf8')
    meta=dict(rev=ix.s['rev'],snapshot=ix.s['import']['MA:library']['sha'],requested=len(rows),
              jobs=len(data['jobs']),missing=len(failures),units=len(data['units']))
    if plan:return meta
    results,log=invoke(cfg,data,out,timeout) if data['jobs'] else ([],{})
    lookup={x['id']:x for x in rows}
    report=[]
    for row in results+failures:
        rec=lookup[row['id']]
        report.append(dict(**row,kind=rec['kind'],stages=origin.get(row['id'],[]),links=rec['links']))
    counts=Counter(x['status'] for x in report)
    meta.update(status=dict(counts),elapsed=round(time.monotonic()-start,2),environment=log)
    record=dict(**meta,results=report)
    (out/'verification.json').write_text(dump(dict(**record,receipt=digest(dump(record)))),encoding='utf8')
    return meta


def read_receipt(path):
    result=json.loads(Path(path).read_text(encoding='utf8'))
    receipt=result.pop('receipt')
    require(digest(dump(result))==receipt,'检查报告的摘要已改变')
    return result


def combine(store,ix,paths):
    """Merge only same-revision receipts. Never promote the generated proof to a research claim."""
    engine=Discovery(store,ix)
    wanted={r['id']:r for r in engine.all if r['source']=='lean' and r['kind'] in LINKS}
    src=ix.s['import']['MA:library']['sha']
    data={}
    environments=[]
    seen=set()
    for path in paths:
        packet=read_receipt(path)
        require(packet['rev']==ix.s['rev'] and packet['snapshot']==src,'快照或版本不一致')
        log=packet['environment']
        if log:
            require(hashfile(path.parent/'lean.log')==log['log'] and hashfile(path.parent/'manifest.json')==log['manifest'],'原始检查记录不符')
            if 'stderr' in log:require(hashfile(path.parent/'stderr.log')==log['stderr']==digest(b''),'stderr changed')
        environments.append(log)
        for r in packet['results']:
            key=r['id']
            require(key in wanted and wanted[key]['links']==r['links'],'候选或接入前提不符')
            if key in data and r['status']=='unavailable':continue
            if key in data:require(data[key]['status']=='unavailable','同一候选有多个已执行结果')
            if r['status']=='verified':
                require(log and log['exit']==0 and len(r['report']['links'])==len(r['links']),'不完整的验证结果')
                require(set(r['report']['axioms'])<={'propext','Classical.choice','Quot.sound'},'存在额外公理')
                require([z['code_hash'] for z in r['stages']]==[engine.rows[i]['hash'] for i in wanted[key]['ids']],'声明不符')
            data[key]=dict(**r,engine=len(environments)-1)
            seen.add(key)
    rows=[data[k] for k in wanted if k in seen]
    summary={kind:dict(Counter(r['status'] for r in rows if r['kind']==kind)) for kind in LINKS}
    totals=dict(Counter(r['status'] for r in rows))
    counts=dict(Counter(r['links'][0]['condition'] for r in rows if r['kind']=='bridge'))
    return dict(rev=ix.s['rev'],snapshot=src,expected=len(wanted),submitted=len(data),totals=totals,
                summary=summary,histogram=counts,environments=environments,results=rows)


def save_checks(folder,record):
    target=Path(folder)/'checks.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_suffix('.tmp')
    temp.write_text(dump(dict(**record,receipt=digest(dump(record)))),encoding='utf8')
    temp.replace(target)
    return target


def campaign(store,ix,configs,output,select=None,limit=0,timeout=1800):
    """Run different Lean versions in different processes. Retry only unavailable jobs."""
    directory=Path(output)
    directory.mkdir(exist_ok=True,parents=True)
    require(not any(directory.iterdir()),'输出目录非空，请用新的运行目录')
    paths=[]
    for i,path in enumerate(configs):
        target=directory/('run-'+str(i+1))
        run(store,ix,path,target,select=select,limit=limit if not i else 0,timeout=timeout)
        paths.append(target/'verification.json')
        select=[r['id'] for r in read_receipt(paths[-1])['results'] if r['status']=='unavailable']
        if not select:break
    result=combine(store,ix,paths)
    dest=save_checks(directory,result)
    return dict(**{k:v for k,v in result.items() if k not in ('results','histogram')},report=str(dest))


def saved(store,ix):
    """Reports are visible only after their local receipt was recorded."""
    for k,e in sorted(ix.s['evidence'].items(),key=lambda kv:-kv[1]['_rev']):
        if e.get('level')!='local-lean-run' or ix.check.check('e:'+k)['status']!='active':continue
        if e.get('source_sha')!=ix.s['import'].get('MA:library',{}).get('sha'):continue
        sha=e.get('report_sha','')
        if not re.fullmatch('[a-f0-9]{64}',sha):continue
        report=store.home/'reports'/(sha+'.json')
        if not report.is_file():continue
        require(hashfile(report)==sha,'本机组合报告摘要不符')
        data=read_receipt(report)
        require(data['snapshot']==e['source_sha'] and data['rev']<=ix.s['rev'],'错误的快照')
        return data


def summary(record,key='',status='',limit=10):
    if not record:return dict(available=False,results=[],notice='此版本没有绑定本地自动验证报告')
    rows=[r for r in record['results'] if (not key or key==r['id'] or
          any(key==v['study'] for v in r['stages'])) and (not status or status==r['status'])]
    return dict(**{k:v for k,v in record.items() if k not in ('results','environments')},
                available=True,filtered=len(rows),results=rows[:limit],
                engines=[r.get('version') for r in record['environments']],
                notice='检查证明项在保留前提时可组合。未证明剩余前提可同时满足。不能把技术阻塞作为数学反例。')


def attach(store,report,actor):
    """An explicit user action, with no approval or automatic mathematical inference."""
    from .logic import apply
    from .service import Service
    path=Path(report)
    packet=read_receipt(path)
    ix=Service(store).get()
    s=ix.s
    require(packet['rev']==s['rev'] and s['import']['MA:library']['sha']==packet['snapshot'],'工作区已变化')
    require(packet['submitted']==packet['expected']==len(packet['results']),'仅完整检查可绑定')
    engine=Discovery(store,ix)
    ids={r['id'] for r in engine.all if r['kind'] in LINKS and r['source']=='lean'}
    require(ids=={r['id'] for r in packet['results']},'复核对象已改变')
    sources=sorted({'MA:'+v['study'] for r in packet['results'] for v in r['stages']})
    sha=hashfile(path)
    target=store.home/'reports'/(sha+'.json')
    target.parent.mkdir(exist_ok=True)
    if not target.exists():target.write_bytes(path.read_bytes())
    require(hashfile(target)==sha,'报告副本校验失败')
    v=dict(level='local-lean-run',origin='reports/'+target.name,report_sha=sha,
           source_sha=packet['snapshot'],state='active',derived=sources,
           excerpt='本地 Lean 组合验证，保留全部剩余假设。'+dump(packet['summary']))
    return apply(store,[dict(kind='evidence',key='run-'+sha[:18],value=v)],actor,'保存本机组合验证记录',s['rev'])
