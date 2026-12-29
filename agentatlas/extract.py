"""Extract conditional statements, never conclusions detached from their context."""
from bisect import bisect_right
import re
from .store import digest, require
from .logic import text

VERSION = 'clauses-2+blocks-1'
MATH = re.compile(r'\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([^\n]*?\\\)|'
                  r'(?<!\\)\$(?:\\.|[^$\n])+\$|[^\S\n]*\x60[^\x60\n]+\x60')
UNCERTAIN = re.compile(
    r'猜想|未(?:能|证|知|解|确|完成)|待证|待验|有待|能否|是否|可能|尚无|尚不|仍开放|问题是|'
    r'错误|不成立|谬误|误用|尝试|暂不|不能推出|不能保证|反例|证明思路|反设|假如|反证|'
    r'conjectur|unproved|open problem|counterexample|not true|might\b|we ask|suppose otherwise', re.I)
ANAPHOR = re.compile(r'上述|下列|如下|以下|下式|上式|相应|前述|该条件|原条件|此时|该类|这时|'
                      r'这里|表[一二三\d]|定理[一二三\d]|这两|后一|额外|这正是|其中|所需结论|同一不等式|'
                      r'它们|这种|所得图|底图|原问题|两端均|所给|反推|箭头|the following|as above', re.I)
SETUP = re.compile(r'^(?:设|记 |假定|假设|规定|约定|固定|给定|任取|取正|令 |考虑|本文只|原图|有限简单图|'
                   r'入选条件|基本条件|全文|所有指数|在本文|Let |Assume |Fix |Suppose )', re.I)
LABEL = re.compile(r'^(?:[-*+]\s+|\d+[.)、]\s*|>\s*)?'
                   r'(?:(?:定理|命题|引理|推论|结论|性质|Theorem|Lemma|Corollary)\s*[一二三四五六七八九十\d.]*'
                   r'(?:（[^）]+）)?\s*[.：:、]?\s*)?', re.I)
SEP = re.compile(r'(?i)(?:，?\s*(?:并且|而且|以及|且|与其同时)|\s+(?:and|AND)\s+|\s*(?:∧|\\land\b|&&)\s*)')
IFF = re.compile(r'(?i)(?:恰?当且仅当|在且仅在|(?:恰好|恰)?等价于|的充要条件(?:为|是)|\bif and only if\b|\biff\b|↔|⇔|<=>|\\iff\b)')
IMPLIES = re.compile(r'蕴含|推出|⇒|=>|⟹|\\(?:implies|Rightarrow)\b|\bimplies\b', re.I)
GUARD = re.compile(r'(?:如果|若(?!干)|只要(?!求)|假如|\bif\b\s+|\bprovided that\b\s+)', re.I)
THEN = re.compile(r'[，,]?\s*(?:(?<![规原正否法准守细])则|便有|就有|就能|\bthen\b)\s*', re.I)


def blocks(body):
    """Blank-line delimited Markdown, retaining line numbers and math displays."""
    lines = body.splitlines()
    heading = ''
    fence = ''
    start = None
    for i, raw in enumerate(lines+['']):
        t = raw.strip()
        if fence:
            if t.startswith(fence): fence = ''
            continue
        marker = t.startswith(('\x60\x60\x60', '~~~'))
        header = re.match(r'^#{1,6}\s+(.+)$', t)
        bullet = re.match(r'^([-*+] |\d+[.)、]\s*|\|)', t)
        if start is not None and (not t or marker or header or bullet or lines[start].startswith('|')):
            yield start+1, heading, '\n'.join(lines[start:i])
            start = None
        if marker: fence = t[:3]
        elif header: heading = header[1]
        elif t and start is None: start = i


def sentences(block):
    # Mask sentence punctuation inside mathematical spans, preserving positions.
    def mask_span(m):
        v=m[0]
        stop = v.startswith(('$$',r'\[')) and re.search(r'[。.]\s*(?:\\tag\{[^{}]+\}\s*)?(?:\$\$|\\\])$',v)
        return '@'*(len(v)-1)+('。' if stop else '@')
    mask = MATH.sub(mask_span, block)
    start = 0
    for m in re.finditer(r'[。？！!?]|(?<!\d)\.(?=\s|$)|\.(?!\d)(?=\s|$)|\Z', mask):
        pos, end = start, m.end()
        start = end
        if pos and block[pos:pos+2]=='**' and block[:pos].count('**')%2:
            pos+=2
        while pos < end and block[pos].isspace(): pos += 1
        while end > pos and block[end-1].isspace(): end -= 1
        if end > pos: yield pos, end, block[pos:end]


