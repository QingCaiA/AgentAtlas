'use strict';
const $=id=>document.getElementById(id);
// Small UI primitives, shared by the offline catalogue and the local workbench.
const desk=(()=>{
 const ns='http://www.w3.org/2000/svg';
 const paths={
  side:'M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM9 4v16',
  right:'m9 6 6 6-6 6',left:'m15 6-6 6 6 6',up:'m6 15 6-6 6 6',down:'m6 9 6 6 6-6',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5.5 5 5',
  moon:'M20.6 14.3A9 9 0 0 1 9.7 3.4 9 9 0 1 0 20.6 14.3Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  expand:'M3 9V4h6M15 4h6v5m0 6v5h-6m-6 0H3v-5',shrink:'M9 4v5H3m18 0h-6V4M3 15h6v5m6 0v-5h6',
  close:'m6 6 12 12M18 6 6 18',refresh:'M3 12a9 9 0 0 1 16-6l2 3M21 3v6h-6m6 3a9 9 0 0 1-16 6l-2-3m0 6v-6h6',
  file:'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6m-6 4h5',
  copy:'M8 8h12v13H8zM4 16V3h11',link:'M10 14l4-4m-7 1-2 2a5 5 0 0 0 7 7l3-3m2-4 2-2a5 5 0 0 0-7-7L9 7',
  star:'m12 2 3 6.5 7 .9-5 5 .9 7-5.9-3.2-6 3.2 1-7-5-5 7-.9Z',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
  graph:'M4 9h5v6H4zm11-6h6v5h-6zm0 13h6v5h-6zM9 12h3m3-6h-3v12h3',
  book:'M12 6C9 4 6 4 2 5v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1Zm0 0v14',
  grid:'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
  db:'M4 6a8 3.5 0 1 0 16 0A8 3.5 0 1 0 4 6Zm0 0v12a8 3.5 0 0 0 16 0V6M4 12a8 3.5 0 0 0 16 0',
  shield:'M12 2 4 5v6q0 7 8 11 8-4 8-11V5ZM12 7v5m0 4v.2',
  check:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM8 12l3 3 5-6',
  hash:'M4 9h17M3 15h17M10 3 7 21M17 3l-3 18',plus:'M5 12h14M12 5v14',
  power:'M12 3v8m-6-5a9 9 0 1 0 12 0',filter:'M3 6h18M6 12h12m-9 6h6',
  arrow:'M5 12h14m-6-6 6 6-6 6',branch:'M5 7a2 2 0 1 0 0-4 2 2 0 1 0 0 4Zm0 0v10m0 4a2 2 0 1 0 0-4 2 2 0 1 0 0 4Zm14-14a2 2 0 1 0 0-4 2 2 0 1 0 0 4ZM5 17c0-8 14 0 14-10'
 };
 function make(t,c,...kids){const n=document.createElement(t);n.className=c;n.append(...kids);return n}
 function svg(t,attr){const n=document.createElementNS(ns,t);for(const [k,v] of Object.entries(attr))n.setAttribute(k,v);return n}
 function glyph(name,size=17){
  const n=svg('svg',{viewBox:'0 0 24 24',width:size,height:size,'aria-hidden':true,fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linecap':'round','stroke-linejoin':'round'});
  n.append(svg('path',{d:paths[name]}));return n
 }
 function hint(n,label){n.title=label;n.setAttribute('aria-label',label);return n}
 function action(name,label,cb,visible=false){
  const b=hint(make('button',visible?'':'tool',glyph(name,16)),label);b.type='button';if(visible)b.append(label);b.onclick=cb;return b
 }
 function pref(k){try{return localStorage.getItem('atlas-'+k)}catch{return null}}
 function save(k,v){try{localStorage.setItem('atlas-'+k,v);return true}catch{return false}}
 function theme(dark){
  document.documentElement.dataset.theme=dark?'dark':'light';
  hint($('theme'),dark?'切换到浅色':'切换到深色').replaceChildren(glyph(dark?'sun':'moon'))
 }
 function section(t,ico){return make('h3','section-title',glyph(ico,18),t)}
 function tabs(items,selected){
  const bar=make('div','tabs');
  items.forEach(([label,ico,cb,count],i)=>{
   const b=make('button','',glyph(ico,16),label);
   if(count!=null)b.append(make('span','count',String(count)));
   b.setAttribute('aria-pressed',i===selected);b.onclick=cb;bar.append(b)
  });
  requestAnimationFrame(()=>{if(bar.isConnected){const current=bar.children[selected];if(current)bar.scrollLeft=Math.max(0,current.offsetLeft-bar.offsetLeft-(bar.clientWidth-current.offsetWidth)/2)}});
  return bar
 }
 const body=document.body, mobile=matchMedia('(max-width:720px)'),narrow=matchMedia('(max-width:900px)');
 function drawer(open){
  body.classList.toggle('drawer',open);
  $('menu').setAttribute('aria-expanded',narrow.matches?open:!body.matches('.fold,.reading'));
  $('main').inert=open;
  if(open)$('quick').focus()
 }
 function reading(on){
  body.classList.toggle('reading',on);$('focus').setAttribute('aria-pressed',on);
  hint($('focus'),on?'退出专注阅读 (Esc)':'专注阅读').replaceChildren(glyph(on?'shrink':'expand'));drawer(false)
 }
 function reset(){drawer(false);reading(false);body.classList.remove('picked')}
 function pick(){drawer(false);if(mobile.matches)body.classList.add('picked')}
 function showList(){body.classList.remove('picked');reading(false)}
 function reveal(b){
  if(!b)return;
  const area=b.parentElement,box=area.getBoundingClientRect(),r=b.getBoundingClientRect();
  if(r.top<box.top||r.bottom>box.bottom){
   let first=b;
   const room=Math.max(0,(box.height-r.height)/2);
   while(first.previousElementSibling&&r.top-first.previousElementSibling.getBoundingClientRect().top<=room)first=first.previousElementSibling;
   area.scrollTop+=first.getBoundingClientRect().top-box.top
  }
 }
 function move(step){
  const active=document.querySelector('.entry[aria-current=true]');
  if(!active)return;
  const next=step>0?active.nextElementSibling:active.previousElementSibling;
  if(!next?.matches('.entry'))return;
  next.click();const selected=document.querySelector('.entry[aria-current=true]');reveal(selected);
  if(!mobile.matches)selected?.focus({preventScroll:true})
 }
 function arrows(){
  const current=document.querySelector('.entry[aria-current=true]');
  $('prev').disabled=!current?.previousElementSibling?.matches('.entry');
  $('next').disabled=!current?.nextElementSibling?.matches('.entry')
 }
 function init(find,searchInput){
  document.querySelectorAll('[data-ico]').forEach(n=>n.prepend(glyph(n.dataset.ico)));
  document.querySelectorAll('button[title]').forEach(n=>n.setAttribute('aria-label',n.title));
  theme(pref('theme')==='dark');
  $('theme').onclick=()=>{theme(document.documentElement.dataset.theme!=='dark');save('theme',document.documentElement.dataset.theme)};
  $('menu').onclick=()=>{if(narrow.matches)return drawer(true);if(body.matches('.reading'))reading(false);else body.classList.toggle('fold');drawer(false)};
  $('focus').onclick=()=>reading(!body.matches('.reading'));
  $('shade').onclick=()=>drawer(false);$('toList').onclick=showList;
  narrow.addEventListener('change',reset);mobile.addEventListener('change',reset);
  $('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1);
  const resultPane=document.querySelector('.sidebar .results');
  new MutationObserver(arrows).observe(resultPane,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-current']});
  reset();arrows();
  const palette=$('commands'),field=$('commandQuery'),out=$('matches');
  let idx=0,turn=0,timer;
  function highlight(i){
   const options=out.querySelectorAll('button');
   if(!options.length)return;
   idx=(i+options.length)%options.length;
   options.forEach((b,j)=>b.setAttribute('aria-selected',idx===j));
   field.setAttribute('aria-activedescendant',options[idx].id);reveal(options[idx])
  }
  async function results(){
   const id=++turn;out.replaceChildren();field.removeAttribute('aria-activedescendant');
   const q=field.value.trim();
   try{
    const matches=await find(q);
    if(turn!==id||!palette.open)return;
    for(const [key,title,run] of matches){
     const b=make('button','',key?make('span','mono',key):glyph('grid'),make('span','',title));
     b.setAttribute('role','option');b.tabIndex=-1;b.id='choice-'+out.childElementCount;
     b.onclick=()=>{palette.close();reset();run()};out.append(b)
    }
    if(!out.childElementCount)out.append(make('div','empty','没有匹配的页面或研究'));
    out.scrollTop=0;highlight(0)
   }catch(e){if(turn===id)out.replaceChildren(make('div','empty',e.message))}
  }
  function quick(){drawer(false);palette.showModal();field.value='';field.focus();results()}
  $('quick').onclick=quick;$('cmdClose').onclick=()=>palette.close();
  field.oninput=()=>{turn++;clearTimeout(timer);out.replaceChildren();timer=setTimeout(results,130)};
  field.onkeydown=e=>{
   if(e.isComposing)return;
   if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();highlight(idx+(e.key==='ArrowDown'?1:-1))}
   if(e.key==='Enter'){e.preventDefault();out.querySelector('[aria-selected=true]')?.click()}
  };
  palette.onclose=()=>{turn++;clearTimeout(timer)};
  document.addEventListener('keydown',e=>{
   if(e.defaultPrevented||e.isComposing||document.querySelector('dialog[open]'))return;
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();quick();return}
   if(e.ctrlKey||e.altKey||e.metaKey)return;
   if(e.key==='Escape'){
    if(body.matches('.drawer')){drawer(false);$('menu').focus()}
    else if(body.matches('.reading,.picked'))showList();
    return
   }
   if(e.target.matches('input,select,textarea,[contenteditable]'))return;
   if(e.key==='/'){e.preventDefault();reset();const q=searchInput();if(q){q.focus();q.select()}else quick()}
   if(!body.matches('.drawer')&&['j','k'].includes(e.key)){e.preventDefault();move(e.key==='j'?1:-1)}
  })
 }
 // Collapse repeated edges only in the preview. The full view keeps all relations.
 function preview(id,edges,visit,more){
  if(!edges.length)return null;
  const kinds={math:'定理演化',follow:'研究承接',schedule:'开题调度'};
  const group=[new Map(),new Map()],counts=new Map();
  for(const e of edges){
   const incoming=e.to===id,key=incoming?e.from:e.to;
   const lane=group[incoming?0:1];
   if(!lane.has(key))lane.set(key,[]);
   lane.get(key).push(e);counts.set(e.type,(counts.get(e.type)||0)+1)
  }
  const root=make('section','preview'),top=make('div','row apart',section('研究脉络','branch'));
  const jump=action('arrow','全部关系 · '+edges.length,more,true);jump.className='flat';top.append(jump);
  const board=make('div','mapboard'),columns=[],targets=[];
  for(let i=0;i<3;i++){
   const map=i===1?null:group[i/2];
   const column=make('div','col'),nodes=make('div','spots');
   const cap=map?(i===0?'来源':'后续')+' · '+map.size:'当前研究';
   column.append(make('span','',cap),nodes);columns.push(nodes);board.append(column);
   if(!map){nodes.append(make('div','spot hub',make('span','',id)));continue}
   if(!map.size)nodes.append(make('span','muted','暂无记录'));
   const priority=e=>Object.keys(kinds).indexOf(e.type);
   const sorted=[...map].map(([k,es])=>[k,es.sort((a,b)=>priority(a)-priority(b))[0]]).sort((a,b)=>priority(a[1])-priority(b[1]));
   for(const [key,e] of sorted.slice(0,3)){
    const b=make('button','spot '+e.type,make('span','',key));
    hint(b,key+' · '+kinds[e.type]+(e.relation?' · '+e.relation:''));
    b.onclick=()=>visit(key);nodes.append(b);targets.push([b,i,e.type])
   }
  }
  const legend=make('div','legend');
  for(const [key,label] of Object.entries(kinds))if(counts.has(key))legend.append(make('span','',make('i','line '+key),label+' '+counts.get(key)));
  const truncated=group.some(m=>m.size>3);
  root.append(top,board,legend,make('div','minor',(truncated?'每侧预览最多 3 个相邻课题。':'')+'连线记录研究关系，不代表证明蕴含。'));
  const svgBox=svg('svg',{'aria-hidden':true,class:'wires'});board.prepend(svgBox);
  function draw(){
   if(!board.isConnected||!board.clientWidth)return;
   svgBox.replaceChildren();
   const frame=board.getBoundingClientRect(),mid=columns[1].firstElementChild.getBoundingClientRect();
   for(const [b,i,type] of targets){
    const box=b.getBoundingClientRect(),[a,z]=i?[mid,box]:[box,mid];
    const x=a.right-frame.left,y=a.top+a.height/2-frame.top,u=z.left-frame.left,v=z.top+z.height/2-frame.top,m=(x+u)/2;
    const g=svg('g',{class:type});
    g.append(svg('path',{d:'M'+x+' '+y+' C'+m+' '+y+' '+m+' '+v+' '+(u-4)+' '+v,stroke:'currentColor',fill:'none','stroke-width':1.5}),
       svg('path',{d:'M'+(u-6)+' '+(v-3.5)+'l6 3.5 -6 3.5Z',fill:'currentColor'}));
    svgBox.append(g)
   }
  }
  // Observer lifetime follows the article, including switches between detail tabs.
  requestAnimationFrame(()=>{
   if(!board.isConnected)return;
   draw();
   if(typeof ResizeObserver==='undefined')return;
   const ro=new ResizeObserver(draw);ro.observe(board);
   const mo=new MutationObserver(()=>{if(!board.isConnected){ro.disconnect();mo.disconnect()}});
   mo.observe($('reader'),{childList:true,subtree:true})
  });
  return root
 }
 return {make,init,glyph,action,section,tabs,preview,reset,pick,reveal,save,pref,showList}
})();


const session=location.hash.slice(1)||sessionStorage.getItem('atlas-session');
if(session){sessionStorage.setItem('atlas-session',session);history.replaceState(null,'','/')}
const names={active:'已认可',ready:'可重启',pending:'待核对',opposed:'有反例记录',conflict:'证据冲突',blocked:'缺前提',stopped:'已阻断',missing:'未找到',stale:'待复核',rejected:'已否决',revoked:'已撤回',new:'新登记',same_form:'规范式相同',similar:'相似候选',scope_mismatch:'范围不同'};
const tabs=[
 ['rank','研究价值排序','按当前版本计算。点击候选查看分项依据和筛选原因。正式前瞻实验单独锁定。','M4 20V13H8V20ZM10 20V4H14V20ZM16 20V9H20V20Z'],
 ['risk','失败路线匹配','输入拟用的断言或证明思路。只查当前版本的本地证据。','M4 5H20V19H4ZM8 10H16M8 14H14'],
 ['use-stats','工具调用统计','按来源声明汇总目标证明、调用位置和本机反馈。','M4 20V13H8V20ZM10 20V4H14V20ZM16 20V9H20V20Z'],
 ['agenda','问题与接手','切换历史版本查看当时的研究边界。展开来源、后续与修订，按角色导出任务书。','M4 4H20V10H4ZM4 15H10V21H4ZM14 15H20V21H14ZM12 10V13M7 15V13H17V15'],
 ['tools','数学工具','按题号追溯每项研究的证明原文、使用前提和边界。','M4 3H15L20 8V21H4ZM15 3V8H20M8 12H16M8 16H13'],
 ['lemmas','中间引理发现','由目标反推条件并以反例筛选。','M4 3H10V9H4ZM14 15H20V21H14ZM7 9V18H14M14 6H20M17 3V9'],
 ['proofpaths','证明缺口匹配','核对研究目标、证明所需条件、阻断原因和可复用模块。','M3 4H9V10H3ZM15 14H21V20H15ZM9 7H18V14M6 10V17H15'],
 ['modules','外部数学模块','独立外部索引 · 按编号查候选，回原文核对适用条件。','M4 4H11V11H4ZM13 4H20V11H13ZM4 13H11V20H4ZM13 13H20V20H13Z'],
 ['methods','方法复用','从来源或目标题查前提、结论和实际用法，核对每项证据。','M4 5H10V11H4ZM14 13H20V19H14ZM10 8H17V13M14 16H7V11'],
 ['resources','科研资源','按版本查看研究演化、反例和失败线索，以及分开保存的评测题和参考依据。','M4 4H20V20H4ZM4 10H20M10 10V20M7 7H8M12 7H17'],
 ['study','研究库','按问题、编号或关键词查找研究，展开适用范围和核验说明。','M3 4H9Q12 4 12 7Q12 4 15 4H21V20H15Q12 20 12 22Q12 20 9 20H3ZM12 7V21'],
 ['extract','原文拆解','从研究正文提取条件与结论，核对范围后可存为待审主张。','M4 3H16L20 7V21H4ZM15 3V8H20M7 12H17M7 16H14'],
 ['discover','跨项目发现','对照不同项目的原文和 Lean 声明，检查尚缺的条件与可能的冲突。','M5 7A2 2 0 1 1 5 3A2 2 0 1 1 5 7M5 21A2 2 0 1 1 5 17A2 2 0 1 1 5 21M19 14A2 2 0 1 1 19 10A2 2 0 1 1 19 14M7 6L17 11M7 18L17 13'],
 ['questions','研究问题','从已有声明中找出可以检验的问题，核对前提、反例和后续结果。','M12 21A9 9 0 1 0 12 3A9 9 0 1 0 12 21M9 9Q9 6 12 6Q15 6 15 9Q15 11 12 12V14M12 16V18'],
 ['route','路线与缺口','按具体前提补查。候选结果须经审核才能重启路线。','M6 7V17M6 12H14Q18 12 18 8V7M3 2H9V7H3ZM3 17H9V22H3ZM15 2H21V7H15Z'],
 ['claim','主张与证据','检查结论的支持路径、反例、版本和不同表述。','M5 3H16L20 7V21H5ZM9 12L12 15L17 9'],
 ['lean','Lean 声明','按名称定位已存源码。名称命中仅供导航。','M8 6L2 12L8 18M16 6L22 12L16 18M14 3L10 21'],
 ['log','版本记录','查看事件、路线变化和每次修订产生的影响。','M3 12A9 9 0 1 0 6 5L3 8M3 2V8H9M12 7V12L16 15']
];
let page='study',rev=0,head=0,overview,readOnly=true,tick=0,focusKey='',latestLog=[],storeProfile='custom';
const el=(t,v,c)=>{const e=document.createElement(t);if(v!=null)e.textContent=v;if(c)e.className=c;return e};
const node=(...kids)=>{let n=el('div');n.append(...kids);return n};
const row=(...kids)=>{let v=node(...kids);v.className='row';return v};
const code=t=>el('span',t,'code');
const small=t=>el('div',t,'minor');
names.integer_equivalent='整数不等式等价';
const tag=t=>el('span',names[t]||t,'tag '+(names[t]?t:''));
const text=t=>el('div',t||'暂无内容','body');
const json=t=>el('pre',JSON.stringify(t,null,2));
function box(title,body,cls=''){const n=el('div',null,'box '+cls);n.append(el('b',title),typeof body==='string'?text(body):body);return n}
function detail(title,...kids){let e=el('details');e.append(el('summary',title),...kids);return e}
function button(label,fn,cls=''){let e=el('button',label,cls);e.onclick=()=>wrap(fn);return e}
function input(value,placeholder){let t=el('input');t.value=value;t.placeholder=placeholder;t.setAttribute('aria-label',placeholder);return t}
function select(items){let f=el('select');f.setAttribute('aria-label','筛选');for(const [a,b] of items)f.add(new Option(b,a));return f}
const line=(...kids)=>{let d=node(...kids);d.className='part';return d};
function error(err){$('error').textContent=err?String(err.message||err):'';$('error').hidden=!err;
 if(err&&$('pop').open){$('content').querySelector('.bad')?.remove();$('content').prepend(el('div',err.message,'bad'))}}
async function wrap(f){error(null);try{return await f()}catch(e){error(e)}}
async function api(op,fields={}){
 const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Atlas':session||''},body:JSON.stringify({op,...(rev&&op!=='apply'?{rev}:{}),...fields})});
 const v=await r.json();if(!r.ok)throw Error(v.error||'本地服务没有响应');return v
}
function modal(title,...kids){$('popname').textContent=title;$('content').replaceChildren(...kids);if(!$('pop').open)$('pop').showModal();$('pop').scrollTop=0}
function jump(p,id){$('pop').close();return openPage(p,id)}
function ref(k){return button(k,()=>jump('claim',k),'sub')}
const writable=()=>!readOnly&&head===rev;
async function refresh(version=0){
 rev=0;
 const top=await api('overview');head=top.rev;latestLog=top.events;
 rev=version||head;
 overview=version&&version!==head?await api('overview'):top;
 $('revision').replaceChildren(...latestLog.map(v=>new Option('v'+v.seq+' · '+new Date(v.stamp).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}),v.seq)));
 $('revision').value=String(rev);$('historical').hidden=rev===head;
 $('write').disabled=!writable();$('mode').textContent=readOnly?'只读会话':rev===head?'本地工作区':'历史视图';
 const stats=overview.snapshot?.counts;$('crumb').textContent=stats?stats.studies+' 项研究 · '+stats.cases+' 条反例':'独立工作区';
 await openPage(page,focusKey);
}
function list(items,key,title,meta,status,render,first){
 const left=$('left'),right=$('right');left.replaceChildren();right.replaceChildren();
 if(!items.length){left.append(el('div','暂无符合条件的记录','empty'));right.append(el('div','尝试调整筛选或登记新资料。','empty'));return}
 const target=items.find(t=>String(key(t))===String(first))||items[0];
 const buttons=new Map();
 async function choose(t,explicit=false){
  if(explicit)desk.pick();
  const id=String(key(t));focusKey=id;let cur=++tick;
  for(const [item,v] of buttons){
   v.classList.toggle('chosen',item===t);v.setAttribute('aria-current',item===t)
  }
  desk.reveal(buttons.get(t));
  const body=await render(t);
  if(cur===tick){right.replaceChildren(...body);$('reader').scrollTop=0}
 }
 for(let t of items){let b=button('',()=>choose(t,true),'entry');const id=key(t),a=row(code(id),tag(status(t)));b.append(a,el('strong',title(t)));let info=meta(t);if(info)b.append(small(info));left.append(b);buttons.set(t,b)}
 left.scrollTop=0;return choose(target)
}
function toolbar(hint,choices,handler,value=''){
 const q=input(value,hint),filter=select(choices);let go=()=>handler(q.value.trim(),filter.value);
 q.type='search';q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)wrap(go)};filter.onchange=()=>wrap(go);
 $('tools').replaceChildren(q,filter,button('查找',go,'solid'));return go
}
async function openPage(p,first=''){
 desk.reset();page=p;focusKey=first;tick++;$('main').dataset.page=p;$('reader').scrollTop=0;
 const [,title,desc]=tabs.find(t=>t[0]===p);$('title').textContent=title;$('desc').textContent=desc;
 for(const b of $('nav').querySelectorAll('button')){
  b.classList.toggle('on',b.dataset.tab===p);b.setAttribute('aria-pressed',b.dataset.tab===p);
  if(b.dataset.tab===p&&!$('nav').parentElement.contains(document.activeElement))b.scrollIntoView({block:'nearest'})
 }
 $('tools').replaceChildren();$('counter').textContent='';$('left').replaceChildren();$('right').replaceChildren();
 const c=overview.counts;
 if(p==='risk')return routeRiskPage(first);
 if(p==='use-stats')return useStatsPage(first);
 if(p==='tools')return proofToolsPage(first);
 if(p==='lemmas')return lemmaPage(first);
 if(p==='proofpaths')return proofPathsPage(first);
 if(p==='modules')return externalModulesPage(first);
 if(p==='methods')return methodsPage(first);
 if(p==='resources')return resourcesPage(first);
 if(p==='agenda')return agendaPage(first);
 if(p==='rank')return rankPage(first);
 if(p==='questions')return questionPage(first);
 if(p==='study'){
   const go=toolbar('搜索研究编号或关键词，如 A-DEMO、单射、双射',[['fused','融合检索'],['meta','题名与摘要'],['head','原件首段'],['full','主文档全文'],['case','反例与主张']],async(q,mode)=>{
    const serial=++tick;const out=await api('search',{q,limit:200,mode});if(serial!==tick)return;
    $('counter').textContent='显示 '+out.results.length+' 项 / 共 '+c.study+' 项';
    return list(out.results,x=>x.id,x=>x.title,x=>x.omitted.length?'展开查看 '+x.omitted.join('、'):'',x=>x.status,showStudy,first)
   },first);
   $('tools').append(button('检查同步',syncPreview));return go()
 }
 if(p==='extract'||p==='discover')return researchPage(p,first)
 if(p==='claim'){
  const go=toolbar('输入主张编号或陈述片段',[['','全部状态'],['active','已认可'],['pending','待核对'],['blocked','缺少证据'],['opposed','有反例'],['stale','待复核'],['conflict','冲突'],['rejected','已否决']],async(q,status)=>{
   const serial=++tick;let out=await api('claims',{q,status,limit:200});if(serial!==tick)return;
   $('counter').textContent='显示 '+out.length+' 项 / 共 '+c.claim+' 项';
   return list(out,x=>x.id,x=>x.statement,x=>x.study||'',x=>x.check.status,showClaim,first)
  },first);
  $('tools').append(button('比较表述',()=>compare($('tools').querySelector('input').value)));
  return go()
 }
 if(p==='route'){
   const go=toolbar('按路线目标或编号查找',[['','全部路线'],['ready','可重启'],['blocked','缺前提'],['stopped','已阻断']],(q,status)=>{
    const ls=overview.routes.filter(x=>(!status||x.state===status)&&(x.id+x.goal).toLowerCase().includes(q.toLowerCase()));
    ls.sort((a,b)=>Number(a.id.startsWith('MA:'))-Number(b.id.startsWith('MA:')));
    $('counter').textContent=ls.length+' 条路线';
    return list(ls,x=>x.id,x=>x.goal,x=>'满足 '+(x.needs.length-x.missing.length)+' / '+x.needs.length+' 项前提',x=>x.state,showRoute,first)
   });
   $('tools').append(button('新证据提醒',async()=>{
     const w=await api('watch');
     modal('快照 v'+w.snapshot_rev+' · 旧记录待复查',small('下列联系只提示复查，不会覆盖历史状态或作为证明。'),
       ...w.updates.map(v=>line(row(button(v.from_id,()=>jump('study',v.from_id),'sub'),'→',button(v.to_id,()=>jump('study',v.to_id),'sub')),small(v.before+' / '+v.after))),
       ...w.suggestions.map(v=>row(button(v.route,()=>jump('route',v.route),'sub'),'新增候选',button(v.candidate,()=>jump('study',v.candidate),'sub'))),
       small('共 '+w.updates.length+' 条研究联系，'+w.suggestions.length+' 个待核候选。'))
   }));return go()
 }
 if(p==='lean'){
  const q=input('','如 all_three、connectivity 或完整限定名'),study=input(first,'可选研究编号');
  async function go(){
   const serial=++tick;const ls=await api('lean',{id:study.value.trim(),q:q.value.trim(),limit:80});if(serial!==tick)return;
   $('counter').textContent='显示 '+ls.length+' 条 · 已索引 '+(overview.snapshot?.counts.decls||0)+' 条';
   return list(ls,x=>x.study+' · '+x.file+':'+x.line,x=>x.qualified,x=>'',x=>'声明',async x=>[
    code(x.study),el('h2',x.qualified),el('pre',x.signature),small('声明内容摘要'),code(x.code_hash),
    button('查看源码',()=>source(x.study,x.sha,x.line)),button('回到研究',()=>jump('study',x.study))])
  }
  for(const t of [q,study])t.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)wrap(go)};
  $('tools').append(q,study,button('查找',go,'solid'));return go()
 }
 $('counter').textContent=overview.events.length+' 条版本记录';
 $('tools').append(button('校验快照与事件链',async()=>modal('本地校验',json(await api('verify')))),small('事件时间以本机时区显示。'));
 return list(overview.events,x=>'v'+x.seq,x=>x.reason,x=>new Date(x.stamp).toLocaleString('zh-CN'),x=>x.changes+' 项',async x=>{
  const changes=await api('change',{rev:x.seq,before:x.seq-1});
  const data=[code('v'+x.seq+' · '+x.actor),el('h2',x.reason),text('发生时间 '+x.stamp),small('事件摘要'),code(x.checksum),el('h3','路线变化')];
  for(let a of changes.alerts)data.push(row(button(a.route,()=>jump('route',a.route),'sub'),tag(a.old),'→',tag(a.new)));
  if(!changes.alerts.length)data.push(small('没有路线状态变化'));
  data.push(detail('全部对象差异',json(changes.objects)),detail('受影响主张（'+changes.consequences.length+'）',json(changes.consequences)),
   button('查看此版本',()=>refresh(x.seq)));
  return data
 },first)
}
async function source(id,sha,lineNo=1){
 const a=await api('source',{id,sha:sha||undefined,line:lineNo,limit:45});
 const pos=input(a.line,'起始行');pos.type='number';pos.min='1';pos.max=a.total;
 const tools=row(button('前 45 行',()=>source(id,a.sha,Math.max(1,lineNo-45))),pos,button('定位',()=>source(id,a.sha,Number(pos.value))));
 if(a.line+45<=a.total)tools.append(button('后 45 行',()=>source(id,a.sha,a.line+45)));
 if(writable())tools.append(button('引用此段',()=>editor([{kind:'cite',key:'ref-'+Date.now(),value:{study:id,sha:a.sha,line:a.line,limit:Math.min(5,a.lines.length)}}])));
 modal(a.file,small(id+' · 共 '+a.total+' 行'),code(a.sha),el('pre',a.lines.map((l,j)=>String(a.line+j).padStart(4)+'  '+l).join('\n')),tools)
}
async function showStudy(x){
 const {record:v,claims,routes,edges}=await api('study',{id:x.id});
 const key=el('span',x.id,'identity-code');
 const state=tag(v.status||'未注明');
 if(v.status==='原轮已验收')state.classList.add('good');
 const actions=desk.make('div','read-actions',desk.action('copy','复制 ID',async()=>{
   try{
    await navigator.clipboard.writeText(x.id);$('toast').textContent='已复制 '+x.id;
    clearTimeout(copyTimer);copyTimer=setTimeout(()=>$('toast').textContent='',1800)
   }catch{window.prompt('请复制编号',x.id)}
 }),desk.action('file','查看原件',()=>wrap(()=>source(x.id)),true));
 const heading=desk.make('div','heading',row(key,state),actions);
 const meta=small('登记时间 '+(v.reported||'未提供')+'　·　记录版本 v'+v._rev);
 meta.classList.add('meta-date');
 const tags=desk.make('div','row tags');
 for(const t of Array.isArray(v.tags)?v.tags:[])tags.append(desk.make('span','',desk.glyph('hash',13),t));
 const content=node();
 const relations=edges.map(e=>({from:e.src,to:e.dst,type:/调度|派题|schedul/i.test(e.kind)?'schedule':/定理|演化|演进|evol/i.test(e.kind)?'math':'follow',relation:e.relation}));
 const change=i=>{
  for(const [j,b] of Array.from(bar.children).entries())b.setAttribute('aria-pressed',i===j);
  content.replaceChildren();
  if(i===0){
   const summary=text(v.summary);summary.classList.add('summary-text');
   const limits=box('适用范围与边界',v.limits||'未注明','warn');
   limits.firstChild.prepend(desk.glyph('shield',16));
   content.append(desk.section('研究摘要','book'),summary,limits);
   const graph=desk.preview(x.id,relations,k=>wrap(()=>jump('study',k)),()=>change(1));
   if(graph)content.append(graph);
   content.append(desk.section('原记录的核验说明','check'),text(v.verification||'未核验'),
     row(button('研究接手简报',()=>researchDesk(x.id,'dossier'),'solid'),button('送审证据表',()=>researchDesk(x.id,'reviewpack')),button('分支与后续',()=>branchPanel(x.id))));
  }else if(i===1){
   content.append(desk.section('研究关系 · '+edges.length,'branch'),small('按当前版本列出全部直接关系。研究承接与定理演化均不代表逻辑蕴含。'));
   edges.forEach((e,j)=>{
    const part=line(row(tag(e.kind),button(e.src+' → '+e.dst,()=>jump('study',e.src===x.id?e.dst:e.src),'sub')),small(e.relation));
    part.className='route-link '+relations[j].type;content.append(part)
   });
   content.append(button('分支与后续',()=>branchPanel(x.id)),button('查跨项目联系',()=>jump('discover',x.id),'sub'))
  }else if(i===2){
   content.append(desk.section('原件与证明','file'),
    row(button('查看原件',()=>source(x.id),'solid'),button('逐项证据与附件检查',()=>researchDesk(x.id,'reviewpack')),button('文件目录',files),button('Lean 声明',()=>jump('lean',x.id)),button('拆解这份原文',()=>jump('extract',x.id))));
   if(overview.snapshot)content.append(detail('在 MathAtlas 中定位',small('在本机 MathAtlas 的 vault/index.html 中检索此编号。两库的快照可能不同。'),code(x.id)))
   if(v.questions?.length)content.append(detail('原始问题与范围（'+v.questions.length+'）',...v.questions.map(m=>line(text(m.question),small(m.scope)))));
   content.append(detail('定位与检索依据',small(v.file),code(v.doc),json(x.ranks)),
    desk.section('复用与核对','grid'),row(button('数学工具',()=>jump('tools',x.id)),button('方法复用',()=>jump('methods',x.id)),button('外部模块',()=>jump('modules',x.id)),button('证明缺口',()=>jump('proofpaths',x.id)),button('中间引理',()=>jump('lemmas',x.id))));
   if(routes.length)content.append(desk.section('相关路线','branch'),...routes.map(k=>row(button(k,()=>jump('route',k),'sub'))));
   content.append(desk.section('主张记录 · '+claims.length,'check'),...claims.map(t=>row(ref(t.id),tag(t.check.status))));
  }else{
   content.append(desk.section('研究交接','book'),
    row(button('研究接手简报',()=>researchDesk(x.id,'dossier'),'solid'),button('送审证据表',()=>researchDesk(x.id,'reviewpack')),button('核对前项并交接',()=>handoff(false))),
    desk.section('接续研究','branch'),
    row(button('分支与后续',()=>branchPanel(x.id)),button('查看相关研究问题',()=>jump('questions',x.id)),button('生成任务书',()=>taskPanel(x.id))))
  }
  $('reader').scrollTop=0
 };
 const bar=desk.tabs([
  ['研究概览','book',()=>change(0)],['研究关系','graph',()=>change(1),edges.length],
  ['原件与工具','file',()=>change(2)],['交接','branch',()=>change(3)]
 ],0);
 change(0);
 return [heading,el('h2',v.title),meta,tags,bar,content];
 async function files(){
  const search=input('','筛选文件名');
  const area=node();const find=async()=>{const res=await api('files',{id:x.id,q:search.value,limit:200});area.replaceChildren(small('最多显示 200 份'),...res.map(e=>button(e.file+' · '+e.sha.slice(0,9),()=>source(x.id,e.sha),'sub')))};
  search.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)wrap(find)};modal('文件与内容版本',row(search,button('筛选',find)),area);return find()
 }

 async function handoff(advice){
   const a=await api('handoff',{id:x.id,advice,limit:5});
   const save=button('保存交接 JSON',()=>{
     const link=el('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(a,null,2)],{type:'application/json'}));
     link.download=x.id+'-v'+rev+(advice?'-advice':'-evidence')+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000)
   });
   modal('研究交接 · '+x.id,small(a.boundary),...revisionPanels(a.lineage),box('前五项之外补回 '+a.added.length+' 个登记前项',
    '已登记 '+a.registered_parents.length+' 项，补回 '+(a.added.join('、')||'无')+'。未能按原件提供 '+a.not_available.length+' 项。'),
    row(save,button(advice?'隐藏单独登记的意见':'加入单独登记的意见',()=>handoff(!advice))),json(a))
 }
}

