'use strict';
const kinds={shape:'结构同形',alternative:'同结论 · 条件不同',bridge:'前提衔接',chain:'连续衔接',join:'条件互补',parallel:'原文相近',blocked:'暂不连接'};
let lastResearch={};
function progress(msg){
 $('left').replaceChildren(small(msg));$('right').replaceChildren();
}
function bullets(items){
 const list=el('ol',null,'conditions');
 for(const s of items)list.append(el('li',s));
 return list;
}
function exportFile(label,value,name){
 return button(label,()=>{
  const data=new Blob([JSON.stringify(value,null,2)],{type:'application/json'});
  const link=el('a');link.href=URL.createObjectURL(data);link.download=name+'.json';link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),2000);
 });
}
async function researchPage(p,first){
 const prose=p==='extract';
 const options=prose?[['all','全部候选'],['statement','定理与结论段'],['conditional','句内关系'],['explicit','未触发提示'],['flagged','需检查语境'],['iff','充要条件']]:
  [['all','全部联系'],...Object.entries(kinds),['prose','仅原文'],['lean','仅 Lean']];
 const resume=first&&lastResearch.page===p&&lastResearch.selected===first;
 const search=input(resume?lastResearch.query:first,prose?'研究编号，如 A-DEMO · 留空浏览全库':'编号、声明名或条件，如 A-DEMO、Caps');
 const filter=select(options);
 if(resume)filter.value=lastResearch.mode;
 let offset=resume?lastResearch.offset:0;
 const prev=button('上一页',()=>go(offset-30)),next=button('下一页',()=>go(offset+30));
 const run=button('查找',()=>go(0),'solid');
 $('tools').replaceChildren(search,filter,run,prev,next,button('试读新文稿',trial));
 search.onkeydown=e=>{if(e.key==='Enter')wrap(()=>go(0))};filter.onchange=()=>wrap(()=>go(0));
 async function go(pos){
  const seq=++tick;
  const q=search.value.trim(),mode=filter.value;
  progress(prose?'正在拆解正文…':'正在核对签名、定义和条件…');
  const fields={limit:30,mode,offset:pos};
  if(q&&(prose||/^(?:[DN]-[a-f0-9]{16,18}|R\d+|[AF]-[a-z0-9-]+)$/i.test(q)))fields.id=q.match(/^[ND]-[a-f0-9]{16,18}$/)?q:q.toUpperCase();
  else fields.q=q;
  const out=await api(p,fields);
  if(!prose){
   const receipt=await api('checks',{limit:0});
   if(receipt.available){
    const hit=await api('checks',{id:out.results[0]?.id,limit:1});
    out.firstCheck=hit.results[0];
    out.headline=receipt;
   }
  }
  if(seq!==tick)return;
  offset=pos;prev.disabled=pos===0;next.disabled=pos+30>=out.total;
  $('counter').textContent=out.total?(pos+1)+'–'+(pos+out.results.length)+' / '+out.total+' 项':'没有符合条件的候选';
  if(!prose&&out.method_warning)$('counter').textContent+=' · '+out.method_warning;
  if(!prose&&!out.total&&out.method_preflight){
    $('left').replaceChildren(small('未生成组合候选，仍可核对关联的证明方法。'));
    $('right').replaceChildren(methodWarnings(out.method_preflight));
    return;
  }
  const remember=id=>{lastResearch={page:p,query:q,mode,offset,selected:id}};
  if(prose)return list(out.results,x=>x.id,x=>x.conclusion,x=>x.study+' · L'+x.line+'  '+(x.flags.join('、')||x.section),
   x=>x.relation==='statement'?'结论段':x.relation==='iff'?'充要':'充分条件',async x=>{remember(x.id);return showExtraction(x)},first);
  return list(out.results,x=>x.id,x=>x.links.length?x.links.map(z=>z.condition).join('  +  '):x.steps[0].name+' / '+x.steps.at(-1).name,
    x=>x.steps.map(z=>z.study).join(x.kind==='join'?' · ':' → '),
    x=>kinds[x.kind],async x=>{
     remember(x.id);
     const record=!out.headline?null:out.firstCheck?.id===x.id?out.firstCheck:(await api('checks',{id:x.id,limit:1})).results[0];
     return showDiscovery(x,out,false,record);
    },first);
 }
 return go(offset);
}
function showExtraction(x){
 const whole=x.relation==='statement';
 const data=[row(code(x.study||'试读文本'),tag(whole?'定理与结论段':x.relation==='iff'?'充要条件':'充分条件'),tag('pending')),
  el('h2',x.section||x.file),small(x.file+' · 第 '+x.line+(x.line!==x.end_line?'–'+x.end_line:'')+' 行')];
 if(x.guard)data.push(box('适用对象与限定语',x.guard));
 if(x.premises.length)data.push(box(whole?'段首设定':'原文给出的条件',bullets(x.premises)));
 data.push(box(whole?'结论段 · 保留限定语':x.relation==='iff'?'结论 · 反向也需核对':'结论',x.conclusion,'good'));
 if(x.quantifier_cues.length)data.push(small('量词与范围用词  '+x.quantifier_cues.join('  ·  ')));
 if(x.flags.length)data.push(box('核对提示',x.flags.join('、'),'warn'));
 data.push(el('h3','原句'),text(x.quote));
 if(x.context.length||x.previous)data.push(detail('上文与可能的全局设定',
    ...x.context.map(y=>line(code('L'+y.line),text(y.quote))),x.previous?text(x.previous):small('请查全文')));
 if(!x.study)return data;
 data.push(box('原库记录的边界',x.limits||'未注明','warn'),detail('原说明与定位',text(x.verification),code(x.sha)),
   small('引用按整行保存。候选仅覆盖本句，须核对原文隐含条件。'),
   row(button('原件定位',()=>source(x.study,x.sha,Math.max(1,x.line-3))),button('回到研究',()=>jump('study',x.study)),
       button('查跨项目联系',()=>jump('discover',x.study))));
 if(x.registered)data.push(row(small('已有本地主张'),ref(x.id)));
 else if(writable())data.push(button('存为待审主张',()=>editor(x.draft),'solid'));
 data.push(exportFile('保存候选 JSON',{rev,candidate:x},x.id));
 return data;
}
function showDiscovery(x,out,temporary=false,record=null){
 const cards=[row(code(x.id),tag(kinds[x.kind]),tag(x.source==='prose'?'原文':'Lean 声明')),
     el('h2',x.reason)];
 if(x.method_preflight)cards.push(methodWarnings(x.method_preflight));
 const names=x.steps.map(z=>z.study);
 if(x.links.length){
  const path=x.kind==='join'?names[0]+' + '+names[1]+' → '+names[2]:names.join(' → ');
  const summary=x.links.length>1?node(small(path)):node();
  for(const l of x.links){
   const [a,b]=[l.provider,l.consumer].map(key=>x.steps.find(t=>t.id===key));
   summary.append(row(code(a.study),small('→'),code(b.study),el('b',l.condition),
    small(l.supplied_as?'原写法 '+l.supplied_as:l.projected?'取合取项':'')));
  }
  if(x.group_size>1)summary.append(small('同类条件共 '+x.group_size+' 组。多次命中可能来自同一常用引理。'));
  cards.push(box('拟衔接的条件',summary,'good'));
 }
 if(x.check_separately?.length)cards.push(box('同名符号需分开核对',x.check_separately.map(a=>a.left+' 与 '+a.right+' 的 '+a.symbols.join('、')+' 没有随该条件传递，不能直接视作同一对象。').join('\n'),'warn'));
 const notes=async()=>{
  const history=await api('opinions',{id:x.id});
  modal('独立复核记录',small('按所用快照显示，不改变主张状态。'),
   ...Object.entries(history).map(([id,v])=>line(row(tag(v.snapshot===overview.snapshot?.sha?'同一快照':'其他快照'),code('v'+v._rev),small(v.author)),text(v.note),detail('定位与凭据',json({id,...v})))));
 };
 if(x.opinion_count)cards.push(button('查看独立复核记录 · 本快照 '+x.same_snapshot_notes+' / 共 '+x.opinion_count+' 条',notes,'solid'));
 if(x.definition_checks.length){
  const labels={same:'同限定名、同声明摘要',unknown:'定义待核',conflict:'定义或命名空间不符'};
  cards.push(detail('定义核对 · '+x.definition_checks.map(c=>c.symbol+' '+labels[c.status]).join('，'),json(x.definition_checks)));
 }
 if(record){
  const verified=record.status==='verified';
  const check=verified?node(text('这次组合还保留 '+record.report.assumptions.length+' 项命题前提。'),
   detail('查看生成的证明项',el('pre',record.report.term)),
   detail('剩余前提与完整类型',bullets(record.report.assumptions),el('pre',record.report.type)),
   detail('公理和来源',json({公理:record.report.axioms,重放依赖闭包:record.replayed,声明:record.stages}))):
   node(text(record.detail),small('未通过此检查不能推出原命题不成立。'));
  cards.push(box(verified?'Lean 已验证带条件的组合':'组合未通过',check,verified?'good':'warn'));
 }
 if(out.headline)cards.push(detail('本机验证汇总 · '+out.headline.totals.verified+' / '+out.headline.expected,
   small(out.headline.notice),json(out.headline.summary)));
 cards.push(small(out.notice));
 if(x.kind==='alternative')cards.push(box('两边的条件差异',node(small('第一项独有'),bullets(x.common.left),small('第二项独有'),bullets(x.common.right))));
 if(x.kind==='parallel')cards.push(detail('比较术语和参数',small('第一项独有  '+x.common.left_only.join(' ')),small('第二项独有  '+x.common.right_only.join(' '))));
 x.steps.forEach((z,j)=>{
  const a=line(row(tag(x.kind==='join'?(j===2?'目标':'来源 '+(j+1)):'第 '+(j+1)+' 项'),code(z.study),small(z.file+' · L'+z.line)),
     el('h3',z.name),text(z.conclusion));
  if(z.remaining.length)a.append(detail((x.links.length?'仍须核对的显式参数与前提':'原有参数与条件')+' · '+z.remaining.length,bullets(z.remaining)));
  else a.append(small('没有余下的显式项。仍需复核上下文。'));
  a.append(detail(x.source==='lean'?'完整签名与副本':'原文与语境',el('pre',z.signature),small('出现位置  '+z.copies.join('、')),
   ...(z.context||[]).map(v=>text(v.quote)),small(z.limits),small(z.verification)));
  if(z.study!=='@trial')a.append(row(button('定位原件',()=>source(z.study,z.sha,Math.max(1,z.line-2)),'sub'),
    button('研究详情',()=>jump('study',z.study),'sub')));
  cards.push(a);
 });
 if(!temporary){
  const actions=row(exportFile('保存核对材料',{rev,notice:out.notice,connection:x},x.id));
  if(writable())actions.append(button('记录复核意见',()=>editor([{kind:'opinion',key:'review-'+Date.now(),
    value:{target:x.id,author:'local',note:'',snapshot:overview.snapshot?.sha,revision:rev,steps:x.ids}}])));
  cards.push(actions,detail('本次扫描范围',json(out.stats),small('计数为整库结果。相同代码按来源合并，未统计外部证明依赖。'),json(out.truncated)));
 }
 return cards;
}
function trial(){
 const area=el('textarea');area.rows=6;
 area.placeholder='例如，若图连通且最大度至多四，则存在合格染色。';
 const body=node();
 async function analyze(){
  const q=area.value.trim();
  if(!q)throw Error('请粘贴正文');
  body.replaceChildren(small('试读中…'));
  const a=await api('extract',{q,limit:80}),links=await api('discover',{trial:q,limit:12});
  body.replaceChildren(el('h3','找到 '+a.total+' 处候选，'+links.total+' 组跨文稿候选'),
   small('只在原文间对照。片段缺少全局条件，请回到全文确认。'),
   ...a.results.map(x=>detail('L'+x.line+'  '+x.conclusion.slice(0,70),...showExtraction(x))),
   ...links.results.map(x=>detail(kinds[x.kind]+' · '+x.steps.map(z=>z.study).join(' / '),...showDiscovery(x,links,true))));
  if(links.total>12)body.append(small('仅列出前 12 组联系。'));
 }
 modal('试读新文稿',small('粘贴一段未登记的研究报告。在本机临时对照，关闭后不写入数据库。'),area,button('拆解并对照',analyze,'solid'),body);
}
async function syncPreview(){
 if(rev!==head)throw Error('请切回最新版本后检查来源');
 modal('检查 MathAtlas 来源',small('正在校验来源与本地快照…'));
 const p=await api('sync_preview');
 const parts=[box(p.identical?'当前快照与来源一致':'发现不同的来源快照',
    p.count+' 项研究，新增 '+p.added.length+' 项，修改 '+p.edited.length+' 项，移除 '+p.removed.length+' 项。',p.review_required?'warn':'good'),
   small('正式成果只在 MathAtlas 登记一次。同步将读取本机默认来源，保留 AgentAtlas 历史版本和本地意见。'),
   detail('差异与来源摘要',json(p))];
 if(p.added.length)parts.push(box('新研究',p.added.join('、')));
 if(p.review_required)parts.push(box('请先核对修订','有旧记录或文件被修改、替换或移除。请按使用说明在命令行复核。','warn'));
 else if(!p.identical&&writable()&&p.rev===rev){
  const go=button('导入新快照',async()=>{
    go.disabled=true;
    try{
     const result=await api('sync_apply',{sha:p.incoming});
     $('pop').close();await refresh();
     modal('已导入 v'+result.rev,small('来源保持独立，自动提取只生成候选。'),
      ...p.added.map(id=>row(code(id),button('看原文拆解',()=>jump('extract',id)),button('查跨项目联系',()=>jump('discover',id)))));
    }finally{go.disabled=false}
  },'solid');parts.push(go);
 }
 modal('检查 MathAtlas 来源',...parts);
}
