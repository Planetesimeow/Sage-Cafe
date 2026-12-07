'use strict';
window.DirectoryUI=(()=>{
  const C=UniversityDirectory,K=Kazami,D=Desk,U=KazamiUI,B=BrewRules;
  const {esc,icon,action,options}=U;
  const brief=(a,l,id)=>action(a,l,{id,cls:'text-btn'});
  const linked=(url,label)=>K.usableURL(url)?'<a class="dir-source" href="'+esc(K.usableURL(url))+'" target="_blank" rel="noopener noreferrer">'+esc(label)+' '+icon('link',13)+'</a>':'';
  const names=(s)=>s.nameJa!==C.schoolName(s)?'<small lang="ja">'+esc(s.nameJa)+'</small>':'';
  const shortName=C.shortName;
  const tag=(sector)=>'<span class="dir-type '+tone(sector)+'">'+esc(C.typeLabels[sector]||'类型待核')+'</span>';
  const tone=t=>['national','public','private'].includes(t)?'tone-'+t:'tone-unknown';
  const emblem=(type,category,size)=>DisciplineBadges.badge(C.typeLabels[type]||'',category,size);
  const labelCat=id=>DisciplineBadges.categories.find(g=>g.id===id)?.label||'方向待确认';
  const statusLabel=p=>p.state==='mext_announcement_intake_stop'?'已公布停招':p.state==='no_new_intake_in_base_table'?'名录里暂无新生记录':!p.selectable?'暂不能加入志望':C.linksForYear(p,K.entryYear).length?'已核对 '+K.entryYear+' 入学要项':C.reviewStatus(p,K.entryYear).label;
  const lookup=(s,p)=>p?.schoolId===s?.id;
  function windowFacts(p,book,routeIds,now=new Date()){
    return AdmissionWindows.summary(p,now,{year:book.entryYear,routeIds,routeFacts:book.prefs.routeFacts,eventProgress:book.prefs.eventProgress});
  }
  function windowMarkup(p,book,routeIds,now){
    const data=windowFacts(p,book,routeIds,now);
    const state=p.selectable?data.label:statusLabel(p),summary=p.selectable?data.deadline:'';
    return '<b class="window-state" data-phase="'+esc(data.phase||'unknown')+'">'+esc(state)+'</b>'+(summary?' · '+esc(summary):'')+(data.entry?'<span class="entry-unit">'+esc(data.entry)+'</span>':'');
  }
  function windowTag(p,book,routeIds,now){
    return '<span class="application-window" data-window-program="'+esc(p.id)+'"'+(routeIds?' data-window-routes="'+esc(routeIds.join(','))+'"':'')+'>'+windowMarkup(p,book,routeIds,now)+'</span>';
  }
  function refreshWindows(){
    const nodes=document.querySelectorAll('[data-window-program]');if(!nodes.length)return;
    const book=currentBook(),now=new Date();
    for(const node of nodes){
      const p=C.programs.get(node.dataset.windowProgram);if(!p)continue;
      const routes=node.dataset.windowRoutes;
      const html=windowMarkup(p,book,routes===undefined?undefined:routes?routes.split(','):[],now);
      if(node.innerHTML!==html)node.innerHTML=html;
    }
  }
  const currentBook=()=>K.read();
  const registered=(p,book=currentBook())=>book.schools.find(s=>s.directory?.programId===p.id);
  const initial=()=>({query:'',type:'',category:'',verified:false,schoolId:'',schoolLimit:8,majorLimit:12,majorQuery:''});
  let state=initial();
  let context='page',returnBrew=false,current=[],lastTrigger=null;
  const host=()=>document.querySelector('dialog[open] [data-directory-browser]')||document.querySelector('main [data-directory-browser]');
  function panel(){
    return '<section class="panel dir-browser'+(context==='page'?' paper-leaf leaf-herb':'')+'" data-directory-browser aria-label="全国大学与专业检索"><div class="dir-tools"><label class="dir-search">'+icon('search',20)+'<input type="search" id="dir-query" aria-label="用中文或日文搜大学、专业" placeholder="中文或日文校名、专业、地区" value="'+esc(state.query)+'"></label>'+
      '<label class="dir-select"><span>学校类型</span><select id="dir-type">'+options(Object.entries(C.typeLabels),state.type,'全部类型')+'</select></label>'+
      '<label class="dir-select"><span>专业方向</span><select id="dir-category">'+options(DisciplineBadges.categories.map(g=>[g.id,g.label]),state.category,'全部方向')+'</select></label>'+
      '<label class="dir-check"><input type="checkbox" id="dir-verified" '+(state.verified?'checked':'')+'>已有正式路线</label></div>'+
      '<div class="dir-columns"><div class="dir-school-column"><div class="dir-section-caption" id="dir-count" aria-live="polite"></div><div id="dir-schools"></div></div><div id="dir-programs" class="dir-program-column" tabindex="-1"></div></div></section>';
  }
  function page(){
    context='page';returnBrew=false;
    return '<div class="pagebar"><div><h1 class="page-title">大学名录</h1><p>'+K.entryYear+' 年 4 月入学 · 从校名或专业开始找。</p></div>'+action('dir-mine','我的志望',{icon:'book'})+'</div>'+panel();
  }
  function open(fromBrew=false,keep=false){
    if(!keep)state=initial();
    context='dialog';returnBrew=fromBrew;
    D.modal('从大学名录选择志望',panel()+'<div class="dir-footer">'+brief('dir-manual','手动登记名录外志望')+(returnBrew?brief('brew-return','返回调配台'):'')+'</div>');
    refresh();host().querySelector('#dir-query').focus({preventScroll:true});
  }
  function refresh(){
    const root=host();if(!root)return;
    current=C.search(state.query,state.type,state.category,state.verified);
    if(!current.some(r=>r.school.id===state.schoolId)){state.schoolId=current[0]?.school.id||'';state.majorLimit=12;state.majorQuery='';}
    root.querySelector('#dir-count').textContent=current.length+' 所大学';
    const themes=SchoolStages.forBook(currentBook());
    root.querySelector('#dir-schools').innerHTML=current.slice(0,state.schoolLimit).map(({school:s,programs:ps})=>{
      const skin=themes.school(s.id);
      return '<button class="dir-school '+tone(s.sector)+' '+skin.className+'" type="button" data-action="dir-school" data-id="'+esc(s.id)+'" aria-pressed="'+(state.schoolId===s.id)+'">'+skin.art+'<span><strong>'+esc(C.schoolName(s))+'</strong>'+names(s)+'<small>'+esc([s.prefecture,ps.length?ps.length+' 个专业':'暂无本科条目'].filter(Boolean).join(' · '))+'</small></span>'+skin.badges+tag(s.sector)+'</button>';
    }).join('')+
      (current.length>state.schoolLimit?brief('dir-more-schools','再显示 '+Math.min(12,current.length-state.schoolLimit)+' 所'):'');
    drawSchool(root);
  }
  function drawSchool(root=host(),rowsOnly=false){
    if(!root)return;
    const selected=current.find(r=>r.school.id===state.schoolId),el=root.querySelector('#dir-programs');
    if(!selected){el.innerHTML=U.emptyPanel('这一页没找到。换个日文校名或旧校名，或少选一项筛选条件试试。',brief('dir-reset','重置筛选'));return;}
    const {school:s,programs:all}=selected;
    const term=C.fold(state.majorQuery);
    const pool=all.filter(p=>!term||C.searchable(p).includes(term));
    const display=pool.slice().sort((a,b)=>Number(b.selectable)-Number(a.selectable)||Number(!!C.linksForYear(b,K.entryYear).length)-Number(!!C.linksForYear(a,K.entryYear).length));
    const book=currentBook(),now=new Date();
    const my=new Map(book.schools.filter(r=>r.directory).map(r=>[r.directory.programId,r]));
    const themes=SchoolStages.forBook(book),schoolSkin=themes.school(s.id);
    const rows=display.slice(0,state.majorLimit).map(p=>{
      const mark=my.get(p.id),cat=C.direction(p),skin=themes.program(p);
      const below=[p.faculty!==shortName(p)?p.faculty:'',p.major&&p.department!==p.faculty?p.department:'',p.city||p.prefecture,p.years?p.years+'年制':'',p.mode==='distance'?'通信课程':''].filter(Boolean).join(' · ');
      const verb=mark?'已加入':p.selectable?'加入志望':statusLabel(p);
      const desc='win-'+context+'-'+p.id;
      return '<div class="dir-major '+skin.className+'">'+(skin.backdrop||'')+'<button class="dir-pick" data-action="'+(mark?'dir-open-selected':'dir-add')+'" data-id="'+esc(p.id)+'" '+(!p.selectable&&!mark?'disabled':'')+' aria-label="'+esc(verb+' '+shortName(p))+'" aria-describedby="'+esc(desc)+'">'+SchoolStages.emblem(emblem(s.sector,cat,43),skin)+'<span><strong lang="ja">'+esc(shortName(p))+'</strong><span id="'+esc(desc)+'">'+windowTag(p,book,mark?.directory.routes,now)+'</span><small>'+esc([below,mark&&skin.label].filter(Boolean).join(' · '))+'</small></span><span class="dir-add-label">'+(mark?icon('check',15):p.selectable?icon('plus',15):'')+esc(verb)+'</span></button>'+brief('dir-info','资料',p.id)+'</div>';
    }).join('');
    const majorRows=(rows||'<p class="dir-empty">'+(all.length?'在这所学校里没找到这个专业，试试学科或学部的名称。':'该校暂无可列出的本科学部或学科。')+'</p>')+
      (display.length>state.majorLimit?brief('dir-more-majors','再显示 '+Math.min(16,display.length-state.majorLimit)+' 个专业'):'');
    if(rowsOnly&&el.querySelector('.dir-major-rows')){el.querySelector('.dir-major-rows').innerHTML=majorRows;el.querySelector('.dir-majors-head span').textContent=pool.length+' 项';return;}
    const schoolCheck=SageIntakes.coverage?.[K.entryYear]?.schools[s.id];
    const schoolLabels={partial:'已有部分依据，各专业见下方',none_found:'暂未见本届要项',found:'已查到本届路线公告'};
    const schoolReview=schoolCheck?'<p class="dir-note">'+esc(K.entryYear+' 入学 · '+(schoolLabels[schoolCheck.state]||'校方资料待查')+' · 核对于 '+schoolCheck.checkedOn)+'</p>':'';
    const schoolSource=linked(schoolCheck?.url||s.admissionsUrl||s.homepage,'校方资料')||linked(C.data.sources[s.evidence?.[0]?.source_id]?.url,'名录出处');
    el.innerHTML='<header class="dir-school-title '+tone(s.sector)+' '+schoolSkin.className+'">'+schoolSkin.art+'<div>'+tag(s.sector)+'<h2>'+esc(C.schoolName(s))+'</h2>'+names(s)+'</div>'+schoolSkin.badges+'<span>'+schoolSource+'</span></header>'+schoolReview+
      '<div class="dir-majors-head"><h3>选择志望专业</h3><span>'+pool.length+' 项</span></div>'+
      (all.length>7||state.majorQuery?'<label class="dir-subsearch">'+icon('search',15)+'<input id="dir-major-query" aria-label="在本校查专业" placeholder="在本校查专业" value="'+esc(state.majorQuery)+'"></label>':'')+
      '<div class="dir-major-rows">'+majorRows+'</div>';
  }
  function selectSchool(id){
    state.schoolId=id;state.majorLimit=12;state.majorQuery='';refresh();
    if(matchMedia('(max-width:720px)').matches){const el=host()?.querySelector('#dir-programs');el?.focus({preventScroll:true});el?.scrollIntoView({block:'start',behavior:'instant'});}
  }
  function back(){
    if(context==='dialog')open(returnBrew,true);
    else{D.close();D.render();refresh();}
    const id=lastTrigger;if(id)host()?.querySelector('[data-id="'+CSS.escape(id)+'"]')?.focus({preventScroll:true});
  }
  const routeLabel=id=>{const o=C.offerings.get(id);return o?[o.unit||o.faculty,o.route,o.roundJa||({'first':'第一期','second':'第二期','late':'后期'})[o.round]].filter(Boolean).join(' · '):id;};
  const levelLabel=l=>({post_admission_destination:'入学后分流去向',faculty:'学部统一招生',department_or_major:'学科／专攻招生'})[l]||'正式路线';
  function programLinks(p,year=K.entryYear){
    const unique=new Map();
    for(const link of C.linksForYear(p,year)){
      const old=unique.get(link.offeringId);
      if(!old||old.level==='faculty'&&link.level!=='faculty')unique.set(link.offeringId,link);
    }
    return [...unique.values()];
  }
  const linkScope=link=>link.level==='faculty'&&C.offerings.get(link.offeringId)?.unitKind==='entry_class'?'仅关联学部 · 本专业分流去向待核':levelLabel(link.level);
  function routeDetails(p,book,id){
    const row=windowFacts(p,book,[id]).rows[0];if(!row)return '';
    const refs=new Map();
    const stages=row.endpoints.map(e=>{
      for(const ref of e.references){
        if(!refs.has(ref.sourceId))refs.set(ref.sourceId,new Set());
        for(const page of ref.pages)refs.get(ref.sourceId).add(page);
      }
      const notes=[e.condition,e.note].filter((v,i,all)=>v&&v!=='关注本路线'&&all.indexOf(v)===i);
      return '<dt>'+esc(e.label)+'</dt><dd>'+esc(e.date)+(e.precision==='date'?'（仅公布日期）':'')+notes.map(n=>'<small>'+esc(n)+'</small>').join('')+'</dd>';
    }).join('');
    const source=DirectorySchedule.evidence([...refs].map(([source_id,pages])=>({source_id,pdf_pages:[...pages].sort((a,b)=>a-b)})))||linked(row.source,'校方募集要项');
    return '<details class="dir-score-detail route-docs"><summary>递交方式与校方依据</summary>'+(row.entryKind==='class'?'<p>'+esc(row.unitText)+'</p>':'')+'<dl aria-label="各阶段的日本时间">'+stages+'</dl>'+source+'</details>';
  }
  function checkSource(p,year){
    const check=C.reviewStatus(p,year).check;
    return check?'<p class="dir-note">上次核对 '+esc(check.checkedOn)+' · '+linked(check.url,'查看核对来源')+'</p>':'';
  }
  function pastReference(p,year){
    const past=SageIntakes.legacyYear;
    if(year===past)return '';
    const links=programLinks(p,past);
    if(!links.length)return '';
    const records=links.map(link=>{
      const route=DirectorySchedule.routeFor(link.offeringId);
      const rules=route.rules.map(line=>'<p class="dir-note">'+esc(line)+'</p>').join('');
      const dates=route.events.filter(e=>e.at).map(e=>'<li>'+esc(e.label_zh+' · '+e.at.slice(0,e.precision==='date'?10:16).replace('T',' '))+'</li>').join('');
      return '<details class="dir-score-detail"><summary>'+esc(routeLabel(route.id))+'</summary>'+rules+(dates?'<ul>'+dates+'</ul>':'')+DirectorySchedule.evidence(route.evidence)+'</details>';
    }).join('');
    return '<details class="dir-score-detail intake-history"><summary>往年参考 · '+past+' 年 4 月入学</summary><p class="hint">这是上一届的要项，供你准备材料时参考。本届成绩对照和日历采用 '+year+' 入学的公告。</p>'+records+'</details>';
  }
  function picker(p,old){
    const s=C.schools.get(p.schoolId),book=currentBook();
    const routes=programLinks(p).map(l=>'<label class="dir-route-option"><input name="route" type="checkbox" value="'+esc(l.offeringId)+'" '+(old?.directory.routes.includes(l.offeringId)?'checked':'')+'><span><strong>'+esc(routeLabel(l.offeringId))+'</strong>'+windowTag(p,book,[l.offeringId])+'<small>'+esc([linkScope(l),l.note].filter(Boolean).join(' · '))+'</small></span></label>').join('');
    D.modal('选择要跟进的招生路线','<form class="form" id="dir-route-form"><h3>'+esc(C.schoolName(s)+' · '+shortName(p))+'</h3><p class="hint">勾出准备跟进的路线，栞会把对应的校方日程夹进岛上日历。</p>'+routes+'<p class="errorline" role="alert" hidden>请至少选一条招生路线。</p><div class="form-actions">'+brief(old?'school-view':'dir-back','返回',old?.id)+'<button type="submit" class="primary">'+(old?'保存路线':'加入我的志望')+'</button></div></form>');
    document.querySelector('#dir-route-form').onsubmit=e=>{e.preventDefault();const ids=new FormData(e.currentTarget).getAll('route');if(!ids.length){e.currentTarget.querySelector('.errorline').hidden=false;return;}save(p,ids,old);};
  }
  async function save(p,routes,previous){
    const s=C.schools.get(p.schoolId);if(!s?.selectable||!p.selectable||!lookup(s,p))return;
    const mode=K.bookKey;
    const update=()=>{
      if(K.bookKey!==mode)return;
      K.change(b=>{
        const old=b.schools.find(r=>r.directory?.programId===p.id);
        if(previous&&!old||old&&!previous)return;
        const bound=C.ref({schoolId:s.id,programId:p.id,routes,followNew:!routes.length},b.entryYear);
        const sc=K.school({...old,id:old?.id||'dir-'+p.id,name:C.schoolName(s),faculty:C.majorName(p),year:String(b.entryYear),route:bound.routes.map(routeLabel).join(' / ')||C.reviewStatus(p,b.entryYear).label,sector:s.sector,directory:bound,updated:new Date().toISOString()});
        if(old)b.schools[b.schools.indexOf(old)]=sc;else b.schools.push(sc);
        if(!b.prefs.brew.active){b.prefs.brew=B.recipe({...b.prefs.brew,active:true});b.prefs.brewAt=sc.updated;}
      });
    };
    if(!K.rehearsing&&navigator.locks?.request)await navigator.locks.request('sage-cafe-directory-selection',update);else update();
    if(K.bookKey!==mode)return;
    const viewContext=context,toBrew=returnBrew;
    D.close();D.render();
    if(SageDiscovery.directoryReturn()){D.toast('专业已经记好，来收下这枝鼠尾草吧。');return;}
    if(previous){const rec=registered(p,K.read());if(rec)Sheets['school-view'](rec.id);}
    else if(toBrew&&viewContext==='dialog'){BrewCounter.counter(true);}
    else if(viewContext==='dialog')open(false,true);
    D.toast(previous?'招生路线与日历已更新':routes.length?'专业已加入我的志望，校方日程已同步':'专业已加入我的志望');
  }
  function add(id){
    const p=C.programs.get(id);if(!p?.selectable)return;lastTrigger=id;
    const old=registered(p);if(old){openSelected(id);return;}
    const links=programLinks(p);
    if(links.length>1||links.length===1&&!C.exactRouteLink(links[0]))picker(p,null);else save(p,links.map(l=>l.offeringId),null);
  }
  function openSelected(id){
    const p=C.programs.get(id);if(!p)return;
    const record=registered(p);if(record)Sheets['school-view'](record.id);
  }
  function info(id){
    const p=C.programs.get(id);if(!p)return;lastTrigger=id;
    const school=C.schools.get(p.schoolId),cat=C.direction(p),book=currentBook(),existing=registered(p,book);
    const model={directory:{schoolId:p.schoolId,programId:p.id,routes:[]}},scores=C.facts(model)?.fields||{};
    const rows=B.dimensions.map(d=>{const r=scores[d.key];return '<div class="dir-fact"><b>'+esc(d.factLabel||d.label)+'</b><span>'+esc(r?.value?r.value+' / 100':'暂无分数')+'</span><small>'+esc(r?.note||'')+' '+linked(r?.source,'出处')+'</small></div>';}).join('');
    D.modal('专业资料','<div class="detail"><header class="dir-detail-title '+tone(school.sector)+'">'+emblem(school.sector,cat,53)+'<div><strong>'+esc(shortName(p))+'</strong><small>'+esc(C.schoolName(school)+' · '+C.majorName(p))+'</small></div></header><p>'+esc([labelCat(cat),p.field,p.prefecture,p.city,p.years?p.years+'年制':'',statusLabel(p)].filter(Boolean).join(' · '))+'</p>'+
      (programLinks(p).length?'<h3>'+book.entryYear+' 入学招生单位</h3>'+programLinks(p).map(l=>'<div class="route-record"><strong>'+esc(routeLabel(l.offeringId))+'</strong>'+windowTag(p,book,[l.offeringId])+routeDetails(p,book,l.offeringId)+'<small class="dir-note">'+esc(linkScope(l))+'</small></div>').join(''):'')+
      checkSource(p,book.entryYear)+pastReference(p,book.entryYear)+'<details class="dir-score-detail"><summary>查看五维评分与出处</summary>'+rows+'</details><div class="detail-actions">'+brief('dir-back','返回名录')+(existing?action('dir-open-selected','打开已选志望',{id,cls:'primary'}):p.selectable?action('dir-add','加入我的志望',{id,cls:'primary',icon:'plus'}):'')+'</div></div>');
  }
  function children(group,book,themes=SchoolStages.forBook(book)){
    return group.items.map(r=>{const s=r.school,p=C.forProgram(s),c=p?C.direction(p):DisciplineBadges.category('',s.faculty);
      const skin=themes.program(s);
      return '<div data-tour="stages" class="wish-major '+skin.className+'">'+(skin.backdrop||'')+'<button data-action="school-view" data-id="'+esc(s.id)+'">'+SchoolStages.emblem(emblem(group.sector,c,37),skin)+'<span><strong>'+esc(p?shortName(p):s.faculty||'学部待登记')+'</strong>'+(p?windowTag(p,book,s.directory.routes):'')+'<small>'+esc([p?.faculty||s.year,p?.city,skin.label].filter(Boolean).join(' · '))+'</small></span></button><span class="major-score">'+(r.score===null?'待补':r.score.toFixed(1)+' 分')+'</span>'+brief('remove-schools','移除',s.id)+'</div>';}).join('');
  }
  function groupCard(g,book,themes=SchoolStages.forBook(book)){
    const top=g.items[0],skin=themes.school(g);
    return '<details class="school-group '+tone(g.sector)+'" data-group="'+esc(g.key)+'"><summary class="rank-school '+skin.className+'" data-id="'+esc(top.school.id)+'">'+skin.art+'<span class="rank-place">'+(g.rank===null?'—':String(g.rank).padStart(2,'0'))+'</span><span class="rank-name"><strong>'+esc(g.name)+'</strong><small>'+esc([C.typeLabels[g.sector],g.items.length+' 个志望专业'].filter(Boolean).join(' · '))+'</small>'+rankExplanation(g)+'</span>'+skin.badges+icon('chevron',16)+'</summary><div class="wish-majors">'+children(g,book,themes)+(g.items.length>1?brief('dir-remove-school','移除整所学校',g.key):'')+'</div></details>';
  }
  function rankExplanation(g,showScore=true){
    if(g.manual)return '<small class="rank-basis">手动顺位</small>';
    if(g.score===null)return '<small class="rank-basis">'+esc(g.missing.length?'评分待补 · '+g.missing.join('、'):'可比较的评分资料待补')+'</small>';
    const labels={major:'专业排名',school:'学校排名',load:'课业轻松度',career:'就业',place:'地点'};
    const leaders=[...new Set(g.leaders)],lead=leaders.slice(0,2).join('、')+(leaders.length>2?'等 '+leaders.length+' 个专业':'');
    const best=(g.leaders.length>1?'并列最高':'本校最高')+(showScore?' '+g.score.toFixed(1)+' 分':'')+' · '+lead;
    const dims='计入'+g.counted.map(k=>labels[k]).join('、');
    const missing=g.excluded.length?'（占原配方 '+g.weight+'%） · 本次未计入'+g.excluded.map(k=>labels[k]).join('、'):'';
    return '<small class="rank-leader">'+esc(best)+'</small><small class="rank-basis">'+esc(dims+missing)+'</small>';
  }
  function groups(book){
    const result=B.ranking(book,book.prefs.brew,K.mode==='demo'),manual=!book.prefs.brew.active&&!C.directoryMode(book);
    return {result,manual,list:C.rankedGroups(result,book,manual)};
  }
  function mine(book,q,starOnly){
    const term=C.fold(q),{list}=groups(book);
    const matches=term?new Map(C.search(q).map(({school,programs})=>[school.id,new Set(programs.map(p=>p.id))])):null;
    const shown=list.filter(g=>(!starOnly||g.items.some(r=>r.school.star))&&(!term||g.items.some(({school:s})=>matches.get(g.key)?.has(s.directory?.programId)||C.fold([s.name,s.faculty,s.year,s.stage].join(' ')).includes(term))));
    const themes=SchoolStages.forBook(book);
    return shown.length?'<div class="school-groups">'+shown.map(g=>groupCard(g,book,themes)).join('')+'</div>':U.emptyPanel(book.schools.length?'这组条件下还没找到志望，换个词或看看全部学校吧。':'第一张志望卡还空着。去名录挑个想读的专业吧。',action('school-new','从名录选专业',{icon:'search'}));
  }
  function profile(s){
    const p=C.forProgram(s);if(!p)return '';
    const links=programLinks(p),cat=C.direction(p),levels=[...new Set(links.filter(l=>s.directory.routes.includes(l.offeringId)).map(linkScope))];
    return '<div class="dir-detail-title '+tone(C.sector(s))+'">'+emblem(C.sector(s),cat,50)+'<div><strong>'+esc(labelCat(cat))+'</strong><small>'+esc([C.typeLabels[C.sector(s)],p.field,p.prefecture,p.city,p.years?p.years+'年制':'',statusLabel(p)].filter(Boolean).join(' · '))+'</small></div></div>'+
      (levels.length?'<p class="dir-note">招生方式 · '+esc(levels.join(' / '))+'</p>':'')+
      (s.directory.routes.length?DirectorySchedule.profile(s):'<p class="dir-note">'+esc(links.length?'请核对已公布的招生单位，再选择要跟进的路线。':C.reviewStatus(p,Number(s.year)).label+'。核实后会在这里显示适用的要求与日程。')+'</p>')+checkSource(p,Number(s.year))+pastReference(p,Number(s.year))+
      '<div class="detail-actions">'+(links.length>1||links.length&&!s.directory.routes.length?brief('dir-routes',s.directory.routes.length?'调整跟进路线':'选择本届路线',s.id):'')+brief('remove-schools','从我的志望移除',s.id)+'</div>';
  }
  Object.assign(Sheets,{
    'school-new':()=>open(false),'brew-add':()=>open(true),'dir-back':back,'dir-mine':()=>{D.close();location.hash='schools';},
    'dir-school':selectSchool,'dir-add':add,'dir-info':info,'dir-open-selected':openSelected,
    'dir-routes':id=>{const s=D.book.schools.find(r=>r.id===id),p=s&&C.forProgram(s);if(p)picker(p,s);},
    'dir-more-schools':()=>{state.schoolLimit+=12;refresh();},'dir-more-majors':()=>{state.majorLimit+=16;drawSchool();},
    'dir-remove-school':key=>{
      const records=D.book.schools.filter(s=>C.groupKey(s)===key);if(!records.length)return;
      const mode=K.bookKey;
      D.modal('移除这所志望校','<div class="detail"><p>从志望中移除'+esc(records[0].name)+'的 '+records.length+' 个专业及关联的校方日程？个人便笺和练习会保存在手帐里。</p><div class="detail-actions">'+brief('close','取消')+'<button type="button" class="danger" id="dir-confirm-school">确认移除</button></div></div>');
      document.querySelector('#dir-confirm-school').onclick=()=>{if(mode===K.bookKey)K.removeSchools(records.map(s=>s.id));D.close();D.render();D.toast('志望校及关联日程已更新');};
    },
    'dir-reset':()=>{state=initial();if(context==='dialog')open(returnBrew);else D.render();}
  });
  document.addEventListener('input',e=>{
    const input=e.target;if(!input.closest('[data-directory-browser]'))return;
    if(input.id==='dir-major-query'){
      state.majorQuery=input.value;state.majorLimit=12;drawSchool(host(),true);return;
    }
    if(input.id==='dir-query')state.query=input.value;
    else if(input.id==='dir-type')state.type=input.value;
    else if(input.id==='dir-category')state.category=input.value;
    else if(input.id==='dir-verified')state.verified=input.checked;
    else return;
    state.schoolLimit=8;state.majorLimit=12;state.majorQuery='';refresh();
  });
  function beginRehearsal(){
    const previous={state,context,returnBrew,current,lastTrigger};
    state=initial();
    return ()=>{({state,context,returnBrew,current,lastTrigger}=previous);};
  }
  return {page,open,refresh,refreshWindows,groups,mine,groupCard,children,profile,tone,tag,routeLabel,emblem,rankExplanation,beginRehearsal};
})();
