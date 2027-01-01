"""Evidence locations in one immutable source snapshot. Never open a path from a report."""
from collections import defaultdict
import ntpath
import re
from urllib.parse import unquote
from . import adapter
from .resources import PRIVATE, SKIPFILE
from .store import digest, dump

TEXT = {'.md', '.markdown', '.tex', '.txt', '.lean', '.csv'}
SCRIPTS = {'.py', '.ps1', '.js', '.cjs', '.mjs', '.sh', '.r', '.ipynb', '.cmd', '.bat'}
LINK = re.compile(r'\[([^\[\]\r\n]*)\]\(([^()\r\n]+)\)')
COMMAND = re.compile(r'''(?:^|\s)["']?([^\s"'<>|;]+\.(?:py|ps1|[cm]?js|lean|r|sh|csv|json|txt|toml|lock))["']?(?=\s|$)''',re.I)
ASSERTION = re.compile(r'^(?:#+\s*|[-*]\s+)?(?:\*\*)?(?:定理|引理|推论|命题|结论|证据范围|下界|上界|Theorem\b|Lemma\b)')
STATUS = {'included':'已附','omitted':'未附','unresolved':'未定位','ambiguous':'多处匹配','mismatch':'版本或位置不符'}

def canonical(p):
    return ntpath.normcase(ntpath.normpath(p))

def suffix(p):
    return ntpath.splitext(p)[1].lower()

def kind(p):
    ext = suffix(p)
    if ext in SCRIPTS: return 'script'
    if ext == '.lean': return 'lean'
    if ext in ('.csv','.tsv','.dat'): return 'data'
    if ext in ('.md','.markdown','.tex','.txt','.pdf'): return 'paper'
    if re.search(r'receipt|lock|manifest|回执|清单',p,re.I): return 'receipt'
    return 'attachment'

def summary(rows, commands):
    a=sum(x['status']=='included' for x in rows)
    b=sum(x['status']=='omitted' for x in rows)
    return dict(tracked=len(rows),included=a,omitted=b,unresolved=len(rows)-a-b,
                commands=commands,mode='review-only')

def evidence(tag, row, start=0, end=0, declaration='', note='', ref=''):
    return dict(kind=tag,file=row['file'],sha=row['sha'],line=start,end_line=end or start,
                declaration=declaration,note=note,ref=ref,status=row['status'])

