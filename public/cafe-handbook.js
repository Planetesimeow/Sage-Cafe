'use strict';
window.CafeHandbook=(()=>{
  const K=Kazami,U=KazamiUI,states=new Map();
  let displayed='',timer;
  const online=()=>CafePractice.allowed()&&!K.rehearsing;
  function state(scope){
    if(!states.has(scope))states.set(scope,{revision:0,sent:'',memo:null,sending:null,dirty:true,failed:false});
    return states.get(scope);
  }
  function projection(b){
    const schools=b.schools.filter(s=>s.directory).map(s=>{
      const d=s.directory;
      const routes=(d.routes||[]).flatMap(id=>{
        const r=DirectoryRoutes.byId[id];
        return r?.route?[{name:r.route,round:r.roundJa||''}]:[];
      });
      if(s.bulletinRoute)routes.push(s.bulletinRoute);
      return {school:d.schoolId,program:d.programId,routes,follow:d.followNew===true};
    });
    const tasks=[],put=(id,title,due,scope='')=>{if(due&&title)tasks.push({id,title,due,scope});};
    const schoolOf=id=>b.schools.find(s=>s.id===id)?.directory?.schoolId||'';
    for(const t of b.tasks)if(!t.done&&t.kind!=='wait')put(t.id,t.title,t.due,schoolOf(t.schoolId));
    for(const s of b.schools){
      const scope=s.directory?.schoolId||'';
      if(s.stage==='准备出愿'||s.stage==='合格'&&s.deadlineKind==='入学手续截止'){
        put('deadline-'+s.id,s.name+' · '+s.deadlineKind,s.deadline,scope);
        if(s.deadline&&s.deadlineKind==='材料必着'&&s.lead&&!s.mailed)put('post-'+s.id,'寄出'+s.name+'的材料',K.shift(s.deadline,-s.lead),scope);
      }
      if(s.interviewState==='已获资格'&&!['结束申请','入学手续完成'].includes(s.stage))put('interview-'+s.id,'参加'+s.name+'面试',s.interview,scope);
    }
    for(const t of DirectorySchedule.events(b))if(!t.done&&!t.preview&&!t.archived&&t.handling?.actionable)put(t.key,[t.name,t.title].filter(Boolean).join(' · '),t.due,t.route?.institutionId||'');
    const choices=new Map(Object.entries(b.prefs.examChoices||{}).filter(([,v])=>['watch','skip'].includes(v.status)).map(([id,v])=>[id,v.status]));
    const official=ExamRegistration.events(b);
    const confirmed=new Set(official.map(row=>row.examRecordId));
    for(const row of official)choices.set(row.id,'booked');
    for(const e of b.exams){
      if(e.phase!=='已报名'||confirmed.has(e.id))continue;
      const listed=e.officialId&&ExamRegistration.lookup(e.officialId,b);
      const uncertain=listed&&(listed.reviewPending||listed.withdrawn||listed.date!==e.date);
      put('exam-'+e.id,uncertain?'核对 '+e.type+' 准考证上的考试日期':'参加 '+e.type+' 考试',e.date);
    }
    const scores=Object.fromEntries(Object.keys(CafePractice.labels).map(t=>[t,CafePractice.scores(b.exams,t,K.today())]));
    return {year:b.entryYear,schools,tasks,range:b.prefs.practiceRange,practiceFocus:CafePractice.preference(),scores,region:b.prefs.toeflRegion,
      examChoices:[...choices].map(([id,status])=>({id,status}))};
  }
  function updated(){
    window.dispatchEvent(new Event('cafe-daily-updated'));
  }
  async function sync(){
    if(!online())return;
    const scope=K.bookScope,s=state(scope),account=window.CafeAccount;
    if(s.sending)return s.sending;
    s.sending=(async()=>{
      for(let n=0;n<5&&online()&&K.bookScope===scope;n++){
        const doc=K.read(), snap=projection(doc);
        const extra=account?account.payload(scope,doc):{};
        const fingerprint=JSON.stringify(account?[snap,doc]:snap);
        const current=s.sent===fingerprint;
        if(current&&(!account||document.querySelector('#sheet[open] form')||(!s.failed&&Date.now()-(s.checked||0)<25000))){s.dirty=false;return;}
        const res=current?await CafePractice.request('book-version',{bookRevision:extra.bookRevision},scope):
          await CafePractice.request('sync',{...extra,snapshot:snap,revision:s.revision,preference:CafePractice.preference?.()},scope);
        s.checked=Date.now();
        if(res.status==='current'){s.dirty=false;s.failed=false;account.healthy(scope);return;}
        if(account&&res.status==='book_conflict'){
          if(current&&document.querySelector('#sheet[open] form')){
            s.checked=0;document.addEventListener('close',schedule,{once:true,capture:true});return;
          }
          s.sent='';s.dirty=true;
          if(!account.reconcile(scope,res))throw Error('unresolved notebook changes');
          continue;
        }
        s.revision=res.revision;
        if(res.status==='conflict')continue;
        if(res.status!=='synced')throw Error('sync unavailable');
        if(account)account.accepted(scope,res.bookRevision,doc);
        s.sent=fingerprint;s.failed=false;
      }
      if(K.bookScope===scope){
        const doc=K.read(),snap=projection(doc);
        if(s.sent!==JSON.stringify(account?[snap,doc]:snap))throw Error('sync pending');
      }
      s.dirty=false;
    })().catch(err=>{s.failed=true;account?.failed(scope);throw err;}).finally(()=>{s.sending=null;});
    return s.sending;
  }
  async function refresh(){
    if(!online())return;
    const scope=K.bookScope,s=state(scope);
    try{
      await sync();
      if(K.bookScope!==scope)return;
      const result=await CafePractice.request('daily',{},scope);
      if(!result.day||s.dirty||K.bookScope!==scope)return;
      window.ExamRegistration?.syncReview?.(result.examReviewVersion);
      const recovered=s.failed;s.failed=false;
      const old=s.memo;
      if(recovered||!old||JSON.stringify(old)!==JSON.stringify(result)){
        s.memo=result;updated();
        if(old&&old.day!==result.day)CafePractice.enter();
      }
    }catch{s.failed=true;updated();}
  }
  function schedule(){
    if(!online())return;
    clearTimeout(timer);timer=setTimeout(refresh,120);
  }
  function changed(){
    if(!online())return;
    state(K.bookScope).dirty=true;
    if(window.CafeAccount)void refresh();
    else schedule();
  }
  function onView(){
    if(!online()||displayed===K.bookScope)return;
    displayed=K.bookScope;schedule();
    queueMicrotask(()=>{if(online())CafePractice.enter();});
  }
  function current(){
    if(!online())return null;
    const s=state(K.bookScope);
    return s.dirty?null:s.memo;
  }
  function link(url,label){
    try{const u=new URL(url);if(!['https:','http:'].includes(u.protocol))return '';}catch{return '';}
    return '<a href="'+U.esc(url)+'" target="_blank" rel="noopener noreferrer">'+U.esc(label)+' ↗</a>';
  }
  function sources(id){
    const memo=current(),rows=[...(memo?.news||[]),...(memo?.events||[])];
    const seen=new Set();
    const list=rows.filter(r=>(!id||String(r.id)===id)&&!seen.has(r.id)&&seen.add(r.id));
    Desk.modal('栞收下的公告',list.length?'<div class="detail">'+list.map(r=>'<section class="detail-block"><h3>'+U.esc(r.title)+'</h3><p>'+U.esc(r.summary||'')+'</p>'+
      link(r.url,'打开官方原文')+'</section>').join('')+'</div>':'<p>暂时没有新核实的消息。</p>');
  }
  function chooseRoutes(){
    const choices=current()?.routeChoices||[];
    const list=choices.map((row,i)=>{
      const name=window.UniversityDirectory?.schools.get(row.scope)?.nameZh||row.scope;
      const program=window.UniversityDirectory?.programs.get(row.program_id);
      return '<section class="detail-block"><h3>'+U.esc([name,program?.faculty,program?.department].filter(Boolean).join(' · '))+'</h3>'+
        row.options.map((opt,n)=>U.action('bulletin-pick',[opt.name,opt.round,(row.selected||[]).some(s=>s.name===opt.name&&s.round===opt.round)?'已选':''].filter(Boolean).join(' · '),{id:i+'-'+n})).join('')+'</section>';
    });
    Desk.modal('选择本届招生路线',list.join('')||'<p>当前志望的路线已对应。</p>');
  }
  function pickRoute(key){
    const [i,n]=key.split('-').map(Number),row=current()?.routeChoices?.[i],opt=row?.options?.[n];
    if(!opt)return;
    K.change(book=>{for(const school of book.schools)if(school.directory?.schoolId===row.scope&&school.directory?.programId===row.program_id){
      school.bulletinRoute=opt;school.updated=new Date().toISOString();
    }});
    Desk.close();Desk.render();Desk.toast('这条路线的正式日程会放进岛上日历。');
  }
  function events(){
    return (current()?.events||[]).filter(e=>K.dateOK(e.date)).map(e=>({id:String(e.id),key:'bulletin-'+(e.event_id||e.id),kind:'todo',act:'weekly-detail',system:true,
      calendarSource:'school',title:e.title,meta:e.school_name||'校方已公布',due:e.date,officialExam:true,desk:K.dayDelta(e.date)>=0&&K.dayDelta(e.date)<=14}));
  }
  function mark(){
    if(!online())return '';
    const s=state(K.bookScope);
    return s.failed?'<small class="slip-sync">手帐已保存在浏览器，连接恢复后会继续同步。</small>':'';
  }
  window.addEventListener('cafe-book-change',changed);
  window.addEventListener('storage',e=>{if(e.key===K.bookKey)changed();});
  window.addEventListener('focus',schedule);
  window.addEventListener('online',schedule);
  window.addEventListener('DOMContentLoaded',onView);
  setInterval(()=>{if(!document.hidden)schedule();},30000);
  return {sync,refresh,current,onView,projection,sources,events,mark,chooseRoutes,pickRoute,lines:period=>current()?.greetings?.[period]||[]};
})();