def unpack(raw):
    """Preserve math, including commas, conjunctions and negations."""
    spans = []
    def save(m):
        spans.append(m[0].strip())
        return '\ue000'+str(len(spans)-1)+'\ue001'
    t = MATH.sub(save, raw).strip().replace('**','')
    t = LABEL.sub('', t, count=1).strip()
    t = t.strip(' \n。.')
    def restore(v):
        return re.sub(r'\ue000(\d+)\ue001', lambda m:spans[int(m[1])],v.strip(' ,，:：\n\t'))
    return t, restore


def parse(raw):
    """A sufficient condition points forward. An iff uses the sufficient side first."""
    if '\ue000' in raw or '\ue001' in raw: return
    t, restore = unpack(raw)
    if not t or re.search(r'[?？!！]|https?://|(?:^|\s)python\b|蕴含式|等价关系|^这等价|^此等价',t) or UNCERTAIN.search(t): return
    if re.search(r'只有|仅当(?!且)|除非|\bonly if\b|\bunless\b', IFF.sub('',t), re.I): return
    # Remove a quantifier / ambient guard from the conclusion, keep it separately.
    guard = ''
    g = GUARD.search(t)
    iff = IFF.search(t)
    if iff and g and iff.start()<=g.start()<iff.end():g=None
    imp = IMPLIES.search(t)
    if (iff and (g or imp)) or len(GUARD.findall(IFF.sub('',t))) > 1: return
    rel = 'if'
    if iff:
        if len(IFF.findall(t)) != 1: return
        rel = 'iff'
        left,right = t[:iff.start()].rstrip(' ,，'), t[iff.end():]
        if iff[0] == '在且仅在':
            if not right.endswith('时'): return
            right = right[:-1]
        if left.startswith(('在','当','对','对于','给定','任意','For ','for ')) and '，' in left:
            guard, left = left.rsplit('，',1)
        if re.search('因[为此]|其中|所以|等价地|由此|不等价|不成立',left+right): return
        cond, result = right, left
    elif g:
        guard = t[:g.start()].strip(' ，,')
        if guard and not re.search(r'^(?:对|给定|在|任意|固定|设|对于|假设|当|这里|令|再|[Ff]or )|时$|下$',guard): return
        tail = t[g.end():]
        if imp or re.search(r'否则|反之|然而|事实上|但是|但若',tail): return
        found = THEN.search(tail)
        if found:
            cond, result = tail[:found.start()],tail[found.end():]
            if THEN.search(result): return
        else:
            parts = re.split(r'，|,\s+',tail)
            if len(parts)!=2 or re.match(r'^(?:且|并|and )',parts[1]): return
            cond, result = parts
            rel = 'comma'
    elif imp:
        if len(IMPLIES.findall(t))!=1 or re.search(r'不可|不能|无法|并不|不|未|难以|不一定|not\b',t[:imp.start()]): return
        cond,result = t[:imp.start()],t[imp.end():]
        if imp[0]=='推出' and not re.match(r'^(?:\ue000|[A-Za-z]\b)',cond): return
    else:
        return
    cond, result = cond.strip(' ，,'),result.strip(' ，,')
    if not cond or not result or len(guard)>180 or re.search(r'[；;]|^\||^\]|^\)',t): return
    if re.search(r'^(?:记|称|取 |考虑|考察|检查|设 |令 |假设|假定|需要|要证|按|只需|见|参见|可用 |直接用|使用 |运行|点击)',result): return
    if re.search(r'上[述面]|这就|的证明|下列|例如|定理指出|由此|证明了|错误地|知道|要证明|并非|不等价|非等价',guard+cond+result): return
    if re.search(r'(?:[，,、]|并且|且|则|=|≤|≥|\\le|\\ge|为|如下|有|成立当|至少|至多|不超过|不低于|大于|小于|满足)$',result): return
    if re.match('^(?:就称|称为|就叫|记为|下称|称|记作|暂停|可以转而)',result):return
    if re.search(r'定理|命题|引理|如下|因此|所以|因为|矛盾|不妨|记作|称为|直接得到|后文|本轮|原文',cond+result) and rel=='comma': return
    disjunction = re.search(r'或|∨|\\lor\b|\bor\b',cond,re.I)
    # Never silently change the binding of a quantifier or split alternatives.
    compound = disjunction or re.search(r'∀|∃|每一|存在|任意|每个|所有|[（(][^）)]*(?:且|\band\b|∧)|\b(?:all|any|every|there exists)\b',restore(cond),re.I)
    parts = [cond] if compound else SEP.split(cond)
    if any(not p.strip() for p in parts): return
    premises = [restore(p) for p in parts]
    out = restore(result)
    if not out or not all(premises): return
    flags = ['上下文依赖'] if ANAPHOR.search(t) else []
    if rel=='comma': flags.append('省略则字')
    if disjunction: flags.append('保留析取')
    if re.search(r'因而|所以|从而|故|于是|因为|，而|，并(?!且)|，再|原问题|如下|矛盾|不妨|得到的|的情形|'
                 r'证明|推出|组合得|说明|切开后|配对求和|提取|前者|后者|设有|就取|取无穷|根据|由.+定义',t):
        flags.append('可能为证明片段')
    if re.search(r'\]\(|\bLemma\b',t) or re.match(r'^不满足$|^为|^成立$',cond):flags.append('检查指代')
    if re.search(r'违反|禁去|每步|将其|把它|标记$|展开得|按此|记为|称为|暂停|转而|余图|化简|选取',result):
        flags.append('定义或证明操作')
    if re.search('这样的|同一份|两项|这几|同一个集合|旧的|框架|原有|时为|一经',t) and '上下文依赖' not in flags:
        flags.append('上下文依赖')
    if re.search(r'^[^。]{0,24}(?:就|便)?[是为]?[上下一两三]?式$',result):flags.append('检查指代')
    if re.search(r'\\lor\b|∨',restore(cond)) and not disjunction:flags.append('保留析取')
    if re.search(r'(?:\ue000\d+\ue001|[A-Za-z])\s*的?充要条件',result):flags.append('复合关系')
    cues=list(dict.fromkeys(re.findall(r'任意|所有|每个|存在|唯一|至少|至多|∀|∃|\\forall|\\exists|\b(?:all|every|some|exists|unique)\b',raw,re.I)))
    return dict(relation='iff' if rel=='iff' else 'if', rule=rel, guard=restore(guard),quantifier_cues=cues,
                premises=premises, conclusion=out, flags=flags)