function compare(value='',id=''){
 const integer=el('input');integer.type='checkbox';integer.disabled=Boolean(id);
 const q=el('textarea');q.rows=3;q.value=value;q.placeholder='待比较的命题';
 const area=node();
 async function go(){
    const res=await api('match',{q:q.value.trim(),id,limit:12,...(integer.checked?{scope:{domain:'integer'}}:{})});
    area.replaceChildren(small('相似度只产生候选，不能据此判定定理等价。'));
    for(const v of res){
        const a=line(row(ref(v.id),tag(v.match)),text(v.statement),small(JSON.stringify(v.scope)));
       if(id&&writable())a.append(button('记录比较判断',()=>editor([{kind:'mapping',key:'cmp-'+Date.now(),value:{left:id,right:v.id,basis:'',relation:'unresolved'}}])));
        area.append(a)
    }
 }
 const choice=el('label');choice.append(integer,' 变量全为整数，启用线性不等式比较');
 modal('表述与适用范围对照',q,id?small('使用当前主张的登记范围'):choice,button('查找相似表述',go),area);
 if(value||id)return go()
}
async function showClaim(x){
 const d=await api('claim',{id:x.id});const v=d.claim;
 const data=[row(code(x.id),tag(v.check.status)),el('h2',v.statement),small('v'+v._rev+' · '+(v.note||v.category||'独立陈述')),
  box('适用范围',Object.entries(v.scope||{}).map(([a,b])=>a+' · '+b).join('\n')||'未限定','warn'),
  row(button('比较表述',()=>compare(v.statement,x.id)),button('登记的研究',()=>jump('study',v.study||'')))];
 if(v.review)data.push(box('审核 · '+v.review.actor,text(v.review.basis+' · 对象版本 v'+v.review.version)));
 if(writable()&&!x.id.startsWith('MA:')){
  data.push(row(...[['approve','认可'],['hold','暂缓'],['reject','否决']].map(([decision,label])=>button(label,()=>editor([{kind:'review',key:x.id,value:{decision,basis:''}}]))),
  button('修改主张',()=>{let {id,check,review,_rev,...r}=v;editor([{kind:'claim',key:id,value:r}])})))
 }
 data.push(el('h3','支持与反驳'),small('同一组内须全部成立，组之间可以互相替代。'),
    json({支持路径:v.support,有效路径:v.check.paths,问题引用:v.check.issues,反驳:v.against,能力:v.gives}));
 for(const p of d.parents)data.push(row(ref(p.id),tag(p.check.status)));
 for(const p of d.proofs){
   const a=line(row(code(p.id),tag(p.check.status==='active'?'来源有效':p.check.status)),small(p.origin),text(p.excerpt.slice(0,460)));
   if(p.excerpt.length>460)a.append(detail('展开完整摘录',text(p.excerpt)));
   if(p.anchor)a.append(button('原件定位',()=>source(p.study,p.anchor,p.line||1)));
   if(writable())a.append(button(p.mask?.disabled?'恢复这一来源':'本地停用此证据',()=>editor([{kind:'mask',key:p.id,value:{disabled:!p.mask?.disabled}}]),'danger'));
   a.append(detail('来源链与摘要',json(p.check),code(p.sha)));data.push(a)
 }
 if(d.mappings.length)data.push(detail('曾登记的比较',json(d.mappings)));
 return data
}
async function showRoute(x){
 const r=await api('gaps',{id:x.id,limit:5});
 async function packet(advice){
   const o=await api('packet',{id:x.id,advice,limit:40});
   const content=JSON.stringify(o,null,2),download=button('保存 JSON',()=>{
      const url=URL.createObjectURL(new Blob([content],{type:'application/json'}));
      let link=el('a');link.href=url;link.download='Atlas-'+o.mode+'-v'+o.version+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),2000)
   });
   modal(advice?'交接 · 含前任观点':'交接 · 证据视图',small(o.complete?'所需路径完整。仍须复核原件。':'有缺失、反驳或省略项，不能当作完整论证。'),download,el('pre',content))
 }
 const items=[row(code(x.id),tag(r.state)),el('h2',r.goal),box('可用前提 '+(r.needs.length-r.missing.length)+' / '+r.needs.length,
    r.stop.length?'存在阻断证据 '+r.stop.join('、'):r.missing.length?'还需补查 '+r.missing.join('、'):'达到重启条件，请核对新路线。目标并未自动判为解决。',r.state==='ready'?'good':'warn'),
    row(button('仅证据交接',()=>packet(false),'solid'),button('含前任意见',()=>packet(true)))];
 for(const n of r.needs){
    items.push(el('h3',n.cap),small(n.query||''),small(JSON.stringify(n.scope||{})));
    if(n.matched.length)items.push(row(tag('active'),...n.matched.map(ref)));
    if(n.pending.length)items.push(row('待核对',...n.pending.map(ref)));
    if(n.different_scope.length)items.push(row('范围不符',...n.different_scope.map(ref)));
    if(!n.matched.length){
      items.push(el('h3','可补查的材料'),small('仅作为候选。确认对象、量词和适用范围后，登记证据与对应能力。'));
      for(const v of n.suggestions)items.push(line(code(v.id),button(v.title,()=>jump('study',v.id),'sub'),small('命中排名 '+Object.entries(v.ranks).map(([k,x])=>k+' '+x).join(' / '))));
      items.push(detail('比较主张',...n.claim_suggestions.map(v=>line(ref(v.id),tag(v.match),text(v.statement)))));
      if(writable())items.push(button('为此前提登记主张',()=>editor([{kind:'claim',key:'C-'+Date.now(),value:{statement:'',scope:n.scope||{},gives:[n.cap],support:[['e:替换为证据ID']]}}])))
    }
 }
 if(writable())items.push(button('记录个人判断',()=>editor([{kind:'opinion',key:'op-'+Date.now(),value:{author:'local',target:x.id,note:''}}])));
 return items
}
function editor(ops){
 const time=Date.now(),templates={
   '证据 + 主张':[{kind:'evidence',key:'E-'+time,value:{origin:'',excerpt:'',state:'active'}},
    {kind:'claim',key:'C-'+time,value:{statement:'',scope:{},support:[['e:E-'+time]],gives:[]}}],
   '整数主张':[{kind:'claim',key:'C-'+time,value:{statement:'P > b',scope:{domain:'integer'},support:[],gives:[]}}],
   '路线':[{kind:'route',key:'T-'+time,value:{goal:'',needs:[{cap:'',scope:{},query:''}],stop:[]}}],
   '意见':[{kind:'opinion',key:'O-'+time,value:{target:'',author:'local',note:''}}],
   '核验':[{kind:'review',key:'',value:{decision:'hold',basis:''}}]};
 const selector=select(Object.keys(templates).map(k=>[k,k]));
 const txt=el('textarea');txt.rows=13;txt.value=JSON.stringify(ops||templates[selector.value],null,2);
 selector.onchange=()=>{txt.value=JSON.stringify(templates[selector.value],null,2)};
 const actor=input('local','操作者'),reason=input('','变更原因（必填）');
 const base=rev;
 const commit=button('写入新版本',async()=>{
    const changes=JSON.parse(txt.value);
    if(!Array.isArray(changes))throw Error('请输入操作数组');
    if(!reason.value.trim())throw Error('请填写变更原因');
    const out=await api('apply',{base,actor:actor.value,reason:reason.value,changes});
    $('pop').close();await refresh();modal('已登记 v'+out.rev,small('原研究库保持不变'),json(out))
 },'solid');
 modal('登记变更 · 基于 v'+rev,ops?small('请核对编号与内容。相同编号写入新版本。'):row('模板',selector),
   small('只写入 AgentAtlas。审核依据需填写在 basis 中。通过审核不等于完成形式证明。'),txt,row(actor,reason,commit))
}
let copyTimer;
const groups=[
 ['研究空间',['study','agenda','questions','rank','resources']],
 ['证明与复用',['tools','methods','proofpaths','lemmas','lean','modules']],
 ['检索与核对',['discover','extract','risk','claim','route']],
 ['工作记录',['use-stats','log']]
];
for(const [title,keys] of groups){
 $('nav').append(el('div',title,'caption'));
 for(const k of keys){
  const [,label,,path]=tabs.find(item=>item[0]===k);
  const b=button(label,()=>openPage(k),'navitem');b.dataset.tab=k;
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('fill','none');svg.setAttribute('stroke-width','1.7');svg.setAttribute('aria-hidden','true');
  const p=document.createElementNS(svg.namespaceURI,'path');p.setAttribute('d',path);svg.append(p);
  b.prepend(svg);$('nav').append(b)
 }
}
desk.init(async q=>{
 const views=groups.flatMap(([,keys])=>keys).map(k=>tabs.find(t=>t[0]===k));
 const found=views.filter(([k,label])=>label.toLowerCase().includes(q.toLowerCase())||k.includes(q.toLowerCase()))
  .map(([k,label])=>['',label,()=>wrap(()=>openPage(k))]);
 if(q&&overview){
  const {results}=await api('search',{q,mode:'fused',limit:8});
  for(const r of results)found.push([r.id,r.title,()=>wrap(()=>jump('study',r.id))])
 }
 return found
},()=>$('tools').querySelector('input,textarea'));

