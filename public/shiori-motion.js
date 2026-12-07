'use strict';

window.ShioriMotion=(()=>{
  // Only the sprig turns around her fingers. The original drawing supplies both pieces.
  const outline=[[133,265],[126,260],[110,260],[95,253],[76,249],[76,237],
    [96,226],[99,224],[99,213],[98,201],[101,189],[108,182],[112,170],
    [123,159],[134,158],[138,163],[139,181],[146,189],[149,210],[151,227],
    [165,229],[174,237],[174,247],[158,256],[141,262],[136,264]];
  const edge=outline.map(([x,y])=>(100*x/560).toFixed(3)+'% '+(100*y/747).toFixed(3)+'%');
  const sprig='polygon('+edge.join(',')+')';
  const sitter='polygon(evenodd,0% 0%,100% 0%,100% 100%,0% 100%,0% 0%,'+edge.concat(edge[0]).join(',')+',0% 0%)';
  const stillLife={
    'blue/0':['sprig'], 'blue/1':['fireflies',.207,.074],
    'dusk/0':['lantern',.057,.373], 'night/2':['steam',.504,.419]
  };
  // Each pose turns as a single rigid drawing around its support. Entries give
  // the contact point, seconds per breath and direction of the slight lean.
  const seats={
    dawn:[[.50,.91,4.2,-.7],[.54,.90,3.9,1.1],[.48,.93,4.6,-.7]],
    morning:[[.50,.87,3.6,-1.4],[.50,.97,4.0,.9],[.50,.97,3.9,-1.05]],
    noon:[[.16,.96,3.5,1.4],[.49,.97,4.3,-.6],[.43,.93,4.0,1.0]],
    afternoon:[[.52,.97,4.2,-.8],[.65,.94,3.9,1.1],[.51,.97,4.5,-.55]],
    dusk:[[.50,.95,3.8,-1.15],[.53,.89,3.8,1.0],[.55,.91,4.1,-.9]],
    blue:[[.50,.92,4.1,-.7],[.45,.98,3.8,1.3],[.24,.97,3.5,-1.35]],
    night:[[.51,.94,4.2,.85],[.50,.97,4.4,-.8],[.51,.93,4.6,.55]]
  };
  const storageKey='sage-cafe.shiori-motion.v1', reduce=matchMedia('(prefers-reduced-motion: reduce)');
  let pref=null,reader,button,stage,img,control,observer,resizer,loading,visible=false,loaded=false,revision=0;
  function restore(){try{pref=localStorage.getItem(storageKey);}catch{pref=null;}}
  function enabled(){return pref==='on'||(pref!=='off'&&!reduce.matches);}
  function refresh(){
    if(!reader)return;
    const on=enabled(),armed=on&&loaded;
    const title=on?'暂停栞的动态':!pref&&reduce.matches?'播放栞的动态（当前跟随系统减少动态）':'播放栞的动态';
    if(control.title!==title){
      control.setAttribute('aria-pressed',String(on));control.title=title;
      control.querySelector('.motion-icon').innerHTML=KazamiUI.icon(on?'pause':'play',15);
    }
    reader.toggleAttribute('data-animate',armed);
    reader.dataset.motion=armed&&visible&&!document.hidden?'on':'still';
    if(stage.dataset.pose==='sprig'){
      img.style.clipPath=armed?sitter:'';
    }
  }
  function size(){
    if(!loaded||!button)return;
    const scale=Math.min((button.clientWidth-4)/img.naturalWidth,(button.clientHeight-6)/img.naturalHeight);
    if(scale<=0)return;
    const height=Math.round(img.naturalHeight*scale);
    stage.style.width=Math.round(img.naturalWidth*scale)+'px';stage.style.height=height+'px';
    // Keep the travel readable even when the full illustration is thumbnail-sized.
    stage.style.setProperty('--inhale',String(1+Math.min(.045,6.5/height)));
  }
  function detach(){
    ++revision;loading?.abort();observer?.disconnect();resizer?.disconnect();
    if(img)img.style.clipPath='';
    stage?.querySelector('.sprig-layer')?.remove();
    reader=button=stage=img=control=null;loaded=visible=false;
  }
  function show(next,key){
    detach();const ticket=revision;loading=new AbortController();
    reader=next;button=reader.querySelector('.reader-portrait');stage=button.querySelector('.portrait-stage');
    img=stage.querySelector('img');control=reader.querySelector('.motion-toggle');
    stage.style.width='';stage.style.height='';
    const [period,index]=key.split('/'),[x,y,seconds,lean]=seats[period][Number(index)];
    stage.style.setProperty('--seat',x*100+'% '+y*100+'%');stage.style.setProperty('--breath-time',seconds+'s');
    stage.style.setProperty('--lean',lean+'deg');
    const [effect,ex,ey]=stillLife[key]||['breath'];
    // Until a usable cutout is ready, the intact portrait breathes on its own.
    stage.dataset.pose=effect==='sprig'?'breath':effect;
    const accent=stage.querySelector('.portrait-accent');accent.replaceChildren();accent.removeAttribute('data-effect');
    function whenLoaded(image,fn){
      const ready=()=>{if(ticket===revision&&image.naturalWidth)fn();};
      if(image.complete)ready();
      else image.addEventListener('load',ready,{once:true,signal:loading.signal});
    }
    if(effect==='sprig' && CSS.supports('clip-path',sitter)){
      const layer=new Image();layer.className='sprig-layer';layer.alt='';layer.setAttribute('aria-hidden','true');
      layer.src=img.src;layer.style.clipPath=sprig;
      layer.style.transformOrigin=(133/560*100)+'% '+(265/747*100)+'%';
      accent.before(layer);
      whenLoaded(layer,()=>{layer.dataset.ready='true';stage.dataset.pose='sprig';refresh();});
    }else if(ex!==undefined){
      accent.dataset.effect=effect;accent.style.left=ex*100+'%';accent.style.top=ey*100+'%';
      accent.innerHTML='<i></i><i></i><i></i>';
    }
    if('IntersectionObserver' in window){
      observer=new IntersectionObserver(entries=>{if(ticket===revision){visible=entries.at(-1).isIntersecting;refresh();}});
      observer.observe(button);
    }else visible=true;
    if('ResizeObserver' in window){resizer=new ResizeObserver(size);resizer.observe(button);}
    refresh();
    whenLoaded(img,()=>{loaded=true;size();refresh();});
  }
  function toggle(){pref=enabled()?'off':'on';try{localStorage.setItem(storageKey,pref);}catch{}refresh();}
  document.addEventListener('visibilitychange',refresh);window.addEventListener('resize',size);
  window.addEventListener('pageshow',()=>{size();refresh();});
  window.addEventListener('storage',e=>{if(e.key===storageKey||e.key===null){restore();refresh();}});
  reduce.addEventListener('change',refresh);restore();
  return {show,detach,toggle,enabled};
})();
