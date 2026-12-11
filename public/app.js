'use strict';
window.Desk = (() => {
  const K=Kazami, U=KazamiUI;
  const {icon,esc,action,badge,kindLabel,kindIcon,dueText,emptyPanel,titleOf}=U;
  const H=SageHome, R=ScoreRules, Island=IslandDesk;
  const nav=[['desk','cup','窗边手帐'],['directory','search','大学名录'],['schools','campus','志望校册'],['exams','pen','考试与练习']];
  let book=K.read(), tab='all',showDone=false,expanded=false,starOnly=false,query='',examTab='全部',ear=0;
  let chosenDay=K.today(), month=chosenDay.slice(0,7);
  let timer, lastFocus, clockTimer;
  let lastDate=chosenDay;
  const main=document.querySelector('#main'), dialog=document.querySelector('#sheet');
  const page=()=>nav.find(n=>n[0]===location.hash.slice(1))?.[0]||'desk';
  const schoolName=id=>book.schools.find(s=>s.id===id)?.name||'通用';
  function toast(msg){const box=document.querySelector('#toast');box.textContent=msg;box.hidden=false;clearTimeout(timer);timer=setTimeout(()=>box.hidden=true,3200);}
  function modal(title,html){
    if(!dialog.open)lastFocus=document.activeElement;
    document.querySelector('#sheet-title').textContent=title;document.querySelector('#sheet-body').innerHTML=html;
    const x=dialog.querySelector('[data-action="close"]');x.innerHTML=icon('close',19);
    if(!dialog.open)dialog.showModal();dialog.scrollTop=0;
    const first=dialog.querySelector('[autofocus]');if(first)first.focus({preventScroll:true});else x.focus({preventScroll:true});
  }
  function close(){if(dialog.open)dialog.close();}
  dialog.addEventListener('close',()=>{if(lastFocus?.isConnected)lastFocus.focus({preventScroll:true});});
  dialog.addEventListener('click',e=>{if(e.target!==dialog)return;const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close();});
  function sorted(records){return [...records].sort((a,b)=>(a.due||'9999').localeCompare(b.due||'9999') || ['todo','practice','wait'].indexOf(a.kind)-['todo','practice','wait'].indexOf(b.kind) || a.title.localeCompare(b.title,'zh-CN'));}
  function agendaRows(){
    const list=book.tasks.map(t=>({...t,act:'task-view',key:t.id,calendarSource:'personal',meta:t.schoolId?schoolName(t.schoolId):(t.topic||'个人手帐')}));
    for(const s of book.schools){
      const open=s.stage==='准备出愿' || (s.stage==='合格'&&s.deadlineKind==='入学手续截止');
      if(s.deadline && open && s.deadlineKind==='材料必着' && s.lead && !s.mailed)list.push({key:'post-'+s.id,id:s.id,kind:'todo',act:'school-view',title:'建议寄出材料',meta:s.name+' · 个人倒推',due:K.shift(s.deadline,-s.lead),calendarSource:'personal',system:true});
      if(s.deadline && open)list.push({key:'deadline-'+s.id,id:s.id,kind:'todo',act:'school-view',title:s.deadlineKind,meta:s.name+' · '+(s.deadlineTime?s.deadlineTime+' JST':s.faculty),due:s.deadline,calendarSource:'school',system:true});
      if(s.interview && s.interviewState!=='已参加' && !['结束申请','入学手续完成'].includes(s.stage))list.push({key:'interview-'+s.id,id:s.id,kind:s.interviewState==='学校预告'?'wait':'todo',act:'school-view',title:s.interviewState==='学校预告'?'校方面试预告':'参加学校面试',meta:s.name+(s.time?' · '+s.time+' JST':''),due:s.interview,calendarSource:'school',system:true});
    }
    const official=ExamRegistration.events(book);
    const onCalendar=new Set(official.map(item=>item.examRecordId).filter(Boolean));
    for(const e of book.exams){
      if(!e.date||!ExamRegistration.registered(e)||onCalendar.has(e.id))continue;
      const listed=e.officialId?ExamRegistration.lookup(e.officialId,book):null;
      const needsCheck=listed&&(listed.reviewPending||listed.withdrawn||listed.date!==e.date);
      const desc=e.type==='EJU'?K.sessionName(e.session):e.type==='TOEFL'?e.format:R.typeName(e);
      const days=K.dayDelta(e.date);
      list.push({id:e.id,key:'exam-'+e.id,kind:'todo',act:'exam-view',title:'参加 '+e.type+' 考试',
        meta:[desc,e.phase,needsCheck?'个人登记日期，待与准考证核对':''].filter(Boolean).join(' · '),
        due:e.date,calendarSource:'exam',system:true,officialExam:true,desk:!needsCheck&&e.phase==='已报名'&&days>=0&&days<=7});
    }
    list.push(...DirectorySchedule.events(book),...official,...CafeHandbook.events());
    return sorted(list);
  }
  function taskRow(t) {
    const done=!!t.done;
    const label=t.kind==='wait'?'等消息':kindLabel[t.kind];
    return '<div class="task-row '+(done?'finished':'')+'"><button type="button" class="task-main" data-action="'+esc(t.act||'task-view')+'" data-id="'+esc(t.id)+'"><span class="tile-icon '+esc(t.kind)+'">'+icon(t.system?(t.key?.startsWith('interview')?'mic':'calendar'):kindIcon[t.kind],21)+'</span><span><span class="task-title">'+esc(t.title)+'</span><span class="task-meta"><span>'+label+'</span><i class="sep"></i><span>'+esc(t.meta||schoolName(t.schoolId))+'</span></span></span></button><span class="due '+(t.due&&K.dayDelta(t.due)<=0&&!done?'soon':'')+'">'+esc(dueText(t.due,done))+'</span>'+
      (t.system?action(t.act,'',{id:t.id,cls:'icon-btn',icon:'notes',size:16,aria:'查看'+t.title}):
      '<button type="button" class="round-check '+(done?'done':'')+'" data-action="toggle-task" data-id="'+esc(t.id)+'" aria-label="'+esc((done?'重新打开':'完成')+'「'+t.title+'」')+'">'+(done?icon('check',15):'')+'</button>')+'</div>';
  }
  function tabs(items,active,act){return '<div class="tabs">'+items.map(([value,label,count])=>'<button type="button" class="chip '+(value===active?'active':'')+'" aria-pressed="'+(value===active)+'" data-action="'+act+'" data-id="'+esc(value)+'">'+esc(label)+(count!=null?'<span class="tab-count">'+count+'</span>':'')+'</button>').join('')+'</div>';}
  const section=(name,label)=>'<div class="section-title">'+icon(name,22)+'<h2>'+esc(label)+'</h2></div>';
  const pendingOnDesk=(t,day=K.today())=>!t.done&&(!t.officialExam||t.desk)&&(!t.catalogEvent||(!t.preview&&!t.archived&&t.handling.actionable&&t.due>=day));
  const dueToday=()=>{const day=K.today();return agendaRows().filter(item=>pendingOnDesk(item,day)&&item.due===day).length;};
  function taskPanel(){
    const records=agendaRows(),day=K.today(),pending=records.filter(t=>pendingOnDesk(t,day)),done=records.filter(t=>t.done && (tab==='all'||t.kind===tab));
    const rows=pending.filter(t=>tab==='all'||t.kind===tab);const visible=expanded?rows:rows.slice(0,4);
    return '<section class="panel agenda"><div class="panel-head">'+section('notes','书桌待办')+action('task-new','添加待办',{cls:'text-btn',icon:'plus'})+'</div>'+
    tabs([['all','全部',pending.length],['todo','手续'],['practice','练习'],['wait','等消息']],tab,'task-filter')+
    (visible.length?'<div class="tasklist">'+visible.map(taskRow).join('')+'</div>':emptyPanel('这格便笺空着，想起要办的事就来记一笔。'))+
    (rows.length>4?'<button class="finished-toggle" data-action="expand-tasks">'+esc(expanded?'收起列表':'展开其余 '+(rows.length-4)+' 项')+'</button>':'')+
    (done.length?'<button class="finished-toggle" data-action="show-done">'+icon('check',14)+(showDone?'收起已完成':'查看已完成')+' · '+done.length+'</button>'+(showDone?'<div class="tasklist">'+done.map(taskRow).join('')+'</div>':''):'')+'</section>';
  }
  function readerChoice(){
    const day=K.today(),list=agendaRows().filter(t=>pendingOnDesk(t,day));
    if(!list.length)return {line:'今天的便笺还是空白。想先记哪件事？铅笔在我这儿。',item:null};
    const item=list[ear%list.length], when=item.due===K.today()?'今天':item.due?K.dateLabel(item.due):'';
    const lines={todo:'“'+(when?when+'的':'')+'「'+item.title+'」，我替你夹了书签。”',practice:'“练习本翻好了，要从「'+item.title+'」开始吗？”',wait:'“'+(when?when+'再翻到这里，':'我先把它留在这一页。')+'看看「'+item.title+'」有没有回音。”'};
    return {item,line:lines[item.kind],count:list.length};
  }
  function dailyContent(){
    const day=K.today(),now=Date.now(),weekday=new Intl.DateTimeFormat('zh-CN',{weekday:'short',timeZone:'Asia/Tokyo'});
    const open=agendaRows().filter(item=>pendingOnDesk(item,day)&&item.kind!=='wait'&&item.due);
    const strict=new Set(['online_submission','submit_online_by','pay_online_by','payment','request_by','must_arrive','hand_delivery','respond_by','online_form_creation']);
    const priority=it=>it.catalogEvent?it.handling.priority:it.act==='school-view'?2:it.kind==='practice'?5:3;
    const bucket=days=>days===0?0:days>0&&days<=3?1:days<0?2:days<=7?3:4;
    const waiting=open.filter(it=>!it.catalogEvent||!strict.has(it.event.cutoff_type)||it.event.precision==='date'||Date.parse(it.event.at.length===16?it.event.at+':00+09:00':it.event.at)>=now)
      .map(it=>({it,days:K.dayDelta(it.due,day)})).sort((a,b)=>bucket(a.days)-bucket(b.days)||a.it.due.localeCompare(b.it.due)||priority(a.it)-priority(b.it)||
        (a.it.event?.at||'').localeCompare(b.it.event?.at||'')||a.it.key.localeCompare(b.it.key));
    let words,control;
    const next=waiting[0];
    if(next){
      const {it,days}=next,when=days===0?'今天':days===1?'明天':days>1&&days<=7?weekday.format(new Date(it.due+'T12:00:00+09:00')):K.dateLabel(it.due);
      const stamp=it.catalogEvent&&it.event.precision!=='date'?' '+it.event.at.slice(11,16)+'（日本时间）':'';
      const schools=new Set(waiting.filter(x=>x.days>=0&&x.days<=7&&x.it.catalogEvent&&strict.has(x.it.event.cutoff_type)).map(x=>x.it.route.institutionId));
      const school=it.name||(it.schoolId?schoolName(it.schoolId):'');
      const title=(school?school+'的':'')+'「'+(it.mailed?'确认材料送达':it.title)+'」';
      const due=when+stamp,code=it.event?.code;
      if(days<0)words='你在'+when+'留下的'+title+'还没勾上。要翻开看一眼吗？';
      else if(code==='documents_arrive')words=school+'的材料须在'+due+'送达。'+(it.mailed?'你已经寄出了，今天可以查一下投递进度。':'我把寄送说明夹在这里了。');
      else if(it.event?.cutoff_type==='online_form_creation')words=school+'的网上志愿票制作截止于'+due+'。我把校方那一页夹好了。';
      else if(code==='fee_close'||code==='fee_payment')words=school+'的检定料缴费期限是'+due+'，我把日期记在这里了。';
      else words=due+'，你有一项'+title+'。要一起翻开看看吗？';
      if(schools.size>1&&it.catalogEvent&&days<=7)words='未来七天有 '+schools.size+' 所志望校要办手续。'+words;
      control=action(it.act||'task-view',it.catalogEvent?'查看日程':it.kind==='practice'?'打开练习':'查看安排',{id:it.id,cls:'daily-link'});
    }else if(!book.schools.length){
      words='窗边还有空位。想去哪所大学？挑好专业和招生路线，我来把已核实的日子夹进手帐。';
      control='<a class="daily-link" href="#directory">找第一所大学</a>';
    }else{
      const wanted=book.schools.find(s=>s.id===book.prefs.wish)||book.schools.find(s=>!['结束申请','入学手续完成'].includes(s.stage));
      const unverified=wanted?.directory&&!wanted.directory.routes.length;
      words=unverified?'今天手帐上没有要办的手续。'+wanted.name+'的 '+book.entryYear+' 入学要项还待核对，要一起翻翻校方资料吗？':'今天的手续栏空着。要不要趁咖啡还热，翻翻你的志望？';
      control=unverified?action('school-view','查看志望资料',{id:wanted.id,cls:'daily-link'}):'<a class="daily-link" href="#schools">翻开志望校册</a>';
    }
    const prompt=ExamRegistration.reminder(book,now);
    const showExam=prompt&&(!next||next.days>3||next.it.officialExam);
    if(showExam){
      words=prompt.words;
      control=action('official-detail','看看这一场',{id:prompt.row.id,cls:'daily-link'});
    }
    const edition=CafeBookmark.edition(),current=CafeHandbook.current();
    const memo=current?.day===edition?current:null;
    if(memo){
      words=memo.note;
      if(showExam){
        words+='\n'+prompt.words;
        control=action('official-detail','查看这场考试',{id:prompt.row.id,cls:'daily-link'});
      }else if(!next||next.it.due!==memo.day){
        control=action('dir-cal-date','翻开当天日历',{id:memo.day,cls:'daily-link'});
      }
    }
    const announcements=memo?.news?.length?action('weekly-messages','查看公告原文',{cls:'daily-link'}):'';
    const routes=memo?.routeChoices?.length?action('bulletin-routes','选择招生路线',{cls:'daily-link'}):'';
    return {day:edition,words,control,announcements,routes};
  }
  function dailyNote(){
    const note=dailyContent();
    return '<aside id="shiori-daily" class="daily-slip home-bookmark" aria-labelledby="daily-heading"><img class="slip-mark" src="assets/shiori-daily-mark.webp" alt="">'+
      '<div class="slip-text"><h2 id="daily-heading">栞的今日便笺 <small>'+esc(K.dateLabel(note.day))+'</small></h2>'+
      '<p class="shiori-daily-copy">'+esc(note.words)+'</p>'+CafeHandbook.mark()+'</div>'+
      '<div class="slip-actions"><button type="button" data-action="reader-note" aria-haspopup="dialog" class="daily-link">'+icon('leaflet',16)+'读书签</button>'+note.control+note.announcements+note.routes+'</div></aside>';
  }
  const calendarSources = {
    personal:{name:'个人安排',stamp:'coffee-stamp'},
    school:{name:'校方资料',stamp:'sage-stamp'},
    exam:{name:'考试日程',stamp:'exam-stamp'}
  };
  function calendarStamp(source,size) {
    return '<span aria-hidden="true" class="calendar-stamp stamp-' + source + '">' + icon(calendarSources[source].stamp,size) + '</span>';
  }
  function calendar() {
    const first=new Date(month+'-01T12:00:00Z'), offset=(first.getUTCDay()+6)%7;
    const days=new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth()+1,0)).getUTCDate();
    const byDate=new Map(), today=K.today();
    for(const item of agendaRows()) {
      if(item.done&&!item.catalogEvent || !item.due || !item.due.startsWith(month+'-')) continue;
      if(!byDate.has(item.due)) byDate.set(item.due,[]);
      byDate.get(item.due).push(item);
    }
    let grid=['一','二','三','四','五','六','日'].map(x=>'<span class="weekday">'+x+'</span>').join('')+'<span></span>'.repeat(offset);
    for(let n=1;n<=days;n++) {
      const date=month+'-'+String(n).padStart(2,'0'), items=byDate.get(date)||[];
      const sources=Object.keys(calendarSources).map(key=>({key,count:items.filter(item=>item.calendarSource===key).length})).filter(s=>s.count);
      const label=[K.dateLabel(date),...sources.map(s=>s.count+' 项'+calendarSources[s.key].name)].join('，');
      const stamps=sources.map(s=>calendarStamp(s.key,32)).join('');
      grid+='<button type="button" class="day'+(date===today?' today':'')+(date===chosenDay?' chosen':'')+(stamps?' marked':'')+'" data-action="cal-day" data-id="'+date+
        '" aria-label="'+esc(label)+'" aria-pressed="'+(date===chosenDay)+'"'+(date===today?' aria-current="date"':'')+'>'+
        (stamps?'<span class="day-stamps'+(sources.length>1?' mixed stamps-'+sources.length:'')+'" aria-hidden="true">'+stamps+'</span>':'')+
        '<span class="day-number">'+n+'</span></button>';
    }
    const legend=Object.entries(calendarSources).map(([key,source])=>'<span>'+calendarStamp(key,19)+source.name+'</span>').join('');
    const events=byDate.get(chosenDay)||[];
    const details=events.map(item=>{
      const mark=item.catalogEvent&&item.handling.actionable&&!item.preview&&!item.archived;
      const status=item.done&&item.catalogEvent?item.handling.doneLabel:'';
      const toggle=mark?'<button type="button" class="cal-mark" data-action="'+(item.done?'dir-reopen':'dir-complete')+'" data-id="'+esc(item.id)+'" data-progress-key="'+esc(item.progressKey)+'" aria-label="'+esc((item.done?'撤销':'标记'+item.handling.doneLabel)+' · '+item.title)+'">'+esc(item.done?'撤销':'标记'+item.handling.doneLabel)+'</button>':'';
      return '<div class="cal-entry"><button type="button" class="cal-event" data-action="'+esc(item.act)+'" data-id="'+esc(item.id)+
        '" aria-label="'+esc([calendarSources[item.calendarSource].name,item.title,item.meta,status].filter(Boolean).join('，'))+'">'+
        calendarStamp(item.calendarSource,18)+'<span>'+esc(item.title)+' · '+esc(item.meta)+(status?' <b class="cal-done">'+esc(status)+'</b>':'')+'</span></button>'+toggle+'</div>';
    }).join('');
    const prompt=ExamRegistration.reminder(book);
    const nudge=prompt?'<div class="reg-calendar-note">'+icon('bell',16)+'<span>'+esc(prompt.words)+'</span>'+action('official-detail','看看',{id:prompt.row.id,cls:'text-btn'})+'</div>':'';
    return '<section id="calendar" tabindex="-1" class="panel calendar"><div class="panel-head">'+section('calendar','岛上日历')+'<span class="calendar-tools">'+action('exam-hub','考试报名',{cls:'text-btn',icon:'exam-stamp',size:17})+action('cal-today','今天',{cls:'text-btn'})+'</span>'+
      '</div><div class="calendar-bar"><strong>'+first.getUTCFullYear()+' 年 '+(first.getUTCMonth()+1)+' 月</strong><span>'+
      action('cal-move','',{id:'-1',cls:'icon-btn',icon:'previous',aria:'上个月'})+action('cal-move','',{id:'1',cls:'icon-btn',icon:'chevron',aria:'下个月'})+
      '</span></div><div class="cal-grid">'+grid+'</div><div class="cal-legend" aria-label="日历图例">'+legend+
      '</div><div class="cal-summary"><strong>'+esc(K.dateLabel(chosenDay))+' · '+(events.length?events.length+' 件安排':'暂无安排')+'</strong>'+details+'</div>'+nudge+'</section>';
  }
  function schoolList(){
    return DirectoryUI.mine(book,query,starOnly);
  }
  const pagehead=(title,sub,btn)=>'<div class="pagebar"><div><h1 class="page-title">'+title+'</h1><p>'+esc(sub)+'</p></div>'+btn+'</div>';
  function schoolsPage(){return pagehead('志望校册','挑一所大学翻开，看看你收藏的专业各自要准备什么。',action('school-new','从大学名录选专业',{cls:'primary',icon:'search'}))+
    '<section class="paper-leaf leaf-star school-folio" aria-label="我的志望"><div class="page-tools">'+action('brew-open','调配志望',{cls:'brew-entry',icon:'cup'})+tabs([['all','全部学校',new Set(book.schools.map(UniversityDirectory.groupKey)).size],['star','重点志望']],starOnly?'star':'all','school-filter')+'<label class="searchfield">'+icon('search',17)+'<input id="school-query" aria-label="查找已选大学或专业" placeholder="查找已选大学或专业" value="'+esc(query)+'"></label></div><div id="school-list">'+schoolList()+'</div></section>';}
  function examCard(e){
    const key=R.examKey(e), matches=book.schools.filter(s=>R.matchExam(s,e)?.pass), val=H.scoreDisplay(e);
    return '<article class="exam-entry"><div class="card-top"><span class="tile-icon">'+icon(H.groupIcon(key),24)+'</span><div><h3>'+esc(R.typeName(e))+'</h3><small>'+esc(H.examStamp(e))+'</small></div>'+badge(e.phase,'green')+'</div><div class="miniline"><b>'+esc(val.value)+(val.max?' / '+esc(val.max):'')+'</b><span>'+esc(val.caption)+' · '+matches.length+' 个志望可用</span></div><div class="card-actions">'+action('exam-view','查看考次',{id:e.id,icon:'notes'})+action('exam-edit','编辑',{id:e.id,cls:'text-btn',icon:'pen',size:14})+'</div></article>';
  }
  function examsPage(){
    const english=EnglishView.selected(book);
    const records=book.exams.filter(e=>{
      const family=EnglishView.family(e);
      if(family)return (examTab==='全部'||examTab==='英语')&&family===english;
      return examTab==='全部'||e.type===examTab;
    }).sort(R.newest);
    const prs=sorted(book.tasks.filter(t=>t.kind==='practice')).sort((a,b)=>Number(a.done)-Number(b.done));
    return pagehead('考试与练习','报名、成绩和想再试一次的题，都收在这本手帐里。','<div class="reg-page-actions">'+action('exam-hub','考试报名',{cls:'button',icon:'exam-stamp'})+action('exam-new','录入考试',{cls:'primary',icon:'plus'})+'</div>')+
    CafeJournal.shelf(true)+'<div class="study-pages"><section class="paper-leaf leaf-coffee exam-folio"><div class="folio-heading">'+section('exam-stamp','考试记录')+'</div>'+
    '<div class="page-tools">'+tabs([['全部','全部考试'],['EJU','EJU'],['英语','英语'],['N1','JLPT N1'],['其他','其他']],examTab,'exam-filter')+(['全部','英语'].includes(examTab)?'<div class="exam-english-choice"><span>英语 · '+(english==='ielts'?'雅思':'托福')+'</span>'+EnglishView.toggle(english,'exams')+'</div>':'')+'</div>'+
    (records.length?'<div class="exam-entries">'+records.map(examCard).join('')+'</div>':emptyPanel('这里还没有考次。报名后，栞会把考试那天圈进日历。',action('exam-new','录入考次',{icon:'plus'})))+'</section>'+
    '<section class="paper-leaf leaf-herb practice-folio"><div class="folio-heading">'+section('pen','练习本')+action('practice-new','安排练习',{cls:'text-btn',icon:'plus'})+'</div>'+(prs.length?'<div class="tasklist">'+prs.map(t=>taskRow({...t,meta:t.schoolId?schoolName(t.schoolId):t.topic||'个人练习'})).join('')+'</div>':emptyPanel('这页还空着。下一次想练什么？'))+'</section></div>';
  }
  function render(){
    book=K.read();CafeHandbook.onView();const p=page();document.title='鼠尾草咖啡厅 · '+nav.find(n=>n[0]===p)[2];
    document.body.dataset.page=p;
    document.querySelector('#main-nav').innerHTML=nav.map(n=>'<a class="nav-link '+(p===n[0]?'active':'')+'" '+(p===n[0]?'aria-current="page" ':'')+'href="#'+n[0]+'">'+icon(n[1],18)+n[2]+'</a>').join('');
    document.querySelector('#archive-button').innerHTML=icon('layers',16)+(K.mode==='demo'?'体验手帐':'我的手帐')+' · '+book.entryYear;
    const demoNote=K.mode==='demo'?'<p class="notice-bar">'+book.entryYear+' 年入学体验手帐 · 学校来自真实名录。成绩、练习和志望选择是模拟记录。</p>':'';
    const desk=p==='desk';main.innerHTML=demoNote+(K.issue?'<div role="status" class="notice-bar">'+esc(K.issue)+'</div>':'')+(desk?dailyNote()+Island.windowPanel(dueToday())+'<div class="cafe-dashboard">'+H.scores(book)+Island.readerPanel()+H.rank(book)+H.wish(book)+CafeBlackboard.panel()+taskPanel()+calendar()+'</div>':p==='directory'?DirectoryUI.page():p==='schools'?schoolsPage():examsPage());
    if(p==='directory')DirectoryUI.refresh();
    Island.sync();
  }
  const dispatch={
    ...ExamRegistration.handlers, ...StudyJournal.handlers,
    'bulletin-routes':()=>CafeHandbook.chooseRoutes(),'bulletin-pick':id=>CafeHandbook.pickRoute(id),'weekly-detail':id=>CafeHandbook.sources(id),'weekly-messages':()=>CafeHandbook.sources(''),
    'opening-replay':(_id,button)=>CafeOpening.play(button),
    'goto-blackboard':CafeBlackboard.jump,
    'english-switch':(kind,el)=>EnglishView.move(kind,el.dataset.place,el.dataset.route||''),
    close, 'task-filter':v=>{tab=v;expanded=false;showDone=false;render();},'show-done':()=>{showDone=!showDone;render();},'expand-tasks':()=>{expanded=!expanded;render();},
    'school-filter':v=>{starOnly=v==='star';render();},'exam-filter':v=>{examTab=v;render();},'goto-calendar':()=>{document.querySelector('#calendar')?.focus({preventScroll:true});document.querySelector('#calendar')?.scrollIntoView({block:'center'});},
    'cal-move':v=>{const d=new Date(month+'-01T12:00:00Z');d.setUTCMonth(d.getUTCMonth()+Number(v));month=d.toISOString().slice(0,7);chosenDay=month+'-01';updateCal();},
    'cal-day':v=>{chosenDay=v;updateCal();},'cal-today':()=>{chosenDay=K.today();month=chosenDay.slice(0,7);updateCal();},
    'dir-cal-date':v=>{if(!K.dateOK(v))return;chosenDay=v;month=v.slice(0,7);close();if(page()!=='desk')location.hash='desk';else updateCal();requestAnimationFrame(()=>requestAnimationFrame(()=>document.querySelector('#calendar')?.scrollIntoView({block:'center'})));},
    'dir-event':id=>DirectorySchedule.eventView(id),'dir-conditions':id=>DirectorySchedule.conditionForm(id),
    'dir-complete':(id,el)=>DirectorySchedule.mark(id,true,el.dataset.progressKey),
    'dir-reopen':(id,el)=>DirectorySchedule.mark(id,false,el.dataset.progressKey),
    'dir-mail':(id,el)=>DirectorySchedule.mark(id,'mail',el.dataset.progressKey),
    'dir-unmail':(id,el)=>DirectorySchedule.mark(id,'unmail',el.dataset.progressKey),
    'hour-set':id=>Island.change('period',id),
    'hour-follow':()=>Island.change('follow'),
    'sage-inspect':()=>SageDiscovery.open(),
    'reader-talk':()=>{if(!SageDiscovery.open())Island.talk();},
    'reader-motion':()=>ShioriMotion.toggle(),
    'reader-note':()=>CafeBookmark.open(),
    'reader-task':()=>{
      const {item,line,count}=readerChoice();
      const entry=item?action(item.act,'打开这条记录',{id:item.id,cls:'primary',icon:'book'}):'';
      const another=count>1?action('reader-next','换张便笺',{icon:'leaflet'}):'';
      modal('栞的便笺','<div class="detail">'+Island.noteIntro()+'<p class="copy">'+esc(line)+'</p>'+
        '<div class="detail-actions">'+entry+another+action('task-new','请栞记一件事',{cls:item?'button':'primary',icon:'plus'})+
        action('practice-new','安排练习',{icon:'pen'})+'</div></div>');
    },
    'reader-next':()=>{ear++;dispatch['reader-task']();},
    'toggle-task':v=>{const t=book.tasks.find(r=>r.id===v);if(!t)return;if(!t.done&&t.kind==='practice'){window.Sheets['practice-finish'](v);return;}K.save('tasks',{...t,done:!t.done,finished:t.done?'':new Date().toISOString()});close();render();toast(t.done?'已重新打开':'已收入完成记录');}
  };
  function updateCal(){
    const el=document.querySelector('#calendar');
    if(!el)return;
    const active=document.activeElement, restoreFocus=el.contains(active);
    el.outerHTML=calendar();
    if(restoreFocus){
      const next=document.getElementById('calendar');
      const target=Array.from(next.querySelectorAll('button')).find(b=>b.dataset.action===active.dataset.action && b.dataset.id===active.dataset.id);
      (target||next).focus({preventScroll:true});
    }
  }
  document.addEventListener('click',e=>{const b=e.target.closest('[data-action]');if(!b||b.disabled)return;const fn=dispatch[b.dataset.action]||window.Sheets?.[b.dataset.action];if(fn){e.preventDefault();fn(b.dataset.id||'',b);}});
  document.addEventListener('input',e=>{if(e.target.id==='school-query'){query=e.target.value;document.querySelector('#school-list').innerHTML=schoolList();}});
  window.addEventListener('hashchange',()=>{close();render();window.scrollTo(0,0);});
  function tick(){
    clearTimeout(clockTimer);
    StudyJournal.refresh();
    const scene=IslandHours.view();
    if(scene.date!==lastDate){
      if(chosenDay===lastDate){chosenDay=scene.date;month=chosenDay.slice(0,7);}
      lastDate=scene.date;
      if(page()==='desk'){
        const agenda=document.querySelector('.agenda');
        if(agenda)agenda.outerHTML=taskPanel();
        const count=document.querySelector('.today-count');
        if(count){const due=dueToday();count.textContent=String(due);count.hidden=!due;}
        updateCal();
      }
    }
    if(document.querySelector('[data-window-program]'))DirectoryUI.refreshWindows();
    const slip=document.querySelector('#shiori-daily');
    if(slip){
      const markup=dailyNote();
      const next=document.createElement('template');next.innerHTML=markup;
      if(!slip.isEqualNode(next.content.firstElementChild))slip.replaceWith(next.content.firstElementChild);
    }
    Island.sync(scene);
    clockTimer=setTimeout(tick,60000-Date.now()%60000+20);
  }
  window.addEventListener('storage',event=>{
    if(event.key===IslandHours.storageKey || event.key===null){IslandHours.restore();Island.sync();}
    if(event.key===K.bookKey)render();
  });
  window.addEventListener('cafe-daily-updated',()=>{
    if(page()!=='desk')return;
    Island.syncDescription();
    const slip=document.querySelector('#shiori-daily');if(slip)slip.outerHTML=dailyNote();
    updateCal();const a=document.querySelector('.agenda');if(a)a.outerHTML=taskPanel();
  });
  window.addEventListener('shiori-greetings-updated',()=>Island.syncDescription());
  window.addEventListener('exam-calendar-updated',()=>{if(page()==='desk'){updateCal();const agenda=document.querySelector('.agenda');if(agenda)agenda.outerHTML=taskPanel();}tick();});
  window.addEventListener('pageshow',tick);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick();});
  window.addEventListener('focus',tick);
  window.addEventListener('DOMContentLoaded',()=>{render();tick();});
  function beginRehearsal(){
    const previous={chosenDay,month,query,starOnly};
    chosenDay=K.today();month=chosenDay.slice(0,7);query='';starOnly=false;
    return ()=>{({chosenDay,month,query,starOnly}=previous);};
  }
  return {render,modal,close,toast,schoolName,agendaRows,dailyContent,beginRehearsal,get book(){return book},taskRow,get page(){return page()},setBookMode(v,year){K.select(v,year);tab='all';starOnly=false;query='';examTab='全部';showDone=false;expanded=false;ear=0;chosenDay=K.today();month=chosenDay.slice(0,7);close();render();}};
})();
