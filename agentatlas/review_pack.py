"""Build a local review packet from registered snapshot blobs. No live paths or network."""
import json,re,zipfile,io
from contextlib import closing
from . import adapter
from .store import digest,dump,require
from .research_flow import entries
from .resources import SKIPFILE,PRIVATE

SECTIONS={
 'PROBLEM':'原题、假设与量词','CLAIMS':'主张与证据对应','PROOF':'证明段落与原文',
 'FORMALIZATION':'形式声明及显式前提','DEPENDENCIES':'前作和外部依赖',
 'COUNTEREXAMPLES':'反例和范围限制','VERIFICATION':'登记时的核验记录',
 'REPRODUCE':'复算入口','NOVELTY':'查新与重叠线索'}
RULES={
 'PROBLEM':r'原问|问题来源|量词|原题|问题陈述|定义[ 一二0-9]|假设',
 'PROOF':r'证明|推出|故有|推论|引理|定理|反证|由此',
 'DEPENDENCIES':r'外部|引用|假设|前提|依赖|arXiv|分类表|PublishedPeriods',
 'REPRODUCE':r'^\s*(?:[>$]\s*)?(?:python3?\s+(?:[^#\n]*\.py(?:\s|$)|-m\s+)|lake\s+(?:env|build|exe|lean|test)\b|leanchecker\s+[-\w]|lean\s+(?:-|.*\.lean\b)|node\s+.*\.[cm]?js\b|pwsh\s+.*\.ps1\b|\.\\[\w.-]+\.ps1\b)',
 'NOVELTY':r'查新|重叠|优先权|已知结果|先例|文献|首创|arXiv',
 'COUNTEREXAMPLES':r'反例|失效|不可推广|不能推出|仅限|未覆盖',
 'VERIFICATION':r'公理|重放|内核|编译|复核|复算'}
RUN=re.compile(r'回放|重放|公理|核验|验收|leanchecker|内核|复算|核对正式归档|归档校验|静态审查',re.I)

def inspect(db,board,k):
    v=board.studies[k]
    docs=[]
    citations={}
    extracts={x:[] for x in RULES}
    for p,h,c in db.execute("select path,digest,category from files where study=? order by digest,path",(k,)):
        filename=adapter.name(p)
        if SKIPFILE.search(filename) or PRIVATE.search(filename):continue
        docs.append(dict(file=filename,sha=h,category=c))
        if c!='document' or not filename.lower().endswith(('.md','.markdown','.txt','.tex')):continue
        lines=adapter.blob(db,h).splitlines()
        for i,line in enumerate(lines,1):
            # Inventory and replay logs list every symbol. They are not narrative citations.
            if filename.lower().endswith('.txt') or PRIVATE.search(line):continue
            for name in re.findall(r"\b[A-Z][\w']*(?:\.[\w']+)+",line):
                citations.setdefault(name,[]).append(dict(file=filename,line=i,sha=h))
        for field,pattern in RULES.items():
            if len(extracts[field])>=6:continue
            for i,line in enumerate(lines,1):
                if not re.search(pattern,line,re.I) or PRIVATE.search(line) or len(line)>800:continue
                if field=='PROOF' and len(line)<22:continue
                extracts[field].append(dict(file=filename,sha=h,line=i,text=line.strip()))
                if field!='REPRODUCE' or len(extracts[field])>=6:break
    raw=json.loads(db.execute('select doc from studies where id=?',(k,)).fetchone()[0])
    # Exact mentions outrank generic name matches. A citation is not a proof of correspondence.
    names=set(re.findall(r"\b[A-Z][\w']*(?:\.[\w']+)+",v['verification']+' '+v['summary']))
    decls=entries(db,k,12)
    docs_sha={t['sha'] for t in docs}
    for name,signature,p,line,h,code in db.execute("""select qualified,signature,d.path,d.line,f.digest,d.code_hash
          from decls d join files f using(study,path) where study=? order by qualified,path,line""",(k,)):
        if name not in citations and name not in names:continue
        if any(x['name']==name and x['code_hash']==code for x in decls):continue
        decls.append(dict(study=k,name=name,file=adapter.name(p),line=line,sha=h,signature=signature,code_hash=code))
    decls=[dict(x,citations=citations.get(x['name'],[])[:3],in_record=x['name'] in names)
           for x in decls if x['sha'] in docs_sha]
    decls.sort(key=lambda x:(not bool(x['citations']),not x['in_record'],-len(x['citations'])))
    decls=decls[:24]
    markers=[t for t,pattern in [('显式输入待查','外部|假设|条件性|以.+为前提'),('纸笔部分','纸笔|未形式化'),
                 ('有限复算','样例|有限|证书|枚举'),('有形式化记录','Lean|重放|公理')] if re.search(pattern,v['limits']+v['verification'])]
    missing=[]
    if not decls and not ('修订' in v['status'] and board.history[k]['predecessors']):
        missing.append('本条未定位到形式声明，须核对直接前作或纸笔范围')
    if not RUN.search(v['verification']):missing.append('未定位到核验说明')
    if not extracts['REPRODUCE']:missing.append('未提取到可移植复算命令')
    if not extracts['PROOF']:missing.append('未提取到证明段')
    return dict(id=k,title=v['title'],statement=v['summary'],bounds=v['limits'],record=v['verification'],
             source=v['doc'],status=v['status'],flags=markers,files=docs,excerpts=extracts,declarations=decls,
             references=raw.get('external_refs',[]),registered_claims=[s.get('name','') for s in raw.get('main_claims',[])],
             predecessors=board.history[k]['predecessors'],missing=missing)