$('close').onclick=()=>$('pop').close();
$('refresh').onclick=()=>wrap(()=>refresh());
$('revision').onchange=()=>wrap(()=>{focusKey='';return refresh(Number($('revision').value))});
$('write').onclick=()=>editor();
$('stop').onclick=()=>wrap(async()=>{if(confirm('关闭当前工作台的本机服务？已登记内容会保留。')){await api('exit');sessionStorage.removeItem('atlas-session');document.body.replaceChildren(el('div','工作台已关闭，可再次从本机启动。','empty'))}});
wrap(async()=>{const info=await api('info');readOnly=info.readonly;storeProfile=info.profile;await refresh()})




async function externalModulesPage(first=''){
 const query=input(first,'研究编号、关键词或声明名，如 A-DEMO、单射、互异代表');
 const mode=select([['','全部外部模块'],['lean','声明与符号模板'],['method','方法线索']]);
 const prev=button('上一页',()=>load(pos-20),'sub'),next=button('下一页',()=>load(pos+20),'sub');
 let pos=0;
 const labels={paper:'论文命题',lean:'声明与模板',method:'方法',case:'实例',project:'源码'};
 async function load(offset=0){
  const serial=++tick,q=query.value.trim();
  const out=await api('modules',{q,mode:mode.value,offset,limit:20});
  if(serial!==tick)return;
  pos=offset;prev.disabled=!pos;next.disabled=pos+20>=out.total;
  $('desc').textContent=(out.study?out.study+' · ':'')+out.notice;
  $('counter').textContent='独立索引 '+out.index+(out.extension?' + '+out.extension:'')+' · '+(out.total?(pos+1)+'–'+(pos+out.results.length):'0')+' / '+out.total;
  return list(out.results,x=>x.id,x=>x.title,x=>x.origin.name,x=>labels[x.kind],x=>{
   focusKey=q;
   const a=el('a','查看示例源码 ↗');
   if(/^https:\/\/(github\.com|arxiv\.org|oeis\.org|www\.impan\.pl)\//.test(x.url)){a.href=x.url;a.target='_blank';a.rel='noopener noreferrer'}
   const parts=[row(tag(x.status),code(x.id)),el('h2',x.title),line(text(x.body)),line(el('strong','适用条件与限制'),text(x.scope))];
   if(x.trial)parts.push(line(text(x.trial)));
   if(x.demo){
    parts.push(line(el('strong','从目标反查条件'),text(x.guide||('目标　'+x.demo.goals[0].split(' ')[0].split('.').at(-1))),
     ...x.requires.map(v=>row(tag(x.demo.given.includes(v)?'示例给定':'示例待补'),text(v.split(' ')[0].split('.').at(-1)))),
     small('预置条件仅供试算。请替换成自己的已知事实，实例标识要绑定同一个对象和整组参数。'),
     button('修改条件并试算',()=>lemmaTrial(x.demo),'solid')));
   }
   if(x.related?.length)parts.push(row(...x.related.map(k=>button('边界样例 '+k,()=>jump('modules',k),'sub'))));
   if(x.origin.authors)parts.push(small(x.origin.authors));
   if(x.axioms)parts.push(small('Lean 公理　'+(x.axioms.join(' · ')||'无')));
   if(x.module)parts.push(text('import '+x.module+' · L'+x.line));
   if(x.parent)parts.push(button('查看关联命题 '+x.parent,()=>jump('modules',x.parent),'sub'));
   parts.push(line(a,small(x.origin.name+' · '+x.origin.version),small(x.origin.license),small('仅在点击时打开外部网站。外部索引独立于工作台历史版本。')));
   return parts
  },'')
 }
 query.type='search';query.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)wrap(()=>load())};
 mode.onchange=()=>wrap(()=>load());
 const pick=term=>{mode.value='';query.value=term;return load()};
 $('tools').replaceChildren(query,mode,button('查询',()=>load(),'solid'),
   button('新增模块',()=>pick('扩展'),'sub'),button('可试算',()=>pick('试算'),'sub'),button('全部',()=>pick(''),'sub'),prev,next);
 await load()
}


