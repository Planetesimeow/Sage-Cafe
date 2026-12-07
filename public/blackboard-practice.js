'use strict';

window.CafePractice = (() => {
  const {esc,icon}=KazamiUI;
  const enabled=document.querySelector('meta[name="cafe-practice-api"]')?.content==='v1';
  const labels={eju:'EJU 日语读解','eju-general':'EJU 文综',toefl:'托福阅读'};
  const reading={detail:'细节理解',inference:'推断'};
  const books=new Map(),letters='ABCD';
  const pick=list=>list[Math.floor(Math.random()*list.length)];
  const allowed=()=>enabled&&!Kazami.rehearsing&&(!window.CafeAccount||Kazami.mode==='personal');
  const ownerHeader=()=>({'X-Cafe-Account':window.CafeAccount?.id||'guest'});
  const key=scope=>window.CafeAccount?.cacheKey('practice.'+scope)||'sage-cafe.practice.v1.'+scope;
  let handshake=null,handshakeDay='',topics={};

  function current(){
    const scope=Kazami.bookScope;
    if(books.has(scope))return books.get(scope);
    let stored;
    try{stored=JSON.parse(localStorage.getItem(key(scope))||sessionStorage.getItem(key(scope)));}catch{try{stored=JSON.parse(sessionStorage.getItem(key(scope)));}catch{}}
    const legacy=stored?.slots?.[stored.mode], last=stored?.current||legacy;
    const req=last?.request;
    const valid=req&&typeof req.id==='string'&&/^[\w-]{8,100}$/.test(req.id)&&Object.hasOwn(labels,req.track);
    const book={scope,owner:Kazami.mode,year:Kazami.entryYear,sample:false,skills:{...stored?.skills},
      range:Kazami.read().prefs.practiceRange,request:valid?req:null,stage:'idle',busy:false,poll:0,
      selected:Number.isInteger(last?.selected)&&last.selected>=0&&last.selected<4?last.selected:null,
      question:null,result:null,sending:false,message:''};
    books.set(scope,book);
    return book;
  }
  function save(book){
    const data={current:{request:book.request,selected:book.selected},skills:book.skills};
    try{localStorage.setItem(key(book.scope),JSON.stringify(data));}catch{try{sessionStorage.setItem(key(book.scope),JSON.stringify(data));}catch{}}
  }
  const active=()=>allowed()&&!current().sample;
  function refresh(book,focusId){
    if(active()&&current()===book)window.CafeBlackboard?.refreshPractice(focusId);
  }
  async function connect(){
    const day=new Date().toDateString();
    if(handshakeDay!==day){handshake=null;handshakeDay=day;}
    if(!handshake){const start=()=>fetch('/api/practice/session',{headers:ownerHeader(),credentials:'same-origin',cache:'no-store',signal:globalThis.AbortSignal?.timeout?.(10000)}).then(async res=>{
      const data=await res.json();
      if(data.status==='account_changed'){location.reload();throw Error('account changed');}
      if(!res.ok||data.service!=='sage-cafe-practice-v1')throw Error('练习服务暂时没有连上。');
      topics=data.general_topics;
      return data;
    });
      handshake=(globalThis.navigator?.locks?navigator.locks.request('sage-cafe-session',start):start()).catch(error=>{handshake=null;throw error;});
    }
    return handshake;
  }
  async function request(name,body,scope=Kazami.bookScope){
    await connect();
    const res=await fetch('/api/practice/'+name,{method:'POST',credentials:'same-origin',cache:'no-store',signal:globalThis.AbortSignal?.timeout?.(20000),
      headers:{'Content-Type':'application/json',...ownerHeader()},body:JSON.stringify({book:scope,...body})});
    const data=await res.json();
    if(res.status===401){handshake=null;if(data.status==='account_changed')location.reload();}
    if(!res.ok)throw Error(data.message||'练习服务暂时没有连上。');
    return data;
  }
  function scores(exams,track,today){
    const type=track==='toefl'?'TOEFL':'EJU';
    const recent=exams.filter(e=>e.type===type&&e.phase==='已出分'&&e.date&&e.date<=today)
      .sort((a,b)=>b.date.localeCompare(a.date)||String(b.updated||'').localeCompare(String(a.updated||'')));
    const out=[],used=new Set();
    function add(kind,scale,raw,date,low,high,step=1){
      if(used.has(kind)||raw===undefined||raw===null||raw==='')return;
      const v=Number(raw);
      if(!Number.isFinite(v)||v<low||v>high||!Number.isInteger((v-low)/step))return;
      out.push({scale,value:v,date});used.add(kind);
    }
    for(const e of recent){
      if(track==='eju-general')add('section','eju-general-200',e.scores?.['综合科目'],e.date,0,200);
      else if(track==='eju'){
        add('section','eju-reading-200',e.readingScore,e.date,0,200);
        add('total','eju-japanese-400',e.scores?.['日本语'],e.date,0,400);
      }else if(e.scale==='1–6'){
        add('section','toefl-reading-6',e.readingScore,e.date,1,6,.5);
        add('total','toefl-overall-6',e.score,e.date,1,6,.5);
      }else if(e.scale==='0–120'){
        add('section','toefl-reading-30',e.readingScore,e.date,0,30);
        add('total','toefl-total-120',e.score,e.date,0,120);
      }
    }
    return out;
  }
  function refreshRange(book){
    book.range=Kazami.read(book.owner,book.year).prefs.practiceRange;
    return book.range;
  }
  function filter(book){
    if(book.range.length!==1)return '';
    const track=book.range[0], opts=track==='eju-general'?topics:reading;
    return '<label class="chalk-topic">下一题的考点 <select data-live-topic aria-label="下一题的考点">'+
      '<option value="">让栞挑选</option>'+Object.entries(opts).map(([id,label])=>'<option value="'+esc(id)+'"'+
      (book.skills[track]===id?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>';
  }
  function preference(){
    const book=current(),range=refreshRange(book),track=range[0];
    return range.length===1&&book.skills[track]?{track,skill:book.skills[track]}:{};
  }
  async function load(book,after=''){
    if(book.busy||book.sending||!allowed()||book!==current())return;
    book.busy=true;
    if(book.poll){clearTimeout(book.poll);book.poll=0;}
    if(!book.question||after){book.stage='loading';book.message='';refresh(book);}
    try{
      await window.CafeHandbook?.sync();
      if(book!==current()||!allowed())return;
      const data=await request('board',{mode:after?'more':'open',after,preference:preference()},book.scope);
      if(data.status==='needs_sync')throw Error('sync pending');
      const same=book.request?.id===data.request_id;
      if(!same){book.selected=null;book.result=null;book.question=null;}
      book.request={id:data.request_id,track:data.track,skill:data.skill};
      if(data.status==='ready'){
        book.question=data;book.result=data.result||null;book.stage='ready';book.message='';
        if(Number.isInteger(data.selected))book.selected=data.selected;
      }else if(data.status==='in_progress'||data.status==='retry_later'){
        const waiting=data.status==='in_progress';
        book.stage=waiting?'loading':'failed';book.message=data.message||'';
        const wait=waiting?2500:Math.max(5000,Math.min(300000,(data.retryAt*1000||Date.now()+60000)-Date.now()+200));
        book.poll=setTimeout(()=>load(book),wait);
      }else throw Error('unavailable');
    }catch{
      book.stage=book.question?'ready':'failed';book.message='刚才没连上。栞替你留着这道题，过一会儿再试。';
      if(!book.question&&book===current())book.poll=setTimeout(()=>load(book),30000);
    }finally{
      book.busy=false;save(book);refresh(book);
    }
  }
  function next(retry=false){
    if(!active())return;
    const book=current();
    if(book.stage==='ready'&&!book.result||book.sending||book.busy)return;
    void load(book,!retry&&book.result?book.request.id:'');
  }
  function enter(){
    if(!allowed())return;
    const book=current();
    if(book.sample||book.busy||book.sending)return;
    void load(book);
  }
  function selectChoice(id,n){
    const book=current();
    if(book.stage!=='ready'||book.sending||book.result||book.question.item_id!==id||!Number.isInteger(n)||n<0||n>3)return false;
    book.selected=n;book.message='';save(book);return true;
  }
  async function grade(id){
    const book=current(),req=book.request;
    if(book.stage!=='ready'||book.sending||book.result||book.question.item_id!==id||book.selected===null)return;
    book.sending=true;book.message='';refresh(book);
    try{
      const result=await request('answer',{item_id:id,choice:book.selected},book.scope);
      if(book.request===req)book.result=result;
    }catch{
      if(book.request!==req)return;
      try{
        const saved=await request('status',{request_id:req.id},book.scope);
        if(saved.result){book.result=saved.result;book.selected=saved.selected;}
      }catch{}
      if(!book.result)book.message='刚才没收到判分结果，可以再交一次。';
    }finally{
      if(book.request===req){book.sending=false;save(book);refresh(book,book.result?'chalk-result':undefined);}
    }
  }
  function work(renderQuestion){
    const book=current();
    const controls=filter(book);
    if(book.stage==='ready'&&book.question){
      const q=book.question,answer=book.result?letters.indexOf(book.result.correct_option):-1;
      const feedback=book.result?'<div class="chalk-proof"><p>原文依据</p>'+book.result.evidence.map(line=>
        '<blockquote lang="'+(q.track==='toefl'?'en':'ja')+'">'+esc(line)+'</blockquote>').join('')+
        '<details><summary>看四个选项的解析</summary>'+book.result.choice_notes_zh.map(line=>'<p>'+esc(line)+'</p>').join('')+'</details></div>':'';
      return controls+renderQuestion({id:q.item_id,track:labels[q.track],topic:q.skill_label,lang:q.track==='toefl'?'en':'ja',
        stem:q.question,choices:q.options,passage:q.passage,answer},{selected:book.selected,graded:!!book.result,busy:book.sending,
        feedback,live:true,source:(q.source==='night_stock'?'栞备好的题 · ':q.source==='reviewed_reserve'?'栞的备用题 · ':'栞的练习题 · ')+['','基础','进阶','挑战'][q.level],message:book.message});
    }
    const waiting=book.stage==='loading',failed=book.stage==='failed';
    const title=waiting?'栞正在写题，稍等一会哦！':failed?book.message:'准备好了吗？我来给你出一道题。';
    return controls+'<div class="chalk-live-intro" aria-live="polite"><p class="chalk-subject"><span>'+
      esc(labels[book.request?.track]||'栞的练习题')+'</span></p><h3 class="chalk-stem" id="chalk-stem" tabindex="-1">'+
      esc(title)+'</h3></div>'+(waiting?'':'<button type="button" class="chalk-submit" data-live-start'+(failed?' data-retry':'')+'>'+
      icon('pen',16)+(failed?'重试这道题':'请栞出一题')+'</button>');
  }
  const cogShape='<path fill-rule="evenodd" d="M12.1 6.5 13.4 5.4 13.7 2.3 18.3 2.3 18.6 5.4 19.9 6.5 21.6 6.7 24.1 4.7 27.3 7.9 25.3 10.4 25.5 12.1 26.6 13.4 29.7 13.7 29.7 18.3 26.6 18.6 25.5 19.9 25.3 21.6 27.3 24.1 24.1 27.3 21.6 25.3 19.9 25.5 18.6 26.6 18.3 29.7 13.7 29.7 13.4 26.6 12.1 25.5 10.4 25.3 7.9 27.3 4.7 24.1 6.7 21.6 6.5 19.9 5.4 18.6 2.3 18.3 2.3 13.7 5.4 13.4 6.5 12.1 6.7 10.4 4.7 7.9 7.9 4.7 10.4 6.7Z M21.5 16a5.5 5.5 0 1 0-11 0 5.5 5.5 0 1 0 11 0Z"/>';
  function cog(x,y,scale,angle,shade){
    return '<g class="gear-wheel" fill="'+shade+'" transform="translate('+x+' '+y+') rotate('+angle+') scale('+scale+') translate(-16 -16)">'+
      cogShape+'<circle class="cog-etch" cx="16" cy="16" r="7.3"/></g>';
  }
  const gear='<svg class="practice-cog" viewBox="0 0 37 30" aria-hidden="true" focusable="false">'+
    cog(12.5,16.8,.72,0,'#dbad55')+cog(26.2,9.7,.49,21,'#eac77c')+cog(26.5,21.9,.40,0,'#ce9841')+'</svg>';
  function settingsButton(){
    return '<button class="practice-settings" type="button" data-practice-settings aria-haspopup="dialog" aria-label="练习设置" title="练习设置">'+gear+'</button>';
  }
  function settings(){
    if(!allowed())return;
    const book=current(),range=refreshRange(book);
    const enabledRows=Object.entries(labels).map(([id,label])=>'<label class="range-choice"><input type="checkbox" name="range" value="'+id+'"'+
      (range.includes(id)?' checked':'')+'><span>'+label+'</span></label>').join('');
    const later=['EJU 文数','EJU 理数','EJU 理综'].map(label=>'<label class="range-choice pending"><input type="checkbox" disabled><span>'+
      label+'</span><small>筹备中</small></label>').join('');
    Desk.modal('练习设置','<form id="practice-range-form" class="range-form"><fieldset><legend>随机出题范围</legend>'+
      '<p>目前支持 EJU 日语读解、EJU 文综和托福阅读。每天日本时间凌晨四点，栞会按你勾选的科目备足十道，连黑板上那道也算。做完了，再请她写一道就好。</p>'+
      '<p data-stock-count role="status" hidden></p><div class="range-grid">'+enabledRows+later+'</div></fieldset><p class="range-hint" role="status" hidden>至少留一科，让栞知道该出什么题。</p>'+
      '<div class="range-actions"><button type="submit" class="primary">保存范围</button></div></form>'+
      '<details class="stock-drawer"><summary>翻看内置样题</summary><p>这里的样题可以随手试做。在小黑板上正式交卷后，栞会记下你的表现。</p>'+
      ['EJU','TOEFL','N1'].map(id=>'<button type="button" class="chip" data-practice-sample="'+id+'">'+(id==='N1'?'JLPT N1':id)+'</button>').join(' ')+'</details>');
    const counter=document.querySelector('#practice-range-form [data-stock-count]');
    (async()=>{
      await window.CafeHandbook?.sync();
      const stock=await request('stock',{},book.scope);
      if(counter?.isConnected&&book.scope===Kazami.bookScope&&Number.isInteger(stock.ready)){
        counter.textContent='手边已备好 '+stock.ready+' 道。'+(stock.on_board?'黑板上没交的那道也算在里面。':'');
        counter.hidden=false;
      }
    })().catch(()=>{});
  }
  document.addEventListener('submit',event=>{
    if(event.target.id!=='practice-range-form'||!allowed())return;
    event.preventDefault();
    const range=new FormData(event.target).getAll('range').filter(v=>Object.hasOwn(labels,v));
    if(!range.length)return;
    Kazami.change(b=>{b.prefs.practiceRange=range;b.prefs.practiceAt=new Date().toISOString();});
    const book=current();book.range=range;book.sample=false;enter();
    Desk.close();Desk.render();
    document.querySelector('[data-practice-settings]')?.focus({preventScroll:true});
    Desk.toast('记下了。下一题就从这些科目里挑。');
  });
  document.addEventListener('click',event=>{
    if(event.target.closest('[data-practice-settings]')){settings();return;}
    const sample=event.target.closest('[data-practice-sample]');
    if(sample&&allowed()){
      current().sample=true;Desk.close();CafeBlackboard.showSample(sample.dataset.practiceSample);return;
    }
    const button=event.target.closest('[data-live-start]');
    if(button&&active())next(button.hasAttribute('data-retry'));
  });
  document.addEventListener('change',event=>{
    if(event.target.matches('#practice-range-form input[name=range]')){
      const form=event.target.form,empty=!form.querySelector('input[name=range]:checked');
      form.querySelector('[type=submit]').disabled=empty;form.querySelector('.range-hint').hidden=!empty;
    }else if(active()&&event.target.matches('[data-live-topic]')){
      const book=current();if(book.range.length!==1)return;
      book.skills[book.range[0]]=event.target.value;save(book);
      window.dispatchEvent(new Event('cafe-book-change'));
    }
  });
  if(enabled){
    window.addEventListener('DOMContentLoaded',enter,{once:true});
    window.addEventListener('pageshow',event=>{if(event.persisted)enter();});
    window.addEventListener('storage',event=>{
      if(allowed()&&event.key===Kazami.bookKey)refreshRange(current());
    });
  }
  return {allowed,active,settingsButton,work,next,enter,preference,grade,selectChoice,scores,labels,request,
    artKey:()=>active()?(current().request?.id||'practice'):''};
})();
