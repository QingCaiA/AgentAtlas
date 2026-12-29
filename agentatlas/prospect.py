"""Prospective trials operate on an isolated local source snapshot and an as-of state."""
from datetime import datetime,timezone
from pathlib import Path
import json,shutil
from .adapter import hashfile
from .store import require,dump,digest
from .search import Index
from .agenda import Agenda
from .frontier import collect
from .scan import Snapshot


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def save(path,obj):
    with path.open('x',encoding='utf8',newline='\n') as f:
        f.write(obj if isinstance(obj,str) else dump(obj))
    return hashfile(path)


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def board_at(folder):
    index=load(folder/'input.json')
    for name in ('source.sqlite','state.json','pool.json'):
        require(hashfile(folder/name)==index['hashes'][name],'frozen input changed: '+name)
    return reconstruct(folder)


def reconstruct(folder):
    state=load(folder/'state.json')
    sha=state['import']['MA:library']['sha']
    require(hashfile(folder/'source.sqlite')==sha,'snapshot mismatch')
    frozen=Snapshot(folder/'source.sqlite',sha)
    ix=Index(frozen,state)
    ix.frontier=collect(frozen,ix)
    return Agenda(frozen,ix,ix.frontier)


def freeze(store,folder,rev=None,sha=None):
    folder=Path(folder)
    state=store.read(rev)
    source=state['import']['MA:library']['sha']
    require(not sha or source==sha,'请核对来源版本')
    folder.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(store.snapshot(source),folder/'source.sqlite')
    save(folder/'state.json',state)
    b=reconstruct(folder)
    save(folder/'pool.json',b.rows)
    meta=dict(time=now(),rev=b.rev,stamp=state['stamp'],studies=len(b.studies),candidates=len(b.rows),
              hashes={k:hashfile(folder/k) for k in ('state.json','source.sqlite','pool.json')})
    return dict(**meta,receipt=save(folder/'input.json',meta))


def engines():
    package=Path(__file__).resolve().parent
    return [package.parent/'atlas.py',*sorted(package.glob('*.py')),package/'protocol.md']


def sources():
    return {p.relative_to(Path(__file__).resolve().parents[1]).as_posix():hashfile(p) for p in engines()}


def register(folder):
    import sys
    from .ranking import MAXIMA,THRESHOLD
    b=board_at(folder)
    require(dump(b.rows)==(folder/'pool.json').read_text('utf8'),'候选清单与冻结源不符')
    files=sources()
    for name in files:
        dest=folder/'code'/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('xb') as f:
            f.write((Path(__file__).resolve().parents[1]/name).read_bytes())
        require(hashfile(dest)==files[name],'源码复制不一致')
    save(folder/'实验方案.md',Path(__file__).with_name('protocol.md').read_text('utf8'))
    register=dict(time=now(),python=sys.version,rev=b.rev,input=hashfile(folder/'input.json'),
                  code=files,protocol=hashfile(folder/'实验方案.md'),count=5,maxima=MAXIMA,similarity=THRESHOLD)
    return dict(registered=register['time'],pool=len(b.rows),receipt=save(folder/'registration.json',register))


def checked(folder):
    reg=load(folder/'registration.json')
    require(reg['input']==hashfile(folder/'input.json') and reg['protocol']==hashfile(folder/'实验方案.md'),
            '登记后输入或协议已改变')
    require(sources()==reg['code'],'代码版本变化，请使用实验目录的 code/atlas.py 验算')
    require(all(hashfile(folder/'code'/k)==h for k,h in reg['code'].items()),'归档代码已变更')
    b=board_at(folder)
    require(dump(b.rows)==(folder/'pool.json').read_text('utf8'),'候选不一致')
    return b


def rank_table(records):
    import csv,io
    from .ranking import MAXIMA
    stream=io.StringIO(newline='')
    w=csv.writer(stream,lineterminator='\n')
    w.writerow(['总序','入选','总分',*MAXIMA,'研究','问题编号','题目','原文','状态','原因'])
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
    for r in records:
        w.writerow(list(map(safe,[r['rank'],r['selection'],r['score'],*[r['parts'][k] for k in MAXIMA],
            r['study'],r['id'],r['question'],r['quote'],r['status'],' / '.join(r['blocked'])])))
    return '\ufeff'+stream.getvalue()