const conditionNames={given:'已满足',derived:'由前步得到',missing:'待补',blocked:'受阻',conditional:'依赖未满足'};
// Only explicit premises in this route become dependencies. These are not
// inferred from document links, spelling similarities or the user's query.
function dependencyMap(path,stepRows){
 const labels={given:'给定',derived:'已推出',conditional:'依赖待满足',missing:'待补',blocked:'受阻'};
 const nodes=new Map(),edges=[];
 function add(key,state,level=0,index=-1){
  if(nodes.has(key))return nodes.get(key);
  const b=el('button',null,'dep '+state);
  b.title=labels[state]+' · '+key;
  b.append(el('i'),el('span',key));
  b.onclick=()=>choose(key);
  const item={key,b,state,level,index};nodes.set(key,item);return item
 }
 for(const [i,s] of path.steps.entries()){
  const parents=Object.entries(s.conditions).map(([k,v])=>add(k,v));
  const level=1+Math.max(-1,...parents.map(a=>a.level));
  const output=add(s.out,s.state,level,i);
  for(const input of parents)edges.push({input,output})
 }
 const root=el('section',null,'dep-map'),viewport=el('div',null,'dep-scroll'),plane=el('div',null,'dep-plane');
 const legend=el('div',null,'legend'),info=el('div',null,'dep-info');
 const levels=[];
 for(const item of nodes.values()){
  if(!levels[item.level])levels[item.level]=el('div',null,'dep-level');
  levels[item.level].append(item.b)
 }
 for(const [key,title] of Object.entries(labels))if([...nodes.values()].some(n=>n.state===key)){
  legend.append(desk.make('span',key,el('i'),title))
 }
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('aria-hidden','true');plane.append(svg,...levels);
 viewport.append(plane);
 root.append(row(el('strong','条件依赖'),small('选择节点核对前提与去向')),legend,viewport,info,small('颜色表示这条路线中的条件状态。Lean 验收范围以原记录为准。'));
 for(const e of edges){
  const wire=document.createElementNS(svg.namespaceURI,'path');
  wire.setAttribute('fill','none');svg.append(wire);e.wire=wire
 }
 function draw(){
  if(!plane.offsetWidth)return;
  const frame=plane.getBoundingClientRect();
  let lane=0;
  for(const {input,output,wire} of edges){
   const a=input.b.getBoundingClientRect(),b=output.b.getBoundingClientRect();
   const x=a.right-frame.left,y=a.top+a.height/2-frame.top,u=b.left-frame.left,v=b.top+b.height/2-frame.top;
   // Alternate bypass edges between the upper and lower gutters.
   const bypass=output.level-input.level>1;
   const offset=5+Math.floor(lane/2)%3*5;
   const route=lane%2===0?offset:frame.height-offset;
   if(bypass)lane++;
   const d=bypass?
    ' C'+(x+16)+' '+y+' '+(x+8)+' '+route+' '+(x+24)+' '+route+' H'+(u-24)+' C'+(u-8)+' '+route+' '+(u-16)+' '+v+' '+u+' '+v:
    ' C'+((x+u)/2)+' '+y+' '+((x+u)/2)+' '+v+' '+u+' '+v;
   wire.setAttribute('d','M'+x+' '+y+d+'m-5 -3 5 3-5 3')
  }
 }
 function choose(key,scroll=true){
  const active=nodes.get(key);
  for(const n of nodes.values())n.b.setAttribute('aria-pressed',String(n===active));
  for(const e of edges){
   const direct=e.input===active||e.output===active;
   e.wire.classList.toggle('direct',direct);
   if(direct)svg.append(e.wire)
  }
  const label=el('strong',key),state=el('span',labels[active.state],'tag '+active.state);
  info.replaceChildren(row(state,label));
  if(path.blocked?.[key])info.append(text(path.blocked[key]));
  if(active.index>=0){
   const s=path.steps[active.index];
   info.append(text(s.why),button('定位第 '+(active.index+1)+' 步',()=>{
    const target=stepRows[active.index];target.focus({preventScroll:true});target.scrollIntoView({block:'center'})
   },'sub'))
  }
  for(const [name,from,to] of [['前提','output','input'],['用于','input','output']]){
   const neighbours=edges.filter(e=>e[from]===active).map(e=>e[to]);
   if(neighbours.length)info.append(row(small(name),...neighbours.map(n=>button(n.key,()=>choose(n.key),'sub'))))
  }
  if(scroll)viewport.scrollLeft=active.b.parentElement.offsetLeft-(viewport.clientWidth-active.b.offsetWidth)/2
 }
 const initial=[...nodes.values()].find(n=>n.state==='blocked'||n.state==='missing')||[...nodes.values()].at(-1);
 choose(initial.key,false);
 requestAnimationFrame(()=>{
  if(!plane.isConnected)return;
  const ro=new ResizeObserver(draw);ro.observe(plane);
  const mo=new MutationObserver(()=>{if(!plane.isConnected){ro.disconnect();mo.disconnect()}});
  mo.observe($('right'),{childList:true,subtree:true});draw()
 });
 return root
}


