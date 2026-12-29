'use strict';
const proofModes=[
 ['all','全部研究'],['steps','有证明使用步骤'],['portable','可单独编译 · Std'],['proof','证明入口'],['review','复核引理'],['auto','新增 · 自动待核'],
 ['paper','纸笔推导'],['candidate','候选备忘'],['finite','有限复算'],
 ['audit','审查或修订'],['design','资料隔离'],['lean','查全部公开声明'],['linked','本题和演化邻项']
];
function proofEntry(e,primary){
 const header=row(code(e.lean),small(e.file+' · L'+e.line+'–'+e.end));
 const inspect=button('打开原件',()=>source(e.study,e.sha,e.line),'sub');
 const info=[header,box('显式参数和假设',el('pre',e.binders||'参阅完整类型及上文')),
  box('结论与剩余前提',el('pre',e.result)),
  row(inspect,button('看上文',()=>source(e.study,e.sha,Math.max(1,e.line-15)),'sub')),
  detail('展开完整类型与证明片段',el('pre',e.signature),el('pre',e.proof),
   small((e.excerpt_only?'证明片段已截短。':'')+'已核归档文件和声明摘要，未在此处执行 Lean。'),
   code(e.sha),code(e.code_hash))];
 if(e.risks.length)info.unshift(box('需另查证明依赖',e.risks.join('、'),'warn'));
 if(e.same_source?.length)info.push(detail('另有 '+e.same_source.length+' 项同文副本 · 不计为使用',small('限定名与声明正文摘要一致，仍须核对导入与定义。'),
   row(...e.same_source.map(s=>button(s,()=>jump('tools',s),'sub')))));
 if(e.purpose)info.unshift(text(e.purpose));
 return primary?line(...info):detail(e.lean,...info);
}
function proofCard(x,out){
 const body=[row(code(x.study),tag(x.label),small(x.group)),el('h2',x.title)];
 if(x.kind==='design'||x.kind==='stale'){
   body.push(box('处理边界',x.guard,'warn'),small('该项不计入可复用证明。'));return body;
 }
 if(x.title!==x.reported_title)body.push(small(x.reported_title));
 const jumps=row(button('来源研究',()=>jump('study',x.study),'sub'),button('复用与反例',()=>jump('methods',x.study),'sub'));
 body.push(jumps);
 if(x.portable)body.push(box('单文件入口 · 仅需 Std',node(code(x.portable.name),
   small('AtlasTools.lean 已在 Lean '+x.portable.lean+' 编译并通过独立重放。此验收只覆盖抽取的片段。')),'good'));
 if(x.kind==='auto'||x.kind==='lean')body.push(box('候选 · 待核对',
   '按原文及声明选取，尚未核对独立适用性。'+(x.origin==='snapshot'?'本次建库时已提取。':''),'warn'));
 if(!['auto','lean'].includes(x.kind)||!x.entry){
   body.push(box('输入与条件',x.inputs),box('做法与输出',x.output,['proof','review'].includes(x.kind)?'good':''));
 }
 body.push(box('不可直接外推的范围',x.guard,'warn'));
 if(x.steps?.length){
   body.push(el('h3','证明使用步骤 · '+x.steps.length),
     small('按实际调用的引理列出。同一研究的其他引理单独标明。'));
   for(const s of x.steps){
      const where=({tool:'这里的入口被调用',caller:'这里的入口调用了工具',study:'同一研究的其他引理'})[s.relation];
      body.push(detail(s.tool+' → '+s.caller+' · L'+s.site.line,
        row(tag(s.label),small(where)),text(s.source+' → '+s.target),proofStep(s),
        button('查看方法和边界',()=>jump('methods',s.method),'sub')));
   }
 }
 if(x.entry)body.push(proofEntry(x.entry,true));
 if(x.checked_entries?.length)body.push(el('h3','已核对的相关入口 · '+x.checked_entries.length),
     ...x.checked_entries.map(e=>proofEntry(e,false)));
 if(x.passage)body.push(box('原文定位 · 第 '+x.passage.line+' 行',node(text(x.passage.quote),
   button('打开文稿',()=>source(x.study,x.passage.sha,x.passage.line),'sub'))));
 if(x.additional_entries.length)body.push(el('h3','同一研究的其他入口 · 待核对'),
   ...x.additional_entries.map(e=>proofEntry(e,false)));
 if(x.kind!=='lean'&&x.entry&&!x.additional_entries.length)
   body.push(button('提取这一项的其他入口',()=>jump('tools',x.study),'sub'));
 if(x.methods.length)body.push(el('h3','已整理的方法卡'),row(...x.methods.map(m=>button(m,()=>jump('methods',m),'sub'))));
 if(x.cases.length)body.push(el('h3','已登记反例与边界'),...x.cases.map(methodCase));
 if(x.followups.length)body.push(detail('已登记的后续与修订 · '+x.followups.length,
   ...x.followups.map(t=>line(row(tag(t.revision?'待核修订':t.kind),button(t.study,()=>jump('tools',t.study),'sub')),
     text(t.title),small(t.status)))));
 body.push(detail('原登记的结论、边界与验收',small(x.reported_status),text(x.summary),box('当时的边界',x.scope,'warn'),
    text(x.verification),small('研究记录 v'+x.study_rev+' · 查询 v'+out.rev)),
   small(out.notice));
 return body;
}
async function proofToolsPage(first=''){
 const query=input(first,'研究编号或关键字，比如 A-DEMO、共同、修补');
 const mode=select(proofModes);
 const prev=button('上一页',()=>load(pos-25),'sub'),next=button('下一页',()=>load(pos+25),'sub');
 let pos=0;
 async function load(offset=0){
   const serial=++tick,q=query.value.trim();
   const args={limit:25,offset,mode:mode.value};
   if(/^(?:R\d+|[AF]-[A-Za-z0-9_.-]+)$/i.test(q))args.id=q;
   else args.q=q;
   if(mode.value==='linked'&&!args.id){
     progress('请先输入要核对的研究编号。');return;
   }
   progress('正在核对版本、原件与声明摘要…');
   const out=await api('tools',args);
   if(serial!==tick)return;
   pos=offset;prev.disabled=pos===0;next.disabled=pos+25>=out.total;
   const cov=out.coverage;
   const total=Object.values(cov).reduce((a,b)=>a+b,0);
   $('desc').textContent=mode.value==='lean'?'限定名与声明正文摘要去重。相同副本仍须核对上下文。':
    total+' 项研究　·　'+((cov.proof||0)+(cov.review||0))+' 个已核源码入口　·　'+(cov.auto||0)+' 项自动待核　·　'+(cov.design||0)+' 项隔离';
   if(out.warnings.length)$('desc').textContent+='　·　'+out.warnings.length+' 项需复核';
   $('counter').textContent='v'+out.rev+' · '+(out.total?(pos+1)+'–'+(pos+out.results.length):'0')+' / '+out.total;
   if(!out.total){
     focusKey=q;
     $('left').replaceChildren(small('本版没有匹配项。'));
     $('right').replaceChildren(text('可试用其他关键词或切换到「查全部公开声明」。'),small(out.notice));return;
   }
   if(mode.value==='lean')out.results.forEach((r,i)=>{r.rowId=r.study+' · '+String(pos+i+1)});
   return list(out.results,x=>x.rowId||x.study,x=>x.title,x=>x.kind==='lean'?x.entry?.file:x.group,x=>x.label,x=>{
     focusKey=q||x.study;
     return proofCard(x,out)
   },first);
 }
 query.type='search';query.onkeydown=e=>{if(e.key==='Enter')wrap(()=>load())};
 mode.onchange=()=>wrap(()=>load());
 $('tools').replaceChildren(query,mode,button('查找',()=>load(),'solid'),prev,next,
   button('查看新增',()=>{query.value='';mode.value='auto';return load()},'sub'));
 await load();
}
