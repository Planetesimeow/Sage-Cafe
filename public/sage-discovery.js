'use strict';
window.SageDiscovery=(()=>{
  const {esc,icon}=KazamiUI, K=Kazami;
  const surprise='咦，怎么在发光？', blessing='鼠尾草代表了智慧与知识，一切都会顺利。';
  const blessingDuration=15000,afterGift='好啦，已经夹进手帐了。要一起回咖啡厅吗？';
  const runs=new Map(),storage=window.CafeAccount?.cacheKey('leaf.')||'sage-cafe.leaf-encounter.v1.';
  let encounter=null,blessingTimer=0,blessingUntil=0;
  const dialog=()=>document.getElementById('sage-encounter');
  function run(){
    if(!runs.has(K.bookScope)){
      let saved;try{saved=JSON.parse(sessionStorage.getItem(storage+K.bookScope));}catch{}
      runs.set(K.bookScope,{pose:typeof saved?.pose==='string'?saved.pose:'',spark:saved?.pose==='blue/0'&&saved.spark===true});
    }
    return runs.get(K.bookScope);
  }
  function remember(value){
    try{sessionStorage.setItem(storage+K.bookScope,JSON.stringify(value));}catch{}
  }
  function updateBlessing(prefs){
    const now=Date.now(),given=prefs.luckySchool?Date.parse(prefs.luckyAt):NaN;
    const until=given<=now&&now<given+blessingDuration?given+blessingDuration:0;
    if(until!==blessingUntil){
      clearTimeout(blessingTimer);blessingUntil=until;
      if(until)blessingTimer=setTimeout(()=>{
        blessingUntil=0;
        updateBlessing(K.read().prefs);
        IslandDesk.sync();
      },until-now);
    }
    if(encounter?.finished&&encounter.mode===K.bookScope){
      const line=dialog().querySelector('[data-gift-line]'),text=until?blessing:afterGift;
      if(line&&line.textContent!==text)line.textContent=text;
    }
    return !!until;
  }
  function observe(reader,scene){
    const state=run(),pose=scene.period.id+'/'+scene.index;
    const touring=window.CafeTour?.active===true;
    if(!touring&&pose!==state.pose&&(!encounter||encounter.mode!==K.bookScope)){
      state.pose=pose;
      state.spark=pose==='blue/0'&&Math.random()<0.10;
      remember(state);
    }
    const lit=!touring&&state.spark&&pose==='blue/0'&&state.pose===pose;
    reader.toggleAttribute('data-lucky-leaf',lit);
    const button=reader.querySelector('.reader-portrait'),label=lit?'看看栞手里发光的鼠尾草':'轻点栞，听她说说岛上的事';
    button.setAttribute('aria-label',label);button.title=label;
    const inspect=reader.querySelector('[data-action="sage-inspect"]');if(inspect)inspect.hidden=!lit;
    const holding=updateBlessing(Desk.book.prefs);
    return lit?surprise:holding?blessing:'';
  }
  function choices(book){
    const groups=DirectoryUI.groups(book).list,schools=new Map();
    for(const group of groups)for(const {school} of group.items){
      const key=SchoolStages.keyFor(school);if(!key)continue;
      if(!schools.has(key))schools.set(key,{key,name:school.name,records:[]});
      schools.get(key).records.push(school);
    }
    return [...schools.values()];
  }
  function message(){
    if(!encounter)return;
    const book=K.read(),list=choices(book),box=dialog().querySelector('.encounter-words');
    const existing=list.find(s=>s.key===book.prefs.luckySchool);
    const wish=book.schools.find(s=>s.id===book.prefs.wish);
    const defaultSchool=list.find(s=>s.key===encounter.choice)||list.find(s=>wish&&s.key===SchoolStages.keyFor(wish))||list[0];
    if(encounter.finished){
      box.innerHTML='<h2 id="encounter-title">栞 <small lang="ja">しおり</small></h2><p class="encounter-line" data-gift-line>'+(updateBlessing(book.prefs)?blessing:afterGift)+'</p><p class="encounter-hint">'+esc(encounter.name)+'收到了「鼠尾草的指引」。</p><button class="primary" type="button" data-encounter="close">收好手帐</button>';
    }else{
      const line='你看，连叶脉都亮了！我在书上读过，碰到这样的鼠尾草会有好运。'+(list.length?'你想把它送给哪所大学？':'你先去名录里挑个想读的专业吧，我帮你拿着。');
      const field=list.length?'<form id="sage-gift-form"><label for="sage-recipient">志望大学</label><select id="sage-recipient" name="recipient">'+
        KazamiUI.options(list.map(s=>[s.key,s.name+(s.key.startsWith('manual:')?'（手动登记）':'')]),defaultSchool?.key)+'</select><p class="encounter-hint">'+(existing?'上一枝还夹在'+esc(existing.name)+'那一页。换一所，手帐上的标记也会移过去。':'送好以后，心愿校对照会翻到这所大学。')+'</p><button class="primary" type="submit">送给这所大学</button></form>':
        '<button class="primary" type="button" data-encounter="directory">去名录选大学</button>';
      box.innerHTML='<h2 id="encounter-title">栞 <small lang="ja">しおり</small></h2><p class="encounter-line">'+line+'</p>'+field;
      const form=box.querySelector('form');if(form)form.onsubmit=give;
    }
  }
  function open(){
    const reader=document.querySelector('#island-reader[data-lucky-leaf]'),scene=IslandHours.view();
    if(encounter||window.CafeTour?.active||!reader||!run().spark||scene.period.id!=='blue'||scene.index!==0)return false;
    const el=dialog();
    encounter={mode:K.bookScope,finished:false,choice:'',fromDirectory:false};
    el.innerHTML='<div class="encounter-world"><div class="encounter-rays" aria-hidden="true"></div><div class="encounter-stars" aria-hidden="true">'+Array.from({length:12},(_,i)=>'<i style="--i:'+i+';left:'+(6+(i*31)%89)+'%;top:'+(7+(i*19)%64)+'%"></i>').join('')+'</div>'+
      '<button type="button" class="encounter-dismiss" data-encounter="close" aria-label="回到咖啡厅">'+icon('close',20)+'</button>'+
      '<div class="encounter-art" aria-hidden="true"><div class="encounter-aura"></div><img class="encounter-plant" src="assets/lucky-sage.webp" alt=""><img class="encounter-girl" src="assets/shiori-sage-guidance.webp" alt=""></div>'+
      '<div class="encounter-words"></div></div>';
    el.dataset.scene='discover';message();el.showModal();
    el.querySelector('.encounter-words h2').tabIndex=-1;el.querySelector('.encounter-words h2').focus({preventScroll:true});
    return true;
  }
  async function give(event){
    event.preventDefault();
    const active=encounter;if(!active||active.mode!==K.bookScope||active.finished||active.saving||!dialog().open)return;
    const key=String(new FormData(event.currentTarget).get('recipient')||'');
    active.saving=true;
    const save=()=>{
      if(encounter!==active||K.bookScope!==active.mode||!dialog().open)return;
      K.change(book=>{
        const target=choices(book).find(s=>s.key===key);
        if(!target)return;
        const current=target.records.find(s=>s.id===book.prefs.wish)||target.records[0],stamp=new Date().toISOString();
        book.prefs.luckySchool=key;book.prefs.luckyAt=stamp;
        book.prefs.wish=current.id;book.prefs.wishAt=stamp;
        active.finished=true;active.name=target.name;
      });
    };
    try{
      if(navigator.locks?.request)await navigator.locks.request('sage-cafe-luck-'+active.mode,save);else save();
    }finally{active.saving=false;}
    if(encounter!==active||active.mode!==K.bookScope)return;
    if(active.finished){
      const state=run();state.spark=false;remember(state);dialog().dataset.scene='gift';Desk.render();
    }
    message();
    dialog().querySelector('.encounter-words button')?.focus({preventScroll:true});
  }
  function directoryReturn(){
    if(!encounter?.fromDirectory||!dialog().open||encounter.mode!==K.bookScope)return false;
    encounter.fromDirectory=false;message();dialog().querySelector('select')?.focus({preventScroll:true});return true;
  }
  const el=dialog();
  el.addEventListener('click',event=>{
    const action=event.target.closest('[data-encounter]')?.dataset.encounter;
    if(action==='close'&&!encounter?.saving)el.close();
    if(action==='directory'&&encounter?.mode===K.bookScope&&!encounter.finished){encounter.fromDirectory=true;DirectoryUI.open();}
  });
  el.addEventListener('cancel',event=>{if(encounter?.saving)event.preventDefault();});
  el.addEventListener('close',()=>{
    encounter=null;el.replaceChildren();IslandDesk.sync();
    document.querySelector('.reader-portrait')?.focus({preventScroll:true});
  });
  return {observe,open,directoryReturn};
})();