function obligations(p){
 const section=node();
 if(p.binding) section.append(row(...Object.entries(p.binding).map(([k,v])=>code(k+' = '+v))));
 for(const [label,items] of [['已满足',p.satisfied],['已推出',p.derived],['待补',p.missing]]){
  if(items?.length)section.append(box(label,items.join(' · '),label==='待补'?'warn':'good'))
 }
 for(const [k,v] of Object.entries(p.blocked||{}))section.append(box('受阻 · '+k,v,'warn'));
 return section
}
function jointPanel(x){
 const parts=[row(code(x.id),tag('条件推演')),el('h2',x.title),text(x.context),
   box('共同见证',x.diagnosis,x.joint_bindings.length?'good':'warn'),text(x.guard),
   row(button('修改条件并试算',()=>lemmaTrial(x.scope),'solid'),
       button('看目标端调用',()=>openPage('proofpaths','calls|'+x.target),'sub'))];
 for(const group of x.groups) parts.push(line(el('strong',group.slots.join(' = ')+' · '+group.type),
    text(group.uses.join(' · ')),small('候选对象　'+group.candidates.join('、'))));
 for(const [j,p] of x.candidates.entries()){
  parts.push(line(el('strong','路线 '+(j+1)+(p.complete?' · 条件齐备':'')),obligations(p),
    ...p.steps.map(s=>box((s.reference||[s.source]).join('、')+' → '+s.out,
      Object.entries(s.conditions).map(([n,v])=>conditionNames[v]+' '+n).join(' · ')))));
 }
 if(x.truncated)parts.push(small('路线仅展示前 24 条。'));
 for(const c of x.cases)parts.push(methodCase(c));
 for(const s of x.sources)parts.push(detail(s.lean,el('pre',s.signature),
    button('核对原件 · '+s.file+' L'+s.line,()=>source(s.study,s.sha,s.line),'sub')));
 return parts
}
function effectPanel(x){
 const p=x.provider,c=x.original;
 const premise=u=>line(el('strong',u.name+' · '+u.type),code('传入 '+u.argument));
 const go=(s,n,label)=>button(label+' · '+s.file+' L'+n,()=>source(s.study,s.sha,n),'sub');
 const declaration=(label,s)=>detail(label+' · '+s.tool,el('pre',s.signature),
    go(s.ref,s.ref.line,'核对原声明'),...s.inputs.map(premise),detail('证明项回执',json(s.receipt)));
 return [row(tag('已核对直接传参'),code(x.target)),el('h2',x.caller),
   text(x.title),box('由这一步消掉的原前提',node(...x.discharged.map(premise)),'good'),
   ...(x.audit?[...x.discharged.map(u=>text(u.name+'　'+x.audit.supplied[u.name])),
      box('构造这一步仍需的条件',node(...x.audit.requires.map(premise))),
      ...(x.audit.data.length?[detail('数据参数，不计入已消项',...x.audit.data.map(premise))]:[])]:[
      detail('构造所用的原始输入',...p.inputs.map(premise))]),
   el('h3','代入对象'),text(Object.entries(x.objects).map(([a,b])=>a+' ↦ '+b).join('　')),
   el('h3','原声明仍需的输入 · '+x.remaining.length),...x.remaining.map(u=>node(premise(u),...(x.audit?[small(x.audit.retained[u.name])]:[]))),
   small('这里列出这一步以外的输入。下方可核对目标证明实际传了什么。'),
   el('h3','目标证明'),el('pre',p.code+'\n'+c.code),
   row(go(c.site,c.site.caller_line,'目标声明'),go(p.site,p.site.line,'构造'),go(c.site,c.site.line,'使用')),
   declaration('原声明与实参',c),declaration('构造方法及其所需条件',p),
   detail('目标声明与适用范围',el('pre',x.target_signature),text(x.guard)),
   box('受阻例',x.blocked,'warn'),
   ...(x.cases.length?[small('相关反例只约束各自注明的范围。'),...x.cases.map(methodCase)]:[]),
   button('返回目标端调用',()=>openPage('proofpaths','calls|'+x.caller),'sub')];
}

