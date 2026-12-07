'use strict';
window.CafeBookmark=(()=>{
  const dialog=document.querySelector('#shiori-bookmark');
  const remembered=new Map();
  let visitDay='',fallbackReady=false,pending=false,openedDay='',openedBook='';
  // Tokyo's four o'clock edition. The selected island scenery has its own clock.
  const edition=(ms=Date.now())=>new Date(ms+5*3600000).toISOString().slice(0,10);
  const seenKey=()=> (window.CafeAccount?.cacheKey('bookmark.')||'sage-cafe.bookmark.v1.')+Kazami.bookScope;
  function seen(key,day){
    try{if(localStorage.getItem(key)===day)return true;}catch{}
    return remembered.get(key)===day;
  }
  function paint(note){
    const date=dialog.querySelector('time');
    date.dateTime=note.day;date.textContent=Kazami.dateLabel(note.day,true);
    const words=dialog.querySelector('#bookmark-words');
    if(words.dataset.copy!==note.words){
      words.replaceChildren(...note.words.split('\n').filter(Boolean).map(line=>{
        const p=document.createElement('p');p.textContent=line;return p;
      }));
      words.dataset.copy=note.words;
    }
    const links=dialog.querySelector('#bookmark-links');
    const markup=note.control+note.announcements+note.routes+KazamiUI.action('reader-task','翻翻手帐里的待办',{cls:'daily-link'});
    if(links.dataset.copy!==markup){links.innerHTML=markup;links.dataset.copy=markup;}
  }
  function open({tour=false}={}){
    if((!tour&&(Kazami.rehearsing||window.CafeTour?.active))||document.hidden||document.querySelector('dialog[open]'))return;
    const note=Desk.dailyContent(),key=seenKey();
    paint(note);
    dialog.showModal();
    dialog.scrollTop=0;
    openedDay=note.day;openedBook=Kazami.bookScope;
    if(tour)return;
    remembered.set(key,note.day);
    try{localStorage.setItem(key,note.day);}catch{}
  }
  function ready(){
    return visitDay===edition()&&!document.hidden&&!Kazami.rehearsing&&!window.CafeTour?.active&&
      !document.querySelector('dialog[open]')&&!seen(seenKey(),visitDay)&&
      (fallbackReady||!CafePractice.allowed()||CafeHandbook.current()?.day===visitDay);
  }
  function attempt(){
    if(pending||!ready())return;
    const claim=()=>{if(ready())open();};
    if(!navigator.locks){claim();return;}
    pending=true;
    navigator.locks.request(seenKey(),claim).catch(claim).finally(()=>{pending=false;});
  }
  function entered(){
    if(document.hidden)return;
    visitDay=edition();
    attempt();
  }
  window.addEventListener('DOMContentLoaded',()=>{
    entered();
    setTimeout(()=>{fallbackReady=true;attempt();},8500);
  });
  window.addEventListener('pageshow',entered);
  document.addEventListener('visibilitychange',entered);
  document.addEventListener('close',()=>queueMicrotask(attempt),true);
  window.addEventListener('cafe-tour-ended',attempt);
  window.addEventListener('cafe-daily-updated',()=>{
    if(dialog.open&&openedDay===edition()&&openedBook===Kazami.bookScope)paint(Desk.dailyContent());
    else attempt();
  });
  dialog.addEventListener('click',event=>{
    if(event.target.closest('.bookmark-stow,.bookmark-dismiss,[data-action],a[href]'))dialog.close();
    else if(event.target===dialog){
      const r=dialog.getBoundingClientRect();
      if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();
    }
  });
  return {open,edition};
})();
