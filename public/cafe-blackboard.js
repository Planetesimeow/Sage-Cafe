'use strict';

window.CafeBlackboard = (() => {
  const {esc,icon}=KazamiUI;
  const questions=window.ChalkboardQuestions;
  const byId=new Map(questions.map(item=>[item.id,item]));
  const tracks=[['all','混合练习'],['EJU','EJU'],['TOEFL','TOEFL'],['N1','JLPT N1']];
  const letters=['A','B','C','D'];
  const books=new Map();
  const stash=window.CafeAccount?.cacheKey('blackboard.')||'sage-cafe.blackboard.v1.';
  const includesTrack=value=>tracks.some(([id])=>id===value);
  const randomItem=list=>list[Math.floor(Math.random()*list.length)];
  const scope=()=>Kazami.rehearsing?'tour':Kazami.bookScope;

  function save(state) {
    if (Kazami.rehearsing) return;
    try { sessionStorage.setItem(stash+scope(),JSON.stringify(state)); } catch {}
  }
  function draw(state,track) {
    const pool=questions.filter(q=>track==='all'||q.track===track);
    const seen=state.seen[track]||[];
    const fresh=pool.filter(q=>q.id!==state.id&&!seen.includes(q.id));
    const other=pool.filter(q=>q.id!==state.id);
    const next=randomItem(fresh.length?fresh:other.length?other:pool);
    state.seen[track]=fresh.length?[...seen,next.id]:[next.id];
    Object.assign(state,{track,id:next.id,selected:null,graded:false,artKey:''});
    save(state);
  }
  function session() {
    const key=scope();
    if (books.has(key)) return books.get(key);
    let stored;
    if (!Kazami.rehearsing) {
      try { stored=JSON.parse(sessionStorage.getItem(stash+key)); } catch {}
    }
    const track=includesTrack(stored?.track)?stored.track:'all';
    const item=byId.get(stored?.id);
    const seen={};
    for (const [id] of tracks) {
      const old=stored?.seen?.[id];
      if (Array.isArray(old)) seen[id]=[...new Set(old.filter(entry=>byId.has(entry)))].slice(-questions.length);
    }
    const selected=Number.isInteger(stored?.selected)&&item?.choices[stored.selected]!==undefined?stored.selected:null;
    const state={track,seen,id:item?.id||'',selected,graded:selected!==null&&stored?.graded===true,
      artKey:typeof stored?.artKey==='string'?stored.artKey:'',poses:{},poseRuns:{}};
    for (const [period,variants] of Object.entries(ChalkboardArt)) {
      const previous=stored?.poses?.[period];
      if (variants.some(v=>v.pose===previous)) {
        state.poses[period]=previous;
        state.poseRuns[period]=stored?.poseRuns?.[period]===2?2:1;
      }
    }
    books.set(key,state);
    if (!item || (track!=='all'&&item.track!==track)) draw(state,track);
    return state;
  }
  function work(state) {
    if (CafePractice.active()) return CafePractice.work(questionCard);
    const item=byId.get(state.id);
    return questionCard(item,{...state,source:'原创样题',feedback:esc(item.explanation)});
  }
  function questionCard(item,state) {
    const optionRows=item.choices.map((label,i)=>{
      const picked=state.selected===i,correct=state.graded&&item.answer===i;
      const verdict=correct?(picked?'✓ 答对':'✓ 正确答案'):state.graded&&picked?'你的选择':'';
      const status=correct?' correct':state.graded&&picked?' missed':'';
      return '<label class="chalk-option'+status+'"><input type="radio" name="chalk-answer" value="'+i+'"'+
        (picked?' checked':'')+(state.graded||state.busy?' disabled':'')+'><span class="chalk-letter" aria-hidden="true">'+letters[i]+'</span>'+
        '<span class="chalk-option-words" lang="'+item.lang+'">'+esc(label)+'</span>'+
        (verdict?'<small class="chalk-verdict">'+verdict+'</small>':'')+'</label>';
    }).join('');
    const feedback=state.graded?'<div class="chalk-explanation" tabindex="-1" id="chalk-result"><strong>'+
      (state.selected===item.answer?'答对了。':'这题选 '+letters[item.answer]+'。')+'</strong> '+state.feedback+'</div>':'';
    return '<div class="chalk-intro"><p class="chalk-subject"><span>'+esc(item.track==='N1'?'JLPT N1':item.track)+' · '+esc(item.topic)+'</span><i aria-hidden="true"></i>'+esc(state.source)+'</p>'+
      (item.passage?'<blockquote class="chalk-passage" lang="'+item.lang+'">'+esc(item.passage)+'</blockquote>':'')+
      '<h3 id="chalk-stem" class="chalk-stem" lang="'+item.lang+'" tabindex="-1">'+esc(item.stem)+'</h3></div>'+
      '<form class="chalk-form" id="chalk-form" data-question="'+esc(item.id)+'"><fieldset class="chalk-options" aria-labelledby="chalk-stem">'+optionRows+
      '</fieldset>'+feedback+(state.message?'<p role="status" class="chalk-message">'+esc(state.message)+'</p>':'')+
      '<div class="chalk-controls">'+(state.graded?'':'<button type="submit" class="chalk-submit"'+(state.selected===null||state.busy?' disabled':'')+'>'+icon('check',16)+(state.busy?'正在核对…':'对答案')+'</button>')+
      (state.live&&!state.graded?'':'<button type="button" data-chalk-next'+(state.busy?' disabled':'')+' class="'+(state.graded?'chalk-submit':'chalk-skip')+'"><span aria-hidden="true">↻</span> '+(state.live?'再做一道':'换一题')+'</button>')+'</div></form>';
  }
  function panel() {
    const state=session();
    const menu='<label class="chalk-filter"><span class="chalk-sr">样题科目</span><select aria-label="样题科目" data-chalk-track>'+
      tracks.map(([id,label])=>'<option value="'+id+'"'+(id===state.track?' selected':'')+'>'+label+'</option>').join('')+
      '</select><span aria-hidden="true">⌄</span></label>';
    return '<section class="cafe-chalkboard" id="cafe-blackboard" aria-labelledby="chalk-heading">'+
      '<header class="chalk-heading"><div class="chalk-title-tools"><h2 id="chalk-heading" tabindex="-1">'+icon('leaflet',22)+'栞的小黑板</h2>'+
      (CafePractice.allowed()?CafePractice.settingsButton():'')+'</div>'+(CafePractice.active()?'':menu)+'</header>'+
      '<div class="chalk-stage"><div class="chalk-slate"><div class="chalk-writing" id="chalk-work">'+work(state)+'</div></div>'+
      '<div class="chalk-portrait"><img id="chalk-shiori" alt="" decoding="async" draggable="false"></div></div>'+CafeJournal.shelf()+'</section>';
  }
  function sync(period) {
    const board=document.getElementById('cafe-blackboard');
    if (!board) return;
    const state=session(), variants=ChalkboardArt[period.id];
    const artKey=(CafePractice.active()?CafePractice.artKey():state.id)+'/'+period.id;
    let art=variants.find(v=>v.pose===state.poses[period.id]);
    if (!art || state.artKey!==artKey) {
      const run=state.poseRuns[period.id]||0;
      const available=run>=2?variants.filter(v=>v!==art):variants;
      const next=randomItem(available.length?available:variants);
      state.poseRuns[period.id]=next===art?Math.min(run+1,2):1;
      art=next;
      state.poses[period.id]=art.pose;state.artKey=artKey;save(state);
    }
    if (board.dataset.artKey===artKey+'/'+art.pose) return;
    const holder=board.querySelector('.chalk-portrait'), image=holder.firstElementChild;
    board.dataset.artKey=artKey+'/'+art.pose;
    board.dataset.pose=art.pose;
    holder.style.setProperty('--art-ratio',String(art.width/art.height));
    holder.style.setProperty('--perch',art.anchor+'%');
    image.width=art.width;image.height=art.height;
    image.alt='栞穿着'+period.outfit+'，'+art.alt+'。';
    image.src=art.src;
  }
  function update(state,focusId) {
    const workArea=document.getElementById('chalk-work');
    if (!workArea) return;
    workArea.innerHTML=work(state);
    sync(IslandHours.view().period);
    const el=document.getElementById(focusId);
    if (el) el.focus({preventScroll:true});
  }
  function jump() {
    const board=document.getElementById('cafe-blackboard');
    if (!board) return;
    document.getElementById('chalk-heading').focus({preventScroll:true});
    board.scrollIntoView({block:'start'});
  }
  document.addEventListener('change',event=>{
    const input=event.target;
    if (input.matches('[data-chalk-track]')) {
      const state=session();
      if (includesTrack(input.value)) {draw(state,input.value);update(state);}
      return;
    }
    if (!input.matches('#chalk-form input[name="chalk-answer"]')) return;
    if (CafePractice.active()) {
      if (CafePractice.selectChoice(input.form.dataset.question,Number(input.value))) input.form.querySelector('[type="submit"]').disabled=false;
      return;
    }
    const state=session(),choice=Number(input.value);
    if (state.graded || input.form.dataset.question!==state.id || !byId.get(state.id).choices[choice]) return;
    state.selected=choice;save(state);
    input.form.querySelector('[type="submit"]').disabled=false;
  });
  document.addEventListener('submit',event=>{
    if (event.target.id!=='chalk-form') return;
    event.preventDefault();
    if (CafePractice.active()) {void CafePractice.grade(event.target.dataset.question);return;}
    const state=session();
    if (event.target.dataset.question!==state.id || state.graded || state.selected===null) return;
    state.graded=true;save(state);update(state,'chalk-result');
    const result=document.getElementById('chalk-result');
    const box=result.getBoundingClientRect();
    if (box.top<0 || box.bottom>innerHeight) result.scrollIntoView({block:'nearest'});
  });
  document.addEventListener('click',event=>{
    if (!event.target.closest('[data-chalk-next]')) return;
    if (CafePractice.active()) CafePractice.next();
    else {const state=session();draw(state,state.track);update(state,'chalk-stem');}
    const board=document.getElementById('cafe-blackboard');
    if (board.getBoundingClientRect().top<0) board.scrollIntoView({block:'start'});
  });
  function refreshPractice(focusId) {
    if (!document.getElementById('chalk-work')||!CafePractice.active()) return;
    update(session(),focusId);
    if (focusId==='chalk-result') document.getElementById(focusId)?.scrollIntoView({block:'nearest'});
  }
  if (CafePractice.allowed()&&new URLSearchParams(location.search).get('view')==='practice'&&(!location.hash||location.hash==='#desk')) {
    window.addEventListener('DOMContentLoaded',()=>requestAnimationFrame(()=>{
      const opening=document.getElementById('cafe-opening');
      if (opening?.open) opening.addEventListener('close',jump,{once:true});
      else jump();
    }),{once:true});
  }
  function showSample(track) {
    if (!includesTrack(track)) return;
    draw(session(),track);Desk.render();
  }
  return {panel,sync,jump,refreshPractice,showSample};
})();