function boundaryPanel(x){
 const span='L'+x.line+(x.end===x.line?'':'–'+x.end);
 return [row(tag(x.lane),code(x.id)),el('h2',x.title),small(x.scope),
   box('这个例子排除了什么',x.blocks,'warn'),box('仍然可能成立的情形',x.preserves),
   el('h3','反例与见证'),text(x.statement),text(x.witness),small(x.verification),
   row(button('核对原件 · '+x.file+' '+span,()=>source(x.study,x.sha,x.line),'solid'),
       button('查关联的前提记录',()=>openPage('proofpaths','effects|'+x.id),'sub')),
   detail('原文摘录 · '+span,el('pre',x.quote),code(x.sha)),
   button('回到研究 · '+x.study,()=>jump('study',x.study),'sub')];
}

function applicationPanel(x){
 const s=x.site,r=x.ref;
 const at=(label,ref,n)=>button(label+' · '+ref.file+' L'+n,()=>source(ref.study,ref.sha,n),'sub');
 const slot=p=>line(row(code(p.name),small('←'),code(p.argument)),text(p.reason),
    ...(p.provider_name?[small('构造来自 '+p.provider_name)]:[]),
    detail('形参类型与实参证据 · L'+p.line+(p.end===p.line?'':'–'+p.end),
      el('pre',p.type),el('pre',p.code),at('核对实参',s,p.line),detail('证明项明细',json(p.term))));
 const parts=[row(tag(x.lane),tag(x.source===x.target?'同一登记':'跨登记'),code(x.id)),
   el('h2',x.title),small(x.model+' · '+s.file+' L'+s.line+' · 第 '+x.occurrence+' / '+x.occurrences+' 次应用'),
   box('这次调用得到的结论',x.result),text(x.objects),box('目标仍需满足',x.retains),
   row(at('原声明',r,r.line),at('目标声明',s,s.caller_line),at('调用处',s,s.line))];
 if(x.peers.length){
   parts.push(desk.section('同一定理的其他调用','branch'),
     small('同一份定理证明可以用于不同对象。每次调用分别核对前提。'),
     row(...x.peers.map(p=>button(p.model+' · '+p.caller+' · 第 '+p.occurrence+' 次',
          ()=>openPage('proofpaths','effects|'+p.id),'sub')),
         button('查看整组',()=>openPage('proofpaths','shared|'+x.id),'sub')));
 }
 for(const [label,links] of [['上游证明',x.upstream],['使用本证明的目标',x.downstream]]){
   if(links?.length)parts.push(detail(label+' · '+links.length,
     small('逐段核对直接应用。沿路径查看时不重复统计上游前提。'),
     ...links.map(p=>button(p.caller+' → '+p.tool+' · '+p.model,()=>openPage('proofpaths','effects|'+p.id),'sub'))));
 }
 const groups=[['本步补齐',x.discharged],['特化后成立',x.special],['保留或限制',x.remaining],['展开后输入',x.expanded]];
 parts.push(desk.section('逐项核对','check'),row(...groups.map(([label,items])=>tag(label+' '+items.length))));
 if(!groups.some(([,items])=>items.length))parts.push(small('本次应用没有命题实参。返回的结论不计入补齐数。'));
 for(const [label,items] of groups)if(items.length){
   parts.push(box(label,node(...items.map(slot)),items===x.discharged?'good':''));
 }
 parts.push(box('适用边界',x.limit,'warn'));
 if(x.cases.length){
   parts.push(desk.section('相关反例','shield'),...x.cases.map(c=>line(
      button(c.title+' · '+c.id,()=>openPage('proofpaths','boundaries|'+c.id),'sub'),
      text(c.blocks),small(c.preserves),at('原件',c,c.line))));
 }
 parts.push(detail('两端声明与调用原文',small(x.source),el('pre',x.signature),
      small(x.target),el('pre',x.target_signature),el('pre',s.quote)),
   detail('完整形参与目标假设',json(x.inputs),json(x.context)),
   detail('证明项与实参核对回执',json(x.receipt)),
   row(button('看目标端调用',()=>openPage('proofpaths','calls|'+x.caller),'sub'),
       button('查看来源方法',()=>jump('methods',x.method),'sub')));
 return parts
}

