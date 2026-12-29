'use strict';
const methodModes=[
 ['all','全部方法'],['steps','逐步查证明使用'],['proof','跨研究证明使用'],['internal','同项证明内使用'],['blocked','迁移受阻'],['interface','接口待核'],
 ['name','仅同名或副本'],['external','独立外部应用'],['revision','验收修订'],['progress','后续进展'],
 ['context','范围对照'],['reported','登记自述待核'],['leads','演化线索 · 待提炼']
];
function methodWarnings(info){
 const body=node();
 if(info.via_evolution.length)body.append(text('只由定理演化关联，未核对证明使用 · '+info.via_evolution.join('、')));
 for(const msg of info.conflicts)body.append(text(msg.study+' · '+msg.reason));
 for(const item of info.revisions)body.append(text('另有修订待核 · '+item.title));
 for(const a of info.alerts)body.append(line(code(a.study),text(a.why)));
 for(const c of info.cases)body.append(methodCase(c));
 body.append(row(...info.methods.map(k=>button(k,()=>jump('methods',k),'sub'))),small(info.notice));
 return box('组合前先核对范围、反例与修订',body,'warn');
}
function methodCase(c){
 const parts=[text(c.statement),box('见证',c.witness),box('适用范围',c.scope,'warn'),small(c.verification)];
 if(c.line&&c.sha)parts.push(button('查证据 · 第 '+c.line+' 行',()=>source(c.study,c.sha,c.line),'sub'));
 return detail(c.title+' · '+c.id,...parts);
}
function methodEvidence(item){
 const links=item.evidence.map(e=>line(button((e.lean||e.file)+' · L'+e.line,
    ()=>source(e.study,e.sha,e.line),'sub'),text(e.quote),code(e.sha)));
 return detail('核对原文与 Lean 入口 · '+links.length+' 处',small('登记状态 · '+item.reported_status),
    text(item.verification||'核对状态未注明'),small('研究记录 v'+item.study_rev+' · '+item.record_sha),...links);
}
function proofStep(s){
 const site=s.site,src=s.source_ref;
 return line(row(code(s.tool),small('用于'),code(s.caller)),
   box('代入条件',s.inputs),box('这一步得到',s.result,'good'),box('接下来怎么用',s.role),
   el('pre',site.quote),
   row(button('来源引理 · '+src.file+' L'+src.line,()=>source(src.study,src.sha,src.line),'sub'),
       button('目标定理 · L'+site.caller_line,()=>source(site.study,site.sha,site.caller_line),'sub'),
       button('调用行 · '+site.file+' L'+site.line,()=>source(site.study,site.sha,site.line),'solid')));
}
function stepPage(x){
 return [row(tag(x.label),code(x.source),small('→'),code(x.target)),el('h2',x.title),
    text(x.why),proofStep(x),row(button('查看方法和边界',()=>jump('methods',x.method),'sub'),
        button('查看目标工具',()=>jump('tools',x.target),'sub')),
    small('核对范围为来源声明、目标证明体与调用原文。同项步骤单列，不计入跨研究使用。')];
}
function methodCard(x,out){
 const curated=x.origin==='curated';
 const body=[row(tag(curated?'原件核对':'登记自述待核'),code(x.source),small(x.version)),el('h2',x.title),small(x.theorem)];
 const sections=row(button('查来源工具',()=>jump('tools',x.source),'sub'));
 const heading=label=>{
   const h=el('h3',label);
   sections.append(button(label,()=>h.scrollIntoView({block:'start'}),'sub'));
   return h;
 };
 body.push(sections);
 if(x.via_evolution.length){
   const links=x.via_evolution.map(e=>line(text(e.relation),button('查目标原文 · '+e.target,()=>source(e.target,e.sha,e.line||1),'sub')));
   body.push(box('由定理演化找到 · 尚未核对该目标是否使用此方法',node(...links),'warn'));
 }
 for(const msg of out.warnings.filter(a=>a.method===x.id||a.study===x.source))
    body.push(box('版本需复核',msg.reason,'warn'));
 for(const u of x.uses.filter(a=>a.kind==='revision'))
    body.push(box('验收修订 · '+u.target,node(text(u.why),methodEvidence(u)),'warn'));
 if(x.transfer){
    const t=x.transfer;
    body.push(box('核对目标 · '+t.target,node(
      text(t.exact_proof?'有目标证明使用记录。':t.matches.length?'有相关记录，尚须核对该目标的全部前提。':'没有已核对的迁移记录。下方全部前提待核。'),
      ...(t.missing.length?[bullets(t.missing)]:[]),small(t.notice)),t.exact_proof?'good':'warn'));
 }
 body.push(box('输入',x.inputs),text(x.quantifiers),box('使用条件',bullets(x.requires)),
    box('在这些条件下得到',x.output,curated?'good':''),box('适用边界',x.limits,'warn'),methodEvidence(x));
 const used=x.uses.map((u,i)=>({...u,hit:x.matched_uses.includes(i)})).filter(u=>u.kind!=='revision');
 if(used.length){
    body.push(heading('应用与对照 · '+used.length),small('全卡已核对 '+x.checked_targets.length+' 个目标，独立外部应用 '+x.external_targets.length+' 个。'));
    for(const u of used.sort((a,b)=>Number(b.hit)-Number(a.hit))){
      const content=node(row(tag(u.label),code(u.target)),text(u.why));
      if(u.steps?.length){
        content.append(small((u.kind==='reported'?'登记自述待核 · ':'')+u.steps.length+' 个使用步骤'));
        for(const s of u.steps)content.append(proofStep(s));
      }
      if(u.independence)content.append(box('独立性依据',u.independence));
      if(u.missing.length)content.append(box('缺少的条件或剩余问题',bullets(u.missing),'warn'));
      content.append(methodEvidence(u),button('查看目标研究',()=>jump('study',u.target),'sub'));
      body.push(u.hit?line(content):detail('另一个对照 · '+u.target,content));
    }
 }
 if(x.cases.length)body.push(heading('反例与边界 · '+x.cases.length),...x.cases.map(methodCase));
 const reports=out.conditional_checks;
 if(reports?.total)body.push(detail('同快照条件组合 · '+reports.total+' 项，最多列 8 项',
    small(reports.notice),...reports.results.map(r=>line(button(r.id,()=>jump('discover',r.id),'sub'),
    text(r.studies.join(' → ')),small(r.entry_match?'本页入口也命中，仍需核对':'仅研究编号命中'),bullets(r.assumptions)))));
 if(x.transfer)body.push(detail('展开两边的组合提醒',methodWarnings(out.preflight)));
 if(out.followups.length)body.push(detail('关联后续 · 仅作版本线索',...out.followups.map(s=>
    line(button(s.study,()=>jump('study',s.study),'sub'),text(s.title),small(s.status)))));
 body.push(el('h3','检验范围'),small(x.holdout.status==='untested'?'尚无独立留出检验。历史回看不能用于盲评。':
    '仅登记汇总，按 '+x.holdout.split+' 划分。通过 '+x.holdout.passed+' / '+x.holdout.tested+'，未独立核实。'),
    small(out.notice),row(button('来源研究',()=>jump('study',x.source)),button('查跨项目联系',()=>jump('discover',x.source),'sub')),
    detail('查看完整字段和版本摘要',json({rev:out.rev,snapshot:out.snapshot,catalog:out.catalog_sha,method:x})));
 return body;
}
async function methodsPage(first=''){
 const inputQ=input(first,'研究编号、方法编号或关键词，如 A-DEMO、修补');
 const target=input('','可选目标题，如 A-DEMO');
 const filter=select(methodModes);
 let pos=0;
 const prev=button('上一页',()=>load(pos-30)),next=button('下一页',()=>load(pos+30));
 async function load(offset=0){
    const serial=++tick,q=inputQ.value.trim(),mode=filter.value;
    target.disabled=mode==='leads';
    const args={mode,limit:30,offset};
    if(/^(?:R\d+|[AFM]-[\w.-]+)$/i.test(q))args.id=q;
    else args.q=q;
    if(!target.disabled&&target.value.trim())args.target=target.value.trim();
    progress('正在核对所选版本的证据…');
    const out=await api('methods',args);
    if(serial!==tick)return;
    pos=offset;
    prev.disabled=pos===0;next.disabled=pos+30>=out.total;
    $('counter').textContent='v'+out.rev+' · '+(out.total?(pos+1)+'–'+(pos+out.results.length):'0')+' / '+out.total;
    $('desc').textContent=(mode==='steps'?'共 '+out.total+' 步，覆盖 '+out.targets+' 项目标研究。跨研究 '+(out.counts.proof||0)+' 步，同项 '+(out.counts.internal||0)+' 步。':
       mode==='leads'?'仅有演化记录，需回到目标证明核实。':
       '本次匹配 '+(out.counts.proof||0)+' 条跨研究使用，'+(out.counts.internal||0)+' 条同项使用，'+(out.counts.external||0)+' 条独立外部应用。')
       +(out.match_mode==='declaration'?' 已按声明名精确筛选。':'')
       +(out.warnings.length?' 有 '+out.warnings.length+' 项证据需复查。':'');
    if(!out.results.length){
       focusKey=q;
       const message=mode==='external'?'所选版本没有匹配的独立外部应用记录。':'未找到匹配的方法记录。';
       $('left').replaceChildren(text(message));
       const parts=[small(out.notice)];
       if(mode!=='leads')parts.unshift(button('改查演化线索',()=>{filter.value='leads';return load()}));
       if(out.warnings.length)parts.push(box('方法证据需要复核',bullets(out.warnings.map(x=>x.study+' · '+x.reason)),'warn'));
       if(out.conditional_checks?.total)parts.push(detail('另有同快照条件组合 · '+out.conditional_checks.total+' 项',
         small(out.conditional_checks.notice),json(out.conditional_checks.results)));
       if(out.preflight.cases.length||out.preflight.revisions.length)parts.push(methodWarnings(out.preflight));
       $('right').replaceChildren(...parts);return;
    }
    if(mode==='steps'){
       out.results.forEach((x,i)=>x.seq=pos+i+1);
       return list(out.results,x=>x.seq,x=>x.tool,x=>x.caller+' · '+x.site.file+' L'+x.site.line,
          x=>x.kind==='internal'?'同项':'跨研究',x=>{focusKey=q;return stepPage(x)});
    }
    if(mode==='leads'){
       out.results.forEach((x,i)=>x.seq=pos+i+1);
       return list(out.results,x=>x.seq,x=>x.title,x=>x.source+' → '+x.target,()=> '待提炼',x=>{
          focusKey=q;
          const parts=[row(code(x.source),small('→'),code(x.target)),el('h2',x.title),text(x.relation),
             box('演化线索',x.status+'。需核对实际调用、假设和反例。','warn')];
          if(x.sha&&x.line)parts.push(button('从第 '+x.line+' 行查原文',()=>source(x.target,x.sha,x.line)));
          parts.push(row(button('来源研究',()=>jump('study',x.source)),button('目标研究',()=>jump('study',x.target))));
          return parts;
       });
    }
    return list(out.results,x=>x.id,x=>x.title,x=>x.source+' · '+x.version,
       x=>x.via_evolution.length?'待核线索':x.revisions.length?'有修订':x.origin==='reported'?'登记待核':x.checked_targets.length?'已用 '+x.checked_targets.length+' 项':'查条件',
       x=>methodCard(x,out),first);
 }
 inputQ.type='search';
 for(const field of [inputQ,target])field.onkeydown=e=>{if(e.key==='Enter')wrap(()=>load())};
 filter.onchange=()=>wrap(()=>load());
 $('tools').replaceChildren(inputQ,target,filter,button('查找',()=>load(),'solid'),prev,next,
   button('查使用步骤',()=>{filter.value='steps';return load()},'sub'),
   button('数学工具',()=>jump('tools',inputQ.value.trim()),'sub'));
 return load();
}
