'use strict';
function reviewCommand(study,version){
 const home=storeProfile==='demo'?' --home .local/demo':storeProfile==='default'?'':' --home "替换为当前库目录"';
 return 'python -B -X utf8 atlas.py'+home+' review-pack --id '+study+' --rev '+version+' --out review.zip'
}
async function researchDesk(id,op){
 const seq=tick,version=rev;
 const a=await api(op,{id,limit:5}),pack=op==='reviewpack';
 if(seq!==tick||version!==rev)return;
 const save=button('保存本机 JSON',()=>{
   const link=el('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(a,null,2)],{type:'application/json'}));
   link.download=op+'-v'+a.rev+'-'+id.replace(/[^a-z0-9-]/ig,'_')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000)
 },'solid');
 if(pack&&a.completeness)return reviewDesk(a,save);
 const items=pack?a.claims.map(v=>line(el('h3',v.title),code(v.id),text(v.statement),box('适用范围',v.bounds),
     text(v.record),small(v.flags.join(' · ')),...v.missing.map(x=>box('待查',x,'warn')),
     detail('声明和原件定位',json(v.declarations),json(v.excerpts)))):
   [box('原题',a.original.title),...a.current.concat(a.parents).map(v=>line(button(v.id,()=>jump('study',v.id),'sub'),el('h3',v.title),text(v.summary),
     box('边界',v.limits),...v.corrections.map(t=>box('更正',t,'warn')),detail('验收记录',text(v.verification)))),
   ...a.candidates.map(v=>box('下一项检验',node(text(v.delta),small(v.check)))),
   ...(a.archived||[]).map(v=>detail(v.freshness.label+' · '+v.delta,text(v.reasons.join('。')))),
   ...a.review.map(v=>detail('需复核 · '+v.delta,text(v.reasons.join('。')),json(v.follow))),
   detail('相似失败路线 · 先核对范围',...a.risk.results.map(r=>line(code(r.id),text(r.statement),small(r.scope),small(r.restart)))),
   detail('反例、声明和外部依赖',json(a.cases),json(a.lean),json(a.references))];
 modal((pack?'送审证据表':'研究接手简报')+' · '+id,small(a.notice),row(save,code('v'+a.rev)),
  ...(pack?[small('在 AgentAtlas 目录导出本机送审底稿'),code(reviewCommand(id,a.rev))]:[]),...items)
}

