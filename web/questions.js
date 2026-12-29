'use strict';
const topics={repeat:'重复代价',witness:'共同见证',trade:'指标权衡',scope:'去除条件'};
const decisions={candidate:'待核问题',prior_alert:'已有线索',compatibility:'先查相容性',local_result:'已有本机结果'};
async function questionPage(first){
 const go=toolbar('输入研究编号或关键词，例如 A-DEMO、Matches',[['all','全部问题'],['candidate','待核问题'],['local_result','已有本机结果'],['prior_alert','已有线索'],['witness','共同见证'],['repeat','重复代价'],['trade','指标权衡']],async(q,mode)=>{
  const seq=++tick;
  progress('正在比对声明、量词与证明中重复使用的步骤…');
  const out=await api('questions',{q,mode,limit:200});
  if(seq!==tick)return;
  $('counter').textContent=out.total+' 个问题';
  return list(out.results,x=>x.id,x=>x.title,x=>topics[x.kind]+' · '+[...new Set(x.evidence.map(v=>v.study))].join(' / '),
   x=>decisions[x.status],async x=>{
    const a=[row(code(x.id),tag(topics[x.kind]),tag(decisions[x.status])),el('h2',x.title),text(x.question)];
    if(x.kind==='repeat'){
     const t=x.targets;
     a.push(box('从证明中提取的代价',node(code(t.formula),
       text('起始参数 '+t.base+'，当前 '+t.current+'，候选 '+t.target+'。'),
       el('pre',t.local_obligation||'请查原证明')),'good'),detail('调用位置与证明片段',el('pre',x.excerpt),json(x.ledger)));
    }else if(x.kind==='witness'){
     a.push(box('需要共同满足的条件',node(code(x.targets.witness_type),text('同一对象必须同时满足两侧要求。不得直接合并两个存在量词。'),
       detail('两侧的参数约束',bullets(x.targets.left_requirements),bullets(x.targets.right_requirements)))));
    }else a.push(box(x.status==='local_result'?'原研究目标':'待验证的目标',el('pre',x.targets.goal)));
    for(const r of x.reviews){
     const z=await api('claim',{id:r.claim});
     a.push(box('本机核对结果',node(text(z.claim.statement),row(tag(r.status),ref(r.claim))),r.status==='active'?'good':'warn'));
    }
    if(x.warning)a.push(box('已有线索',x.warning,'warn'));
    if(x.prior_alerts.length)a.push(row(small('近似历史目标'),...x.prior_alerts.map(id=>button(id,()=>jump('route',id),'sub'))));
    a.push(box('为什么值得检查',x.why),box('第一步',x.test),box('判断边界',x.stop,'warn'));
    a.push(el('h3','来源与声明'));
    for(const z of x.evidence)a.push(line(row(code(z.study),button(z.file+' · L'+z.line,()=>source(z.study,z.sha,z.line),'sub')),
         detail(z.name,el('pre',z.signature))));
    if(x.related_cases.length)a.push(detail('同项目反例需逐条核对 · '+x.related_cases.length,...x.related_cases.map(ref)));
    a.push(small(out.notice),exportFile('导出问题与证据',{version:out.rev,item:x},x.id));
    return a;
   },first);
 },first);
 return go();
}
