"""Version-bound, local research datasets. No chat index, model API or live source files."""
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import json, re
from . import adapter
from .agenda import REVISION, lessons
from .store import digest, dump, require

VERSION = "1.1"
NOTICE = "本机资料。登记关系不能代替证明。自动线索和题目待核，不用于推断首创、研究成功率或模型能力。"
PRIVATE = re.compile(r"(?i)(?:[a-z]:[\\/]|\\\\|/(?:home|users|mnt)/|codex://|https?://|[\w.+-]+@[\w.-]+|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}|sk-[a-z0-9_-]{12,}|gh[pousr]_[\w-]+|(?:password|authorization|secret|token|api.?key|密钥|口令|密码)\s*[=:： ]|原始对话|私人聊天|未脱敏|隐藏题|请勿外传|ESM[_-]?2)")
SKIPFILE = re.compile(r"(?i)原始对话|聊天|会话清单|私密|密钥|凭据|原始交互|提示词|隐藏题|secret|password|transcript|credentials|\.env|ESM[_-]?2")
RULES = [
 ("核验异常",r"漏报|误报了|错误放行|验收脚本有误|校验失效|核验异常|重放异常|原始图不一致|旧日志.*(?:无效|不能|失效)|名称冲突|校验未通过"),
 ("重复发现",r"重复发现|重复证明了|已有(?:相同|同一|完全相同)(?:结论|结果|证明)|已由.{1,36}(?:给出|证明|解决)|旧稿已(?:明确|经)?给出"),
 ("证明缺口",r"证明缺口|证明有误|推理缺口|缺少(?:共同|相容性|兼容性|关键|必要).{0,16}(?:见证|证明|前提|假设)|论证(?:无效|错误|不成立)|原(?:证明|推导|稿).{0,30}(?:漏掉|遗漏|忽略|误用|混淆|缺少|有误)|不能从.{1,28}推出"),
 ("方法受阻",r"方法受阻|(?:尝试|构造|路线|方案|方法|策略|论证|推广)(?:在.{1,25})?(?:失败(?!配额)|失效|受阻|行不通|未能|无法)|无法直接(?:推广|延拓|合并)|失败原因[是为：:]"),
 ("反驳线索",r"反例(?:为|是|说明|表明|否定|推翻)|构造了.{0,20}反例|被.{0,20}反例(?:否定|推翻|反驳)|命题被反驳|反驳了|给出.{0,16}反例")
]
PATTERNS = [(k,re.compile(p)) for k,p in RULES]
NO = re.compile("未(?:发现|找到|能|给出|构造|产生|得到|观察|出现|见|从|触发)|没有(?:出现|找到|发生|发现|构造|得到|给出|观察)|无反例|若发现|如发现|不代表|排查|避免|防止|检查是否|不得|不要|不等于|不构成|并非|不能据此|尚无|不再出现|没有反例|尚无定论|下节给出|不曾|不能以")
ROLES = {"summary":"结论或进展","limits":"适用边界","verification":"核验记录"}
INTENT = re.compile("待检验意见|不能解释为|(?:需|应|或|请|要求)给出.{0,22}反例|允许结果|若反例|如果反例|限时|或确证|若没有|失败不能|不能把.{0,22}失败|会漏报|(?:给出|给出了).{0,15}反例下界|失败原因\\s*\\||仅作示例")
LABELS = {"S":"有据支持","C":"与材料矛盾","U":"证据不足"}

def safe(value):
    return isinstance(value,str) and bool(value.strip()) and not PRIVATE.search(value)

def clean(s):
    return s.strip() if safe(s) else ""

def signals(content):
    """Extract an evidence-bearing sentence, never silently call it a refutation."""
    fence=False
    for no,raw in enumerate(content.splitlines(),1):
        if raw.strip().startswith(('~~~','\x60\x60\x60')):
            fence=not fence
            continue
        if fence or len(raw)>1800 or raw.lstrip().startswith(('#','>','%','<!--')) or not safe(raw):
            continue
        for part in re.split(r"(?<=[。！？])", raw):
            s=part.strip().strip('| ').strip()
            if not 10<=len(s)<=450:continue
            explicit=re.match(r"^【(研究收尾|核验异常|重复发现|证明缺口|方法受阻|反驳线索)】(.{5,})",s)
            if explicit:
                yield no,explicit[1],s
                continue
            if NO.search(s) or INTENT.search(s) or '?' in s or '？' in s:continue
            for label,pattern in PATTERNS:
                if pattern.search(s):
                    yield no,label,s
                    break

