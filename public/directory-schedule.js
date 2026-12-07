'use strict';
window.DirectorySchedule=(()=>{
  const routes=DirectoryRoutes.byId;
  const conditions={watching:'已加入志望',applied:'出愿后',admitted:'合格后',passed_first_round:'通过一轮后',using_hand_delivery:'本人选择到校递交',using_post:'本人选择邮寄',uncertain_eligibility:'需要资格预审',applied_with_november_pending:'已出愿，11 月 EJU 待出分',both_eju_tickets_submitted:'已提交两场 EJU 准考证',approved_pending_qualification_b_or_c:'资格 B／C 获准后补交',applied_with_prior_eju:'使用此前的 EJU 考次出愿',admitted_on_path_a:'合格且采用 A 路线',admitted_on_path_b:'合格且采用 B 路线',admitted_with_toefl:'以托福成绩合格'};
  const subjects={japanese:'日本语',japanese_excluding_writing:'日本语',japanese_writing:'记述',japan_and_world:'综合科目',math_course_1:'数学 1',math_course_2:'数学 2',physics:'物理',chemistry:'化学',biology:'生物'};
  Object.assign(conditions,{enrollment_postal:'已核准邮寄办理入学手续',enrollment_in_person:'选择到校办理入学手续'});
  const stages=['watching','applied','passed_first_round','admitted'];
  const routeFor=id=>routes[id];
  const linksFor=s=>(s.directory?.routes||[]).filter(id=>UniversityDirectory.linksForYear(UniversityDirectory.forProgram(s),s.year).some(l=>l.offeringId===id)).map(routeFor).filter(Boolean);
  function applicationEnd(s){
    const ends=linksFor(s).map(r=>{
      const web=r.events.find(e=>e.code==='web_close'||e.code==='application_closes');
      if(web)return web.at.slice(0,10);
      return r.events.filter(e=>e.code==='documents_arrive'||e.code==='hand_delivery_close').map(e=>e.at.slice(0,10)).sort().at(-1);
    });
    return ends.length&&ends.every(Boolean)?ends.sort().at(-1):'';
  }
  const fmtTime=e=>e.precision==='date'?'':(e.precision==='approximate_minute'?'约 ':'')+e.at.slice(11,16)+(e.end_at?'–'+e.end_at.slice(11,16):'')+' JST';
  function facts(raw,year){
    const result={};
    for(const [id,v] of Object.entries(raw||{})){
      if(!Object.hasOwn(routes,id)||year!==undefined&&routes[id].year!==year||!v)continue;
      const stamp=typeof v.registered==='string'?v.registered:'';
      const valid=/^\d{4}-\d\d-\d\d(?:T(?:[01]\d|2[0-3]):[0-5]\d)?$/.test(stamp)&&Kazami.dateOK(stamp.slice(0,10));
      result[id]={registered:valid?stamp:'',conditions:[...new Set(Array.isArray(v.conditions)?v.conditions:[])].filter(k=>Object.hasOwn(conditions,k)),updated:typeof v.updated==='string'?v.updated.slice(0,40):''};
    }
    return result;
  }
  function readProgress(raw,year){
    const saved={};
    for(const [key,entry] of Object.entries(raw||{})){
      if(!key||key.length>680||Object.hasOwn(Object.prototype,key)||typeof entry?.done!=='boolean')continue;
      const ids=Array.isArray(entry.routes)?[...new Set(entry.routes.filter(id=>Object.hasOwn(routes,id)&&(year===undefined||routes[id].year===year)))]:[];
      if(ids.length&&typeof entry.updated==='string'&&Number.isFinite(Date.parse(entry.updated)))saved[key]={done:entry.done,mailed:entry.mailed===true,updated:entry.updated.slice(0,40),routes:ids};
    }
    return saved;
  }
  function resolve(e,records,fact={}){
    if(!e.at)return null;
    if(e.mode==='personal'){
      if(!fact.registered)return null;
      const cap=e.at.slice(0,16);
      if(e.relative_hours){
        if(fact.registered.length!==16)return null;
        const timestamp=Date.parse(fact.registered+':00+09:00')+(e.relative_hours.hours+9)*3600000;
        const own=new Date(timestamp).toISOString().slice(0,16);
        return {...e,at:own<cap?own:cap,precision:'minute',preview:false};
      }
      const rule=e.personal_deadline;if(!rule)return null;
      const day=Kazami.shift(fact.registered.slice(0,10),rule.days_including_anchor-1);
      const own=day+'T'+(rule.local_deadline_hhmm||'23:59'),limited=own>=cap;
      return {...e,at:limited?cap:rule.precision_before_cap==='date'?day:own,precision:limited?'minute':rule.precision_before_cap,preview:false};
    }
    const reached=k=>k==='watching'||records.some(s=>k==='admitted'?['合格','入学手续完成'].includes(s.stage):k==='passed_first_round'?['一次选考通过','校内考与面试','等待结果','合格','入学手续完成'].includes(s.stage):s.stage!=='准备出愿'&&s.stage!=='结束申请');
    if(e.mode==='conditional'&&!e.gates.every(k=>stages.includes(k)?reached(k):fact.conditions?.includes(k)))return null;
    return {...e,preview:e.mode==='preview'&&!reached(e.trigger)};
  }
  function events(book){
    const subscribed=new Map();
    for(const s of book.schools)for(const route of linksFor(s)){
      if(!subscribed.has(route.id))subscribed.set(route.id,[]);
      subscribed.get(route.id).push(s);
    }
    const unique=new Map();
    for(const [id,records] of subscribed){
      const route=routeFor(id),fact=book.prefs.routeFacts?.[id];
      for(const original of route.events){
        const e=resolve(original,records,fact);if(!e)continue;
        const registered=e.mode==='personal'?(fact?.registered||''):'';
        const key=(e.sharedKey||e.id)+'|'+e.at+(registered?'|'+registered:'');
        if(unique.has(key)){
          const row=unique.get(key);for(const s of records)if(!row.schoolIds.includes(s.id))row.schoolIds.push(s.id);
          if(!row.routeIds.includes(id))row.routeIds.push(id);
          row.preview=row.preview&&e.preview;continue;
        }
        unique.set(key,{id:e.id,key:'catalog-'+e.id,act:'dir-event',catalogEvent:true,system:true,calendarSource:'school',kind:e.preview?'wait':'todo',due:e.at.slice(0,10),
          title:e.label_zh,meta:'',schoolIds:records.map(s=>s.id),routeIds:[id],name:records[0].name,preview:e.preview,event:e,route,registered});
      }
    }
    const list=Array.from(unique.values());
    const archived=new Set(book.schools.filter(s=>['结束申请','入学手续完成'].includes(s.stage)).map(s=>s.id));
    for(const row of list){
      row.archived=row.schoolIds.every(id=>archived.has(id));
      const action=AdmissionActions.describe(row);
      row.handling=action;
      row.progressKey=action.key||'';
      const saved=row.progressKey&&book.prefs.eventProgress?.[row.progressKey];
      row.done=!!saved?.done;row.mailed=!!(action.tracksMail&&saved?.mailed);
      row.kind=row.preview||!action.actionable?'wait':'todo';
      row.meta=[row.name,fmtTime(row.event),row.mailed&&!row.done?(action.mailedLabel||'已寄出，待确认送达'):'',row.preview?'校方预告 · '+(conditions[row.event.trigger]||row.event.condition):''].filter(Boolean).join(' · ');
    }
    return list;
  }
  function evidence(items){
    const {esc}=KazamiUI;
    return (items||[]).map(v=>{
      const s=UniversityDirectory.data.sources[v.source_id]||DirectoryRoutes.sources[v.source_id],url=Kazami.usableURL(s?.url);
      return url?'<a class="dir-source" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(s.title||'校方要项')+(v.pdf_pages?.length?' · 第 '+esc(v.pdf_pages.join('、'))+' 页':'')+'</a>':'';
    }).filter(Boolean).join(' ');
  }
  function requirements(dir){
    const all=(dir?.routes||[]).map(routeFor).filter(Boolean);
    if(!all.length)return {};
    const e=all[0].scores?.eju;if(!e||!all.every(x=>JSON.stringify(x.scores?.eju)===JSON.stringify(e)))return {};
    const fixed=[],choices=[];let count=1;
    for(const g of e.all_of_subject_groups||[]){
      const list=g.subjects.flatMap(k=>k==='math_course_unspecified'?['数学 1','数学 2']:subjects[k]||[]);
      if(g.min_count===list.length)fixed.push(...list);else{choices.push(...list);count=g.min_count;}
    }
    const min=e.hard_minimum_scores?.find(k=>k.metric==='total'&&k.operator==='gte'),parts=(e.total_components||[]).map(key=>subjects[key]).filter(Boolean);
    const languages=e.permitted_non_japanese_subject_languages||[];
    const out={eju:!!e.required,sessions:e.accepted_sessions||[],subjects:fixed,electives:choices,electiveCount:count,lang:languages.length===1?(languages[0]==='ja'?'日语':'英语'):'不限',
      sumMin:min&&parts.length?String(min.value):'',sumParts:parts};
    // The exam office can offer several alternative English tests. Only map the
    // iBT requirement here when it is the sole published route.
    const en=all[0].scores.english,opts=en?.options||[];
    if(opts.length===1&&opts[0].test==='toefl_ibt'&&all.every(x=>JSON.stringify(x.scores.english)===JSON.stringify(en))){
      const t=opts[0],gate=t.minimum_any_of?.find(x=>x.scale==='band_6')||t.minimum_any_of?.[0];
      Object.assign(out,{toefl:true,min:gate?String(gate.value):'',scale:gate?.scale==='points_120'?'0–120':'1–6',mybest:t.score_types?.includes('mybest'),home:t.verified_delivery_modes?.includes('home_edition'),ibtFrom:t.test_on_or_after,ibtTo:t.test_on_or_before,delivery:'机构送分'});
    }
    return out;
  }
  function scoreRows(s,key,exam){
    if(!s.directory||s.customRequirements)return null;
    const all=linksFor(s);if(!all.length)return null;
    const r=all[0].scores;
    if(key==='TOEFL'&&s.toefl&&r.english?.options?.length===1){
      const option=r.english.options[0],dates=option.minimum_test_date_ranges;
      if(!dates?.length)return null;
      const range=exam?.date&&dates.find(x=>(!x.start||exam.date>=x.start)&&(!x.end||exam.date<=x.end)),gate=range&&option.minimum_any_of?.find(x=>x.scale===range.scale);
      return gate?{min:String(gate.value),scale:range.scale==='points_120'?'0–120':'1–6'}:{review:'请按本人考试日期核对适用分制与门槛'};
    }
    if(key==='EJU'&&(r.eju?.relative_gate||r.eju?.any_of_subject_paths)){
      return {review:'须用同考次全国平均逐项核对日本语各分项和指定科目，参见校方要项'};
    }
    if(key==='EJU'&&r.eju?.all_of_subject_groups?.some(g=>g.subjects.includes('math_course_unspecified')))return {review:'校方列明数学，具体课程须与当年要项核对'};
    return null;
  }
  function profile(s){
    const {esc,action}=KazamiUI;
    const day=Kazami.today(),selected=events(Kazami.read()).filter(x=>!x.done&&x.schoolIds.includes(s.id)&&x.due>=day).sort((a,b)=>a.due.localeCompare(b.due));
    return linksFor(s).map(r=>{
      const en=r.scores?.english,eju=r.scores?.eju,ref=evidence(r.evidence),upcoming=selected.find(x=>x.routeIds.includes(r.id));
      const status=x=>x.mode==='personal'?'按本人登记时间计算':x.mode==='conditional'?x.condition:x.mode==='preview'?(conditions[x.trigger]||x.condition)+' · 校方预告':'校方日程';
      const eventList=r.events.map(ev=>'<li><span>'+esc(ev.label_zh)+'</span><small>'+esc((ev.mode==='personal'?'校方最晚 ':'')+(ev.at?ev.at.slice(0,10)+' '+fmtTime(ev):'日期待定')+' · '+status(ev))+'</small></li>').join('');
      return '<div class="dir-route-info"><strong>'+esc(DirectoryUI.routeLabel(r.id))+'</strong>'+
        (eju?'<p class="dir-note">EJU 采用考次 '+esc((eju.accepted_sessions||[]).join(' / '))+(eju.relative_gate?' · 逐项与同场次全国平均核对':'')+'</p>':'')+
        (en?.requirement==='one_of'?'<p class="dir-note">英语证明 · '+esc(en.options.map(o=>({toefl_ibt:'TOEFL iBT',ielts_academic:'IELTS Academic',toeic_lr:'TOEIC L&R'})[o.test]||o.test.replaceAll('_',' ').toUpperCase()).join(' / '))+' 中择一</p>':'')+
        '<details class="dir-score-detail"><summary>校方成绩要求与口径</summary>'+r.rules.map(line=>'<p class="dir-note">'+esc(line)+'</p>').join('')+ref+'</details>'+
        '<details class="dir-score-detail"><summary>校方日程与依据 · '+r.events.length+' 项</summary><ol class="dir-timeline">'+eventList+'</ol>'+ref+'</details>'+
        (upcoming?action('dir-cal-date','在日历查看下一项',{id:upcoming.due,cls:'text-btn',icon:'calendar',size:15}):'')+
        (r.events.some(e=>['conditional','personal'].includes(e.mode))?action('dir-conditions','设置个人日程条件',{id:r.id,cls:'text-btn',icon:'pen',size:15}):'')+'</div>';
    }).join('');
  }
  function eventView(id){
    const D=Desk,U=KazamiUI,esc=U.esc,row=events(D.book).find(x=>x.id===id);if(!row)return;
    const e=row.event,canMark=row.handling.actionable&&!row.preview&&!row.archived;
    const mail=canMark&&row.handling.tracksMail&&!row.done?U.action(row.mailed?'dir-unmail':'dir-mail',row.mailed?'撤销寄出记录':'标记已寄出',{id:row.id,cls:'soft'}):'';
    const progress=canMark?'<div class="official-progress"><span>'+esc(row.done?row.handling.doneLabel:row.mailed?(row.handling.mailedLabel||'已寄出，待确认送达'):row.handling.pendingLabel)+'</span><div>'+mail+U.action(row.done?'dir-reopen':'dir-complete',row.done?'撤销办理记录':'标记'+row.handling.doneLabel,{id:row.id,icon:row.done?'cycle':'check',cls:row.done?'soft':'primary'})+'</div></div>':'';
    const note=row.preview?'校方预告 · '+(conditions[e.trigger]||e.condition):row.archived?'志望已归档':!row.handling.actionable?'校方通知 · '+row.handling.pendingLabel:'校方日程';
    const anchors=canMark&&['web_close','application_closes'].includes(e.code)?row.routeIds.filter(k=>routes[k].events.some(ev=>ev.mode==='personal')):[];
    const fee=anchors.map(k=>U.action('dir-conditions','登记实际网申时间，计算缴费期限'+(anchors.length>1?' · '+DirectoryUI.routeLabel(k):''),{id:k,cls:'text-btn'})).join('');
    D.modal(row.title,'<div class="detail"><h3>'+esc(row.name)+'</h3><p>'+esc(row.due+' '+fmtTime(e)+(e.precision==='date'?' · 日本日期':''))+'</p><p>'+esc(e.time_note_zh||'')+'</p><p>'+esc(note)+'</p>'+progress+fee+evidence(e.evidence)+'<div class="detail-actions">'+row.schoolIds.map(k=>{const s=D.book.schools.find(x=>x.id===k);return U.action('school-view',s.faculty,{id:s.id,cls:'text-btn'});}).join('')+'</div></div>');
    for(const button of document.querySelectorAll('.official-progress [data-action]'))button.dataset.progressKey=row.progressKey;
  }
  function mark(id,step,expectedKey){
    let changed=false;
    Kazami.change(b=>{
      const row=events(b).find(x=>x.id===id);
      if(!row||!row.handling.actionable||row.preview||row.archived||row.progressKey!==expectedKey)return;
      const mail=step==='mail'||step==='unmail';
      if(mail&&(!row.handling.tracksMail||row.done))return;
      const done=mail?row.done:step===true,mailed=mail?step==='mail':row.mailed;
      if(done===row.done&&mailed===row.mailed)return;
      b.prefs.eventProgress[row.progressKey]={done,mailed,updated:new Date().toISOString(),routes:row.routeIds.slice()};changed=true;
    });
    Desk.render();
    if(document.querySelector('dialog[open]')){eventView(id);document.querySelector('.official-progress button')?.focus({preventScroll:true});}
    else document.querySelector('.cal-mark[data-progress-key="'+CSS.escape(expectedKey)+'"]')?.focus({preventScroll:true});
    if(changed)Desk.toast(step==='mail'?'已记下寄出，送达后可继续确认':step===true?'已记下办理进度':'已更新办理进度');
  }
  function conditionForm(id){
    const r=routeFor(id),book=Desk.book,rec=book.schools.find(s=>s.directory?.routes.includes(id));if(!r||!rec)return;
    const {esc}=KazamiUI,f=book.prefs.routeFacts?.[id]||{},personal=r.events.filter(e=>e.mode==='personal'),time=personal.some(e=>e.relative_hours);
    const cond=[...new Set(r.events.filter(e=>e.mode==='conditional').flatMap(e=>e.gates).filter(k=>!stages.includes(k)))];
    Desk.modal('个人日程条件','<form id="dir-conditions-form" class="form"><h3>'+esc(DirectoryUI.routeLabel(id))+'</h3>'+
      (personal.length?'<label class="field"><span>本人完成网申的'+(time?'日期与时间':'日期')+'（日本时间）</span><input name="registered" type="'+(time?'datetime-local':'date')+'" value="'+esc((f.registered||'').slice(0,time?16:10))+'"><small>填入实际完成网申的时间，手帐会依这条路线的规则算出缴费期限。</small></label>':'')+
      cond.map(k=>'<label class="checkbox"><input type="checkbox" name="condition" value="'+esc(k)+'" '+(f.conditions?.includes(k)?'checked':'')+'>'+esc(conditions[k]||k)+'</label>').join('')+
      '<p class="errorline" hidden></p><div class="form-actions"><button class="primary" type="submit">保存并更新日历</button></div></form>');
    document.querySelector('#dir-conditions-form').onsubmit=e=>{
      e.preventDefault();const fd=new FormData(e.currentTarget),selected=fd.getAll('condition'),reg=String(fd.get('registered')||'');
      if([['using_post','using_hand_delivery'],['enrollment_postal','enrollment_in_person'],['applied_with_prior_eju','applied_with_november_pending'],['admitted_on_path_a','admitted_on_path_b']].some(pair=>pair.every(k=>selected.includes(k)))){
        const err=e.currentTarget.querySelector('.errorline');err.hidden=false;err.textContent='同一组里有两项互相冲突，请留下实际采用的那一项。';return;
      }
      Kazami.change(b=>{if(b.schools.some(s=>s.directory?.routes.includes(id)))b.prefs.routeFacts[id]={registered:reg,conditions:selected,updated:new Date().toISOString()};});
      Desk.render();Sheets['school-view'](rec.id);Desk.toast('个人日程条件已更新');
    };
  }
  return {events,profile,evidence,eventView,conditionForm,requirements,scoreRows,facts,readProgress,mark,linksFor,routeFor,applicationEnd};
})();
