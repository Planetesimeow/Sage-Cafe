'use strict';
window.CafeTour=(()=>{
  const layout=CafeTourLayout;
  const sampleQuery='东京大学经济学部经济学科';
  const sheetTitle='#sheet[open] #sheet-title';
  const sheetBody='#sheet[open] #sheet-body';
  const steps=[
    {id:'note',page:'desk',at:'#shiori-daily [data-action="reader-note"]',see:'#shiori-bookmark[open] #bookmark-words',
      title:'读读栞的书签',ask:'点「读书签」。我把今天要看的事夹在这里了。',
      perform(){CafeBookmark.open({tour:true});},
      tell:'每天第一次进店，我都会把这张书签递给你。待办、最近的练习和志望校的新消息，都可以回来再看。'},
    {id:'hours',page:'desk',at:()=> '[data-action="hour-set"][data-id="'+(IslandHours.view().period.id==='night'?'afternoon':'night')+'"]',see:'#hero-title',
      title:'换个时间看看',ask:s=>'点「'+s.target.textContent.trim()+'」，看看窗外。',tell:'窗外的景色、我的衣服和手里的事都会跟着换。平时打开「跟随日本时间」，岛上的钟就会自己走。'},
    {id:'english',page:'desk',at:'.score-english-tile .english-switch',see:'.score-english-tile .score-name',
      title:'翻一下英语成绩卡',ask:s=>'点「'+s.target.textContent.trim()+'」。',tell:'这张卡换到另一种英语考试了。托福和雅思各自保存，旁边还能看 EJU 和 N1。'},
    {id:'blackboard',page:'desk',at:'[data-action="goto-blackboard"]',see:'#chalk-stem',
      title:'去小黑板做道题',ask:'点「去小黑板」，我刚写好一道题。',tell:'挑一个答案，再点「对答案」，我把解法写给你。'+(document.querySelector('meta[name="cafe-practice-api"]')?'点金色齿轮选科目。凌晨我会按你选的科目备题，没交的那道一直给你留着。':'黑板上方可以选样题科目。')},
    {id:'directory',page:'desk',at:'#main-nav [href="#directory"]',see:'#dir-query',
      title:'去名录找大学',ask:'点亮起来的「大学名录」，我们找一个专业试试。',tell:'这个搜索框认得中文和日文。校名、学部或专业名，记得哪一个就搜哪一个。'},
    {id:'search',page:'directory',at:'#dir-query',see:'#dir-programs .dir-school-title h2',
      title:'试搜东京大学',ask:'点搜索框，我帮你填一次「东京大学经济学部经济学科」。',
      tell:'找到了。左边列大学，选中一所就能看到它的专业。手机上往下看也能找到同一份列表。',
      perform(node){node.value=sampleQuery;node.dispatchEvent(new Event('input',{bubbles:true}));}},
    {id:'program',page:'directory',at:s=>'#dir-programs [data-action="dir-info"][data-id="'+s.program.id+'"]',see:sheetBody+' .dir-detail-title',
      title:'先翻专业资料',ask:'点经济学科旁边的「资料」。',tell:'这里能翻到本届核对进度和已公布的要项。有往年资料时，也可以展开参考。像东大这样入学后再分专业的学校，也会写清楚从哪条路线报考。'},
    {id:'add',page:'directory',keepSheet:true,at:'#sheet .detail-actions .primary',
      see:s=>s.wasSelected?sheetTitle:'#dir-programs [data-action="dir-open-selected"][data-id="'+s.program.id+'"]',
      title:'把专业放进志望',ask:s=>s.wasSelected?'你的手帐里已经有这个专业。点「打开已选志望」看它的档案。':'点「加入我的志望」，试着收下这个专业。',
      tell:s=>s.wasSelected?'这是你原来收藏的专业，档案里会列出本届已经核实的事项。':'现在专业显示为「已加入」。本届的校方日程核实以后，会跟着这份志望进入日历。这次试加会随导览一起收起。'},
    {id:'rank',page:'schools',at:s=>'#school-list details[data-group="'+s.program.schoolId+'"] > summary',
      see:s=>'#school-list details[data-group="'+s.program.schoolId+'"] .wish-major:has([data-action="school-view"][data-id="'+record(s).id+'"]) [data-action="school-view"]',
      title:'展开志望校册',ask:'点东京大学的名字，翻开下面的专业。',tell:'每个专业各记各的进度。名字下面能看出愿状态和截止时间，小章还会跟着申请、面试和录取换样子。'},
    {id:'brew',page:'schools',at:'[data-action="brew-open"]',see:'#sheet .brew-total',
      title:'打开咖啡调配台',ask:'点「调配志望」，来调一份自己的选校配方。',tell:'这一杯总共是 100%。要是想给课余多留点时间，可以把「课业轻松度」调高一点。'},
    {id:'recipe',page:'schools',keepSheet:true,at:()=>document.querySelector('#sheet [data-blend-range]:not(:disabled)')||document.querySelector('#sheet #brew-jump'),
      see:'#sheet .brew-emphasis',title:'试调一项份量',
      ask:s=>s.target.matches('input')?'点滑杆，或拖动圆点，试着改一项。用键盘也可以按方向键。':'你的配方锁住了份量。点当前顺位，看看这杯咖啡排出了哪些学校。',
      tell:'其余份量会跟着调整。每所大学取已选专业里最高的综合分来排顺位。平时调好后，点「使用这份配方」就能留下它。'},
    {id:'wish',page:'desk',at:'#wish-panel [data-action="wish-choose"]',see:'#sheet select[name="wish"]',
      title:'选一所心愿大学',ask:s=>'点「'+s.target.textContent.trim()+'」，看看窗边可以放哪一份志望。',
      tell:'这次先拿东京大学的经济学科试一试。平时你可以在这里挑自己最想去的学校和专业。',
      after:s=>{document.querySelector('#sheet select[name="wish"]').value=record(s).id;}},
    {id:'compare',page:'desk',keepSheet:true,at:'#sheet .form-actions [type="submit"]',see:'#wish-panel .wish-total, #wish-panel .wish-school',
      title:'把心愿放到窗边',ask:'点「保存」，一起看看成绩对照。',tell:'本届要项核实后，这里会逐项对照你的成绩。学校还没公布的部分，会标明核对进度。'},
    {id:'registration',page:'exams',at:'.pagebar [data-action="exam-hub"]',see:'#sheet [data-exam-hub] .reg-heading',
      title:'翻翻考试报名簿',ask:'点「考试报名」，看看哪天有合适的场次。',tell:'关注场次后我会提醒你报名。在官网报好名，再回来登记，岛上的日历就会圈出考试那天。'},
    ...(document.querySelector('meta[name="cafe-practice-api"]')?[
      {id:'mistakes',page:'exams',at:'.mistake-mark',see:'#sheet #practice-pages',title:'翻开错题集',ask:'点错题集的书签。',tell:'第一次答错的题会收到这里。想重做时，原来的选项和后来的订正都能翻到。'},
      {id:'garden',page:'exams',at:'.growth-mark',see:'#sheet #practice-pages',title:'看看练习的长进',ask:'点表现统计的书签，去窗边看看。',tell:'每盆鼠尾草对应一科。可以换着看近七天、近三十天，或从第一天到现在的表现。'}
    ]:[]),
    {id:'exams',page:'exams',at:'.pagebar [data-action="exam-new"]',see:'#sheet form select[name="type"]',
      title:'记下一场考试',ask:'点「录入考试」，打开成绩记录。',tell:'EJU、托福、雅思和 N1 都按考次记录。还没出分也能先记考试日期，等成绩单到了再补。'},
    {id:'practice',page:'exams',at:'[data-action="practice-new"]',see:'#sheet [name="topic"]',
      title:'给面试留点时间',ask:'点练习本里的「安排练习」。',tell:'在练习主题里选「学校面试」，再填日期和关联的志望。练完可以回来记下哪句话卡住了。'},
    {id:'calendar',page:'desk',at:()=>document.querySelector('#calendar .day.marked')||document.querySelector('#calendar .day.today')||document.querySelector('#calendar .day'),see:'#calendar .cal-summary > strong',
      title:'看看那天的安排',ask:s=>'点亮起来的 '+s.target.querySelector('.day-number').textContent+' 号。',tell:'这一天的安排就在日期下面。咖啡杯是你自己记的，鼠尾草是志望路线带来的校方日程。'},
    {id:'archive',page:'desk',at:'#archive-button',see:'#sheet [data-action="export"]',
      title:'收好自己的手帐',ask:'最后，点页顶的手帐按钮。',tell:'这里可以切换入学年度，也能把当前年度的手帐导出，换设备后再导入。今天就逛到这里，我送你回刚才那一页。'}
  ];
  let run=null,ownHash=false;
  const find=value=>typeof value==='string'?document.querySelector(value):value;
  const value=(setting,state)=>typeof setting==='function'?setting(state):setting;
  const record=s=>Kazami.read().schools.find(item=>item.directory?.programId===s.program.id);
  const prevent=event=>{event.preventDefault();event.stopImmediatePropagation();};
  const commands=s=>[...s.view.card.querySelectorAll('button:not([hidden])')];
  function route(href){
    if(href===location.href)return;
    const prev=location.href;ownHash=true;
    try{history.replaceState(history.state,'',href);window.dispatchEvent(new HashChangeEvent('hashchange',{oldURL:prev,newURL:href}));}
    finally{ownHash=false;}
  }
  function go(page){const url=new URL(location.href);url.hash=page;route(url.href);}

  function release(s){
    for(const el of s.inert)el.inert=false;
    s.inert.clear();
    if(s.described){
      const {el,old}=s.described;
      if(old===null)el.removeAttribute('aria-describedby');else el.setAttribute('aria-describedby',old);
      s.described=null;
    }
  }
  // Exclude whole branches, while preserving the actual target and the guide in the accessibility tree.
  function restrict(s){
    release(s);
    const kept=new Set(),parents=new Set();
    for(const leaf of [s.view.root,s.anchor].filter(Boolean)){
      for(let node=leaf;node&&node!==document.body;node=node.parentElement){
        kept.add(node);if(node.parentElement)parents.add(node.parentElement);
      }
    }
    for(const parent of parents)for(const child of parent.children){
      if(kept.has(child)||child.inert||!(child instanceof HTMLElement)||child.matches('script,style,link'))continue;
      s.inert.add(child);child.inert=true;
    }
    if(s.phase==='act'&&s.target){
      const el=s.target,old=el.getAttribute('aria-describedby');
      s.described={el,old};
      el.setAttribute('aria-describedby',[old,'cafe-tour-count cafe-tour-line'].filter(Boolean).join(' '));
    }
  }
  function focus(s){
    const el=s.phase==='act'?s.target:s.view.next;
    el?.focus({preventScroll:true});
  }
  function resolve(s){
    const step=steps[s.index];
    if(s.phase==='act')return find(value(step.at,s));
    return find(value(step.see,s))||document.querySelector('#sheet[open] #sheet-title')||s.target;
  }
  function draw(s,recenter=true){
    if(run!==s)return;
    layout.attach(s.view);
    const step=steps[s.index],phase=s.phase,anchor=resolve(s);
    if(!anchor?.isConnected||!anchor.getClientRects().length){
      s.anchor=null;release(s);
      s.view.root.dataset.phase='waiting';
      s.view.root.querySelector('#cafe-tour-line').textContent='我在翻这一页……';
      s.view.next.hidden=true;
      if(++s.retries<5)s.retry=requestAnimationFrame(()=>draw(s));
      else finish();
      return;
    }
    s.retries=0;s.anchor=anchor;
    if(phase==='act'){
      s.target=anchor;
      if(step.id==='search'){anchor.readOnly=true;anchor.inputMode='none';}
    }
    const {root,next}=s.view;
    root.dataset.step=step.id;root.dataset.phase=phase;
    root.querySelector('#cafe-tour-count').textContent=(s.index+1)+' / '+steps.length;
    root.querySelector('#cafe-tour-heading').textContent=step.title;
    root.querySelector('#cafe-tour-line').textContent=value(phase==='act'?step.ask:step.tell,s);
    next.hidden=phase!=='explain';next.textContent=s.index===steps.length-1?'回到我的手帐':'继续';
    restrict(s);
    if(recenter)layout.centerOn(anchor);
    layout.position(s.view,anchor);
  }
  function show(s,index){
    s.busy=true;release(s);
    document.querySelector('#shiori-bookmark[open]')?.close();
    const step=steps[index];
    if(!step.keepSheet&&document.querySelector('#sheet').open)Desk.close();
    if(Desk.page!==step.page)go(step.page);
    s.index=index;s.phase='act';s.target=null;s.anchor=null;s.retries=0;
    draw(s);s.busy=false;
    if(run===s)focus(s);
  }
  function schedule(s,recenter=false){
    if(run!==s)return;
    s.recenter||=recenter;
    if(s.pending)return;
    s.pending=requestAnimationFrame(()=>{
      s.pending=0;
      if(run!==s||s.busy)return;
      if(!s.anchor?.isConnected){draw(s);focus(s);}
      else{
        if(s.recenter)layout.centerOn(s.anchor);
        layout.position(s.view,s.anchor);
      }
      s.recenter=false;
    });
  }
  function completeAction(s){
    if(run!==s||s.phase!=='act')return;
    const step=steps[s.index];
    step.after?.(s);
    s.phase='explain';s.busy=false;s.submitForm=null;
    draw(s);focus(s);
  }
  function activate(s,event){
    const step=steps[s.index],el=s.target;
    s.busy=true;s.submitForm=el.form||null;
    release(s);
    if(step.perform){
      prevent(event);step.perform(el,s);
    }else if(el.matches('a[href^="#"]')){
      // Use the normal application router without filling the user's browser history with tour pages.
      prevent(event);route(el.href);
    }
    // Native button handlers, form submission and the <details> default action must run first.
    s.afterClick=setTimeout(()=>completeAction(s),0);
  }
  function finish(restore=true){
    const s=run;if(!s)return;
    run=null;s.abort.abort();s.changes.disconnect();s.sizing?.disconnect();
    cancelAnimationFrame(s.pending);cancelAnimationFrame(s.retry);clearTimeout(s.afterClick);
    release(s);s.view.root.remove();document.querySelector('#shiori-bookmark[open]')?.close();Desk.close();
    for(const restoreState of s.restore)restoreState();
    document.documentElement.classList.remove('cafe-tour-running');
    if(!restore){Desk.render();return;}
    if(location.href!==s.href)route(s.href);else Desk.render();
    [...document.querySelectorAll('#main details')].forEach((node,i)=>{node.open=s.openDetails.has(i);});
    const toast=document.querySelector('#toast');if(toast)toast.hidden=true;
    const returnFocus=()=>{
      if(run)return;
      window.scrollTo(s.x,s.y);
      (s.opener?.isConnected?s.opener:document.querySelector('#cafe-tour-start'))?.focus({preventScroll:true});
    };
    returnFocus();requestAnimationFrame(()=>{returnFocus();window.dispatchEvent(new Event('cafe-tour-ended'));});
  }
  function start(opener){
    if(run||document.querySelector('dialog[open]'))return false;
    const result=UniversityDirectory.search(sampleQuery).find(row=>row.school.id==='utokyo');
    const program=result?.programs.find(p=>{
      const links=UniversityDirectory.linksForYear(p,Kazami.entryYear);
      return p.selectable&&(!links.length||new Set(links.map(l=>l.offeringId)).size===1&&links.some(UniversityDirectory.exactRouteLink));
    });
    if(!program)return false;
    const s={view:layout.mount(),program,opener,href:location.href,x:scrollX,y:scrollY,index:0,phase:'act',
      wasSelected:Kazami.read().schools.some(item=>item.directory?.programId===program.id),
      openDetails:new Set([...document.querySelectorAll('#main details')].flatMap((node,i)=>node.open?[i]:[])),
      abort:new AbortController(),inert:new Set(),busy:true,pending:0,recenter:false};
    run=s;
    s.restore=[Kazami.beginRehearsal(),DirectoryUI.beginRehearsal(),IslandHours.beginRehearsal(),Desk.beginRehearsal()];
    document.documentElement.classList.add('cafe-tour-running');
    const signal=s.abort.signal;
    const on=(node,type,fn,opts={})=>node.addEventListener(type,fn,{signal,capture:true,...opts});
    const inCard=el=>s.view.card.contains(el);
    const isTarget=el=>s.phase==='act'&&!s.busy&&s.target?.contains(el);
    on(window,'click',e=>{
      const cmd=e.target.closest?.('[data-tour-command]');
      if(cmd&&inCard(cmd)){
        prevent(e);
        if(cmd.dataset.tourCommand==='end')finish();
        else if(!s.busy&&s.phase==='explain'&&!cmd.hidden){if(s.index+1===steps.length)finish();else show(s,s.index+1);}
        return;
      }
      if(!isTarget(e.target)||e.button!==0||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey){prevent(e);return;}
      activate(s,e);
    });
    for(const type of ['pointerdown','pointerup','mousedown','mouseup','touchstart','contextmenu','auxclick','dblclick','wheel','touchmove']){
      on(window,type,e=>{
        if(inCard(e.target))return;
        if(type==='wheel'||type==='contextmenu'||type==='auxclick'||type==='dblclick'||!isTarget(e.target))prevent(e);
      },{passive:false});
    }
    on(window,'submit',e=>{if(!s.busy||!s.submitForm||s.submitForm!==e.target)prevent(e);});
    on(window,'change',e=>{
      if(isTarget(e.target)&&e.target.matches('[data-blend-range]'))activate(s,e);
    });
    on(window,'keydown',e=>{
      if(e.key==='Escape'){prevent(e);finish();return;}
      if(e.key==='Tab'){
        prevent(e);
        const list=s.phase==='act'&&s.target?[s.target,...commands(s)]:commands(s);
        const i=list.indexOf(document.activeElement),n=list.length;
        list[(i+(e.shiftKey?-1:1)+n)%n]?.focus({preventScroll:true});return;
      }
      if(e.metaKey||e.ctrlKey)return;
      if(s.busy||(!isTarget(e.target)&&!inCard(e.target))){prevent(e);return;}
      if(isTarget(e.target)&&steps[s.index].id==='search'&&['Enter',' '].includes(e.key)){
        prevent(e);s.target.click();return;
      }
      if(['PageUp','PageDown','Home','End','ArrowUp','ArrowDown','ArrowLeft','ArrowRight',' '].includes(e.key)
          &&!e.target.matches('input[type="range"]')&&!([' '].includes(e.key)&&e.target.matches('button,summary'))){prevent(e);}
    });
    on(window,'focusin',e=>{
      if(s.busy||!s.anchor||inCard(e.target)||isTarget(e.target))return;
      e.stopImmediatePropagation();focus(s);
    });
    on(window,'resize',()=>schedule(s,true));
    if(window.visualViewport)on(visualViewport,'resize',()=>schedule(s,true));
    on(window,'scroll',()=>schedule(s),{passive:true});
    on(window,'hashchange',()=>{if(!ownHash)finish(false);});
    on(window,'pagehide',()=>finish(false));
    s.changes=new MutationObserver(()=>{if(!s.busy&&!s.anchor?.isConnected)schedule(s,true);});
    for(const panel of document.querySelectorAll('#main,#sheet-body'))s.changes.observe(panel,{childList:true,subtree:true});
    if(window.ResizeObserver){s.sizing=new ResizeObserver(()=>schedule(s));s.sizing.observe(s.view.card);}
    if(Desk.page==='desk')Desk.render();
    show(s,0);return true;
  }
  document.querySelector('#cafe-tour-start').addEventListener('click',e=>start(e.currentTarget));
  return {start,end:finish,get active(){return !!run;}};
})();
