'use strict';
async function resourcesPage(first=''){
 const groups=[['history','研究演化'],['failures:case','登记反例与边界'],['failures:lead','待核失败线索'],['failures:lesson','本机失败意见'],
  ['tasks:judgment','评测 · 证据判断示例'],['tasks:handoff','评测 · 版本配对'],['tasks:witness','评测 · 见证与范围'],['tasks:field','评测 · 字段归属']];
 const groupName=Object.fromEntries(groups);
 const hint=(kind)=>groupName['tasks:'+kind]||groupName['failures:'+kind]||kind;
 const label=x=>x.kind==='lead'?x.outcome:hint(x.kind);
 const query=input(first,'研究编号或关键词，留空看全部');
 const filter=select(groups);
 const controls=$('tools');
 let pos=0;
 async function load(next=0){
   const serial=++tick,[mode,status]=filter.value.split(':'),q=query.value.trim();
   const args={mode,status,limit:40,offset:next};
   if(/^(R\d+|(?:A-|F-|T-|MA:)[A-Za-z0-9:_-]+)$/i.test(q))args.id=q;
   else args.q=q;
   const data=await api('resources',args);
   if(serial!==tick)return;
   pos=next;
   const prev=button('上一页',()=>load(Math.max(0,pos-40)),'sub');
   const more=button('下一页',()=>load(pos+40),'sub');
   prev.disabled=!pos;more.disabled=pos+40>=data.total;
   controls.replaceChildren(query,filter,button('查找',()=>load(),'solid'),prev,more);
   const counts=data.counts;
   $('counter').textContent='v'+data.rev+' · '+(data.total?(pos+1)+'–'+(pos+data.results.length):'0')+' / '+data.total;
   $('desc').textContent='演化记录 '+counts.history+'　登记反例或边界 '+(counts.failures_by_kind.case||0)+'　线索 '+(counts.failures_by_kind.lead||0)+'　评测条目 '+counts.tasks+'　·　自动提取待核，仅供本机。';
   return list(data.results,x=>x.id,x=>mode==='history'?x.title:mode==='failures'?x.statement.slice(0,115):x.title,
      x=>x.study||'本机收尾文稿',label,async x=>{
       const parts=[row(tag(label(x)),code(x.study||x.id))];
       if(mode==='history'){
         parts.push(el('h2',x.title),small('首次接收 v'+x.first_rev+' · 本项记录 v'+x.study_rev+' · '+x.status),
           box('这次进展',x.summary||'请查原件'),box('适用边界',x.limits||'请查原件','warn'));
         if(x.verification)parts.push(box('核验说明',x.verification));
         for(const old of x.before)parts.push(detail('对照前项 '+old.study,text(old.summary),box('原来的边界',old.limits||'请查原件','warn')));
         const links=arr=>row(...arr.map(k=>button(k,()=>jump('resources',k),'sub')));
         if(x.parents.length)parts.push(small('前项（含调度，连线不等同于证明）'),links([...new Set(x.parents.map(p=>p.parent))]));
         if(x.successors.length)parts.push(small('后续与修订'),links([...new Set(x.successors.map(p=>p.study))]));
       }else if(mode==='failures'){
         parts.push(el('h2',x.title),text(x.statement));
         if(x.witness)parts.push(box('见证或判断依据',x.witness));
         parts.push(box('适用边界',x.scope||'待核','warn'),text(x.next_step));
         if(x.verification)parts.push(box('核验说明',x.verification));
         if(x.line&&x.source_sha&&['file','登记原件'].includes(x.origin))
           parts.push(button('查原件第 '+x.line+' 行',()=>source(x.study,x.source_sha,x.line)));
       }else{
         const p=x.prompt;
         parts.push(el('h2',p.question),small(x.quality));
         if(typeof p.material==='string')parts.push(box('材料',p.material));
         else for(const [name,value] of Object.entries(p.material))parts.push(line(code(name),text(value)));
         for(const [name,value] of Object.entries(p.options))parts.push(row(code(name),text(value)));
         parts.push(detail('查看参考答案与依据',box(p.options[x.key.label],x.key.reason,'good'),json(x.sources)));
       }
       if(x.study)parts.push(row(button('研究原件',()=>jump('study',x.study)),button('接手问题',()=>jump('agenda',x.study),'sub')));
       parts.push(detail('查看完整字段与来源',json(x)),small(data.notice));
       return parts;
      },first);
 }
 query.type='search';query.onkeydown=e=>{if(e.key==='Enter')wrap(()=>load())};
 filter.onchange=()=>wrap(()=>load());
 controls.replaceChildren(query,filter,button('查找',()=>load(),'solid'));
 await load()
}
