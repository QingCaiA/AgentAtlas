"""MathAtlas adapter. Copy closed SQLite bytes, never attach the source to a writer."""
import hashlib, json, os, re, shutil, tempfile, zlib
from contextlib import closing
from pathlib import Path
from .store import readonly, require, dump, digest
from .logic import commit

def hashfile(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def stable(p):
    require(not any(Path(str(p)+ext).exists() for ext in ('-wal','-journal')),'发现活动日志，请等待来源快照关闭')
def freeze(store,src):
    p=Path(src).resolve(strict=True)
    require(p.is_file() and p!=store.path,'来源需为不同的 research.db 文件')
    stable(p)
    h=hashfile(p)
    dest=store.snapshot(h)
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as tmp:
            part=Path(tmp.name)
            with p.open('rb') as f:shutil.copyfileobj(f,tmp)
        try:
            require(hashfile(part)==h,'复制期间来源发生变化')
            os.replace(part,dest)
        finally:
            part.unlink(missing_ok=True)
    stable(p)
    require(hashfile(dest)==h==hashfile(p),'来源或副本已变化，未导入')
    return h

def name(path):
    return re.split(r'[/\\]',path)[-1]
def blob(db,sha):
    row=db.execute('select encoded from blobs where digest=?',(sha,)).fetchone()
    require(row,'找不到原件')
    b=zlib.decompress(row[0])
    require(digest(b)==sha,'原件校验失败')
    return b.decode('utf-8-sig',errors='replace')
def library(store,s):
    return readonly(store.snapshot(s['import']['MA:library']['sha']))
def source(store,s,study,sha=None,line=1,limit=25):
    require(isinstance(line,int) and line>=1 and 1<=limit<=150,'行号或范围无效')
    rec=s['study'][study]
    sha=sha or rec['doc']
    with closing(library(store,s)) as db:
        row=db.execute('select path from files where study=? and digest=?',(study,sha)).fetchone()
        require(row,'该版本没有此原件')
        lines=blob(db,sha).splitlines()
        require(line<=max(1,len(lines)),'行号超出文件')
        return dict(study=study,file=name(row[0]),sha=sha,line=line,total=len(lines),lines=lines[line-1:line-1+limit])
def files(store,s,study,q='',limit=200):
    with closing(library(store,s)) as db:
        return [dict(file=name(r[0]),sha=r[1],category=r[2]) for r in db.execute(
          "select path,digest,category from files where study=? and instr(lower(path),lower(?))>0 order by category,path limit ?",(study,q,limit))]
def declarations(store,s,q,study='',limit=20):
    sql="""select d.study,d.qualified,d.line,d.path,f.digest,d.signature,d.code_hash
    from decls d join files f on d.study=f.study and d.path=f.path
    where (?='' or d.study=?) and instr(lower(d.qualified),lower(?))>0
    order by (d.qualified=? or d.name=?) desc,d.important desc,d.qualified,d.study limit ?"""
    with closing(library(store,s)) as db:
        return [dict(study=a,qualified=b,line=l,file=name(p),sha=h,signature=sig,code_hash=code)
                for a,b,l,p,h,sig,code in db.execute(sql,(study,study,q,q,q,limit))]
def related(store,s,study):
    with closing(library(store,s)) as db:
        return [dict(src=a,dst=b,kind=k,relation=json.loads(d).get('relation','')) for a,b,k,d in
                db.execute('select src,dst,kind,doc from edges where src=? or dst=?',(study,study))]
def import_db(store,src,expected_rev=None,expected_sha=None):
    h=freeze(store,src)
    state=store.read()
    require(expected_rev is None or state['rev']==expected_rev,'本地版本已改变，请重新预览')
    require(expected_sha is None or expected_sha==h,'来源已改变，请重新预览')
    if state['import'].get('MA:library',{}).get('sha')==h:
        return dict(rev=state['rev'],changes=0,sha=h)
    batch=[]
    def put(t,k,**v):
        batch.append(dict(kind=t,key=k,value=v,_import=True))
    with closing(readonly(store.snapshot(h))) as db:
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','数据库损坏')
        counts={t:db.execute('select count(*) from '+t).fetchone()[0] for t in ('studies','files','cases','edges','ideas','decls')}
        put('import','MA:library',sha=h,counts=counts)
        source_map={(k,p):d for k,p,d in db.execute('select study,path,digest from files')}
        for k,record in db.execute('select id,doc from studies order by id'):
            v=json.loads(record);p=v['sources'][0];sha=source_map[k,p]
            bl=blob(db,sha)
            key='MA:'+k
            report=dict(study=k,title=v['title'],summary=v['summary'],limits=v['limits'],verification=v['verification'],
                        status=v['status'],doc=sha,file=name(p),reported=v.get('finished') or v.get('date'),
                        tags=v.get('tags',[]),questions=[{a:q.get(a,'') for a in ('question','label','scope','status')} for q in v.get('questions',[])])
            put('study',k,**report)
            put('evidence',key,origin=k+'/'+name(p),study=k,root=sha,anchor=sha,excerpt=bl[:1500] or v['title'],
                level='source',state='active',locator='文件开头预览，完整原件按摘要读取')
            put('claim',key,study=k,statement=v['summary'] or v['title'],scope={'来源范围':v['limits'] or '未标注'},
                support=[['e:'+key]],category='survey',note='摘要为候选条目，不能替代逐项核对')
            if k.endswith('-NEXT') or k.startswith('A-XFER'):
                put('route',key,study=k,goal=v['title'],needs=[{'cap':'research:'+k,'query':v['title']+' '+v['summary']}])
                put('opinion',key,target=key,author='原报告',note=v['summary'])
        for tab in ('cases','ideas'):
            for i,k,d in db.execute('select id,study,doc from '+tab+' order by id'):
                v=json.loads(d);key='MA:'+i
                if tab=='ideas':
                    put('route',key,study=k,goal=v['question'],needs=[dict(cap='research:'+i,query=v['title']+' '+v['question'])])
                    put('opinion',key,target=key,author='原方向记录',note=v['method'],warning=v['stop'])
                else:
                    sha=source_map.get((k,v['source']))
                    put('evidence',key,origin=k+'/'+name(v['source']),study=k,root=sha or digest(v['source']),
                        anchor=sha,line=v.get('line'),level='reported-counterexample',state='active',excerpt=v['witness'] or v['title'],
                        verification=v['verification'])
                    put('claim',key,study=k,category='case',statement=v['statement'] or v['title'],scope={'来源范围':v.get('scope') or '未标注'},
                        against=['e:'+key],note=v['title'])
    current={(op['kind'],op['key']) for op in batch}
    studies={op['key']:op['value'] for op in batch if op['kind']=='study'}
    for key,v in state['evidence'].items():
        if v.get('level')=='source-span' and v.get('state')=='active' and not any(
                k==v.get('study') and d==v.get('anchor') for (k,_),d in source_map.items()):
            put('evidence',key,**{**{a:b for a,b in v.items() if a!='_rev'},'state':'pending','note':'原版位置已变化，等待复核'})
        elif v.get('level')=='source-span' and v.get('state')=='active':
            k=v['study']
            old={a:b for a,b in state['study'].get(k,{}).items() if a!='_rev'}
            if studies.get(k)!=old:
                put('evidence',key,**{**{a:b for a,b in v.items() if a!='_rev'},'state':'pending',
                                      'note':'来源研究的范围或登记信息已改变，等待复核'})
    for t in ('claim','evidence','study','opinion','route'):
        for k in state[t]:
            if (t=='study' or k.startswith('MA:')) and (t,k) not in current:
                batch.append(dict(kind=t,key=k,action='remove',_import=True))
    result=commit(store,state,batch,'mathatlas-adapter','只读导入 '+h[:12])
    return dict(**result,sha=h,counts=counts)
