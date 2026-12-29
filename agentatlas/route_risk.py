"""Find applicable past failures without using private conversations or changing question state."""
import re,math
from collections import Counter
from .research_flow import terms
from .store import require
from .agenda import caution,matches
STOP=set('已有 不同 明确 不能 是否 可以 反例 证明 一个 推出 一般 所有 已经 还是 对于 每个 存在 同时 成立 必要 条件 充分 问题 检验 研究 定理 确定 则有 构造'.split())
def tokens(s):
    return {x for x in terms(s) if x not in STOP and not (x.isascii() and len(x)==1)}

def search(data,key='',trial='',limit=6,offset=0,mode=''):
    require(isinstance(trial,str) and 0<len(trial.strip())<=16000,'请提供 1–16000 字符的路线或断言')
    require(mode in ('','local','across') and offset>=0,'请选 local 或 across，偏移非负')
    docs=data['failures']
    pattern=tokens(trial)
    items=[(d,tokens(d['statement'])) for d in docs]
    df=Counter(t for d,ts in items for t in ts)
    w={t:1+math.log((1+len(docs))/(1+c)) for t,c in df.items()}
    def mass(ts):return sum(w.get(t,1.0) for t in sorted(ts))
    out=[];seen=set()
    for d,ts in items:
        local=bool(key and matches(d['study'],key))
        if key and (mode=='local' and not local or mode=='across' and local):continue
        common=ts & pattern
        exact=d['statement'].strip()==trial.strip()
        if not exact and (len(common)<2 or mass(common)<6):continue
        score=mass(common)/max(1,math.sqrt(mass(ts)*mass(pattern)))
        if not exact and score<0.12:continue
        tag=(d['study'],d['statement'],d['kind'])
        if tag in seen:continue
        seen.add(tag)
        next_step=d.get('next_step') or '先对齐原前提。'
        if d['kind']=='lead':next_step='先读原文确认是否真的受阻，核对适用范围和已有后继。'
        out.append(dict(id=d['id'],study=d['study'],scope=d['scope'],kind=d['kind'],outcome=d['outcome'],
            evidence=d.get('witness',''),source_sha=d.get('source_sha'),line=d.get('line'),
            matched=sorted(common,key=lambda t:(-w[t],t))[:10],score=round(score,5),same_topic=local,
            statement=d['statement'],exact=exact,action=next_step,
            restart='写清新增假设、新引理或新构造怎样避开原障碍。只在同一断言与全部条件吻合时复用反例。'))
    out.sort(key=lambda item:(not item['exact'],-item['score']-.08*item['same_topic'],item['kind']=='lead',item['id']))
    return dict(total=len(out),offset=offset,results=out[offset:offset+limit],prompts=caution(trial),
         notice='按词组、罕见程度与题号提示。case 是已登记反例或边界，lesson 是本机记录，lead 仅是原文线索。相似度不判定反驳或停工。')
