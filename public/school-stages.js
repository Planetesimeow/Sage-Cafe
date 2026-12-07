'use strict';
window.SchoolStages = (() => {
  const escape = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const order = {ready:0,applied:1,interview:2,offer:3};
  const art = {
    ready: '<path d="M3.8 10.9c5.2-1.6 9.5-1.1 14.1 1.4 4.7-2.5 9.1-3 14.3-1.4l.4 15.2c-5-.7-9.8.1-14.7 2.4C12.5 26.4 8 25.6 3.4 26z" fill="#a39371" stroke="#665c47" stroke-width="1.7"/><path d="M5.3 8.5c4-1.7 8.6-.7 12.7 2.1 4.1-2.8 8.8-3.8 12.7-2.1l-.2 15.2c-4.5-.9-8.6.2-12.5 2.5-3.9-2.3-8-3.4-12.5-2.5z" fill="#fffae8" stroke="#71654c" stroke-width="1.5"/><path d="M18 11v14m-9.7-11c2.2-.3 4.3.3 6.4 1.5m-6.5 2.2c2.2-.2 4.3.4 6.4 1.6m6.4-3.9c1.1-.7 2-1 3.1-1.3" fill="none" stroke="#b5a27b" stroke-width="1.05"/><path class="ss-ribbon" d="m24.3 8.2 2.9-.3-.2 10.3-1.5-1.6-1.5 2.2z" fill="#838d70" stroke="#697457" stroke-width=".65"/>',
    applied: '<path d="M3.8 11.1c.2-1.1.9-1.7 2.1-1.8l23.6-2c1.3-.1 2.1.5 2.2 1.8l1.2 15.6c.1 1.3-.5 2-1.9 2.2L7.2 29c-1.1.1-2-.5-2.1-1.9z" fill="#f0e8fa" stroke="#725b83" stroke-width="1.8"/><path d="m5.9 26.7 8.5-8.6m16.6 6.5-10-7.1" fill="none" stroke="#aa91b9" stroke-width="1.2"/><path class="ss-envelope-flap" d="m4.8 11 12.1 8.3c1 .6 1.8.6 2.7-.3l11.1-9.9" fill="#fbf4fa" stroke="#917198" stroke-width="1.3"/><path d="M18.1 16.1c1-.6 2 .2 2.4 1.1 1.4.6 1.5 2.2.5 3-.2 1.3-1.4 1.7-2.5 1.4-1.1.7-2.5.2-2.7-1-.9-.7-1-1.8-.3-2.6.1-1.2 1.3-2.1 2.6-1.9z" fill="#9976a7" stroke="#72577f" stroke-width=".85"/><path d="m17.5 19.5 1.6-1.9m-1.2 1.1.1-1m.5.5 1-.1" fill="none" stroke="#f7dda9" stroke-width=".7"/>',
    interview: '<path class="ss-chain" d="M22.9 22c6.3.5 8.6 4.1 6.3 7-2.3 2.8-5.8 1.2-7.8 3.6" stroke="#997741" stroke-width="1.35" fill="none" stroke-dasharray="1.8 1"/><circle cx="15.6" cy="15.6" r="11.2" fill="#d8b579" stroke="#536675" stroke-width="1.7"/><circle cx="15.6" cy="15.6" r="8.9" fill="#cbdfe7" stroke="#7b8c91" stroke-width="1.1"/><path d="M8.3 18a7.4 7.4 0 0 0 11.9 3.4" fill="none" stroke="#9ebfc8" stroke-width="1.5"/><path class="ss-lens-light" d="M10.4 13.2a6.7 6.7 0 0 1 4.8-4.1m1.5-.2h.5" stroke="#fff8dc" stroke-width="1.9" fill="none"/><path d="m23.1 22.8 2 1.6 1.4-1.8-2-1.5z" fill="#d0aa6c" stroke="#5e6c68" stroke-width=".8"/><circle cx="20.8" cy="32.6" r="1.18" fill="#cda865" stroke="#766847" stroke-width=".65"/>',
    offer: '<path d="m11 22-2.2 10 5-2 2.6 3.8 2.2-9.8m.3-1.7 2 10.5 3.1-3.8 4.8 1.2-3.2-9.8" fill="#c8994b" stroke="#916a35" stroke-width="1.05"/><path d="M18 3.8c2.1.1 3 .9 4.2 1.8 2.4-.1 3.7 1.1 4.4 3 2 .9 3 2.6 2.7 4.6 1.3 1.7 1.3 3.5.2 5.5.1 1.9-.7 3.9-2.7 4.7-.5 2-2 3.2-4.1 3.4-1.4 1.4-3.4 1.9-5.1 1.2-2 .7-3.8-.1-5-1.5-2.4-.3-3.6-1.6-4.2-3.4-1.7-.9-2.6-2.5-2.4-4.5-1.2-1.7-1.2-3.7 0-5.3 0-2.2.9-3.9 2.8-4.8.6-2 2.2-3.1 4.3-3.1 1.5-1.1 2.9-1.7 4.9-1.6z" fill="#dbaa52" stroke="#8b692d" stroke-width="1.2"/><circle cx="18" cy="16.5" r="9.6" fill="#f7dfa1" stroke="#aa813c" stroke-width="1.25"/><path d="M11.4 13.1c2.3-.7 4.4-.4 6.6.9 2.3-1.3 4.4-1.6 6.6-.9v6.8c-2.1-.4-4.2 0-6.6 1.2-2.5-1.2-4.5-1.6-6.6-1.2z" fill="#ffedbe" stroke="#967133" stroke-width="1.1"/><path d="M18 14.4v6.1" fill="none" stroke="#b58b47" stroke-width=".9"/><g class="ss-gold-glint" fill="#fff4cb"><path d="m24.2 3 .9 2.8 2.7.9-2.7.9-.9 2.5-.9-2.5-2.4-.9 2.4-.9z"/><circle cx="9.2" cy="20.8" r=".85"/></g>'
  };
  const stageGraphic = key => '<svg viewBox="0 0 36 36" aria-hidden="true" focusable="false" fill="none" stroke-linecap="round" stroke-linejoin="round">'+art[key]+'</svg>';
  // A sage leaf has a shallow scalloped edge and lateral veins branching off its midrib.
  // The animated gold stroke follows the very same path as the permanent midrib.
  const midrib='M1-.4C9.4-3 21.1-7 32.8-11.75';
  function leaf(transform,phase='',gilded=false){
    return '<g class="ss-leaf '+phase+(gilded?' ss-leaf-gold':'')+'" transform="'+transform+'">'+
      '<path class="ss-leaf-blade" d="M0 0Q2.9-4.6 6.3-6.8l1.2.1 1.4-1.7 1.5.1 2.2-1.7 1.6.2 2.4-1.1 1.8.3 2.7-1 1.7.2 2.6-.7 2.4.2 2.1-.4 4.2-.5q-2.1 3.2-4.1 4.5l-1.2.2-1.3 1.7-1.6.1-1.7 1.7-1.4.1-2.5 1.5-1.6-.1-2.4 1.4-1.4-.1-2.9 1.1-1.5-.3Q5.3.8 0 0Z"/>'+
      '<path class="ss-leaf-ribs" d="M7.3-2.5 7.7-5.4m2.9 1.8 1.6-4.1m2.1 2.8 2.3-4m1.6 2.8 2.8-3.6m1.4 2.1 3.1-2.6M8.4-2.8l2.1 1.4m2.1-2.9 3.5 1.2m.2-2.6 4.6.4m-.3-2 3.2-.1"/>'+
      '<path class="ss-leaf-vein" d="'+midrib+'"/>'+
      (phase?'<path class="ss-vein-trace" d="'+midrib+'" pathLength="100"/>':'')+'</g>';
  }
  function spike(transform){
    return '<g class="ss-sage-bloom" transform="'+transform+'"><path class="ss-stem" d="M0 2Q-2-10 1-24"/>'+
      '<path d="M-1-3c-4.1-.5-6.7-2.9-7.2-5.3 3.3-.4 6.1 1.8 7.2 5.3Zm.2-3.9c2.8-.1 5.3-2 6.5-4.4-3.2-.2-5.7 1.3-6.5 4.4Zm-.7-3.1c-3-.6-5.1-3-5.4-5.2 2.8.1 4.8 1.8 5.4 5.2Zm.8-3.6c2.6-.7 4.3-2.6 5-4.7-2.8 0-4.6 2.3-5 4.7Zm.3-4c-2.9-1.2-4.2-3-4-5.1 2.3.4 3.9 2.6 4 5.1Zm.7-2.1c-1.2-2.8-.5-5 1.1-6.5 1.1 2.2.5 4.4-1.1 6.5Z"/></g>';
  }
  function mote(x,y,size,phase){
    return '<g transform="translate('+x+' '+y+') scale('+size+')"><g class="ss-grain '+phase+'">'+
      '<path d="m0-3.6.85 2.7L3.4 0 .85.8 0 3.7-.85.8-3.35 0-.85-.9Z"/><circle cx="4.8" cy="-3.5" r=".6"/></g></g>';
  }
  const sage='<svg class="ss-sage-etch" viewBox="0 0 148 97" fill="none" aria-hidden="true" focusable="false" stroke-linecap="round" stroke-linejoin="round">'+
    '<path class="ss-stem" d="M146 99c-20-9-45-26-60.3-44.5C75 41.7 64.3 27.3 56.8 14.2M114.4 80c2-11.4 2.4-29.3-2.5-45m-14.3 31.3c-11.4-1.5-25.3-7.4-37.4-18.7M81.5 49c.5-11.8-1.4-22.3-5.6-32.8"/>'+
    leaf('translate(121 85) rotate(-147) scale(1.17 .96)','ss-phase-a',true)+
    leaf('translate(114 75) rotate(-39) scale(1.02 .84)','ss-phase-b')+
    leaf('translate(103 71) rotate(-144) scale(.93 .88)')+
    leaf('translate(91 60) rotate(-50) scale(.9 .82)','ss-phase-c',true)+
    leaf('translate(80 49) rotate(-142) scale(.8 .7)')+
    leaf('translate(111 42) rotate(-43) scale(.55 .52)')+
    leaf('translate(72 37) rotate(-70) scale(.55 .58)')+
    spike('translate(65 27) rotate(-31) scale(.88)')+spike('translate(80 25) rotate(-13) scale(.62)')+spike('translate(113 37) rotate(-9) scale(.68)')+
    mote(43,27,.92,'ss-phase-a')+mote(124,16,.75,'ss-phase-b')+mote(57,63,.51,'ss-phase-c')+'</svg>';
  const sageSprigs='<svg class="ss-sage-sprigs" viewBox="0 0 100 77" fill="none" aria-hidden="true" focusable="false" stroke-linecap="round" stroke-linejoin="round">'+
    '<path class="ss-stem" d="M11 81c22.2-16 45.3-41.5 55.5-68M27 66c1-12.5.8-19.4-1.3-26.2m17.4 11.6c7.2-2.8 14-4.2 25.5-4.1"/>'+
    leaf('translate(30 64) rotate(-131) scale(.83 .69)','ss-phase-b')+
    leaf('translate(38 57) rotate(9) scale(.91 .8)','ss-phase-c',true)+
    leaf('translate(47 46) rotate(-124) scale(.74 .7)')+
    leaf('translate(54 37) rotate(-13) scale(.68 .61)')+
    spike('translate(62 24) rotate(22) scale(.73)')+spike('translate(27 43) rotate(-10) scale(.52)')+
    mote(79,25,.7,'ss-phase-c')+mote(16,24,.46,'ss-phase-a')+'</svg>';
  const guideLeaf='<svg viewBox="0 0 20 20" fill="none" aria-hidden="true" focusable="false" stroke-linecap="round" stroke-linejoin="round"><path d="M3.2 16.6C3 10.2 9.8 4.3 17.9 2.5c-1.4 8.3-6.1 14.6-13 14.1Z" fill="#d8ba79" stroke="#fff0bd" stroke-width="1.1"/><path d="M2.4 18.2c4.1-4.9 8.2-8.6 13.4-13.5m-8 8.3-.5-3m3.5.2L14 9m-2.2-.7-.1-2.2" stroke="#72563c" stroke-width=".95"/></svg>';

  function catalogProgram(record){
    if(!record?.directory)return null;
    const d=window.UniversityDirectory,p=d?.programs?.get(record.directory.programId);
    return p&&p.schoolId===record.directory.schoolId&&d.schools.has(p.schoolId)?p:null;
  }
  function keyFor(record){
    if(!record)return '';
    if(typeof record==='string')return window.UniversityDirectory?.schools?.has(record)?record:'';
    const p=catalogProgram(record);
    if(p)return p.schoolId;
    if(window.UniversityDirectory?.schools?.get(record.id)===record)return record.id;
    if(record.directory)return record.id?'manual:record:'+record.id:'';
    const name=String(record.name||'').normalize('NFKC').trim().replace(/\s+/gu,' ').toLowerCase();
    return name?'manual:'+name:record.id?'manual:record:'+record.id:'';
  }
  function programView(key,label){
    const marker='<span class="ss-marker ss-marker-'+key+'" role="img" aria-label="'+escape(label)+'" title="'+escape(label)+'">'+stageGraphic(key)+'</span>';
    const backdrop='<span class="ss-backdrop" aria-hidden="true">'+stageGraphic(key)+'</span>';
    return {key,label,className:'ss-program ss-program-'+key,marker,backdrop};
  }
  const emptyProgram=()=>programView('ready','尚未出愿');
  // A shared calendar deadline does not identify an individual major. Broadcast the
  // school seal only within the actual institution and promote a record only if uniquely linked.
  function completedKind(event){
    if(['first_enrolment_fee','second_enrolment_fee','enrollment_in_person','enrollment'].includes(event.code)||
      ['enrolment_a','enrolment_b','enrolment_close'].includes(event.code)&&event.cutoff_type==='hand_or_post_must_arrive')return 'offer';
    if(event.code==='interview'||event.code==='interview_window')return 'interview';
    if((event.code==='web_close'||event.code==='application_closes')&&
      ['online_submission','submit_online_by'].includes(event.cutoff_type))return 'applied';
    return '';
  }
  function storedProgress(book,routeRecords){
    const confirmed=new Map(),schoolOffers=new Set(),events=new Map(),log=book?.prefs?.eventProgress||{};
    if(!Object.values(log).some(entry=>entry?.done===true))return {confirmed,schoolOffers};
    for(const [routeId,list] of routeRecords){
      const route=window.DirectoryRoutes?.byId?.[routeId];
      for(const event of route?.events||[]){
        const key=event.sharedKey||event.id,entry=log[key],kind=completedKind(event);
        if(!kind||!key||entry?.done!==true||!Array.isArray(entry.routes)||!entry.routes.includes(routeId))continue;
        if(!events.has(key))events.set(key,{kind,records:new Set(),schools:new Set()});
        const match=events.get(key);
        for(const record of list){match.records.add(record.id);match.schools.add(keyFor(record));}
      }
    }
    for(const {kind,records,schools} of events.values()){
      if(schools.size!==1)continue;
      if(kind==='offer')schoolOffers.add([...schools][0]);
      if(records.size!==1)continue;
      const id=[...records][0];
      if((order[confirmed.get(id)]??0)<order[kind])confirmed.set(id,kind);
    }
    return {confirmed,schoolOffers};
  }
  function recordStage(s,completed,links){
    const stage=s?.stage;
    if(stage==='合格'||stage==='入学手续完成')return programView('offer',stage==='合格'?'已确认合格':'入学手续完成');
    if(completed==='offer')return programView('offer','已办妥入学缴费或手续');
    if(stage==='结束申请')return programView('ready','申请已结束');
    const personalInterview=!!s?.interview&&['已获资格','已参加'].includes(s.interviewState);
    const eligibleAfterScreening=stage==='一次选考通过'&&links.length&&links.every(r=>r.events?.some(e=>
      (e.code==='interview'||e.code==='interview_window')&&e.gates?.includes('passed_first_round')));
    if(stage==='校内考与面试'||personalInterview||completed==='interview'||eligibleAfterScreening){
      const label=completed==='interview'||s.interviewState==='已参加'&&personalInterview?'已参加面试':
        personalInterview||eligibleAfterScreening?'已取得面试资格':'已进入校内考与面试阶段';
      return programView('interview',stage==='等待结果'?label+'，等待结果':label);
    }
    if(['已出愿','一次选考通过','等待结果'].includes(stage))return programView('applied',stage);
    if(completed==='applied')return programView('applied','已完成网申');
    return programView('ready','准备出愿');
  }
  function emblem(disciplineSvg,stage){
    return '<span class="ss-emblem">'+disciplineSvg+(stage||emptyProgram()).marker+'</span>';
  }
  function forBook(book,luckyKey=book?.prefs?.luckySchool||''){
    const d=window.UniversityDirectory,records=book?.schools||[];
    const routeRecords=new Map(),linksByRecord=new Map(),byProgram=new Map(),byRecord=new Map(),knownKeys=new Set();
    for(const s of records){
      const p=catalogProgram(s),key=keyFor(s);if(key)knownKeys.add(key);
      if(!p)continue;
      const routes=[...new Set(s.directory.routes||[])].filter(id=>p.links.some(l=>l.offeringId===id))
        .map(id=>window.DirectoryRoutes?.byId?.[id]).filter(r=>r&&r.institutionId===p.schoolId);
      linksByRecord.set(s.id,routes);
      for(const route of routes){
        if(!routeRecords.has(route.id))routeRecords.set(route.id,[]);
        routeRecords.get(route.id).push(s);
      }
    }
    const {confirmed,schoolOffers}=storedProgress(book,routeRecords);
    for(const s of records){
      const p=catalogProgram(s),key=keyFor(s),view=recordStage(s,confirmed.get(s.id),linksByRecord.get(s.id)||[]);
      byRecord.set(s.id,view);
      if(view.key==='offer'&&key)schoolOffers.add(key);
      if(p&&(!byProgram.has(p.id)||order[view.key]>order[byProgram.get(p.id).key]))byProgram.set(p.id,view);
    }
    function program(target){
      if(!target)return emptyProgram();
      if(typeof target==='string')return byProgram.get(target)||byRecord.get(target)||emptyProgram();
      if(d?.programs?.get(target.id)===target)return byProgram.get(target.id)||emptyProgram();
      return byRecord.get(target.id)||recordStage(target,undefined,[]);
    }
    function groupIdentity(group){
      const keys=new Set(group.items.map(row=>keyFor(row.school)).filter(Boolean));
      // The existing ranking can group a manual alias with a real institution. It must
      // never give that institution the manually entered admission or its good-luck mark.
      if(d?.schools?.has(group.key)&&keys.has(group.key))return group.key;
      return keys.size===1?[...keys][0]:'';
    }
    function school(target){
      let key='';
      if(typeof target==='string')key=d?.schools?.has(target)||knownKeys.has(target)?target:'';
      else if(Array.isArray(target?.items))key=groupIdentity(target);
      else key=keyFor(target);
      const lucky=!!key&&key===luckyKey,offer=!!key&&schoolOffers.has(key);
      const className=[lucky||offer?'ss-school':'',lucky?'ss-lucky':'',offer?'ss-has-offer':''].filter(Boolean).join(' ');
      const art=lucky?'<span class="ss-field" aria-hidden="true">'+sage+sageSprigs+'<span class="ss-sage-distant">'+sageSprigs+'</span></span>':'';
      const stamp='<span class="ss-offer" role="img" aria-label="本校已有录取" title="本校已有录取"><img src="assets/offer-seal.webp" width="40" height="40" decoding="async" alt=""></span>';
      const badge='<span class="ss-luck-label">'+guideLeaf+'<span>鼠尾草的指引</span></span>';
      const badges=lucky||offer?'<span class="ss-marks">'+(lucky?badge:'')+(offer?stamp:'')+'</span>':'';
      return {key,lucky,offer,className,art,badges};
    }
    return {school,program};
  }
  return {keyFor,forBook,emblem};
})();
