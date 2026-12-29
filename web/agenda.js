'use strict';
async function researchDesk(id,op){
 const a=await api(op,{id,limit:5}),pack=op==='reviewpack';
 const save=button('保存本机 JSON',()=>{
   const link=el('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(a,null,2)],{type:'application/json'}));
   link.download=op+'-v'+a.rev+'-'+id.replace(/[^a-z0-9-]/ig,'_')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000)
 },'solid');
 const items=pack?a.claims.map(v=>line(el('h3',v.title),code(v.id),text(v.statement),box('适用范围',v.bounds),
     text(v.record),small(v.flags.join(' · ')),...v.missing.map(x=>box('待查',x,'warn')),
     detail('声明和原件定位',json(v.declarations),json(v.excerpts)))):
   [box('原题',a.original.title),...a.current.concat(a.parents).map(v=>line(button(v.id,()=>jump('study',v.id),'sub'),el('h3',v.title),text(v.summary),
     box('边界',v.limits),...v.corrections.map(t=>box('更正',t,'warn')),detail('验收记录',text(v.verification)))),
   ...a.candidates.map(v=>box('下一项检验',node(text(v.delta),small(v.check)))),
   ...a.review.map(v=>detail('需复核 · '+v.delta,text(v.reasons.join('。')),json(v.follow))),
   detail('相似失败路线 · 先核对范围',...a.risk.results.map(r=>line(code(r.id),text(r.statement),small(r.scope),small(r.restart)))),
   detail('反例、声明和外部依赖',json(a.cases),json(a.lean),json(a.references))];
 modal((pack?'送审证据表':'研究接手简报')+' · '+id,small(a.notice),row(save,code('v'+a.rev)),
  ...(pack?[small('完整本机包请在 AgentAtlas 目录运行'),code('python -B -X utf8 atlas.py review-pack --id '+id+' --rev '+a.rev+' --out review.zip')]:[]),...items)
}
async function rankPage(first){
 const go=toolbar('题号、问题编号或关键词',[['selected','五个方向'],['all','全部排序'],['eligible','通过资格筛选'],['excluded','需复核或排除']],async(q,mode)=>{
  const seq=++tick;progress('正在比较候选与研究前项…');
  const out=await api('rank',{q,mode,limit:200});
  if(seq!==tick)return;
  $('counter').textContent=out.filtered+' / '+out.total+' 项';
  return list(out.results,x=>x.id,x=>x.question,x=>x.title,x=>x.score+' 分',async x=>[
   row(tag(x.selection?'入选 '+x.selection:'总序 '+x.rank),code(x.study),tag(x.origin)),
   el('h2',x.question),text(x.quote),
   ...(x.assessment?[detail('前作、边界和后继核对',text(x.assessment.previous),text(x.assessment.bounds),text(x.assessment.check),
    ...x.assessment.follow.map(y=>line(button(y.id,()=>jump('study',y.id),'sub'),text(y.title),small(y.basis))))]:[]),
   box('评分 '+x.score+' / 100',node(...Object.entries(x.parts).map(([k,v])=>{
    const bar=el('progress');bar.max=out.maxima[k];bar.value=v;bar.setAttribute('aria-label',k);
    return line(row(text(k),bar,code(v+' / '+bar.max)))
   }))),
   box('筛选依据',x.blocked.join('。')||'符合筛选条件，在五个不重复的方向内。',x.selection?'good':'warn'),
   small(out.notice),row(button('查看候选',()=>jump('agenda',x.id)),button('生成任务书',()=>taskPanel(x.id),'solid'),button('相似失败路线',()=>jump('risk',x.question),'sub')),
   detail('输入信号和相似记录',json(x.features),text((x.nearest||'无')+' · '+x.overlap))],first)
 },first);return go()
}
function revisionPanels(data){
 return data.revisions.map(x=>box('核对修订 · '+x.id,node(text(x.summary),small(x.status),button('查看修订原件',()=>jump('study',x.id))),'warn'));
}
async function branchPanel(id){
 const a=await api('tree',{id});
 const links=ids=>row(...ids.map(k=>button(k,()=>jump('study',k),'sub')));
 const prev=select(latestLog.filter(v=>v.seq<rev).map(v=>[v.seq,'v'+v.seq]));
 const compare=button('查看此后变化',async()=>{
  const b=await api('evolution',{id,before:Number(prev.value)});
  modal('问题变化 · v'+b.before+' → v'+b.rev,small(b.notice),...b.updates.map(u=>line(code(u.id),text(u.question),small((u.prior||'新出现')+' → '+(u.current||'不可见')))),detail('登记关系变化',json(b.edges)))
 });
 modal('研究分支 · '+id,small(a.notice),...(prev.options.length?[row(prev,compare)]:[]),...a.branches.map(v=>
  line(row(code(v.id),tag('v'+v.revision)),el('h3',v.title),text(v.summary),box('适用边界',v.limits),
   ...revisionPanels(v),small('前项'),links(v.predecessors),small('后续'),links(v.successors),
   row(...v.questions.map(k=>button(k,()=>jump('agenda',k),'sub'))),
   detail('关系依据与登记状态',text(v.status),json(v.relations)))));
}
async function taskPanel(id){
 const roles=select([['explore','独立探索'],['proof','形式证明'],['counter','寻找反例'],['audit','独立复核'],['synthesis','综合研究']]);
 const advice=select([['no','隐藏路线建议'],['yes','附加路线建议']]);
 const panel=node();
 let version=0;
 async function render(){
  const n=++version;
  advice.disabled=roles.value==='audit';
  const a=await api('brief',{id,mode:roles.value,advice:!advice.disabled&&advice.value==='yes'});
  if(n!==version)return;
  const save=button('保存本机任务书',()=>{
   const link=el('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(a,null,2)],{type:'application/json'}));
   link.download='v'+a.rev+'-'+a.study+'-'+a.role+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  },'solid');
  panel.replaceChildren(el('h3',a.target),box('任务',a.task),text(a.given),box('边界',a.limits,'warn'),
   ...((a.methods||[]).map(m=>line(code(m.id),text(m.test)))),
   ...(a.backlinks?.length?[detail('历史文稿线索 · 核对对象与量词',...a.backlinks.map(v=>line(code(v.study+' · '+v.file+' L'+v.line),text(v.excerpt))))]:[]),
   text(a.stop),row(save,code('v'+a.rev)),detail('完整任务书与原件摘要',json(a)));
 }
 roles.onchange=advice.onchange=()=>wrap(render);
 modal('生成任务书',row(roles,advice),small('含本机资料，外发前需另行核对授权与范围。'),panel);
 await render()
}
async function agendaPage(first){
 const go=toolbar('研究编号、问题编号或关键词',[['all','全部方向'],['derived','摘要结构推导'],['open','原文边界'],['lean','证明结构'],['idea','已登记方向'],['check_successor','需核对后续'],['lessons','反例与失败经验'],['trial','试读论证风险']],async(q,mode)=>{
  const seq=++tick;
  const fail=['lessons','trial'].includes(mode);
  const args={limit:200};
  if(mode==='trial')args.trial=q;
  else if(/^(?:[RAFQI]-|G-|R\d+$|MA:)/i.test(q))args.id=q;
  else args.q=q;
  progress('正在检查边界和后续…');
  const data=await api(fail?'lessons':'agenda',fail?args:{...args,mode});
  if(seq!==tick)return;
  $('counter').textContent='显示 '+data.results.length+' / '+data.total;
  if(fail){
   await list(data.results,x=>x.id,x=>x.statement,x=>x.study,x=>x.kind,async x=>[
    row(tag(x.outcome),code(x.id)),el('h2',x.statement),box('证据与限制',x.witness,'warn'),json(x.scope),
    box('下一步',x.next_step),button('查看研究',()=>jump('study',x.study))],first);
   if(mode==='trial')$('right').prepend(box('只读风险提示',data.prompts.map(v=>v.test).join(' ')||'未命中规则，仍须核实原论证。','warn'));
   return;
  }
  return list(data.results,x=>x.id,x=>x.question,x=>x.study,x=>x.origin,async x=>{
   const hand=await api('handoff',{id:x.study});
   const parts=[row(tag(x.origin),code(x.study)),el('h2',x.question),...revisionPanels(hand.lineage),
    box('来源 · '+x.source,x.quote),text(hand.target.statement),box('适用边界',hand.target.scope,'warn')];
   if(x.status==='local_result')parts.push(box('已有审核记录',row(...x.claims.map(ref)),'good'));
   if(hand.lineage.successors.length)parts.push(box('先核对后续',node(...(x.coverage||[]).map(v=>line(small(v.test),text(v.basis))),row(...hand.lineage.successors.map(k=>button(k,()=>jump('study',k),'sub')))),'warn'));
   parts.push(row(button('生成任务书',()=>taskPanel(x.id),'solid'),button('相似失败路线',()=>jump('risk',x.question),'sub'),button('分支与后续',()=>branchPanel(x.study)),button('研究原件',()=>jump('study',x.study))),
    detail('展开建议与停止条件',text(x.method),text(x.stop)),detail('记录及其他来源',json(x)));
   if(writable())parts.push(button('登记失败经验',()=>editor([{kind:'opinion',key:'lesson-'+Date.now(),value:{
    category:'lesson',author:'local',target:x.study,source:'MA:'+x.study,failure:'',outcome:'证明缺口',note:'',scope:'',reason:'',next_step:''}}])));
   return parts
  },first);
 },first);
 return go()
}
async function routeRiskPage(first){
 const topic=input('','可选题号，如 A-DEMO');
 const go=toolbar('输入待查断言或证明思路',[['','全部研究'],['local','同题'],['across','其他题']],async(trial,mode)=>{
   if(!trial){
    tick++;$('counter').textContent='相似记录';
    $('left').replaceChildren(small('输入断言后，匹配的反例和失败记录会列在这里。'));
    const start=desk.make('div','risk-start',desk.glyph('shield'),el('h2','核对拟用的断言'),
     text('可以粘贴一句断言，或从「问题与接手」选一条候选，查看相似失败路线。'),
     row(button('输入断言',()=>$('tools').querySelector('input').focus(),'solid'),button('问题与接手',()=>jump('agenda'))));
    $('right').replaceChildren(start);return
   }
   if(mode&&!topic.value.trim())throw Error('请填写题号');
   const seq=++tick;progress('正在对照原文、边界和登记反例…');
   const a=await api('risk',{trial,id:topic.value.trim(),mode,limit:80});
   if(seq!==tick)return;
   $('counter').textContent=a.total+' 条相似记录';
   await list(a.results,v=>v.id,v=>v.statement,v=>v.study,v=>v.kind==='lead'?'线索':v.outcome,async v=>[
      small(a.notice),el('h2',v.statement),code(v.id),small('共同词组　'+v.matched.join(' · ')),
      box('适用范围',String(v.scope)),box('证据',v.evidence||'查看原文确认'),box('再次尝试的条件',v.restart,'warn'),text(v.action),
      small(v.source_sha||''),...(v.study?[button('打开研究',()=>jump('study',v.study))]:[])]);
   if(a.prompts.length)$('right').prepend(...a.prompts.map(x=>box(x.kind,x.test,'warn')))
 },first);
 $('tools').append(topic);return go()
}
async function useStatsPage(first){
 const go=toolbar('题号、工具、调用者或方法',[['','全部调用'],['body','已核证明项'],['cross','跨研究'],['blocked','自报受阻'],['manual','有本机事件']],async(q,mode)=>{
   const seq=++tick;progress('正在核对调用位置和证明项回执…');
   const a=await api('use-stats',{q,mode,limit:200});
   if(seq!==tick)return;
   const c=a.counts;
   $('counter').textContent=a.total+' 个工具 · '+c.proof_sites+' 处调用 · '+c.body_sites+' 处证明项回执';
   return list(a.results,x=>x.id,x=>x.tool,x=>x.sources.join(' · '),x=>x.body_sites+' 已核',async x=>[
     el('h2',x.tool),small(a.notice),
     box('证据',text('源码位置 '+x.proof_sites+'　证明项回执 '+x.body_sites+'　跨登记 '+x.cross_study+'　跨登记且有证明项回执 '+x.cross_body+'　题号不交 '+x.cross_topic)),
     box('本机记录',text('已记录检索 '+x.lookups+'　自报受阻 '+x.reported_blocked+'　自报消除前提 '+x.reported_discharged+'　自报贡献 '+x.reported_contributions)),
     ...x.sites.map(t=>line(row(code(t.caller),tag(t.body?'有证明项回执':'源码定位')),text(t.why),text(t.result),small(t.site.file+' L'+t.site.line),
       row(button(t.source,()=>jump('study',t.source),'sub'),button(t.target,()=>jump('study',t.target),'sub'),button('查看调用处',()=>source(t.target,t.site.sha,t.site.line),'sub')))),
     detail('记录与版本',json(x.events),json(a.warnings),small(a.snapshot),small('未计入其他快照的事件 '+a.ignored_events))])
 },first);return go()
}