def anchor(study,rec,field):
    return dict(study=study,source_sha=rec['doc'],study_rev=rec['_rev'],field=field,
                field_sha=digest(rec[field]))

def row_id(prefix,*parts):
    return prefix+"-"+digest(dump(parts))[:20]

def active(ix,study):
    return ix.check.check("e:MA:"+study)["status"]=="active"

def history_rows(store,ix,valid):
    """One node per study. Preserve directions and kinds, including correction notices."""
    s=ix.s
    incoming=defaultdict(list)
    outgoing=defaultdict(list)
    with closing(adapter.library(store,s)) as db:
        paths={(k,p):v for k,p,v in db.execute("select study,path,digest from files")}
        for a,b,kind,doc in db.execute("select src,dst,kind,doc from edges order by src,dst,kind,doc"):
            if a==b or a not in valid or b not in valid:continue
            edge=json.loads(doc)
            reason=clean(edge.get("relation"))
            link=dict(parent=a,kind=kind,reason=reason,line=edge.get("line"),
                      source_sha=paths.get((b,edge.get("source"))),parent_rev=s['study'][a]['_rev'])
            incoming[b].append(link)
            outgoing[a].append(dict(study=b,kind=kind))
        cards={k:json.loads(doc) for k,doc in db.execute('select id,doc from studies') if k in valid}
    with closing(store.connect()) as db:
        first=dict(db.execute("select key,min(seq) from items where kind='study' and seq<=? group by key",(s['rev'],)))
    for k in sorted(valid,key=lambda v:(-first.get(v,0),v)):
        v=s["study"][k]
        flag=bool(REVISION.search(v['title']+' '+v['status']))
        before=[dict(study=p,summary=clean(s['study'][p]['summary']),limits=clean(s['study'][p]['limits']),
                     source_sha=s['study'][p]['doc']) for p in sorted({l['parent'] for l in incoming[k] if l['kind']!='调度'})]
        yield dict(id=k,study=k,title=clean(v['title']) or k,first_rev=first.get(k),study_rev=v['_rev'],
                   reported=clean(v.get('reported')),status=clean(v['status']),
                   kind="修订待核" if flag else "研究记录",summary=clean(v['summary']),
                   limits=clean(v['limits']),verification=clean(v['verification']),
                   parents=incoming[k],before=before,successors=outgoing[k],source_sha=v["doc"],
                   tags=[clean(t) for t in v.get('tags',[]) if safe(t)]),cards[k],paths

