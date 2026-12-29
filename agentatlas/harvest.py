"""Publish only to the local ignored cache. Read and write transactions stay separate."""
from pathlib import Path
from contextlib import closing
from collections import Counter
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from tempfile import NamedTemporaryFile
import json, os
from . import adapter,resources
from .store import require, dump, digest
from .sync import preview, sync, DEFAULT
from .service import Service

INFO="""# 科研资源 · 本机工作副本

本包可能含未发表的成果。未经筛选、去重、授权及独立核对，请勿对外分发。
history.jsonl 每个研究编号一行，含已登记前项、调度关系、版本边界和核验说明。first_rev 是首次接收序号，不能代替实际研究时间。尝试、修订和新定理分开理解。
failures.jsonl 中 case 来自反例或边界登记，lesson 为本机结构化意见，lead 为待核线索。原文提及反例不证明该反例成立。source_sha 与 line 或字段名用于核对来源。
tasks.jsonl 是输入。每行按 question 处理给定 material，选择 options 的一个键。不要提供其他文件给受测者。作答每行写一个 JSON 对象，包含 id 和 label。用 python score.py predictions.jsonl 按任务分别评分。key.jsonl 是答案，sources.jsonl 是题目来源和质量标记。
field 考察登记字段归属，handoff 配对两版摘要与边界，witness 区分见证和范围。自动标签仅说明出处，不判定数学真假。材料与选项可能相似或暴露题号，不能视为未见题；请按题族、共享证明与时间分隔，再单独盲审。不会调用被测模型。
本机查历史请指定 query resources --rev 版本。任何来源被停用后以最新动态视图为准。不要把此前导出的旧副本当成当前接收结果。
"""

def archive(ix,data):
    rows=data["tasks"]
    keys=sorted(rows,key=lambda r:digest("order1"+r["id"]))
    def provenance(t):
        ids=sorted({s["study"] for s in t["sources"]}|{t["study"]})
        return dict(id=t['id'],study=t['study'],quality=t['quality'],sources=t['sources'],instances=t['instances'],
                    studies=ids,study_docs={k:ix.s["study"][k]["doc"] for k in ids},
                    latest_study_or_seed_rev=max([t.get("min_rev",0)]+[ix.s["study"][k]["_rev"] for k in ids]))
    def lines(values):return "".join(dump(x)+"\n" for x in values).encode()
    files={"history.jsonl":lines(data['history']),"failures.jsonl":lines(data['failures']),
           "tasks.jsonl":lines(t["prompt"] for t in keys),
           "key.jsonl":lines(dict(t["key"],type=t["kind"],labels=list(t["prompt"]["options"])) for t in keys),
           "sources.jsonl":lines(provenance(t) for t in keys),
           "score.py":Path(__file__).with_name('resource_score.py').read_bytes(),"README.md":INFO.encode()}
    s=ix.s
    meta=dict(rev=s['rev'],snapshot=s['import'].get('MA:library',{}).get('sha'),counts=resources.stats(data),
              sha256={k:digest(v) for k,v in files.items()},schema=resources.VERSION,notice=resources.NOTICE)
    files['manifest.json']=(dump(meta)+"\n").encode()
    return files,meta

def publish(store,ix,data):
    folder=store.home/"resources"
    folder.mkdir(exist_ok=True)
    files,meta=archive(ix,data)
    target=folder/"current.zip"
    with NamedTemporaryFile(dir=folder,suffix='.tmp',delete=False) as tmp:
        part=Path(tmp.name)
    try:
        with ZipFile(part,"w") as z:
            for path,b in files.items():z.writestr(ZipInfo(path),b,compress_type=ZIP_DEFLATED)
        with ZipFile(part) as z:
            require(z.testzip() is None and all(z.read(k)==v for k,v in files.items()),"科研资源包复核失败")
        sha=adapter.hashfile(part)
        # Lock just the final version check and rename. Other writers can't publish an older view.
        with closing(store.connect()) as db:
            db.execute('begin immediate')
            require(ix.s["rev"]==db.execute("select coalesce(max(seq),0) from events").fetchone()[0],"本地版本已变化，等待重试")
            require(not (folder/"paused").exists(),"科研资源已暂停")
            changed=not target.exists() or adapter.hashfile(target)!=sha
            if changed:os.replace(part,target)
            db.commit()
        return dict(state="ready",rev=meta['rev'],snapshot=meta["snapshot"],counts=meta["counts"],updated=changed,sha256=sha)
    finally:part.unlink(missing_ok=True)