function callsPanel(x){
 const parts=[el('h2',x.caller),text(x.targets.join('、')),el('pre',x.signature),
   button('查前提消除记录',()=>openPage('proofpaths','effects|'+x.caller),'sub'),
   text(x.reported_status),box('适用范围',x.guard,'warn')];
 for(const s of x.steps){
   parts.push(row(tag(s.at_entry?'直接用于核对入口':'用于中间定理'),tag(s.body_check?'已查编译证明项':'源码核对'),code(s.source)),
     proofStep(s));
   if(s.body_check)parts.push(detail('查看证明项回执',json(s.body_check)));
 }
 return parts
}
function draftPanel(x){
 return [row(tag('尚未确认前提'),code(x.target)),el('h2',x.caller),text(x.title),
  box('直接传入的参数，可能包含数据',node(...x.linked.map(p=>text(p.name+' · '+p.type+' ← '+p.argument))),'warn'),
  el('pre',x.code),button(x.file+' L'+x.provider[0]+'–'+x.consumer[1],()=>source(x.target,x.sha,x.provider[0]),'sub'),
  detail('复核所需输入与位置',json(x)),button('核对目标与回执',()=>openPage('proofpaths','calls|'+x.caller),'sub')];
}
function goalView(data,mode,initial){
 const c=data.counts,summary=data.summary||{};
 const apps=typeof summary.applications==='object'?summary.applications:summary;
 const counter=$('counter');
 if(mode==='boundaries')counter.textContent=data.total+' 条反例 · '+Object.keys(summary.by_lane||{}).length+' 个方向';
 else if(mode==='effects'||mode==='shared'){
   counter.textContent=data.total+' 条记录 · '+summary.targets+' 个目标 · 补齐 '+summary.discharged+' 项';
   if(apps.applications)counter.textContent+=' · 特化 '+apps.special+' · 保留 '+apps.remaining+' · 展开 '+apps.expanded;
 }else counter.textContent=c?c.target_proofs+' 个目标 · '+c.entry_body_check+' 个已核入口有证明项证据 · 其中跨研究 '+c.cross_entry_body_check:
    data.total+(mode==='drafts'?' 组传参待核':mode==='joint'?' 个目标':' 项待核研究');
 $('desc').textContent=data.notice;
 const notes=[...(data.warnings||[]),...(data.excluded||[])];
 const foot=notes.length?[detail('核对提示及不计入的记录 · '+notes.length,json(notes))]:[];
 if(summary.legacy_discharged!=null)foot.unshift(small('补齐数含旧版相邻传参 '+summary.legacy_discharged+' 项。特化、保留与展开仅统计逐项核验的应用。'));
 const render=x=>[...(mode==='boundaries'?boundaryPanel(x):x.kind==='application'?applicationPanel(x):
    mode==='drafts'?draftPanel(x):mode==='effects'?effectPanel(x):mode==='calls'?callsPanel(x):mode==='joint'?jointPanel(x):
    [el('h2',x.title),button('看研究入口',()=>jump('tools',x.target),'solid'),...x.items.map(y=>detail(y.caller||y.reason,json(y)))]),...foot];
 if(!data.results.length){
   $('left').replaceChildren(text('当前筛选无结果'));
   $('right').replaceChildren(text(data.notice),...foot);
   if(mode==='effects')$('right').append(button('查目标端调用并人工核对',()=>openPage('proofpaths','calls|'+initial),'solid'));
   if(mode==='shared')$('right').append(button('查看单次前提记录',()=>openPage('proofpaths','effects|'+initial),'solid'));
   return
 }
 return list(data.results,x=>x.id,x=>x.title||x.caller,
   x=>mode==='boundaries'?x.blocks:x.kind==='application'?x.model+' · '+x.site.file+' L'+x.site.line+(x.occurrences>1?' · 第 '+x.occurrence+' 次':''):
      x.linked?x.caller:x.discharged?x.caller+' · 其余 '+x.remaining.length+' 项':x.diagnosis||(x.steps?x.steps.length+' 个步骤 · '+x.target:x.items.length+' 项待核'),
   x=>mode==='boundaries'?x.lane:x.kind==='application'?'补齐 '+x.discharged.length+' · 保留 '+x.remaining.length:
      x.linked?'待复核':x.discharged?'已消 '+x.discharged.map(p=>p.name).join('、'):x.steps?(x.entry_body_check?'已核入口':x.has_body_check?'已查证明项':'源码'):x.items?'待核':x.witness_conflict?'见证不合':'核对前提',
   x=>{focusKey=mode+'|'+initial;return render(x)},mode==='shared'?initial:'')
}