def collect_leads(store,ix,records,valid):
    s=ix.s
    # A concrete counterexample, an attested boundary, and a mention in prose are distinct.
    for v in lessons(ix):
        k=v['study']
        if k not in valid:continue
        op=s['opinion'].get(v['id'],{})
        ev=s['evidence'].get(v['id'],{})
        scope=v.get('scope')
        if isinstance(scope,dict):scope=" / ".join(clean(a) for a in scope.values())
        if not safe(v['statement']) or not safe(v['witness']):continue
        registered=v['outcome']=='已登记反例或边界'
        yield dict(id=v['id'],study=k,title=clean(s['claim'].get(v['id'],{}).get('note')) or v['outcome'],
                   kind='case' if registered else 'lesson',outcome=v['outcome'],statement=v['statement'],
                   witness=v['witness'],scope=clean(scope),next_step=clean(v.get('next_step')),
                   verification=clean(ev.get('verification')),source_sha=ev.get('anchor') if registered else op.get('report_sha') or s['evidence'][op['source']].get('anchor'),
                   line=ev.get('line') if registered else op.get('line'),origin="登记原件" if registered else "本机意见",
                   study_rev=s["study"][k]["_rev"])
    for key,op in s["opinion"].items():
        if op.get("category")!="attempt" or not safe(op.get("note")):continue
        if op.get("study") and (op["study"] not in valid or op.get("study_doc")!=s["study"][op["study"]]["doc"]):continue
        yield dict(id=key,study=op.get("study",""),title="未成题尝试",kind="lead",outcome=op.get("outcome","方法受阻"),
                   statement=op["note"],witness="",scope="单次归档线索，未作为成果登记",next_step="据原件判断失败对象。",
                   verification="",source_sha=op.get("report_sha"),line=op.get("line"),origin="单独选定的收尾文稿",study_rev=op["_rev"])
    if not records:return
    seen=set()
    with closing(adapter.library(store,s)) as db:
        for event,card,paths in records:
            k=event["study"]
            # Only allow the registration's explicit document list, never drafts, directory walks or dialogs.
            def documents():
                for path in dict.fromkeys(card.get("sources",[])):
                    name=adapter.name(path)
                    if SKIPFILE.search(name) or not name.lower().endswith((".md",".txt",".tex")):continue
                    h=paths.get((k,path))
                    if not h:continue
                    n=db.execute("select length(encoded) from blobs where digest=?",(h,)).fetchone()
                    if not n or n[0]>1_000_000:continue
                    body=ix.body[k] if h==event["source_sha"] else adapter.blob(db,h)
                    if len(body)<=1_000_000:yield 'file',h,body
                for field in ROLES:
                    yield field,event["source_sha"],event[field]
            for origin,sha,body in documents():
                for line,category,quote in signals(body):
                    tag=row_id("lead",k,category,quote)
                    if tag in seen:continue
                    seen.add(tag)
                    yield dict(id=tag,study=k,title=event["title"],kind="lead",outcome=category,statement=quote,
                               witness="",scope=event["limits"],verification="",next_step="核对原文和量词，不由这条线索判定数学真假。",
                               source_sha=sha,line=line if origin=="file" else None,origin=origin,
                               study_rev=event["study_rev"])

def task(study,kind,question,material,options,label,reason,sources):
    # Options and IDs are independent of option correctness; no reference IDs in test prompts.
    public=dict(type=kind,question=question,material=material,options=options)
    key=row_id('T',study,public)
    return dict(id=key,study=study,title=question,kind=kind,prompt=dict(id=key,**public),
                key=dict(id=key,label=label,reason=reason),sources=sources,quality="自动生成待核")

def generate(ix,history,failures):
    studies=ix.s['study']
    for event in history:
        k=event['study']
        if k not in studies or event["kind"]=="尝试线索":continue
        rec=studies[k]
        # Non-semantic extraction control, deliberately kept separate from mathematics.
        for field,label in ROLES.items():
            v=event[field]
            if not (8<=len(v)<=1200) or sum(v==event[f] for f in ROLES)>1:continue
            yield task(k,"field","这段话在原始登记中属于哪一个字段？",v,ROLES,field,
                       "登记字段为"+label+"。这是来源标签，不判定数学真伪。",[anchor(k,rec,field)])
        for old in event["before"]:
            p=old["study"]
            if not event["summary"] or not old["summary"]:continue
            if not (event["limits"] and old["limits"]) or event["limits"]==old["limits"]:continue
            if event["summary"]==old["summary"]:continue
            if any(len(v)>1300 for v in [event['summary'],old['summary'],event['limits'],old['limits']]):continue
            # Guess which scope goes with which result; ordering is independent for each pair.
            summaries=[old["summary"],event["summary"]]
            bounds=[old["limits"],event["limits"]]
            flip=int(digest(dump([k,p,summaries]))[:2],16)%2
            if flip:summaries.reverse()
            if int(digest(dump([p,k,bounds]))[:2],16)%2:bounds.reverse()
            label="A" if bounds[0]==(event["limits"] if flip else old["limits"]) else "B"
            refs=[anchor(i,studies[i],f) for i in [p,k] for f in ["summary","limits"]]
            yield task(k,"handoff","两份有承接关系的记录中，哪条边界与第一段摘要登记在同一版？",
                       {"第一段":summaries[0],"第二段":summaries[1]},dict(zip("AB",bounds)),label,
                       "按原始登记配对。未判定另一条边界在逻辑上是否也成立。",refs)
    for f in failures:
        if f["kind"]!="case" or not f["source_sha"] or not f['witness'] or not f['scope']:continue
        if f["witness"]==f["scope"]:continue
        opts=sorted([f["witness"],f["scope"]],key=lambda t:digest(f['id']+t))
        yield task(f["study"],"witness","哪一个选项是原记录的见证字段？另一项是适用范围。",
                   f["statement"],dict(zip("AB",opts)),"AB"[opts.index(f["witness"])],
                   "只比对登记的见证与范围。反例和边界条目可能否定的对象不同。",
                   [dict(study=f["study"],case=f["id"],source_sha=f["source_sha"],line=f["line"])])