def packet(board,key):
    require(key in board.studies and board.sha,'请用有来源的有效研究编号')
    h=board.history[key]
    scope=[key]+h['predecessors']
    with closing(adapter.library(board.ix_store,board.ix.s)) as db:
        cards=[inspect(db,board,k) for k in scope]
    for card in cards:
        card['evidence_ids']=[card['id']]
        card['linked_formal']=[]
    cards[0]['evidence_ids']=scope
    if '修订' in cards[0]['status'] and not cards[0]['declarations']:
        cards[0]['linked_formal']=[v['id'] for v in cards[1:] if v['declarations']]
        if cards[0]['linked_formal']:
            cards[0]['flags'].append('修订说明与前作证明分列，未自动继承验收')
        else:cards[0]['missing'].append('本条及直接前作均未定位到形式声明，须核对纸笔范围')
    out=dict(rev=board.rev,snapshot=board.sha,study=key,claims=cards,corrections=h['revisions'],
             cases=[v for v in board.failures if v['study'] in scope and v['outcome']=='已登记反例或边界'],
             notice='本地送审底稿，按登记主张组织。直接前作与声明只作定位，须人工核对每条量词、桥接步骤和形式化范围。未执行命令、未重建 Lean、未代替全文查新。原件节选不全须标记待查。')
    out['receipt']=digest(dump(out))
    return out

def sections(p):
    allsec={k:['# '+v,p['notice'],'研究 '+p['study']+' · v'+str(p['rev'])+' · '+p['receipt']] for k,v in SECTIONS.items()}
    for c in p['claims']:
        head='## '+c['id']+'　'+c['title']
        for part in allsec.values():part.append(head)
        allsec['PROBLEM'].extend([c['statement'],c['bounds']])
        allsec['CLAIMS'].extend([c['statement'],'**范围**　'+c['bounds'],'**证据记录**　'+'、'.join(c['evidence_ids']),
                       '**核对标记**　'+'、'.join(c['flags'] or ['待查']),'**缺件提示**　'+'。'.join(c['missing'] or ['仍须逐项确认实质覆盖']),
                       '原件摘要 '+c['source'],'登记的子主张　'+'、'.join(c['registered_claims'] or ['未分列'])])
        allsec['FORMALIZATION'].append(c['bounds'])
        for t in c['declarations']:
            allsec['FORMALIZATION'].append(t['name']+' · '+t['file']+' L'+str(t['line'])+' · '+t['sha']+'\n\n    '+t['signature'].replace('\n','\n    '))
            allsec['FORMALIZATION'].append('正文提及　'+'、'.join(x['file']+' L'+str(x['line']) for x in t['citations']) if t['citations'] else '来源　'+('登记说明点名' if t['in_record'] else '索引候选，待人工对照'))
        if c['linked_formal']:
            allsec['FORMALIZATION'].append('本条仅作修订。下列前作含形式声明，须核对修订是否改变原有前提或结论。'+'、'.join(c['linked_formal']))
        elif not c['declarations']:allsec['FORMALIZATION'].append('本记录没有可定位的声明，核对下列前作或纸笔范围。')
        allsec['DEPENDENCIES'].append('直接前作　'+'、'.join(c['predecessors'] or ['无有效记录']))
        allsec['DEPENDENCIES'].extend(str(x) for x in c['references'])
        allsec['COUNTEREXAMPLES'].append(c['bounds'])
        allsec['VERIFICATION'].append(c['record'] or '缺少登记验收说明')
        for k,items in c['excerpts'].items():
            for x in items:
                allsec[k].append(x['file']+' L'+str(x['line'])+' · '+x['sha']+'\n\n> '+x['text'])
            if not items:allsec[k].append('快照中未提取对应节选，须查看原件。')
    for x in p['cases']:allsec['COUNTEREXAMPLES'].append(x['id']+'　'+x['statement']+'\n\n'+str(x['scope']))
    for x in p['corrections']:allsec['CLAIMS'].append('优先核对后续更正 '+x['id']+'　'+x['summary'])
    return {k+'.md':'\n\n'.join(v)+'\n' for k,v in allsec.items()}

def export(p,store,path):
    """Include registered documents and located Lean source blobs only, never follow embedded paths."""
    files={k:v.encode() for k,v in sections(p).items()}
    files['evidence.json']=dump(p).encode()
    state=store.read(p['rev'])
    require(p['snapshot']==state['import']['MA:library']['sha'],'快照不符')
    with closing(adapter.library(store,state)) as db:
        import zlib
        for c in p['claims']:
            anchors={d['sha'] for d in c['declarations']}|{c['source']}
            for doc in c['files']:
                if doc['category']!='document' and doc['sha'] not in anchors:continue
                ext=doc['file'].rsplit('.',1)[-1].lower()
                if ext not in ('md','markdown','tex','txt','lean'):continue
                h=doc['sha']
                data=zlib.decompress(db.execute('select encoded from blobs where digest=?',(h,)).fetchone()[0])
                require(digest(data)==h,'原件摘要不符')
                files['sources/'+h+'.'+ext]=data
    files['README.md']=('仅供本机复核。先读 CLAIMS，再核对证据与更正。evidence.json 按记录列出文件名和摘要。'
        'sources 按摘要提供已登记文本及定位到的 Lean 文件，未覆盖完整依赖树。复算前请取完整原包并检查指令。'
        '请分开记录证据未附、数学错误、文字修订和复审结论。不得直接对外分发本包。').encode()
    files['SHA256SUMS.txt']=''.join(digest(data)+'  '+k+'\n' for k,data in sorted(files.items())).encode()
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(buf) as z:require(z.testzip() is None,'归档核对失败')
    with path.open('xb') as f:f.write(buf.getvalue())
    return dict(study=p['study'],receipt=p['receipt'],path=str(path),files=len(files),sha256=digest(buf.getvalue()))