class Trace:
    def __init__(self,db,k,raw,card,paths,paragraphs):
        self.db,self.k,self.raw,self.card=db,k,raw,card
        self.paths=paths
        self.text=paragraphs
        self.inventory=[]
        self.traces=[]
        self.selected={}
        self.labels=defaultdict(list)
        self.by_path=defaultdict(list)
        self.included={}
        self.used=set()
        self.files=defaultdict(list)
        for p in paths:
            self.files[canonical(p)].append(p)
        for p,line,name,full,sig,code in db.execute(
            """select path,line,name,qualified,signature,code_hash from decls
               where study=? and kind in ('theorem','lemma') order by path,line,qualified""",(k,)):
            if p not in paths: continue
            d=dict(study=k,name=full,file=adapter.name(p),line=line,sha=paths[p],
                   signature=sig,code_hash=code,citations=[],in_record=False)
            self.by_path[p].append(d)
            for label in {name,full}:
                self.labels[p,label].append(d)

    def track(self,p=None,*,file='',status='',reason='',parent=None,line=0,label='',tag='',target=0,decl=''):
        # p is always a key from the filtered snapshot file table, never a live file.
        h=self.paths[p] if p else ''
        name=adapter.name(p) if p else file
        ext=suffix(name)
        if not status:
            if not p:
                status,reason='unresolved','当前登记快照未定位，需查原项目'
            elif ext not in TEXT:
                status,reason='omitted','快照中有记录，此类附件不随审阅包分发'
            else:
                status='included'
        member='sources/'+h+ext if status=='included' else ''
        row=dict(file=name,sha=h,status=status,reason=reason,kind=tag or kind(name),
                 source_sha=self.paths[parent] if parent else '',source_file=adapter.name(parent) if parent else '',
                 line=line,label=label,member=member,target_line=target,declaration=decl)
        key=tuple(row.values())
        if key not in self.used:
            self.used.add(key)
            self.inventory.append(row)
        if member:self.included[p]=row
        return row

    def select(self,p,d,parent=None,line=0,declared=False):
        key=(d['sha'],d['line'],d['name'])
        pick=self.selected.setdefault(key,d)
        if declared:pick['in_record']=True
        if parent:
            at=dict(file=adapter.name(parent),line=line,sha=self.paths[parent])
            if at not in pick['citations']:pick['citations'].append(at)

    def load(self,p):
        if p not in self.text:self.text[p]=adapter.blob(self.db,self.paths[p]).splitlines()
        return self.text[p]

    def link(self,parent,i,label,href):
        path=unquote(href.split('#')[0].split('?')[0].strip().strip('<>'))
        if not path or ':' in path or ntpath.isabs(path) or any(ord(c)<32 for c in path):return
        file=adapter.name(path)
        if not suffix(file) or SKIPFILE.search(file) or PRIVATE.search(file):return
        label=label.strip().strip('`')
        if PRIVATE.search(label):label=''
        dest=canonical(ntpath.join(ntpath.dirname(parent),path))
        options=self.files.get(dest,[])
        loc=dict(parent=parent,line=i,label=label[:160])
        if len(options)!=1:
            if options:
                return self.track(file=file,status='ambiguous',reason='相对位置对应多个快照文件',**loc)
            return self.track(file=file,**loc)
        p=options[0]
        matches=self.labels.get((p,label),[])
        if len(matches)==1:
            d=matches[0]
            self.select(p,d,parent,i)
            return self.track(p,target=d['line'],decl=d['name'],reason='链接文字在目标文件唯一命中，待核对类型',**loc)
        if len(matches)>1:
            self.track(p,reason='仅附源文件，声明名称有歧义')
            return self.track(p,status='ambiguous',reason='同文件同名声明不唯一，未自动关联',**loc)
        return self.track(p,reason='链接定位到文件，未认定证明关系',**loc)

    def registered(self):
        refs={r.get('id'):r for r in self.raw.get('external_refs',[]) if isinstance(r,dict)}
        for pos,c in enumerate(self.raw.get('main_claims',[])):
            if not isinstance(c,dict):continue
            legacy='evidence' not in c
            evs=[]
            for a in ([c] if legacy else c.get('evidence',[])):
                src=a.get('source','')
                p=src if src in self.paths else None
                at=a.get('line',0)
                end=a.get('end_line',at)
                name=a.get('declaration','')
                ref=a.get('ref','')
                typ=a.get('kind','source')
                note,st='',''
                if not p:st,note='unresolved','该版本缺少已登记的证据文件'
                elif not legacy and (a.get('sha')!=self.paths[p] or a.get('anchor_state','located')!='located'):
                    st,note='mismatch','登记的证据摘要或锚点已变化'
                elif suffix(p) in TEXT and not (type(at)==type(end)==int and 1<=at<=end<=len(self.load(p))):
                    st,note='mismatch','证据行号不在当前文本内'
                elif typ=='external' and (not ref or ref not in refs):
                    st,note='unresolved','未找到对应的外部文献编号'
                elif typ=='lean':
                    matches=[d for d in self.by_path[p] if d['name']==name and d['line']==at
                             and d['code_hash']==a.get('code_hash')]
                    if len(matches)==1:self.select(p,matches[0],declared=True)
                    else:st,note='mismatch','声明名、位置或代码摘要不符'
                row=self.track(p,file='未定位来源',tag=typ,target=at if type(at)==int else 0,
                               label=c.get('name','')[:160],decl=name,status=st,reason=note or '登记锚点，数学对应待复核')
                citation=refs.get(ref,{})
                extra=' · '.join(citation[f] for f in ('title','version','locator') if citation.get(f))
                info='　'.join(filter(None,[note,a.get('note',''),extra]))
                item=evidence(typ,row,at if type(at)==int else 0,end if type(end)==int else 0,name,info,ref)
                if not legacy:item.update(expected_sha=a.get('sha',''),code_hash=a.get('code_hash',''))
                evs.append(item)
            self.traces.append(dict(id=c.get('id') or 'legacy-'+str(pos+1),origin='candidate' if legacy else 'registered',
                                    name=c.get('name',''),statement=c.get('statement','旧登记仅提供名称及出处'),
                                    scope=c.get('scope','须回读原文'),remaining=c.get('remaining',''),evidence=evs))

    def candidates(self):
        # Keep each original line with its own references. Never infer proof from co-occurrence.
        for p in sorted(self.paths):
            if suffix(p) not in ('.md','.markdown'):continue
            primary=self.paths[p]==self.card['source']
            for i,line in enumerate(self.load(p),1):
                found=[]
                for m in LINK.finditer(line):
                    row=self.link(p,i,*m.groups())
                    if row:found.append(row)
                if not primary or not line.strip():continue
                hidden=bool(PRIVATE.search(line))
                if hidden and not found:continue
                if not found and not ASSERTION.search(line):continue
                if not found and len(line.strip())<15:continue
                links=[v for v in found if v['declaration']]
                evs=[evidence('source',self.included[p],i,note='主文原句')]
                for r in found:
                    typ=r['kind'] if r['kind'] in ('lean','paper','receipt') else (
                        'finite' if r['kind'] in ('script','data') else 'source')
                    evs.append(evidence(typ,r,r['target_line'],declaration=r['declaration'],note=r['reason']))
                title='、'.join(dict.fromkeys(v['declaration'] for v in links)) or '主文第 '+str(i)+' 行'
                snippet='该行含外部链接或受限字段，摘要省略。请从已登记原件核对。' if hidden else line.strip()[:1400]+('…' if len(line.strip())>1400 else '')
                self.traces.append(dict(id='auto-'+digest(dump([self.k,self.paths[p],i]))[:20],
                    name=title[:140],statement=snippet,
                    scope='原文线索，量词和适用范围待核',remaining='',origin='candidate',evidence=evs))

    def dependencies(self):
        # Resolve unambiguous local imports only. A lexical import is not kernel evidence.
        modules=defaultdict(list)
        imports=defaultdict(list)
        for p in self.paths:
            if suffix(p)!='.lean':continue
            pieces=ntpath.normpath(p)[:-5].split('\\')
            for i in range(len(pieces)):
                modules['.'.join(pieces[i:])].append(p)
        if not self.db.execute("select 1 from sqlite_master where type='table' and name='imports'").fetchone():
            if any(suffix(p)=='.lean' for p in self.included):
                self.track(file='imports',tag='dependency',status='unresolved',reason='该快照未建立导入索引')
            return
        for p,m in self.db.execute('select path,module from imports where study=? order by path,module',(self.k,)):
            if p in self.paths and re.fullmatch(r"[\w'.]+",m):imports[p].append(m)
        todo=[p for p in self.included if suffix(p)=='.lean']
        seen=set()
        while todo:
            parent=todo.pop()
            if parent in seen:continue
            seen.add(parent)
            for m in imports[parent]:
                options=modules.get(m,[])
                if len(options)==1:
                    dep=options[0]
                    self.track(dep,parent=parent,tag='dependency',label=m,reason='词法导入，未核验编译')
                    if dep not in seen:todo.append(dep)
                elif options:
                    self.track(file=m,parent=parent,tag='dependency',label=m,status='ambiguous',reason='多个文件符合该模块名')
                else:
                    self.track(file=m,parent=parent,tag='dependency',label=m,status='unresolved',reason='外部模块或未登记依赖，需核对环境')

    def build(self):
        for p,h in self.paths.items():
            if suffix(p)!='.lean' or self.card['source']==h:
                self.track(p,reason='已登记材料')
        self.registered()
        self.candidates()
        commands=self.card['excerpts']['REPRODUCE']
        for cmd in commands:
            parent=next((p for p,h in self.paths.items() if h==cmd['sha'] and adapter.name(p)==cmd['file']),None)
            if not parent:continue
            for m in COMMAND.finditer(cmd['text']):
                self.link(parent,cmd['line'],'复算命令',m[1])
        # Only the fallback list is capped. Explicit anchors must never be truncated.
        for d in self.card['declarations']:
            key=(d['sha'],d['line'],d['name'])
            if key in self.selected:continue
            self.selected[key]=d
            for p,h in self.paths.items():
                if h==d['sha'] and adapter.name(p)==d['file'] and p not in self.included:
                    self.track(p,reason='索引补充，仅作定位')
        self.dependencies()
        if not self.traces:
            self.traces.append(dict(id='overview',name='登记摘要',statement=self.card['statement'],
                scope=self.card['bounds'],remaining='未找到逐项锚点，须核对原件',origin='candidate',evidence=[
                    evidence('source',r,note='登记主文') for p,r in self.included.items() if self.paths[p]==self.card['source']]))
        totals=summary(self.inventory,len(commands))
        self.card.update(trace=self.traces,inventory=self.inventory,completeness=totals,
                         declarations=list(self.selected.values()))
        if totals['omitted'] or totals['unresolved']:
            self.card['missing'].append(f"引用和材料中 {totals['omitted']} 项未附，{totals['unresolved']} 项待查，见附件清单")