def unique_tasks(rows):
    """Don't multiply credit for copied prompts. Withhold ambiguous answer keys."""
    groups=defaultdict(list)
    for t in rows:
        prompt={a:v for a,v in t['prompt'].items() if a!='id'}
        groups[row_id("T",prompt)].append(t)
    for key,batch in groups.items():
        if len({t["key"]["label"] for t in batch})!=1:continue
        item=batch[0]
        refs={dump(r):r for t in batch for r in t['sources']}
        yield dict(item,id=key,prompt=dict(item['prompt'],id=key),key=dict(item['key'],id=key),
                   same_prompt_studies=sorted({t["study"] for t in batch}),sources=list(refs.values()),
                   instances=len(batch))

def build(store,ix):
    s=ix.s
    valid={k for k in s["study"] if active(ix,k)}
    records=list(history_rows(store,ix,valid)) if s["import"].get("MA:library") else []
    history=[r[0] for r in records]
    failures=list(collect_leads(store,ix,records,valid))
    failures.sort(key=lambda v:(-v["study_rev"],v["kind"],v["id"]))
    for row in failures:
        if row["origin"]=="单独选定的收尾文稿":
            history.append(dict(id=row["id"],study=row["study"],title="未成题尝试",kind="尝试线索",
                              status="仅本机",summary=row["statement"],limits=row["scope"],verification="",
                              source_sha=row["source_sha"],line=row["line"],parents=[],successors=[],before=[],
                              study_rev=row["study_rev"],first_rev=row["study_rev"],tags=[]))
    tasks=list(generate(ix,history,failures))
    seed=store.home/"resources"/"examples.json"
    if seed.is_file():
        for v in json.loads(seed.read_text("utf-8")):
            if v["study"] not in valid or s["rev"]<v["min_rev"]:continue
            if s["study"][v["study"]]["doc"]!=v["pinned"]:continue
            if any(not active(ix,k) for k in v.get("requires",[])):continue
            tasks.append(v)
    return dict(history=history,failures=failures,tasks=list(unique_tasks(tasks)))

def stats(data):
    r={name:len(rows) for name,rows in data.items()}
    r['merged_prompts']=sum(t.get("instances",1)-1 for t in data['tasks'])
    for group in ["failures","tasks","history"]:
        r[group+"_by_kind"]=dict(sorted(Counter(v["kind"] for v in data[group]).items()))
    return r

def page(data,s,mode='history',key='',q='',limit=20,offset=0,status=''):
    require(mode in data and offset>=0,"请选择 history、failures 或 tasks，并使用非负偏移量")
    key=key.upper()
    rows=[x for x in data[mode] if (not key or key==x["study"].upper() or key in x["study"].upper().split("-")
              or x["id"].upper()==key or any(key==k.upper() or key in k.upper().split("-") for k in x.get("same_prompt_studies",[])))
          and (not status or x["kind"]==status or x.get("outcome")==status)
          and (not q or q.casefold() in dump(x).casefold())]
    return dict(rev=s['rev'],snapshot=s['import'].get('MA:library',{}).get('sha'),version=VERSION,
                counts=stats(data),total=len(rows),offset=offset,results=rows[offset:offset+limit],notice=NOTICE)