BLOCK_LABEL = re.compile(
    r'^(?:\*\*(?P<label>(?:主定理|定理|命题|引理|推论|主要结果|主要结论|结论|Theorem|Proposition|Lemma)'
    r'(?!的|证明|依赖|来源|边界)[^*。\n]{0,40}[。.:：]?)\*\*|'
    r'(?P<extra>(?:还|另|也|并)有(?:一条|一个)?[^，。\n]{0,8}结论。))\s*', re.I)
LIST_ROW = re.compile(r'^(?:\d+[.、)]\s*|[-+*]\s+|\|)')
EXPLICIT_SETUP = re.compile(r'^(?:设|固定|假定|假设|给定|取整数|记 |令 |允许|要求|规定|约定|Let |Fix |Assume )',re.I)


def statement(lines,ln,heading,para,study,sha,file,revision,context):
    """Keep a labelled result and any immediately attached list as one unit."""
    marker=BLOCK_LABEL.match(para)
    if not marker or UNCERTAIN.search(marker[0]) or len(para)>4000:return
    end=ln-1+len(para.splitlines())
    # Do not consume items from another paragraph or infer anything from a heading alone.
    if re.search(r'满足|如下|下表|下列|以下|(?:条件|等价|成立|分别是|有)[:：。]?$|[：:]$',para):
        j=end
        while j<len(lines) and not lines[j].strip():j+=1
        while j<len(lines) and LIST_ROW.match(lines[j].strip()) and j-ln<70:
            end=j+1
            j=end
            while j<len(lines) and not lines[j].strip():j+=1
        if j<len(lines) and LIST_ROW.match(lines[j].strip()):return
    quote='\n'.join(lines[ln-1:end])
    body=quote[marker.end():].strip()
    if (not body or len(body)>5000 or len(quote.splitlines())>100 or UNCERTAIN.search(body)
            or re.search(r'[?？]|待复核|暂缓|未能|未解',body)):return
    if not re.search(r'\$|\\\(|\\\[|[=≤≥∃∀]|(?:存在|成立|均有|必有|恰好)',body):return
    setup=[]
    start=0
    for _,b,t in sentences(body):
        if not EXPLICIT_SETUP.match(t) or '则' in t or re.search(r'那么|必有|满足以下',t) or b>=len(body):
            break
        setup.append(t)
        start=b
    result=body[start:].strip()
    if not result or re.search(r'(?:如下|以下|满足|则|为|均有|令|设|见下表|得到|给出|下列|成立于|有[:：])$',result):return
    guard=''
    # The scope is copied, never normalised away. Protect commas in formulae.
    if result.startswith(('在','对于','给定','普通','即使','For ')):
        masked=MATH.sub(lambda m:'@'*len(m[0]),result)
        lead=re.match(r'(?:在[^，。\n]{1,100}(?:上|下|中|内|时)|[^，。\n]{1,80}规则下|即使只要求[^，。\n]+|对于[^，。\n]+|For [^,\n]+)[，,]',masked)
        if lead:
            guard=result[:lead.end()-1].strip()
            result=result[lead.end():].strip()
    if not result:return
    cues=list(dict.fromkeys(re.findall(r'任意|所有|每个|存在|唯一|至少|至多|∀|∃|\\forall|\\exists',body)))
    flags=['整段候选，须核对完整设定']
    if not setup and not guard:flags.append('前提未单独拆出')
    if LIST_ROW.search(result) or '\n1.' in result or '\n|' in result:flags.append('保留列表')
    return dict(id='N-'+digest(f'block-1|{study}|{sha}|{ln}|{quote}')[:18],source='prose',
                study=study,sha=sha,file=file,version=revision,line=ln,end_line=end,column=1,
                quote=quote,section=heading,previous='',context=context[-4:],status='candidate',
                relation='statement',rule='label',label=(marker['label'] or marker['extra']),
                guard=guard,premises=setup,conclusion=result,quantifier_cues=cues,flags=flags)