async function proofPathsPage(first=''){
 const filter=select([['','固定目标'],['joint','联合见证'],['calls','目标端调用'],['effects','前提消除'],['shared','共同调用'],['boundaries','反例边界'],['drafts','传参待核'],['pending','新增待核']]);
 const [mode,key]=first.includes('|')?first.split('|',2):['',first];
 filter.value=mode;
 const q=input(key,'研究编号、目标定理、工具名或反例编号');
 let start=0;
 const back=button('上一页',()=>{start=Math.max(0,start-30);return go()},'sub');
 const next=button('下一页',()=>{start+=30;return go()},'sub');
 const go=async()=>{
  const serial=++tick;
  const initial=q.value.trim();
  const m=filter.value;
  const data=await api('proofpaths',{q:initial,mode:m,limit:30,offset:start});
  if(serial!==tick)return;
  back.remove();next.remove();
  if(m&&data.total>30){
   back.disabled=!start;next.disabled=data.total<=start+30;
   $('tools').append(back,next)
  }
  if(m){focusKey=m+'|'+initial;return goalView(data,m,initial)}
  if(serial!==tick)return;
  $('counter').textContent=data.total+' 个目标 · '+data.rules;
  $('desc').textContent='按本机已整理的前提和目标逐步核对。外部证据独立于历史快照。';
  return list(data.results,x=>x.id,x=>x.title,x=>x.missing.length?'待补 '+x.missing.length+' 项':x.theorem||x.guard,x=>x.status,x=>{
   focusKey=initial;
   const content=[row(code(x.id),tag(x.status)),el('h2',x.goal),text(x.guard),small('来源 '+x.origin),line(el('strong','已知前提'),text(x.given.join(' · ')))];
   if(x.id==='finite')content.push(button('看条件试算',()=>jump('lemmas',x.id),'sub'));
   if(x.theorem)content.push(line(el('strong','已重放的 Lean 命题'),code(x.theorem)));
   else content.push(line(el('strong','当前路线还缺什么'),...x.missing.map(m=>text('• '+m))));
   for(const [i,path] of x.routes.entries()){
    const blocked=Object.values(path.blocked);
    const panel=el('details');panel.open=i===0;
    panel.append(el('summary',(blocked.length?'受阻路线 ':'推导路线 ')+(i+1)+' · '+path.steps.length+' 步'));
    panel.classList.add('proof-route');
    const stepRows=[];
    if(path.steps.length)panel.append(dependencyMap(path,stepRows));
    panel.append(obligations(path));
    for(const [j,st] of path.steps.entries()){
     const v=line(el('strong',(j+1)+'　'+st.out),text(st.why),small(Object.entries(st.conditions).map(([n,v])=>conditionNames[v]+' '+n).join(' · ')||'无额外前提'));
     if(st.url)v.append(button('查看模块 '+st.source,()=>jump('modules',st.source),'sub'));
     else v.append(code(st.source));
     v.tabIndex=-1;stepRows.push(v);panel.append(v);
    }

    content.push(panel)
   }
   content.push(small(data.notice));
   return content
  },'')
 };
 const reset=()=>{start=0;return go()};
 q.type='search';q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)wrap(reset)};
 filter.onchange=()=>wrap(reset);
 $('tools').replaceChildren(filter,q,button('查找',reset,'solid'),button('显示全部',()=>{q.value='';return reset()},'sub'),
    button('新建试算',()=>lemmaTrial({mode:'joint',context:'同一个有限类型上的同一自映射',types:{R:'Type',f:'Endo.R'},slots:{F:'Endo.R'},goals:['bij R ?F'],given:['finite R','endo R f','left_inverse R f']}),'sub'));
 await go()
}


async function lemmaPage(first=''){
 const q=input(first,'输入 finite、joint 或 linear');
 async function go(){
  let mark=++tick, data=await api('lemmas',{q:q.value.trim()});
  if(mark!==tick)return;
  $('counter').textContent=data.total+' 个研究目标';
  $('desc').textContent='演示符号试算和样本筛选，结果需要独立核对。';
  return list(data.results,x=>x.id,x=>x.goal,x=>x.advance,x=>x.review,x=>{
   const body=[row(code(x.id),tag('示例')),el('h2',x.goal),box('试算提示',x.advance),box('接下来检查',x.open),
     row(button('用样本重跑',()=>lemmaTrial(x.demo),'solid'))];
   body.push(line(el('strong','起点'),text(x.before)));
   for(const c of x.proposals)body.push(line(row(tag(c.kind),el('strong',c.name)),text(c.reason)));
   body.push(detail('核对边界与反例',...x.limits.map(text)));
   if(x.verified.length)body.push(line(el('strong','验收入口'),...x.verified.map(v=>row(code(v))),small(x.record)));
   body.push(row(...x.refs.map(r=>button('模块 '+r,()=>jump('modules',r),'sub'))),small(data.notice));
   return body;
  },first)
 }
 q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)wrap(go)};
 $('tools').replaceChildren(q,button('查引理',go,'solid'),button('全部目标',()=>{q.value='';return go()},'sub'),
   button('新建小实验',()=>lemmaTrial({mode:'linear',context:'整数列的候选线性等式',names:['a','b','c'],train:[[1,2,3],[2,3,5],[4,2,6]],hold:[[3,4,7]]}),'sub'));
 await go()
}
function lemmaTrial(seed){
 const edit=el('textarea');edit.rows=11;edit.cols=62;edit.value=JSON.stringify(seed,null,2);edit.setAttribute('aria-label','本机实验 JSON');
 const result=el('section');
 modal('演算候选',text('仅使用下面的输入。可修改样本、前提或留出集复算。不会写入任何研究记录。'),edit,
  row(button('运行发现',async()=>{
    result.replaceChildren();
    const out=await api('lemmas',{scope:JSON.parse(edit.value)});
    const lines=[text(out.status),row(tag('保留 '+out.kept),small('输入摘要 '+out.digest.slice(0,12)))];
    if(out.mode==='joint')lines.push(box('共同见证',out.diagnosis),text(out.context));
    for(const c of out.candidates.slice(0,out.mode==='joint'?24:12)){
     if(out.mode==='joint'){lines.push(line(obligations(c),detail('逐步核对',json(c.steps))));continue}
     if(c.terms)lines.push(box('候选等式',Object.entries(c.terms).map(([n,a])=>(a>0?'+ ':'− ')+(Math.abs(a)===1?'':Math.abs(a)+'·')+n).join(' ').replace(/^\+ /,'')+' = 0'));
     else if(c.missing)lines.push(detail('还需 '+(c.missing.join('、')||'核对全部前提'),json(c)));
     else lines.push(json(c));
    }
    if(out.counterexamples.length)lines.push(detail('查看反例',json(out.counterexamples)));
    result.replaceChildren(...lines)
  },'solid')),result)
}
