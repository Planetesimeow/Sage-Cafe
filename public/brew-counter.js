'use strict';

window.BrewCounter=(()=>{
  const B=BrewRules,K=Kazami,D=Desk,U=KazamiUI,{esc,icon,action,options}=U;
  let draft=null,bookMode='';
  const demo=()=>K.mode==='demo';
  const number=v=>Number(v.toFixed(1)).toLocaleString('zh-CN',{maximumFractionDigits:1});
  const sourceLink=(url,label='来源')=>B.safeUrl(url)?'<a class="brew-source" href="'+esc(B.safeUrl(url))+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>':'';
  const smallButton=(act,label,id)=>action(act,label,{id,cls:'text-btn'});
  function origin(r){
    if(!r)return '';
    return '<small class="brew-origin">'+esc([r.origin,r.note].filter(Boolean).join(' · '))+(r.source?' '+sourceLink(r.source):'')+'</small>';
  }
  function details(r,result){
    function contribution(v){
      if(!v.weight)return '配方为 0%';
      if(r.projected&&!result.shared.some(d=>d.key===v.key))return '本次未计入';
      if(v.contribution===null)return '待补';
      const weight=r.projected?v.weight*100/result.sharedWeight:v.weight;
      return number(v.score)+' × '+number(weight)+'%<br><b>'+number(v.score*weight/100)+' 分</b>';
    }
    return '<div class="brew-breakdown">'+(r.missing.length?'<p class="brew-gap">完整配方待补'+esc(r.missing.join('、'))+'。现有资料对应的总分区间为 '+number(r.points)+'–'+number(r.points+100-r.coverage)+' 分。</p>':'')+r.rows.map(v=>'<div class="brew-line"><i style="--ink:'+v.color+'"></i><div><b>'+esc(v.short)+'</b> '+esc(v.display)+origin(v.record)+'</div><span>'+
      contribution(v)+'</span></div>').join('')+
      smallButton('brew-profile','编辑这所志望的资料',r.school.id)+'</div>';
  }
  function resultList(result){
    const {projected,shared,sharedWeight}=result,groups=UniversityDirectory.rankedGroups(result,D.book);
    const note=projected.length?'<p class="brew-shared">本次只用各专业都有资料的'+esc(shared.map(d=>d.short).join('、'))+'，占原配方 '+sharedWeight+'%。</p>':'';
    const themes=SchoolStages.forBook(D.book);
    const list=groups.map(g=>{
      const skin=themes.school(g);
      return '<details class="brew-result school-group '+DirectoryUI.tone(g.sector)+'" data-result="'+esc(g.key)+'"><summary class="'+skin.className+'">'+skin.art+'<span class="brew-place">'+(g.rank==null?'—':String(g.rank).padStart(2,'0'))+'</span><span><strong>'+esc(g.name)+'</strong><small>'+esc([UniversityDirectory.typeLabels[g.sector],g.items.length+' 个专业'].filter(Boolean).join(' · '))+'</small>'+DirectoryUI.rankExplanation(g,false)+'</span>'+skin.badges+'<span class="blend-score">'+(g.score===null?'待补':g.score.toFixed(1)+'<small>分</small>')+'</span></summary>'+g.items.map(r=>{
      const p=UniversityDirectory.forProgram(r.school),cat=p?UniversityDirectory.direction(p):DisciplineBadges.category('',r.school.faculty);
      const stage=themes.program(r.school);
      return '<details class="brew-program" data-result="'+esc(r.school.id)+'"><summary class="'+stage.className+'">'+(stage.backdrop||'')+SchoolStages.emblem(DirectoryUI.emblem(g.sector,cat,32),stage)+'<span>'+esc(r.school.faculty)+'</span><b>'+(r.score===null?'待补':r.score.toFixed(1))+'</b></summary>'+details(r,result)+'</details>';
    }).join('')+'</details>';}).join('');
    return '<h3>'+ (projected.length?'共同指标暂排':'综合顺位')+'</h3>'+note+(list||'<p class="brew-empty">先添一个想读的专业，再来试试你的第一份配方。</p>');
  }
  function drawResult(){
    const target=document.querySelector('#brew-results');if(!target||!draft)return;
    const opened=new Set([...target.querySelectorAll('details[open]')].map(el=>el.dataset.result));
    const ranked=B.ranking(D.book,draft,demo());
    target.innerHTML=resultList(ranked);
    const jump=document.getElementById('brew-jump'),first=ranked.ordered[0];
    if(jump){
      const tied=first&&UniversityDirectory.rankedGroups(ranked,D.book).filter(g=>g.rank===1).length>1;
      const label=first?(tied?'并列首位 · ':'当前首位 · ')+first.school.name:ranked.pending.length?'查看待补资料':'查看综合顺位';
      if(jump.textContent!==label)jump.textContent=label;
    }
    target.querySelectorAll('details').forEach(el=>{el.open=opened.has(el.dataset.result);});
    document.querySelectorAll('[data-band]').forEach(b=>b.style.flexGrow=String(draft.weights[b.dataset.band]));
    const max=Math.max(...Object.values(draft.weights)),leaders=B.dimensions.filter(d=>draft.weights[d.key]===max);
    const emphasis=document.querySelector('.brew-emphasis');
    emphasis.textContent=leaders.length===5?'均衡配方':leaders.length<=2?'偏重'+leaders.map(d=>d.short).join('和'):'多味并重';
    const fixed=draft.locks.reduce((sum,k)=>sum+draft.weights[k],0);
    B.keys.forEach(k=>{
      const lock=document.querySelector('[data-blend-lock="'+k+'"]'),on=draft.locks.includes(k);
      if(lock.getAttribute('aria-pressed')!==String(on)){lock.setAttribute('aria-pressed',String(on));lock.innerHTML=icon(on?'lock':'unlock',14);}
      lock.title=on?'解锁这一项':'锁定这一项';
      const range=document.querySelector('[data-blend-range="'+k+'"]'),n=document.querySelector('[data-blend-value="'+k+'"]');
      range.max=String(on?100:100-fixed);n.max=range.max;
      range.disabled=n.disabled=on||draft.locks.length>=4||fixed===100;
      range.value=draft.weights[k];range.setAttribute('aria-valuetext',draft.weights[k]+'%');
      range.style.setProperty('--fill',draft.weights[k]+'%');
      if(n!==document.activeElement||n.value!=='')n.value=draft.weights[k];
    });
  }
  function counter(keep=false){
    if(!keep||!draft||bookMode!==K.bookScope){draft=B.recipe(K.read().prefs.brew);bookMode=K.bookScope;}
    const bands=B.dimensions.map(d=>'<i data-band="'+d.key+'" style="background:'+d.color+'"></i>').join('');
    const sliders=B.dimensions.map(d=>{
      const hint=d.key==='load'?' aria-describedby="brew-load-help"':'';
      return '<div class="blend-slider" style="--ink:'+d.color+'"><label for="blend-'+d.key+'"><i></i>'+esc(d.label)+'</label>'+
        '<span class="blend-number"><button type="button" class="blend-lock" data-blend-lock="'+d.key+'" aria-label="锁定'+esc(d.label)+'的比例"></button><input data-blend-value="'+d.key+'" type="number" aria-label="'+esc(d.label)+'百分比"'+hint+' min="0" max="100" step="1">%</span>'+
        '<input id="blend-'+d.key+'" data-blend-range="'+d.key+'" type="range"'+hint+' min="0" max="100" step="1">'+
        (hint?'<p id="brew-load-help">越往右，课业较轻的专业越占优势。</p>':'')+'</div>';
    }).join('');
    const form='<div class="brew-shop"><div class="brew-worktop"><div class="brew-vessel" aria-hidden="true"><div class="brew-glass">'+bands+'</div><span></span></div>'+
      '<div><strong class="brew-emphasis">我的配方</strong><p>先给最在意的一项加点份量。满意了就锁住，余下几项会按比例分。</p><button type="button" id="brew-jump" aria-controls="brew-results" aria-live="polite"></button></div><div class="brew-total"><b>100<span>%</span></b><small>配方总量</small></div></div>'+
      '<div class="brew-columns"><section class="brew-mix"><h3>我的配方</h3>'+sliders+'</section>'+
      '<section id="brew-results" class="brew-results" tabindex="-1" aria-label="综合顺位"></section></div>'+
      '<details class="brew-method"><summary>评分来源与算法</summary><p>五项份量合成一个专业的分数。每所大学按你所选专业中的最高分排序，同分并列。资料有缺项时，会一起列出各校能比较的项目和份量。</p>'+
      '<p>课业轻松度用 100 减去专业的预估课业负担，再按你给的权重计分。如果你在专业资料里自己记了负担，从「很轻」到「很重」五档分别按 35、50、65、80、95 分估算。</p>'+
      '<p>学校和专业排名采用名录的百分制分值，点开专业可以看榜单和名次。就业项参考雇主评价和同领域的毕业去向。地点项采用校区的城市服务与实习可达性参考分。</p></details>'+
      '<div class="brew-footer">'+smallButton('brew-add','添加志望')+'<button type="button" class="primary" data-action="brew-use">'+icon('cup',16)+'使用这份配方</button></div></div>';
    D.modal('志望调配台',form);drawResult();
    const box=document.querySelector('.brew-shop');
    box.querySelector('#brew-jump').onclick=()=>{const el=box.querySelector('#brew-results');el.focus({preventScroll:true});el.scrollIntoView({block:'start'});};
    let base=null;
    const capture=event=>{if(event.target.matches('[data-blend-range],[data-blend-value]'))base={...draft.weights};};
    box.addEventListener('click',e=>{
      const lock=e.target.closest('[data-blend-lock]');if(!lock)return;
      const k=lock.dataset.blendLock;
      draft.locks=draft.locks.includes(k)?draft.locks.filter(v=>v!==k):[...draft.locks,k];
      base=null;drawResult();
    });
    box.addEventListener('focusin',capture);box.addEventListener('pointerdown',capture);
    box.addEventListener('keydown',e=>{if(e.target.matches('[data-blend-range]'))capture(e);});
    box.addEventListener('input',e=>{
      const k=e.target.dataset.blendRange||e.target.dataset.blendValue;
      if(!k||e.target.value==='')return;
      draft.weights=B.adjust(base||draft.weights,k,e.target.value,draft.locks);drawResult();
    });
    box.addEventListener('focusout',e=>{if(e.target.dataset.blendValue)e.target.value=draft.weights[e.target.dataset.blendValue];});
  }
  function saveRecipe(){
    if(!draft||bookMode!==K.bookScope)return;
    K.setBrew(draft);D.close();D.render();D.toast('配方已保存，志望顺位已更新');
  }
  const hints={
    major:'对应学科的全球名次，如 35 或 51–100',
    school:'同版次的世界大学综合名次',
    load:'看一看课程表、实验和作业量，记下你觉得这个专业的课业有多重。',
    career:'QS 雇主声誉，或你对目标行业认可度的评价（0–100）',
    place:'实际就读校区所在的地区'
  };
  function editProfile(id,fromCounter){
    const s=K.read().schools.find(x=>x.id===id);if(!s)return;
    const ref=B.reference(s,demo()),own=B.notes(s.brew);
    function input(d){
      const k=d.key,r=own[k]||{},refRow=ref.fields[k],v=r.value||'';
      let control;
      if(k==='place'||k==='load'){
        const choices=k==='place'?B.regions:B.levels.map((l,i)=>[String(i+1),l]);
        control='<select id="fact-'+k+'" name="'+k+'">'+options(choices,v,refRow?'沿用资料':'尚未评估')+'</select>';
      }else if(k==='career'){
        control='<input id="fact-career" name="career" type="number" min="0" max="100" step="any" value="'+esc(v)+'" placeholder="'+esc(refRow?.value||'0–100')+'">';
      }else{
        control='<input id="fact-'+k+'" name="'+k+'" maxlength="22" value="'+esc(v)+'" placeholder="'+esc(refRow?.directory?(refRow.rank||'填写名次'):refRow?.value||'待补名次')+'">';
      }
      const known=refRow?'<div class="fact-reference">'+icon('book',14)+'<span>'+esc(refRow.origin)+' · '+esc(refRow.directory?(refRow.value?refRow.value+' / 100':'暂无分数'):k==='load'?B.levels[Number(refRow.value)-1]:refRow.value)+' · '+esc(refRow.note)+' '+sourceLink(refRow.source)+'</span></div>':'';
      const workload=k==='load'&&ref.workloadNote?'<div class="fact-reference">'+icon('book',14)+'<span>'+esc(ref.workloadNote)+' '+sourceLink(ref.workloadSource,'课程资料')+'</span></div>':'';
      return '<section class="fact-field" style="--ink:'+d.color+'"><label for="fact-'+k+'"><i></i>'+esc(d.factLabel||d.label)+'</label><small>'+esc(hints[k])+'</small>'+known+workload+control+
        (k==='career'?'<label class="fact-kind">数据口径<select name="career-basis">'+options([['reference','QS 雇主声誉'],['personal','我的目标行业评价']],r.basis||'reference')+'</select></label>':'')+
        '<details'+(r.note||r.source?' open':'')+'><summary>依据与出处</summary><label>版次、学科或个人依据<input name="note-'+k+'" maxlength="180" value="'+esc(r.note||'')+'"></label>'+
        '<label>资料链接<input name="url-'+k+'" type="url" placeholder="https://…" value="'+esc(r.source||'')+'"></label></details></section>';
    }
    D.modal('志望调配资料','<form class="form brew-facts"><div class="fact-title"><strong>'+esc(s.name)+'</strong><span>'+esc(s.faculty)+'</span></div>'+
      '<p class="hint">这里收着匹配到的资料。有自己的依据就添一笔，留空的项目仍用原资料。</p>'+B.dimensions.map(input).join('')+
      '<p class="errorline" role="alert" hidden></p><div class="form-actions"><button type="button" class="button" id="facts-back">'+(fromCounter?'返回调配台':'返回志望')+
      '</button><button class="primary" type="submit">保存资料</button></div></form>');
    const form=document.querySelector('.brew-facts');
    const back=()=>fromCounter?counter(true):Sheets['school-view'](id);
    form.querySelector('#facts-back').onclick=back;
    form.onsubmit=e=>{
      e.preventDefault();const fields={},fd=new FormData(form),msg=form.querySelector('.errorline');
      for(const d of B.dimensions){
        const k=d.key,v=String(fd.get(k)||'').trim(),source=String(fd.get('url-'+k)||'').trim();
        if(v&&!B.validValue(k,v)){msg.hidden=false;msg.textContent='请核对「'+(d.factLabel||d.label)+'」的取值。';form.elements[k].focus();return;}
        if(source&&!B.safeUrl(source)){msg.hidden=false;msg.textContent='资料链接应使用 https 或 http。';form.elements['url-'+k].focus();return;}
        if(v)fields[k]={value:v,note:fd.get('note-'+k),source,basis:k==='career'?fd.get('career-basis'):'reference'};
      }
      const fresh=K.read().schools.find(x=>x.id===id);
      if(!fresh||fresh.name!==s.name||fresh.faculty!==s.faculty){D.close();D.render();D.toast('志望已变更，请重新打开档案');return;}
      K.save('schools',{...fresh,brew:fields,brewAt:new Date().toISOString()});D.render();back();D.toast('调配资料已保存');
    };
  }
  Object.assign(Sheets,{'brew-open':()=>counter(),'brew-return':()=>counter(true),'brew-use':saveRecipe,'brew-profile':id=>editProfile(id,true),'school-brew':id=>editProfile(id,false)});
  return {counter};
})();
