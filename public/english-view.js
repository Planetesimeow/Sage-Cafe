'use strict';
window.EnglishView=(()=>{
  const {esc,icon,options}=KazamiUI;
  const names={toefl:'托福',ielts:'雅思'};
  const localChoices=new Map();
  const family=e=>{const id=AdmissionEnglish.familyOf(e);return Object.hasOwn(names,id)?id:'';};
  const forReport=r=>r.optionId?.startsWith('ielts')?'ielts':r.optionId?.startsWith('toefl')?'toefl':'';
  function latest(exams,kind){
    const sorted=exams.filter(e=>family(e)===kind).sort(ScoreRules.newest);
    return sorted.find(e=>e.phase==='已出分')||sorted[0];
  }
  function selected(book){
    if(names[book.prefs.englishView])return book.prefs.englishView;
    const exams=['toefl','ielts'].map(k=>latest(book.exams,k)).filter(Boolean);
    const first=exams.sort((a,b)=>Number(b.phase==='已出分')-Number(a.phase==='已出分')||ScoreRules.newest(a,b))[0];
    return family(first)||'toefl';
  }
  function toggle(current,place,route=''){
    const other=current==='ielts'?'toefl':'ielts';
    return '<button type="button" class="english-switch" data-action="english-switch" data-id="'+other+'" data-place="'+place+'" data-route="'+esc(route)+'" aria-label="切换到'+names[other]+'">'+icon('cycle',14)+'<span>切换到'+names[other]+'</span></button>';
  }
  const scope=(s,id)=>Kazami.bookScope+'/'+s.id+'/'+id;
  function routeView(book,s,g){
    const id=g.routeIds[0], tie=localChoices.get(scope(s,id)), current=selected(book);
    const reports=g.reports, match=reports.filter(r=>forReport(r)===current);
    const chosen=reports.find(r=>r.optionId===tie)||(match.find(r=>r.pass)||match.find(r=>r.exam)||match[0])||reports.find(r=>r.pass)||reports.find(r=>r.exam)||reports[0];
    let control='';
    if(reports.length===2&&new Set(reports.map(forReport)).size===2&&reports.every(forReport))control=toggle(forReport(chosen),'wish',id);
    else if(reports.length>1)control='<label class="english-options">查看哪项证明<select data-english-route="'+esc(id)+'" data-school="'+esc(s.id)+'">'+options(reports.map(r=>[r.optionId,r.label]),chosen.optionId)+'</select></label>';
    const hint=g.state==='met'&&!chosen.pass?'已有另一份英语成绩满足这项要求。':
      chosen.exam?chosen.label+' · '+(chosen.exam.score||chosen.exam.phase):'查看'+chosen.label+'的要求';
    return {chosen,control,hint};
  }
  function move(kind,place,route,explicit){
    const scoped=document.querySelectorAll('.wish-rule[data-english-group][open]');
    const opened=[...scoped].map(el=>el.dataset.englishGroup);
    if(kind&&names[kind]){
      if(!Kazami.rehearsing)for(const key of localChoices.keys())if(key.startsWith(Kazami.bookScope+'/'))localChoices.delete(key);
      Kazami.change(book=>{book.prefs.englishView=kind;book.prefs.englishAt=new Date().toISOString();});
    }
    if(explicit)localChoices.set(scope({id:explicit.school},route),explicit.option);
    Desk.render();
    for(const key of opened)document.querySelector('.wish-rule[data-english-group="'+CSS.escape(key)+'"]')?.setAttribute('open','');
    const selector=place==='select'?'select[data-english-route="'+CSS.escape(route)+'"]':'[data-action="english-switch"][data-place="'+place+'"]'+(route?'[data-route="'+CSS.escape(route)+'"]':'');
    document.querySelector(selector)?.focus({preventScroll:true});
  }
  document.addEventListener('change',event=>{
    const el=event.target.closest('select[data-english-route]');if(!el)return;
    move(forReport({optionId:el.value}),'select',el.dataset.englishRoute,{school:el.dataset.school,option:el.value});
  });
  return {family,latest,selected,toggle,routeView,move};
})();
