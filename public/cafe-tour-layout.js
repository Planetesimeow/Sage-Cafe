'use strict';
window.CafeTourLayout=(()=>{
  // Finger positions and directions are measured on the transparent production artwork.
  const poses={
    up:{src:'assets/shiori-tour-up.webp',ratio:523/700,x:.0763,y:.0763,dx:-.286,dy:-.958},
    down:{src:'assets/shiori-tour-down.webp',ratio:542/700,x:.031,y:.907,dx:-.292,dy:.956},
    side:{src:'assets/shiori-tour-side.webp',ratio:761/700,x:.9915,y:.4221,dx:.9992,dy:-.0397}
  };
  const clamp=(x,a,b)=>Math.max(a,Math.min(x,Math.max(a,b)));
  function box(node,x,y,w,h){
    Object.assign(node.style,{left:x+'px',top:y+'px',width:w+'px',height:h+'px'});
  }
  function mount(){
    const root=document.createElement('div');
    root.id='cafe-tour';root.setAttribute('popover','manual');
    root.innerHTML='<div class="tour-ring" aria-hidden="true"></div><div class="tour-glass" aria-hidden="true"></div>'+
      '<svg class="tour-thread" aria-hidden="true"><path></path><circle r="2.6"></circle></svg>'+
      '<img class="tour-shiori" alt="" draggable="false">'+
      '<section class="tour-coach" aria-labelledby="cafe-tour-heading"><header><span>栞 <small lang="ja">しおり</small></span><span id="cafe-tour-count"></span></header>'+
      '<div aria-live="polite" aria-atomic="true"><h2 id="cafe-tour-heading"></h2><p id="cafe-tour-line"></p></div>'+
      '<footer><button type="button" data-tour-command="end">退出导览</button><button type="button" data-tour-command="next" hidden>继续</button></footer></section>';
    return {root,card:root.querySelector('.tour-coach'),ring:root.querySelector('.tour-ring'),glass:root.querySelector('.tour-glass'),
      art:root.querySelector('.tour-shiori'),thread:root.querySelector('.tour-thread'),next:root.querySelector('[data-tour-command="next"]')};
  }
  function attach(view){
    const host=document.querySelector('#sheet[open],#shiori-bookmark[open]')||document.body;
    if(view.root.parentNode!==host)host.append(view.root);
    if(typeof view.root.showPopover==='function'&&!view.root.matches(':popover-open'))view.root.showPopover();
    view.root.dataset.mounted='';
  }
  function centerOn(node){
    const sheet=node.closest('#sheet[open]');
    if(!sheet){node.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});return;}
    const r=node.getBoundingClientRect(),s=sheet.getBoundingClientRect();
    const top=s.top+sheet.querySelector('.sheet-head').offsetHeight;
    if(!node.closest('.sheet-head'))sheet.scrollTop+=(r.top+r.bottom-top-s.bottom)/2;
  }
  function verticalGroup(w,h,margin,gap,ah,cw,ch,r){
    const cx=(r.l+r.right)/2,cy=(r.t+r.bottom)/2;
    let best=null;
    const overlap=(x,y,width,height,b)=>Math.max(0,Math.min(x+width,b.right)-Math.max(x,b.l))*Math.max(0,Math.min(y+height,b.bottom)-Math.max(y,b.t));
    for(const name of ['up','down']){
      const below=name==='up',pose=poses[name],aw=pose.ratio*ah,piny=below?r.bottom:r.t;
      const ay=clamp(piny-pose.dy*17-pose.y*ah,margin,h-margin-ah);
      const dy=piny-ay-pose.y*ah;
      for(const mirror of [false,true]){
        const sign=mirror?-1:1,tip=(mirror?1-pose.x:pose.x)*aw;
        const runX=sign*pose.dx*dy/pose.dy;
        for(const place of ['left','right','stack']){
          const stacked=place==='stack',min=place==='right'?margin+cw+gap:margin;
          const max=w-margin-aw-(place==='left'?cw+gap:0);
          if(max<min)continue;
          const pinx=clamp(clamp(cx,min+tip+runX,max+tip+runX),r.l+2,r.right-2);
          const ax=clamp(pinx-tip-runX,min,max);
          const bx=stacked?clamp(cx-cw/2,margin,w-margin-cw):place==='left'?ax+aw+gap:ax-gap-cw;
          const aligned=clamp(ay+(ah-ch)/2,below?r.bottom+8:margin,(below?h-margin:r.t-8)-ch);
          const by=clamp(stacked?(below?ay+ah+gap:ay-gap-ch):aligned,margin,h-margin-ch);
          const dx=pinx-ax-tip,distance=Math.hypot(dx,dy);
          const cosine=(dx*sign*pose.dx+dy*pose.dy)/(distance||1);
          const angle=Math.acos(clamp(cosine,-1,1))*180/Math.PI;
          const collision=overlap(bx,by,cw,ch,r)+overlap(ax,ay,aw,ah,r)+
            overlap(bx,by,cw,ch,{l:ax,t:ay,right:ax+aw,bottom:ay+ah});
          const cost=collision*2+angle+Math.max(0,distance-28)*.4+(stacked?4:0)+
            (below===(cy<h/2)?0:1)+(Math.abs(cx-pinx)/w);
          if(!best||cost<best.cost)best={name,mirror,ax,ay,aw,bx,by,pinx,piny,cost};
        }
      }
    }
    return best;
  }

  function position(view,node){
    if(!node?.isConnected)return;
    const {root,card,ring,glass,art,thread}=view;
    const w=root.clientWidth,h=root.clientHeight,margin=w<650?9:17;
    const r=node.getBoundingClientRect(),sheet=node.closest('#sheet[open]');
    const floor=sheet&&!node.closest('.sheet-head')?sheet.querySelector('.sheet-head').getBoundingClientRect().bottom:2;
    const ceiling=sheet?Math.min(h-2,sheet.getBoundingClientRect().bottom-1):h-2;
    const l=clamp(r.left-4,2,w-8),t=clamp(r.top-4,Math.max(2,floor),ceiling-6);
    const right=clamp(r.right+4,l+5,w-2),bottom=clamp(r.bottom+4,t+5,ceiling);
    box(ring,l,t,right-l,bottom-t);box(glass,l,t,right-l,bottom-t);
    const cx=(l+right)/2,cy=(t+bottom)/2;
    let ah=w<560?clamp(w*.32,91,133):clamp(h*.22,112,174);
    if(h<460)ah=Math.min(ah,93);
    const gap=w<560?5:9;
    const cw=Math.min(w<560?258:304,w-margin*2-ah*.78-gap);
    card.style.width=cw+'px';
    const ch=card.offsetHeight;
    const sideWidth=ah*poses.side.ratio;
    const onLeft=l-margin>=cw+sideWidth+gap+19;
    const onRight=w-margin-right>=cw+sideWidth+gap+19;
    let name,mirror,ax,ay,aw,bx,by,pinx,piny;
    const minPinY=margin+poses.side.y*ah-.55,maxPinY=h-margin-ah+poses.side.y*ah-.55;
    const atHeight=bottom-1>=minPinY&&t+1<=maxPinY;
    const compactLeft=l-margin>=sideWidth+18,compactRight=w-margin-right>=sideWidth+18;
    const sideY=clamp(clamp(cy,minPinY,maxPinY),t+1,bottom-1);
    const sideTop=sideY+.55-poses.side.y*ah;
    const cardAbove=Math.min(sideTop,t)-gap-ch,cardBelow=Math.max(sideTop+ah,bottom)+gap;
    const compact=w<620&&right-l<w*.49&&(compactLeft||compactRight)&&(cardAbove>=margin||cardBelow+ch<=h-margin);
    if(atHeight&&(w>=620&&(onLeft||onRight)||compact)){
      const left=compact?compactLeft&&(!compactRight||cx>w/2):onLeft&&(!onRight||cx>w/2);
      name='side';mirror=!left;aw=sideWidth;
      pinx=left?l:right;piny=sideY;
      ax=left?pinx-14-poses.side.x*aw:pinx+14-(1-poses.side.x)*aw;
      ay=sideTop;
      bx=compact?clamp(ax+(aw-cw)/2,margin,w-margin-cw):left?ax-gap-cw:ax+aw+gap;
      by=compact?(cardAbove>=margin&&(cardBelow+ch>h-margin||cy>h/2)?cardAbove:cardBelow):clamp(ay+ah/2-ch/2,margin,h-margin-ch);
    }else{
      ({name,mirror,ax,ay,aw,bx,by,pinx,piny}=verticalGroup(w,h,margin,gap,ah,cw,ch,{l,t,right,bottom}));
    }
    const pose=poses[name],sign=mirror?-1:1;
    box(art,ax,ay,aw,ah);
    if(art.dataset.pose!==name){art.dataset.pose=name;art.src=pose.src;}
    art.style.transform=mirror?'scaleX(-1)':'none';
    card.style.left=clamp(bx,margin,w-margin-cw)+'px';card.style.top=by+'px';
    root.dataset.pose=name;
    const fx=ax+(mirror?1-pose.x:pose.x)*aw,fy=ay+pose.y*ah;
    const dist=Math.hypot(pinx-fx,piny-fy),lead=Math.min(27,dist*.45);
    const path=thread.querySelector('path'),dot=thread.querySelector('circle');
    path.setAttribute('d','M '+fx+' '+fy+' Q '+(fx+sign*pose.dx*lead)+' '+(fy+pose.dy*lead)+' '+pinx+' '+piny);
    dot.setAttribute('cx',pinx);dot.setAttribute('cy',piny);
  }
  return {mount,attach,centerOn,position};
})();
