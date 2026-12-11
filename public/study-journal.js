'use strict';

window.StudyJournal = (() => {
  const {esc,action} = KazamiUI;
  const prefix = window.CafeAccount?.cacheKey('study.') || 'sage-cafe.guest.study.';
  const pendingPrefix = prefix+'entry.';
  const enabled = () => CafePractice.allowed() && Kazami.mode === 'personal';
  const now = () => Math.floor(Date.now()/1000);
  const isoJST = stamp => new Date((stamp+9*3600)*1000).toISOString().slice(0,16);
  const clock = stamp => isoJST(stamp).slice(11);
  const dayOf = stamp => isoJST(stamp-4*3600).slice(0,10);
  const minuteLabel = m => [Math.floor(m/60)%24,m%60].map(v=>String(v).padStart(2,'0')).join(':');
  const duration = seconds => seconds<60?'不到 1 分钟':Math.floor(seconds/60)+' 分钟';
  const empty = {sessions:[],days:[]};
  let report=empty, syncing=null, failed=false, span=7, selected='', lastRead=0;
  try {report=JSON.parse(localStorage.getItem(prefix+'report'))||empty;} catch {}
  function pending(){
    const rows=[];
    let storage;
    try {storage=window.localStorage;} catch {return rows;}
    for(let i=0;i<storage.length;i++){
      const key=storage.key(i);
      if(key?.startsWith(pendingPrefix)){
        const row=JSON.parse(storage.getItem(key));
        if(row)rows.push({...row,key});
      }
    }
    return rows.sort((a,b)=>a.at-b.at || a.entry.revision-b.entry.revision || a.key.localeCompare(b.key));
  }
  function projected(){
    const records=new Map(report.sessions.map(r=>[r.id,r]));
    const blocked=new Set();
    for(const item of pending()){
      const e=item.entry;
      if(item.problem)blocked.add(e.id);
      if(!blocked.has(e.id) && (records.get(e.id)?.revision||0)<=e.revision)
        records.set(e.id,{...e,revision:e.revision+1});
    }
    return [...records.values()];
  }
  function current(){return projected().find(r=>r.end===null);}
  function controls(){
    if(!enabled())return '';
    const active=current(), queue=pending();
    const today=report.days.find(d=>d.day===dayOf(now()));
    const unconfirmed=active&&!report.sessions.some(r=>r.id===active.id&&r.end===null);
    let state=active?(unconfirmed?'开始时间待同步':'学习中')+' · '+clock(active.start)+' 开始 · 已学 '+duration(Math.max(0,now()-active.start)):
      today?.ids.length?'今日已记 '+duration(today.seconds):'';
    if(queue.some(r=>r.problem))state+=(state?' · ':'')+'有记录待核对';
    else if(queue.length&&!unconfirmed)state+=(state?' · ':'')+'记录待同步';
    else if(failed&&!queue.length)state+=(state?' · ':'')+'暂未连上';
    return '<div class="study-controls"><span class="study-state" role="status">'+esc(state)+'</span>'+
      action(active?'study-stop':'study-start',active?'结束学习':'开始学习',{cls:'soft',icon:'pen'})+
      action('study-open','学习手记',{cls:'text-btn',icon:'book'})+'</div>';
  }
  function update(){
    const host=document.querySelector('#study-clock');
    if(host){const html=controls();if(host.dataset.rendered!==html){host.innerHTML=html;host.dataset.rendered=html;}}
    const view=document.querySelector('#sheet[open] #study-journal');
    if(view){
      const html=page();
      if(view.renderedStudy!==html){view.innerHTML=html;view.renderedStudy=html;}
    }
  }
  async function transfer(){
    const queue=pending(), blocked=new Set();let result=null,wrote=false;
    for(const item of queue){
      if(item.problem){blocked.add(item.entry.id);continue;}
      if(blocked.has(item.entry.id))continue;
      result=await CafePractice.request('study',{entry:item.entry});
      report=result;
      if(result.conflict){
        blocked.add(item.entry.id);
        localStorage.setItem(item.key,JSON.stringify({...item,problem:result.conflict}));
      }else{localStorage.removeItem(item.key);wrote=true;}
    }
    report=result||await CafePractice.request('study',{});
    localStorage.setItem(prefix+'report',JSON.stringify(report));
    failed=false;lastRead=Date.now();
    if(wrote)void window.CafeHandbook?.refresh();
  }
  function sync(){
    if(!enabled()||syncing)return syncing;
    const run=()=>navigator.locks?navigator.locks.request(prefix+'sync',transfer):transfer();
    syncing=Promise.resolve().then(run).catch(()=>{failed=true;}).finally(()=>{syncing=null;update();});
    return syncing;
  }
  function refresh(){
    if(!enabled())return;
    if(Date.now()-lastRead>55000)void sync();
    update();
  }
  function enqueue(entry,replace=[]){
    try{
      localStorage.setItem(pendingPrefix+crypto.randomUUID(),JSON.stringify({at:Date.now(),entry}));
      for(const item of replace)localStorage.removeItem(item.key);
    }catch{Desk.toast('这台设备未能保存打卡，请检查浏览器存储。');return false;}
    update();
    // If another request is already in flight, also flush records added since it started.
    if(syncing)syncing.then(sync);else void sync();
    return true;
  }
  function start(){
    if(current())return;
    enqueue({id:crypto.randomUUID(),revision:0,start:now(),end:null});
  }
  function form(id,resolve=false){
    const related=pending().filter(r=>r.entry.id===id);
    const row=resolve?related.at(-1)?.entry:projected().find(r=>r.id===id);
    const confirmed=report.sessions.find(r=>r.id===id);
    const revision=resolve?(confirmed?.revision||0):(row?.revision||0);
    const fresh=now(),begin=row?.start??fresh,end=row?.end??fresh;
    const message=resolve?'<p>'+esc(related.find(r=>r.problem)?.problem||'请核对这段学习。')+'</p>':'';
    Desk.modal(row?.end===null?'结束学习':row?'订正学习记录':'补记一段学习',message+
      '<form id="study-edit" class="study-edit"><label>开始时间（日本时间）<input type="datetime-local" name="start" step="1" required></label>'+
      '<label>结束时间（日本时间）<input type="datetime-local" name="end" step="1" required></label>'+
      '<div class="detail-actions"><button type="submit" class="primary">保存记录</button>'+
      (resolve?action('study-discard','采用已同步记录',{cls:'text-btn',id}):'')+'</div><p role="status"></p></form>');
    const f=document.querySelector('#study-edit');
    const exact=stamp=>new Date((stamp+32400)*1000).toISOString().slice(0,19);
    f.elements.start.value=exact(begin);
    if(row?.end!==null || dayOf(begin)===dayOf(fresh))f.elements.end.value=exact(end);
    f.onsubmit=e=>{
      e.preventDefault();
      const stamp=name=>Date.parse(f.elements[name].value+'+09:00')/1000;
      const a=stamp('start'),b=stamp('end');
      if(!Number.isFinite(a)||!Number.isFinite(b)||b<a||b>now()+120){
        f.querySelector('[role=status]').textContent='请确认开始、结束时间，并核对是否为日本时间。';return;
      }
      if(enqueue({id:id||crypto.randomUUID(),start:a,end:b,revision},resolve?related:[]))open();
    };
  }
  const dotPos=stamp=>((Number(clock(stamp).slice(0,2))*60+Number(clock(stamp).slice(3))+1200)%1440)/14.4;
  function pattern(label,r){
    if(!r)return '';
    const middle=r.minute;
    return '<p>'+label+' · '+r.days+' 个完整学习日中，'+r.near+' 天在 '+
      minuteLabel((middle+1410)%1440)+'–'+minuteLabel((middle+30)%1440)+' 之间。</p>';
  }
  function page(){
    const days=report.days.slice(-span);
    const max=Math.max(1,...days.map(d=>d.seconds));
    const active=current(),queue=pending();
    const conflicts=queue.filter(r=>r.problem).map(r=>'<p>'+esc(r.problem)+' '+action('study-fix','核对这段记录',{id:r.entry.id,cls:'text-btn'})+'</p>').join('');
    const rows=days.map(d=>{
      const detail=d.ids.length?duration(d.seconds):d.unfinished?'进行中':'无记录';
      const dots=[['first','开始'],['last','结束']].map(([k,label])=>d[k]==null?'':'<i class="study-dot '+k+'" style="left:'+dotPos(d[k])+'%" title="'+label+' '+clock(d[k])+'"></i>').join('');
      return '<button type="button" class="study-day" data-action="study-day" data-id="'+d.day+'" aria-pressed="'+(d.day===selected)+'">'+
        '<span>'+d.day.slice(5).replace('-','/')+'</span><span class="study-bar"><i style="width:'+d.seconds/max*100+'%"></i><b>'+detail+'</b></span>'+
        '<span class="study-times">'+dots+'<span class="sr">'+(d.first!=null?'开始 '+clock(d.first)+'，结束 '+clock(d.last):'')+'</span></span></button>';
    }).join('');
    const day=days.find(d=>d.day===selected), records=projected();
    const entries=day?records.filter(r=>day.ids.includes(r.id)||dayOf(r.start)===day.day):[];
    return '<div class="study-tools">'+[7,30].map(n=>'<button type="button" class="period-button" aria-pressed="'+(span===n)+'" data-action="study-range" data-id="'+n+'">近 '+n+' 天</button>').join('')+
      action('study-add','补记学习',{cls:'text-btn',icon:'plus'})+'</div>'+
      (active?'<p>本段 '+isoJST(active.start).replace('T',' ')+' 开始 · '+action('study-stop','结束学习',{cls:'text-btn'})+'</p>':'')+
      conflicts+(failed?'<p>暂未连上服务器。 '+action('study-retry','重试同步',{cls:'text-btn'})+'</p>':'')+
      (queue.some(r=>!r.problem)?'<p role="status">本机已记下打卡，确认同步后计入图表。</p>':'')+
      '<p class="study-caption">日本时间 04:00 换日。点日期可查看和订正记录。</p>'+
      '<div class="study-day study-head"><span>日期</span><span>学习时长</span><span>● 开始　◇ 结束</span></div>'+
      '<div class="study-axis"><span>04:00</span><span>16:00</span><span>翌日 04:00</span></div>'+rows+
      (day?'<section class="study-detail"><h3>'+day.day+' 的记录</h3>'+ (entries.map(r=>'<p>'+isoJST(r.start).slice(5).replace('T',' ')+' – '+(r.end===null?'进行中':isoJST(r.end).slice(5).replace('T',' '))+' '+action('study-edit','订正',{id:r.id,cls:'text-btn'})+'</p>').join('')||'<p>这天还没有学习记录。</p>')+'</section>':'')+
      '<section class="study-detail"><h3>近 14 天的学习习惯</h3>'+(report.startRhythm?
        pattern('开始',report.startRhythm)+pattern('结束',report.endRhythm):'<p>有 5 个记录完整的学习日后，这里会分别显示开始和收笔的常见时间。</p>')+'</section>';
  }
  function open(){
    if(!enabled())return;
    if(!selected)selected=dayOf(now());
    Desk.modal('学习手记','<div id="study-journal">'+page()+'</div>');
    void sync();
  }
  window.addEventListener('online',sync);
  window.addEventListener('focus',()=>{if(enabled())void sync();});
  window.addEventListener('storage',e=>{
    if(!enabled()||!e.key?.startsWith(prefix))return;
    if(e.key===prefix+'report'&&e.newValue){report=JSON.parse(e.newValue);}
    update();
  });
  return {controls,refresh,handlers:{
    'study-start':start,'study-stop':()=>{const r=current();if(r)form(r.id);},'study-open':open,
    'study-add':()=>form(''),'study-edit':id=>form(id),'study-fix':id=>form(id,true),'study-retry':sync,
    'study-discard':id=>{for(const r of pending().filter(x=>x.entry.id===id))localStorage.removeItem(r.key);open();},
    'study-range':value=>{span=Number(value);if(!report.days.slice(-span).some(d=>d.day===selected))selected=dayOf(now());update();},
    'study-day':day=>{selected=day;update();document.querySelector('.study-detail')?.scrollIntoView({block:'nearest'});}
  }};
})();
