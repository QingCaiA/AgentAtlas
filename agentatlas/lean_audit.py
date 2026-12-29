"""Opt-in local verification of trusted Lean sources. Never called by the web server."""
from pathlib import Path
import re,hashlib,json,subprocess,os,sys,time,shutil
from .store import require,digest,dump
from .audit_436 import ALLOW,parse as parse436

NAME=re.compile(r"[^\W\d][\w']*(?:\.[^\W\d][\w']*)*")
BAD=re.compile(r'(?i)\b(?:panic|sorryAx|exception|fatal|unreachable|declaration uses|internal error)\b|(?:error|warning):')
BAN=re.compile(r'\b(?:sorry|sorryAx|admit|axiom|native_decide|unsafe|extern|implemented_by|trustCompiler|ofReduceBool|ofReduceNat|run_tac|run_cmd|skipKernelTC|initialize|partial|elab|macro)\b')
DRIVERS={'4.19.0':'Replay419.lean','4.36.0':'Replay436.lean'}

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def file(m,ext='.lean'):
    require(NAME.fullmatch(m) and m not in ('AtlasAudit','AtlasReplay'),'需完整模块名或声明名')
    return Path(*m.split('.')).with_suffix(ext)

def clean(text):
    depth=0
    for line in text.splitlines():
        parts=[]
        for p in re.split('(/-|-/|--)',line):
            if p=='/-':depth+=1
            elif p=='-/' and depth:depth-=1
            elif not depth and p=='--':break
            elif not depth:parts.append(p)
        yield ''.join(parts)
    require(not depth,'注释未闭合')

def closure(root,entry,external=False):
    order={};visiting=set()
    def visit(m):
        if m in order:return
        require(m not in visiting,'循环导入 '+m)
        visiting.add(m)
        path=(root/file(m)).resolve(strict=True)
        require(path.is_relative_to(root),'源码越出工程根目录')
        data=path.read_bytes()
        deps=[];imports=[]
        for line in clean(data.decode('utf-8-sig')):
            require(not BAN.search(line),'禁用语法或占位证明 '+m+' · '+line.strip()[:100])
            match=re.match(r'^\s*(?:(?:public|meta|private)\s+)*import\s+(.+)$',line)
            if not match:continue
            for dep in match[1].split():
                if dep in ('all','public','private','meta'):continue
                location=root/file(dep)
                if location.is_file():
                    require(dep.split('.')[0] not in ('Init','Std','Lean'),'不能遮蔽标准库')
                    visit(dep);deps.append(dep)
                else:
                    require(dep.split('.')[0] in ('Init','Std') or external,'未提供依赖 '+dep)
                    imports.append(dep)
        visiting.remove(m)
        order[m]=dict(sha=digest(data),deps=deps,external=imports)
    visit(entry)
    return order

def validate_stream(code,out,err):
    require(code==0 and not err and not BAD.search(out),
            'Lean 检查未通过，退出码 '+str(code)+'，错误流 '+str(len(err))+' 字节。'+(err or out)[-500:])