def assignment(b,x):
    from .agenda import render
    key=x['id']
    source=b.by_id[key]
    k=source['study']
    task=b.brief(key,'explore')
    title=b.studies[k]['title']
    # No score, relative rank, or other selections in an individual task.
    lines=['# 独立研究任务书 · '+title,
           '冻结问题 '+key+' · 来源 '+k+' · v'+str(b.rev),
           '## 固定目标',source['question'],'## 原文依据',source['quote'],
           '## 判定口径',
           '先写明原对象、定义、完整量词及待改变的一项。核对整份原文与最新后续。若发现目标已解决、前提矛盾或抽取出错，记录依据并停止，不换题。',
           source['method'],source['stop']]
    if source['source']=='lean':
        q=next(v for v in b.ix.frontier if v['id']==key)
        lines.extend(['## 形式问题',q['question'],q['why']])
        for e in q['evidence']:
            lines.extend([e['study']+' · '+e['file']+' L'+str(e['line']),'~~~lean\n'+e['signature']+'\n~~~'])
        lines.extend(['## 目标参数','~~~json\n'+json.dumps(q['targets'],ensure_ascii=False,indent=2)+'\n~~~'])
    lines.extend(['## 交付与停止',
        '直接证明或否定主目标为完整解决。未闭合时争取严格加强旧边界的子结论，标明仍缺的假设。将探索、有限证据、已证命题及证伪范围分开，保留复核记录。已有结果、题意无效及未通过核验均按实际情况报告。',
        '## 冻结时的资料',render(task).split('## 已登记结论与边界',1)[-1].strip(),
        '## 查阅说明','材料均为冻结时的本地线索。附属文稿的命中段落可能讨论其他对象。外部查新与后续库变化须另列来源及日期，禁止外发私有库与未授权材料。'])
    return '\n\n'.join(lines)+'\n'


def artifacts(b,registration):
    from .ranking import evaluate
    result=evaluate(b)
    result.update(rev=b.rev,snapshot=b.sha,registration=registration)
    selected=[r for r in result['ranking'] if r['selection']]
    yield 'ranking.json',dump(result)
    yield '排名.csv',rank_table(result['ranking'])
    lines=['# AgentAtlas · 前瞻研究组合',
           f"冻结 v{b.rev} 的 {result['total']} 张候选卡，{result['eligible']} 张通过资格筛选，最终入选 {len(selected)} 个方向。",
           '入选按分数和预先固定的去重规则确定。分数只表示本次规则的优先级。尚未启动研究或确认外部新颖性。',
           '[预注册方案](实验方案.md) · [全部排名](排名.csv) · [机器记录](ranking.json)']
    blank=[]
    for r in selected:
        key=r['id']
        safe=digest(key)[:12]
        name=f'任务书/{safe}.md'
        lines.extend([f"## {r['selection']}　{r['title']}",f"**{r['question']}**",
                      '原文摘录　'+r['quote'],
                      ' · '.join(k+' '+str(v) for k,v in r['parts'].items()),
                      f"总分 {r['score']}，原始次序 {r['rank']}，合格次序 {r['eligible_rank']}。[独立任务书]({name})"])
        blank.append(dict(id=key,study=r['study'],task=name,model=None,budget=None,start=None,end=None,
                          first_progress=None,baseline_check=None,result=None,proof=None,review=None,
                          formal=None,grade=None,cost=None))
        yield name,assignment(b,r)
    yield '五个方向.md','\n\n'.join(lines)+'\n'
    yield '评估空表.json',json.dumps(blank,ensure_ascii=False,indent=2)


def run(folder):
    b=checked(folder)
    reg=hashfile(folder/'registration.json')
    started=now()
    hashes={}
    for name,body in artifacts(b,reg):
        target=folder/name
        target.parent.mkdir(exist_ok=True)
        hashes[name]=save(target,body)
    require(sources()==load(folder/'registration.json')['code'],'运行中代码发生变化')
    result=dict(started=started,finished=now(),registration=reg,files=hashes)
    return dict(time=result['finished'],receipt=save(folder/'result.json',result),outputs=len(hashes))


def verify(folder):
    b=checked(folder)
    result=load(folder/'result.json')
    reg=hashfile(folder/'registration.json')
    require(reg==result['registration'],'登记摘要已变化')
    calculated={name:digest(body) for name,body in artifacts(b,reg)}
    require(calculated==result['files'],'重算结果不一致')
    require(all(hashfile(folder/k)==h for k,h in calculated.items()),'产物已改变')
    return dict(rev=b.rev,files=len(calculated),verified=True,receipt=hashfile(folder/'result.json'))