def refresh(store):
    api=Service(store)
    ix=api.get()
    return publish(store,ix,resources.build(store,ix))

def after_write(store,res):
    """Do not turn a successful main transaction into a failure when only rendering failed."""
    folder=store.home/"resources"
    if (folder/"current.zip").is_file() and not (folder/"paused").exists():
        try:res['resources']=refresh(store)
        except Exception as e:res['resources']=dict(state='retry',error=type(e).__name__,note='写入已生效，运行 harvest 可重新生成资源。')
    return res

def run(store,expected=None,source=DEFAULT,only=None):
    folder=store.home/"resources"
    if (folder/"paused").exists():return dict(state="paused")
    result={}
    if expected:
        require(not only or expected in only,"待收清单里必须包含预期编号")
        plan=preview(store,source,expected)
        # Only queued new records may extend the default collection. Never apply replacements.
        extra=sorted(set(plan['added'])-set(only or [expected]))
        if not plan["current"] or plan['review_required'] or extra or (not plan['identical'] and not plan['added']):
            return dict(state="review",plan=plan,unexpected=extra)
        if not plan['identical']:
            result=sync(store,source,True,False,expected,plan["rev"],plan["incoming"],rebuild=False)
    api=Service(store)
    ix=api.get()
    if expected:
        require(ix.s["import"]["MA:library"]["sha"]==plan['incoming'],"接收单与预览快照不符")
        require(expected in ix.s['study'] and resources.active(ix,expected),'目标缺失或已停用')
    data=resources.build(store,ix)
    report=publish(store,ix,data)
    if expected:
        ids=sorted(set(only or [expected]))
        receipts={}
        for k in ids:
            require(k in ix.s['study'] and resources.active(ix,k),"预期编号不存在或来源已停用")
            intake=api.call('intake',id=k,rev=ix.s['rev'])
            require(intake['target']['id']==k and intake['snapshot']==plan['incoming'] and
                    intake['receipt']==digest(dump({a:b for a,b in intake.items() if a!='receipt'})),'接收单不完整')
            subset={mode:[r for r in group if r['study']==k or k in r.get('same_prompt_studies',[])] for mode,group in data.items()}
            require(any(r['id']==k for r in subset['history']),'缺少演化记录')
            receipts[k]=dict(intake=intake['receipt'],counts=resources.stats(subset))
        report.update(receipts=receipts,changes=result.get('changes',0))
    return report

def capture(store,file,study=None,dry=False):
    """Only consume one selected, local, shareable research note, never a directory or transcript."""
    require(not (store.home/"resources"/"paused").exists(),"已暂停")
    p=Path(file)
    require(p.is_absolute() and not str(p).startswith(('\\\\','//')),"请选本机文稿")
    p=p.resolve(strict=True)
    require('outputs' in [a.lower() for a in p.parts] and p.is_file() and p.suffix.lower() in {'.md','.txt','.tex'}
            and not str(p).startswith(('\\\\','//')) and not resources.SKIPFILE.search(p.name) and p.stat().st_size<=1_000_000,"仅接收本机 outputs 的一份可索引数学文本")
    state=store.read()
    if study:
        require(study in state["study"] and resources.active(Service(store).get(state['rev']),study),"研究不存在或已停用")
    data=p.read_bytes()
    doc=digest(data)
    rows={}
    for line,label,quote in resources.signals(data.decode("utf-8-sig")):
        key=resources.row_id("attempt",study,doc,line,quote)
        value=dict(category="attempt",author="local-rules",target=study or key,study=study or "",
                   study_doc=state["study"][study]["doc"] if study else None,note=quote,outcome=label,report_sha=doc,line=line)
        if key in state['opinion']:
            require({k:v for k,v in state['opinion'][key].items() if k!="_rev"}==value,"同编号不同内容，待复查")
        rows[key]=dict(kind="opinion",key=key,value=value)
    if dry:return dict(state="preview",hits=len(rows),ids=sorted(rows))
    if not rows:return dict(state="no_signal",hits=0)
    from .logic import apply
    res=apply(store,list(rows.values()),"local-harvest","单份已选收尾文稿，只记线索",state["rev"])
    return after_write(store,dict(state="captured",hits=len(rows),**res))