def parse419(text,mods,requested):
    modules={};batch={};names=set();thms=set();aud=[];summary='';physical=0;imports=[]
    for line in text.splitlines():
        if line.startswith('IMPORT\t'):
            _,k,path=line.split('\t')
            imports.append([k,path])
        elif line.startswith(('MODULE ','BATCH ')):
            op,k,n=line.split()
            doc=modules if op=='MODULE' else batch
            require(k in mods and k not in doc and int(n)>0,'多余或重复模块')
            doc[k]=int(n)
        elif line.startswith(('THEOREM ','DECL ')):
            op,k=line.split(' ',1)
            require(k not in names,'重复声明')
            names.add(k)
            if op=='THEOREM':thms.add(k)
        elif line.startswith('PHYSICAL '):
            require(not physical and line==f'PHYSICAL {len(names)} unique {len(names)} duplicates 0','声明总数')
            physical=len(names)
        elif line.startswith('AXIOMS '):
            match=re.fullmatch(r'AXIOMS (\d+) declarations, (\d+) visited, union #?\[([^\]]*)\]',line)
            require(match and int(match[1])==physical and int(match[2])>=physical,'公理审计异常 '+line[:120])
            aud.append({s.strip() for s in match[3].split(',') if s.strip()})
        elif line.startswith('PASS '):
            require(not summary,'重复结束');summary=line
        elif line.strip():raise ValueError('未知重放输出 '+line[:100])
    require(set(mods)==set(modules) and list(batch)==mods and batch==modules,'重放模块不一致')
    require(sum(batch.values())==physical==len(names) and set(requested)<=thms,'缺失声明或目标不在本次证明中')
    require(len(aud)==2 and aud[0]==aud[1] and aud[0]<=ALLOW,'前后公理审计不一致')
    require(text.rstrip().endswith(summary) and summary==f'PASS kernel replay: {len(mods)} modules, {physical} declarations, {len(thms)} theorems','缺少终态')
    return dict(modules=len(mods),physical=physical,unique=physical,theorems=len(thms),axioms=sorted(aud[0]),copies=0,imports=imports)

def change_plan(inputs,old,same):
    change={}
    for m,v in inputs.items():
        change[m]=not same or old.get(m)!=v or any(change[d] for d in v['deps'])
    return [k for k in change if change[k]]