def extract(body, study='', sha=None, file='', revision=None):
    require(text(body) and len(body)<=3_000_000,'请输入不超过 300 万字符的正文')
    sha = sha or digest(body)
    lines=body.splitlines()
    context = []
    section = None
    for ln, heading, para in blocks(body):
        if heading != section:
            context = [r for r in context if r['line']<25][:3]
            section = heading
        if len(para)>12000 or para.lstrip().startswith('|'): continue
        if re.search('路线建议|猜想|未决|未解决|待证|反例|错误|开放问题|失败|待核|研究计划|[Cc]onjectur',heading): continue
        whole=statement(lines,ln,heading,para,study,sha,file,revision,context)
        if whole:yield whole
        prev = ''
        starts = [0]+[i.end() for i in re.finditer('\n',para)]
        for start,end,raw in sentences(para):
            line = ln+bisect_right(starts,start)-1
            end_line = ln+bisect_right(starts,end-1)-1
            column = start-starts[line-ln]+1
            item = parse(raw)
            if item and end_line-line<150:
                flags = item['flags']
                if re.search(r'证明|推导|[Pp]roof',heading) and '可能为证明片段' not in flags:
                    flags.append('可能为证明片段')
                if raw.count('$')%2 or raw.count(r'\[')!=raw.count(r'\]') or raw.count(r'\(')!=raw.count(r'\)'):
                    flags.append('公式未闭合')
                if prev and UNCERTAIN.search(prev): flags.append('上文含保留意见')
                if re.search(r'(?:未完成|建议|仅供|试探|待验|草案)',heading):flags.append('章节待核验')
                if line>ln and not prev: flags.append('跨段检查')
                yield dict(**item, id='N-'+digest(f'clauses-2|{study}|{sha}|{line}|{column}|{raw}')[:18],
                           source='prose',study=study,sha=sha,file=file,version=revision,line=line,
                           end_line=end_line,column=column,quote=raw,section=heading,
                           previous=prev,context=context[-4:],status='candidate')
            prev=raw
        if (SETUP.search(para.lstrip('* ')) or '下列结论同时成立' in para) and len(para)<=1600 and not UNCERTAIN.search(para):
            context.append(dict(line=ln,quote=para))


def draft(item, record):
    """Only prepare an editable local transaction. No write, approval or capability."""
    require(item.get('study') and item['source']=='prose','试读文本不能直接登记')
    k = item['id']
    scope = {'原库边界':record['limits'] or '未标注，须复核',
             '原文条件':' ∧ '.join(item['premises']) or '整段保留，需核对原文全局前提'}
    if item['guard']: scope['限定语']=item['guard']
    return [
        dict(kind='cite',key='E-'+k,value=dict(study=item['study'],sha=item['sha'],
             line=item['line'],limit=item['end_line']-item['line']+1)),
        dict(kind='claim',key=k,value=dict(category='extracted',study=item['study'],
             statement=item['quote'],scope=scope,support=[['e:E-'+k]],
             extraction={a:item[a] for a in ('id','premises','conclusion','guard','flags','relation','column','version')},
             note='原文候选。核对全局量词、适用域、定义及核验记录后再单独审核。'))]
