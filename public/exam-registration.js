'use strict';
window.ExamRegistration = (() => {
  const K=Kazami, {esc,action,icon}=KazamiUI;
  const feeds={
    'eju-jp':{type:'EJU',name:'EJU',region:'jp',agency:'JASSO',source:'https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/index.html',booking:'https://www.jasso.go.jp/ryugaku/eju/examinee/procedure/application.html'},
    'jlpt-jp':{type:'N1',name:'JLPT N1',region:'jp',agency:'JEES',source:'https://info.jees-jlpt.jp/',booking:'https://my.jees-jlpt.jp/user/VCPGCLGN010.php'},
    'toefl-jp':{type:'TOEFL',name:'托福 iBT',region:'jp',agency:'ETS Japan',source:'https://www.toefl-ibt.jp/test_takers/toefl_ibt/centers_dates.html',booking:'https://toeflibt.ets.org/welcome'},
    'toefl-cn':{type:'TOEFL',name:'托福 iBT',region:'cn',agency:'ETS 托福官方',source:'https://toefl.neea.cn/',booking:'https://toefl.neea.cn/'}
  };
  let edition=window.ExamCalendarSeed.feeds, index=new Map(), family='eju', month='', history=false;
  const keyOf=id=>id.split('-').slice(0,2).join('-');
  const feed=row=>feeds[keyOf(row.id)];
  const zone=key=>key.endsWith('-cn')?'北京时间':'日本时间';
  const area=key=>key.endsWith('-cn')?'中国大陆':'日本';
  const slot=id=>id.endsWith('-am')?'上午场':id.endsWith('-pm')?'下午场':'';
  const place=id=>[area(keyOf(id)),slot(id)].filter(Boolean).join(' · ');
  const today=(key,now)=>new Date(now+(key.endsWith('-cn')?8:9)*3600000).toISOString().slice(0,10);
  function rebuild(){
    index=new Map();
    for(const [key,entry] of Object.entries(edition))if(feeds[key])for(const row of entry.rows)index.set(row.id,row);
  }
  rebuild();
  function lookup(id,book=K.read()){
    if(index.has(id))return index.get(id);
    const known=book.exams.find(e=>e.officialId===id)?.date||book.prefs.examChoices?.[id]?.date;
    return known&&feeds[keyOf(id)]?{id,date:known,source:feeds[keyOf(id)].source,withdrawn:true}:null;
  }
  function record(book,row){
    const linked=book.exams.find(e=>e.officialId===row.id);
    if(linked)return linked;
    const f=feed(row);
    if(f.type==='TOEFL')return null;
    const matches=book.exams.filter(e=>!e.officialId&&e.type===f.type&&e.date===row.date);
    return matches.length===1?matches[0]:null;
  }
  const intent=(book,id)=>book.prefs.examChoices?.[id]?.status||'none';
  const registered=e=>e&&['已报名','已参加','已出分'].includes(e.phase);
  function moment(row,field,end=false){
    if(!row[field])return NaN;
    const time=row[field+'Time']||(end?'23:59:59.999':'00:00');
    return Date.parse(row[field]+'T'+time+(feed(row).region==='cn'?'+08:00':'+09:00'));
  }
  function registrationState(row,now=Date.now()){
    const key=keyOf(row.id);
    if(row.reviewPending)return '变更待核对';
    if(row.withdrawn)return '原场次待核对';
    if(row.date<today(key,now))return '考试已结束';
    if(now>=moment(row,'close',true))return '报名已截止';
    if(now<moment(row,'open'))return '尚未开放';
    if(now>=moment(row,'regular',true))return '逾期报名时段';
    return row.open?'报名时段内':'可查考位';
  }
  function title(row){
    const f=feed(row);
    if(f.type==='TOEFL')return f.name+' · '+place(row.id);
    return f.name+' · 第'+(row.id.endsWith('-1')?'一':'二')+'回';
  }
  function enabled(book,row){
    const key=keyOf(row.id);
    return !key.startsWith('toefl-')||feed(row).region===book.prefs.toeflRegion||intent(book,row.id)==='watch'||!!record(book,row);
  }
  function events(book,now=Date.now()){
    const result=[];
    for(const row of index.values()){
      const chosen=record(book,row);
      if(row.reviewPending||row.withdrawn||!registered(chosen)||chosen.date!==row.date)continue;
      const key=keyOf(row.id), delta=K.dayDelta(row.date,today(key,now));
      result.push({
        id:row.id,key:'official-'+row.id+'-date',act:'official-detail',kind:'todo',system:true,
        calendarSource:'exam',officialExam:true,examRecordId:chosen.id,
        desk:chosen.phase==='已报名'&&delta>=0&&delta<=7,due:row.date,
        title:'参加 '+feed(row).name+' 考试',meta:[place(row.id),chosen.phase].filter(Boolean).join(' · ')
      });
    }
    return result;
  }
  function reminder(book,now=Date.now()){
    const candidates=[], committed=new Set(book.exams.filter(e=>registered(e)&&e.date>=today(e.examRegion==='cn'?'toefl-cn':'toefl-jp',now)).map(e=>e.type));
    for(const row of index.values())if(intent(book,row.id)==='watch'&&row.date>=today(keyOf(row.id),now))committed.add(feed(row).type);
    for(const row of index.values()){
      if(row.reviewPending||!enabled(book,row)||intent(book,row.id)==='skip')continue;
      const key=keyOf(row.id), f=feed(row), day=today(key,now), gap=K.dayDelta(row.date,day);
      if(gap<0)continue;
      const e=record(book,row), watched=intent(book,row.id)==='watch', booked=registered(e), state=registrationState(row,now);
      const name=title(row), date=K.dateLabel(row.date), expiry=row.close?K.dateLabel(row.close)+(row.closeTime?' '+row.closeTime+'（'+zone(key)+'）':''):'';
      let rank,words;
      if(booked&&e.date===row.date&&gap<=3){rank=0;words=date+'要参加'+name+'，准考证和证件都收好了吗？';}
      else if(booked||state==='报名已截止')continue;
      else if(watched&&row.regular&&now<moment(row,'regular',true)&&K.dayDelta(row.regular,day)<=3){
        rank=1;words=name+' 的常规报名到'+K.dateLabel(row.regular)+(row.regularTime?' '+row.regularTime+'（'+zone(key)+'）':'')+'截止。想参加的话，可以去官网看看了。';
      }else if(row.close&&K.dayDelta(row.close,day)<=5&&(watched||f.type!=='TOEFL')){
        rank=1;words=name+' 的报名到'+expiry+'截止。打算参加的话，这几天可以办好。';
      }else if(row.open&&K.dayDelta(row.open,day)>=0&&K.dayDelta(row.open,day)<=7){
        rank=watched?2:3;words=name+' 在'+K.dateLabel(row.open)+'开放报名。要我帮你记着吗？';
      }else if(f.type!=='TOEFL'&&state==='报名时段内'){
        rank=3;words=name+' 正在报名，考试在'+date+'。这次要参加吗？';
      }else if(f.type==='TOEFL'&&gap>=3&&gap<=21&&state!=='尚未开放'&&!committed.has(f.type)){
        rank=4;words=date+'有一场'+name+'。想去的话，要不要先看看考位？';
      }
      if(words)candidates.push({row,rank,words});
    }
    return candidates.sort((a,b)=>a.rank-b.rank||a.row.date.localeCompare(b.row.date)||a.row.id.localeCompare(b.row.id))[0];
  }
  function stamp(row,field){
    return row[field]?K.dateLabel(row[field],true)+(row[field+'Time']?' '+row[field+'Time']:''):'';
  }
  function external(url,label,cls=''){
    try{if(new URL(url).protocol!=='https:')return '';}catch{return '';}
    return '<a class="'+esc(cls)+'" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+' ↗</a>';
  }
  const button=(act,label,id,cls='button')=>action(act,label,{id,cls});
  function hubKey(book){return family==='toefl'?'toefl-'+book.prefs.toeflRegion:family+'-jp';}
  function pickButton(act,value,label,current){
    return '<button type="button" class="chip '+(value===current?'active':'')+'" data-action="'+act+'" data-id="'+value+'" aria-pressed="'+(value===current)+'">'+esc(label)+'</button>';
  }
  function verifiedText(key){
    const entry=edition[key], verified=today(key,Date.parse(entry.verifiedAt));
    if(entry.state==='review')return '官方资料有待核对，暂沿用 '+verified+' 核实的日程。';
    if(entry.state==='offline')return '暂时连不上这份官方资料，显示 '+verified+' 核实的日程。';
    const stale=K.dayDelta(today(key,Date.now()),verified)>2;
    return '最近核对 '+verified+(stale?' · 当前显示已保存的日程。':'');
  }
  function hub(){
    const book=K.read(), key=hubKey(book), f=feeds[key], day=today(key,Date.now());
    const all=edition[key].rows, future=all.filter(r=>r.date>=day), past=all.filter(r=>r.date<day);
    const rows=history?past:future, months=[...new Set(rows.map(r=>r.date.slice(0,7)))].sort();
    if(!months.includes(month))month=(history?months.at(-1):months[0])||'';
    const monthRows=f.type==='TOEFL'?rows.filter(r=>r.date.startsWith(month)):rows;
    const art='<span class="reg-ticket" aria-hidden="true">'+icon('exam-stamp',32)+'</span>';
    let html='<div class="exam-ledger" data-exam-hub><div class="reg-heading">'+art+'<div><h3>想参加哪一场？</h3><p>挑好日子，报名截止前栞会提醒你。</p></div></div>'+
      '<div class="tabs" role="group" aria-label="选择考试">'+[['eju','EJU'],['toefl','托福 iBT'],['jlpt','JLPT N1']].map(([v,label])=>pickButton('exam-family',v,label,family)).join('')+'</div>';
    if(f.type==='TOEFL')html+='<div class="reg-regions"><span>托福考区</span><div role="group" aria-label="托福考区">'+[['jp','日本'],['cn','中国大陆']].map(([v,label])=>pickButton('exam-region',v,label,f.region)).join('')+'</div></div>';
    html+='<div class="reg-toolbar"><strong>'+esc(area(key)+'考区 · '+zone(key))+'</strong>'+
      (f.type==='TOEFL'&&months.length?'<label>月份 <select data-exam-month aria-label="选择场次月份">'+months.map(m=>'<option'+(m===month?' selected':'')+'>'+esc(m)+'</option>').join('')+'</select></label>':'')+'</div>';
    if(f.type==='TOEFL')html+='<p class="reg-note">'+(key==='toefl-cn'?'上午场和下午场可分别关注。具体考点和剩余考位，请到教育部教育考试院查询。':'这里记的是考场版考试日。部分日期仍可能调整，具体考点与余位可在 ETS 账户里查询。')+'</p>';
    if(!monthRows.length)html+='<p class="reg-empty">'+(history?'这本报名簿里还没有已结束的考次。':'下一场日期还在等 '+esc(f.agency)+' 公布。核实后就能在报名簿里查到。')+'</p>';
    html+='<div class="reg-list">'+monthRows.map(row=>{
      const rec=record(book,row), status=registered(rec)?rec.phase:intent(book,row.id)==='watch'?'已关注':intent(book,row.id)==='skip'?'本场提醒已收起':registrationState(row);
      const short=f.type==='TOEFL'?(slot(row.id)||'考场版'):'第'+(row.id.endsWith('-1')?'一':'二')+'回';
      return '<button type="button" class="reg-row" data-action="official-detail" data-id="'+esc(row.id)+'"><span class="reg-date">'+esc(K.dateLabel(row.date,f.type!=='TOEFL'))+'</span><span>'+esc(short)+'</span><small>'+esc(status)+'</small>'+icon('chevron',15)+'</button>';
    }).join('')+'</div>';
    html+='<div class="reg-foot">'+(past.length?button('exam-history',history?'看接下来的考次':'查看已结束的考次','','text-btn'):'')+external(key==='toefl-cn'?(all.at(-1)?.source||f.source):f.source,'官方日程')+'</div><p class="reg-source">'+esc(verifiedText(key))+'</p>';
    const missing=Object.entries(book.prefs.examChoices||{}).filter(([id,v])=>v.status==='watch'&&!index.has(id)&&keyOf(id)===key);
    for(const [id,v] of missing)html+='<p class="reg-note">'+button('official-detail',K.dateLabel(v.date,true)+' · 原场次待核对',id,'text-btn')+'</p>';
    Desk.modal('考试报名簿',html+'</div>');
  }
  function detail(id){
    const book=K.read(),row=lookup(id,book);
    if(!row)return;
    const key=keyOf(id), f=feed(row), rec=record(book,row), state=intent(book,id), status=registrationState(row), booked=registered(rec);
    const data=(label,value)=>value?'<div><dt>'+esc(label)+'</dt><dd>'+esc(value)+'</dd></div>':'';
    let html='<div class="exam-ledger" data-exam-detail="'+esc(id)+'"><div class="reg-heading"><span class="reg-ticket">'+icon('exam-stamp',32)+'</span><div><h3>'+esc(title(row))+'</h3><p>'+esc(zone(key)+' · '+(booked?rec.phase:status))+'</p></div></div>';
    html+='<dl class="reg-dates">'+data('考试日期',stamp(row,'date'))+data('开放报名',stamp(row,'open')||(key==='toefl-jp'&&!row.withdrawn?'各考点分批开放，见 ETS':''))+data('常规报名截止',stamp(row,'regular'))+data(row.regular?'逾期报名截止':'报名截止',stamp(row,'close'))+'</dl>';
    if(row.reviewPending)html+='<p class="reg-note">主办方更新了安排。上面是上次核实的日期，栞先收起这场的提醒，请以官方最新公告为准。</p>';
    else if(row.withdrawn)html+='<p class="reg-note">最新官方日程里暂时找不到这一场，报名情况请到官网核对。</p>';
    else if(f.type==='TOEFL')html+='<p class="reg-note">'+(key==='toefl-cn'?'两个截止点均为北京时间当日凌晨零点。考点和各场余位，以报名系统为准。':'各考点分批开放。常规与逾期报名日期按 ETS Japan 的规则计算，具体受理时刻和剩余考位请到 ETS 查询。')+'</p>';
    if(row.sourceArchive)html+='<p class="reg-note">这场来自当年核实的考试院年表。年表链接现已更新至新的年度。</p>';
    if(rec&&rec.date!==row.date)html+='<p class="reg-note">你登记的考试是'+esc(K.dateLabel(rec.date,true))+'，与最新公布日期不同。请先核对准考证。</p>';
    let controls='';
    if(rec&&booked)controls+=button('exam-view','查看我的考试记录',rec.id,'primary');
    else{
      if(!row.reviewPending&&!row.withdrawn&&status!=='考试已结束'&&status!=='报名已截止'){
        controls+=button(state==='watch'?'exam-unwatch':'exam-watch',state==='watch'?'取消关注':'关注报名',id,state==='watch'?'button':'primary');
        controls+=button(state==='skip'?'exam-unwatch':'exam-skip',state==='skip'?'恢复提醒':'这次不考',id,'text-btn');
      }else if(row.withdrawn&&state==='watch')controls+=button('exam-unwatch','取消关注',id);
      if(!row.reviewPending&&!row.withdrawn&&status!=='尚未开放')controls+=button('official-confirm','我已在官网报名',id,'button');
    }
    html+='<div class="reg-controls">'+controls+'</div><div class="reg-links">'+external(f.booking,'去官网报名')+external(row.source,row.sourceArchive?'考试院现行年表':'这场的官方公告')+(row.posterSource&&row.posterSource!==row.source?external(row.posterSource,'ETS 官方年历'):'')+(row.ruleSource?external(row.ruleSource,'报名截止规则'):'')+(row.changeSource?external(row.changeSource,'报名变更公告'):'')+'</div>'+
      '<div class="reg-foot">'+button('exam-hub','回报名簿','','text-btn')+(booked&&rec.date===row.date&&!row.reviewPending&&!row.withdrawn?button('dir-cal-date','在日历中看这一天',row.date,'text-btn'):'')+'</div><p class="reg-source">'+esc(verifiedText(key))+'</p>';
    Desk.modal('考次详情',html+'</div>');
  }
  const handlers={
    'exam-hub':()=>hub(),
    'exam-opening':group=>{
      const key=keyOf(group), year=group.split('-')[2], day=today(key,Date.now());
      const annual=(edition[key]?.rows||[]).filter(row=>row.date.startsWith(year+'-'));
      const first=annual.find(row=>row.date>=day);
      family='toefl';history=!first;month=(first||annual[0])?.date.slice(0,7)||'';hub();
    },
    'exam-family':value=>{if(['eju','jlpt','toefl'].includes(value)){family=value;month='';history=false;hub();}},
    'exam-region':value=>{
      if(!['jp','cn'].includes(value))return;
      K.change(book=>{book.prefs.toeflRegion=value;book.prefs.examRegionAt=new Date().toISOString();});
      history=false;month='';Desk.render();hub();
    },
    'exam-history':()=>{history=!history;month='';hub();},
    'official-detail':id=>{
      if(!feeds[keyOf(id)])return;
      family=id.split('-')[0];detail(id);
    }
  };
  for(const [act,status] of [['exam-watch','watch'],['exam-unwatch','none'],['exam-skip','skip']]){
    handlers[act]=id=>{
      const row=lookup(id);
      if(!row)return;
      K.change(book=>{book.prefs.examChoices[id]={status,date:row.date,updated:new Date().toISOString()};});
      Desk.render();detail(id);
      Desk.toast(status==='watch'?'记好了，报名临近时栞会提醒你。':status==='skip'?'这场的报名提醒收起来了。':'已恢复这场的默认提醒。');
    };
  }
  document.addEventListener('change',e=>{if(e.target.matches('[data-exam-month]')){month=e.target.value;hub();document.querySelector('[data-exam-month]')?.focus();}});
  let lastSync=0,busy=false,lastReview='';
  async function sync(review){
    if(!document.querySelector('meta[name="cafe-practice-api"]')||busy||Date.now()-lastSync<10000)return;
    busy=true;lastSync=Date.now();
    try{
      const response=await fetch('/api/exam-calendar',{cache:'no-store'});
      if(!response.ok)return;
      const data=await response.json();
      if(data.version!==1||!Object.keys(feeds).every(key=>Array.isArray(data.feeds?.[key]?.rows)))return;
      if(JSON.stringify(data.feeds)!==JSON.stringify(edition)){
        edition=data.feeds;rebuild();
        window.dispatchEvent(new Event('exam-calendar-updated'));
        if(document.querySelector('#sheet[open] [data-exam-hub]'))hub();
        const current=document.querySelector('#sheet[open] [data-exam-detail]');if(current)detail(current.dataset.examDetail);
      }
      if(typeof review==='string')lastReview=review;
      if(data.refreshing?.length)setTimeout(sync,15000);
    }catch{/* The bundled verified timetable is available offline. */}finally{busy=false;}
  }
  window.addEventListener('DOMContentLoaded',sync);
  window.addEventListener('focus',sync);
  window.addEventListener('pageshow',sync);
  setInterval(()=>{if(!document.hidden)sync();},3600000);
  function syncReview(version){
    if(typeof version==='string'&&version!==lastReview)return sync(version);
  }
  return {events,reminder,handlers,lookup,record,registered,feed,place,registrationState,syncReview};
})();