def run(home,root,module,theorem,version,out,bin_dir=None,timeout=600,baseline=None,plan=False,packages=()):
    """Independent rebuild by default. A previous receipt only determines the changed closure."""
    root=root.resolve(strict=True)
    require(root.is_dir() and version in DRIVERS and 1<=timeout<=7200,'请检查工具链、目录与超时')
    require(theorem and len(set(theorem))==len(theorem) and all(NAME.fullmatch(t) for t in theorem),'请列出无重复的目标定理')
    require(not packages or version=='4.19.0','4.36 此配置只支持 Init 和 Std')
    packages=[p.resolve(strict=True) for p in packages]
    if bin_dir is None:
        config=home/'engine'/('config36.json' if version=='4.36.0' else 'config.json')
        bin_dir=Path(json.loads(config.read_text(encoding='utf8'))['lean']).parent
    bindir=bin_dir.resolve(strict=True)
    exe=bindir/('lean.exe' if os.name=='nt' else 'lean')
    checker=exe.with_name('leanchecker'+exe.suffix)
    driver=Path(__file__).with_name(DRIVERS[version])
    lock={p.name:sha(p) for p in [exe,driver,Path(__file__),Path(__file__).with_name('audit_436.py'),
        bindir.parent/'lib/lean/Init.olean',bindir.parent/'lib/lean/Std.olean']+([checker] if version=='4.36.0' else [])}
    require(root!=out.resolve(),'输出目录无效')
    inputs=closure(root,module,bool(packages))
    stamp=dict(version=version,locks=lock,packages=list(map(str,packages)))
    old={}
    if baseline:
        old=json.loads(baseline.read_text(encoding='utf8'))
        require(old.pop('receipt',None)==digest(dump(old)) and old.get('status')=='PASS','旧回执异常')
    dirty=change_plan(inputs,old.get('inputs',{}),old.get('engine')==stamp and not packages)
    report=dict(engine=stamp,inputs=inputs,entry=module,requested=theorem,affected=dirty,status='PLAN' if plan else 'INCOMPLETE',
        scope='按入口导入闭包，预编译依赖受信。仅核对形式声明。命题对应与外部假设需人审。',steps=[],objects={})
    if plan:return report
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    logs=out/'logs';logs.mkdir()
    build=out/'build';build.mkdir()
    def save():
        tmp=out/'progress.tmp'
        tmp.write_text(dump(dict(report,receipt=digest(dump(report)))),encoding='utf8')
        tmp.replace(out/'receipt.json')
    save()
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('LEAN_','LAKE_'))}
    env.update(LEAN_PATH=os.pathsep.join(map(str,[build,*packages])),LEAN_SRC_PATH=str(build),
               LEAN_NUM_THREADS='1',PATH=str(bindir)+os.pathsep+env['PATH'])
    def invoke(tag,program,*args):
        start=time.monotonic()
        p=subprocess.run([str(program),*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         timeout=timeout,cwd=build,env=env)
        (logs/(tag+'.stdout')).write_bytes(p.stdout);(logs/(tag+'.stderr')).write_bytes(p.stderr)
        report['steps'].append(dict(tag=tag,cmd=[program.name,*args],exit=p.returncode,stdout=digest(p.stdout),
            stderr=digest(p.stderr),stderr_bytes=len(p.stderr),seconds=round(time.monotonic()-start,3)))
        save()
        text=p.stdout.decode('utf-8').replace('\r\n','\n')
        validate_stream(p.returncode,text,p.stderr.decode('utf-8','replace'))
        return text
    try:
        ver=invoke('version',exe,'--version').strip()
        require('version '+version+',' in ver and '\n' not in ver,'工具链版本不符 '+ver)
        report['distribution']=ver
        opts=['-j1','-DwarningAsError=true']
        mods=list(inputs)
        for i,m in enumerate(mods):
            f=file(m);obj=file(m,'.olean')
            (build/f).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/f,build/f)
            require(sha(build/f)==inputs[m]['sha'],'源码已变化')
            stdout=invoke('build-'+str(i+1),exe,*opts,'-o',obj.as_posix(),f.as_posix())
            require(not stdout.strip(),'编译时发生意外输出 '+stdout[-240:])
            report['objects'][m]=sha(build/obj)
        require(set(build.rglob('*.olean'))=={build/file(m,'.olean') for m in mods},'意外编译产物')
        audit='import '+module+'\n'+'\n'.join('#check '+n+'\n#print axioms '+n for n in theorem)+'\n'
        (build/'AtlasAudit.lean').write_text(audit,encoding='utf8')
        txt=invoke('statements',exe,*opts,'AtlasAudit.lean')
        rows=re.findall(r"'([^'\n]+)' (?:depends on axioms:\s*\[([^\]]*)\]|does not depend on any axioms)",txt)
        require([k for k,_ in rows]==theorem,'声明公理审计有缺失')
        report['axioms']={k:[a.strip() for a in t.split(',') if a.strip()] for k,t in rows}
        require(all(set(a)<=ALLOW for a in report['axioms'].values()),'非标准公理')
        shutil.copyfile(driver,build/'AtlasReplay.lean')
        require(sha(build/'AtlasReplay.lean')==lock[driver.name],'重放器摘要变化')
        text=invoke('replay',exe,*opts,'--run','AtlasReplay.lean',module,*mods)
        result=(parse436 if version=='4.36.0' else parse419)(text,mods,theorem)
        if version=='4.36.0':
            text=invoke('fresh',checker,'--fresh','--verbose',module)
            require('replaying '+module+' with --fresh' in text,'官方复验回执缺失')
        else:
            refs=result.pop('imports')
            report['imports']={n:sha(Path(path)) for n,path in refs}
        for m in mods:
            require(sha(root/file(m))==sha(build/file(m))==inputs[m]['sha'],'输入变化')
            require(sha(build/file(m,'.olean'))==report['objects'][m],'编译对象变化')
        report['statement_sha']=digest(txt)
        (out/'CLAIMS.md').write_text('# 目标声明和显式输入\n\n请对照原题、量词、外部输入与纸笔桥接步骤。内核通过只覆盖下列形式声明及其导入闭包。\n\n~~~text\n'+txt+'\n~~~\n',encoding='utf8')
        report.update(status='PASS',replay=result)
        save()
        return dict(status='PASS',path=str(out/'receipt.json'),**result)
    except BaseException as ex:
        report.update(status='FAILED',error=str(ex)[:1000]);save();raise