// Keep readers inside the selected revision. Opening a source never replaces the review dialog.
function reviewDesk(packet,save){
 const {claims,rev:version,study}=packet;
 const statusNames={included:'已随包附上',omitted:'未附',unresolved:'未定位',ambiguous:'匹配不唯一',mismatch:'版本或位置不符'};
 const kinds={lean:'Lean 声明',paper:'纸笔论证',finite:'有限检查',external:'外部引用',receipt:'核验回执',
    source:'原文',script:'脚本',data:'数据',document:'文稿',input:'输入',lock:'环境锁',attachment:'附件',dependency:'依赖'};
 const status=s=>el('span',statusNames[s]||'待核','tag '+(s==='included'?'good':s==='mismatch'?'conflict':'pending'));
 const fmt=v=>typeof v==='string'?v:JSON.stringify(v);
 const positive=n=>Number.isSafeInteger(n)&&n>0;
 const loc=(file,start,end)=>file+(positive(start)?' · L'+start+(end>start?'–'+end:''):'');
 const count=c=>['材料与引用 '+c.tracked,'已附 '+c.included,'未附 '+c.omitted,'待核 '+c.unresolved,'命令 '+c.commands].join('　');
 const choice=select(claims.map((v,i)=>[String(i),(i?'前作':'本项')+' · '+v.id+'　'+v.title]));
 choice.setAttribute('aria-label','查看本项或直接前作');
 const instructions=detail('导出与核对命令',small(packet.notice),row(save,code('v'+version)),
   small('在 AgentAtlas 目录用新文件名导出审阅底稿。完整复算请另查原项目。'),
   code(reviewCommand(study,version)),
   small('核对包内材料和清单，不运行附件'),code('python -B -X utf8 atlas.py review-check review.zip'),
   small('来源快照'),code(packet.snapshot),small('底稿摘要'),code(packet.receipt));
 const summary=row(code('v'+version),small('本机审阅底稿 · 附件覆盖与证明有效性分开核对'),instructions);
 const view=node(),info=node(),region=desk.make('div','review-desk',summary,
    ...(packet.corrections?.length?[detail('先核对后续更正 · '+packet.corrections.length,json(packet.corrections))]:[]),
    row(tag('整包'),small(count(packet.completeness))),choice,info,view);
 const last=claims.map(()=>0);
 let index=0;
 function sourceView(v,file,sha,start,end,prefix=''){
  if(!/^[a-f0-9]{64}$/i.test(sha||'')||!(/\.(?:lean|md|markdown|txt|tex|csv)$/i.test(file||'')))return null;
  const first=positive(start)?start:1;
  const fold=detail(prefix+loc(file,start,end));
  fold.className='review-source';
  const body=node();
  fold.append(body);
  async function read(pos){
   body.replaceChildren(small('正在读取 v'+version+' 的原件…'));
   try{
    const data=await api('source',{id:v.id,sha,line:pos,limit:30,rev:version});
    if(data.sha!==sha)throw Error('原件摘要与所选记录不符');
    const lines=el('pre');
    data.lines.forEach((s,i)=>{
     const n=data.line+i;
     const cell=el('span',String(n).padStart(4)+'  '+s+'\n');
     if(positive(start)&&n>=first&&n<=Math.max(first,end||first))cell.className='review-hit';
     lines.append(cell)
    });
    const page=row(small('v'+version+' · 共 '+data.total+' 行'));
    if(pos>1)page.append(button('前一段',()=>read(Math.max(1,pos-30))));
    if(pos+data.lines.length<=data.total)page.append(button('后一段',()=>read(pos+30)));
    body.replaceChildren(page,lines,code(sha))
   }catch(e){
    body.replaceChildren(small('原件暂时无法读取。'+e.message),button('重试',()=>read(pos)))
   }
  }
  fold.ontoggle=()=>{if(fold.open&&!body.hasChildNodes())read(Math.max(first-3,1))};
  return fold
 }
 function evidence(v,e,origin){
  const kind=origin==='candidate'&&{lean:'Lean 线索',paper:'文稿线索',finite:'计算线索'}[e.kind];
  const entry=line(row(tag(kind||kinds[e.kind]||'证据'),status(e.status)));
  if(e.declaration)entry.append(code(e.declaration));
  if(e.note)entry.append(text(e.note));
  if(e.ref)entry.append(small('引文标识　'+fmt(e.ref)));
  const link=['included','omitted'].includes(e.status)&&sourceView(v,e.file,e.sha,e.line,e.end_line);
  if(link)entry.append(link);
  else if(e.file)entry.append(small(loc(e.file,e.line,e.end_line)));
  return entry
 }
 function trace(v){
  const items=v.trace||[];
  if(!items.length)return box('尚未拆分子主张','可先查看登记摘要、声明索引和附件清单。');
  const side=el('div',null,'review-choices'),body=el('div',null,'review-proof');
  side.setAttribute('role','group');side.setAttribute('aria-label','选择主张或候选');
  body.setAttribute('aria-live','polite');
  function show(i){
   last[Number(choice.value)]=i;
   for(const [j,b] of Array.from(side.children).entries())b.setAttribute('aria-pressed',i===j);
   const c=items[i],ev=c.evidence||[];
   body.replaceChildren(row(tag(c.origin==='registered'?'登记主张':'候选 · 待核'),code(c.id)),el('h3',c.name||c.id));
   if(c.statement&&c.statement!==c.name)body.append(text(c.statement));
   if(c.scope)body.append(box('适用范围',fmt(c.scope)));
   if(c.remaining)body.append(box('仍需核对',fmt(c.remaining),'warn'));
   if(!ev.length)body.append(small('未定位到对应证据。'));
   for(const e of ev)body.append(evidence(v,e,c.origin))
  }
  items.forEach((c,i)=>{
   const b=button('',()=>show(i)),location=c.evidence?.find(e=>e.kind==='source'&&positive(e.line));
   const label=location&&c.name==='主文第 '+location.line+' 行'?c.statement:c.name;
   b.append(el('span',label||c.statement||c.id),el('small',(c.origin==='registered'?'已登记':'待核候选')+(location?' · L'+location.line:'')+' · '+(c.evidence||[]).length+' 项'));
   side.append(b)
  });
  show(last[Number(choice.value)]);
  const left=node();
  if(items.length>6){
   const q=input('','搜索主张、声明或文件');
   const terms=items.map(c=>[c.name,c.statement,c.id,...(c.evidence||[]).map(e=>[e.file,e.declaration].join(' '))].join(' ').toLowerCase());
   q.oninput=()=>{
    const term=q.value.trim().toLowerCase();
    const current=last[Number(choice.value)];
    const options=Array.from(side.children);
    options.forEach((b,i)=>{b.hidden=!terms[i].includes(term)});
    const found=options.findIndex(b=>!b.hidden);
    if(found<0)body.replaceChildren(small('没有符合条件的主张或候选。'));
    else show(!term||options[current].hidden?found:current);
    side.scrollTop=0
   };
   left.append(q)
  }
  left.append(side);
  return node(small('展开文件名查看快照原文。候选仅用于定位，仍需核对假设和证明范围。'),
    desk.make('div','review-grid',left,body))
 }
 function inventory(v){
  const files=v.inventory||[],query=input('','文件名、声明、文件摘要或来源');
  const filter=select([['all','全部材料'],['missing','未附或待核'],['script','脚本'],['included','已附']]);
  filter.setAttribute('aria-label','筛选附件');
  const body=node(),counter=small('');
  counter.setAttribute('aria-live','polite');
  let offset=0;
  const prev=button('上一页',()=>render(offset-12)),next=button('下一页',()=>render(offset+12));
  function render(pos=0){
   const q=query.value.trim().toLowerCase(),mode=filter.value;
   const hits=files.filter(f=>(mode==='all'||(mode==='missing'?f.status!=='included':mode==='script'?f.kind==='script':f.status==='included'))&&
    [f.file,f.sha,f.source_file,f.member,f.reason,f.declaration,f.label].join(' ').toLowerCase().includes(q));
   offset=Math.max(pos,0);prev.disabled=!offset;next.disabled=offset+12>=hits.length;
   counter.textContent=hits.length?(offset+1)+'–'+Math.min(offset+12,hits.length)+' / '+hits.length+' 项':'没有符合条件的材料';
   body.replaceChildren();
   for(const f of hits.slice(offset,offset+12)){
    const entry=line(row(status(f.status),el('strong',f.file||'未注明文件'),small(({lean:'Lean 源码',paper:'文稿'})[f.kind]||kinds[f.kind]||'材料')));
    if(f.declaration)entry.append(code(f.declaration));
    else if(f.label&&f.label!==f.file)entry.append(small(f.label));
    if(f.reason)entry.append(text(f.reason));
    if(f.source_file){
     const src=sourceView(v,f.source_file,f.source_sha,f.line,f.line,'引用处　');
     entry.append(src||small('引用处　'+loc(f.source_file,f.line)))
    }
    const target=['included','omitted'].includes(f.status)&&sourceView(v,f.file,f.sha,f.target_line,f.target_line,'目标　');
    if(target)entry.append(target);
    if(f.sha||f.member)entry.append(detail('文件摘要与包内位置',...(f.sha?[code(f.sha)]:[]),...(f.member?[small(f.member)]:[])));
    body.append(entry)
   }
  }
  filter.onchange=query.oninput=()=>render();
  render();
  return node(small('按文件和引用位置列出，同一文件可出现多次。未定位的材料仍可能保存在原项目。'),row(query,filter),row(counter,prev,next),body)
 }
 function selectRecord(){
  const v=claims[Number(choice.value)],tabs=[
   ['逐项证据','link',()=>trace(v),v.trace?.length],
   ['附件清单','file',()=>inventory(v),v.inventory?.length],
   ['登记与声明','book',()=>node(text(v.statement),box('适用范围',v.bounds),text(v.record),small(v.flags.join(' · ')),
     detail('声明索引与原文节选',json(v.declarations),json(v.excerpts)),
     detail('登记的子主张和外部引用',json(v.registered_claims),json(v.references)))]
  ];
  const bar=desk.tabs(tabs.map(([name,ico,fn,n],i)=>[name,ico,()=>change(i),n]),index);
  function change(i){
   index=i;
   for(const [j,b] of Array.from(bar.children).entries())b.setAttribute('aria-pressed',i===j);
   view.replaceChildren(tabs[i][2]())
  }
  info.replaceChildren(row(tag('本条'),small(count(v.completeness)),
    ...(v.missing.length?[detail('待查事项 · '+v.missing.length,...v.missing.map(m=>text(m)))]:[])),bar);
  change(index)
 }
 choice.onchange=selectRecord;
 selectRecord();
 modal('送审证据表 · '+study,region)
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
 const go=toolbar('研究编号、问题编号或关键词',[['all','全部方向'],['stale','已过期'],['solved','已解决'],['refuted','被否定'],['narrowed','范围缩小'],['suspect','疑似过期'],['current','未见后继'],['derived','摘要结构推导'],['open','原文边界'],['lean','证明结构'],['idea','已登记方向'],['check_successor','需核对后续'],['lessons','反例与失败经验'],['trial','试读论证风险']],async(q,mode)=>{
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
  return list(data.results,x=>x.id,x=>x.question,x=>x.study,x=>x.freshness?.label||x.origin,async x=>{
   const hand=await api('handoff',{id:x.study});
   const parts=[row(tag(x.origin),code(x.study)),el('h2',x.question),...revisionPanels(hand.lineage),
    box('来源 · '+x.source,x.quote),text(hand.target.statement),box('适用边界',hand.target.scope,'warn')];
   const f=x.freshness;
   if(f&&f.state!=='current'){
    const e=f.evidence;
    parts.splice(2,0,box(f.label,node(text(f.reason),...(f.remaining?[text('边界与余项　'+f.remaining)]:[]),
     ...(f.successor?[button('查看后继 · '+f.successor,()=>jump('study',f.successor),'sub')]:[]),
     ...(e?[detail('核对原文',text(e.quote)),button(e.file+' L'+e.line+'–'+e.end,()=>source(e.study,e.sha,e.line),'sub')]:[])),'warn'));
   }
   if(x.status==='local_result')parts.push(box('已有审核记录',row(...x.claims.map(ref)),'good'));
   if(hand.lineage.successors.length)parts.push(box('先核对后续',node(...(x.coverage||[]).map(v=>line(small(v.test),text(v.basis))),row(...hand.lineage.successors.map(k=>button(k,()=>jump('study',k),'sub')))),'warn'));
   parts.push(row(button(f?.stale?'查看归档依据':'生成任务书',()=>taskPanel(x.id),f?.stale?'sub':'solid'),button('相似失败路线',()=>jump('risk',x.question),'sub'),button('分支与后续',()=>branchPanel(x.study)),button('研究原件',()=>jump('study',x.study))),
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
 const go=toolbar('题号、工具、调用者或方法',[['','全部调用'],['effects','有复核消除'],['body','已核证明项'],['cross','跨研究'],['blocked','自报受阻'],['manual','有本机事件']],async(q,mode)=>{
   const seq=++tick;progress('正在核对调用位置和证明项回执…');
   const a=await api('use-stats',{q,mode,limit:200});
   if(seq!==tick)return;
   const c=a.counts;
   $('counter').textContent=a.total+' 个工具 · '+c.proof_sites+' 处调用 · '+c.body_sites+' 处证明项回执 · '+c.reviewed_discharged+' 项复核消除';
   return list(a.results,x=>x.id,x=>x.tool,x=>x.sources.join(' · '),x=>x.body_sites+' 已核',async x=>[
     el('h2',x.tool),small(a.notice),
     box('证据',text('源码位置 '+x.proof_sites+'　证明项回执 '+x.body_sites+'　跨登记 '+x.cross_study+'　跨登记且有证明项回执 '+x.cross_body+'　题号不交 '+x.cross_topic)),
     ...(x.reviewed_discharged?[box('复核消除 · '+x.reviewed_discharged+' 项',node(
      ...x.sites.flatMap(t=>t.effects.map(f=>line(text(f.caller+' → '+f.consumer),
        ...f.discharged.map(u=>small(u.name+' · '+u.type+' ← '+u.argument)),
        button('查看证明与保留条件',()=>openPage('proofpaths','effects|'+f.id),'sub'))))),'good')]:[]),
     box('本机记录',text('已记录检索 '+x.lookups+'　自报受阻 '+x.reported_blocked+'　自报消除前提 '+x.reported_discharged+'　自报贡献 '+x.reported_contributions)),
     ...x.sites.map(t=>line(row(code(t.caller),tag(t.body?'有证明项回执':'源码定位')),text(t.why),text(t.result),small(t.site.file+' L'+t.site.line),
       row(button(t.source,()=>jump('study',t.source),'sub'),button(t.target,()=>jump('study',t.target),'sub'),button('查看调用处',()=>source(t.target,t.site.sha,t.site.line),'sub')))),
     detail('记录与版本',json(x.events),json(a.warnings),small(a.snapshot),small('未计入其他快照的事件 '+a.ignored_events))])
 },first);return go()
}
