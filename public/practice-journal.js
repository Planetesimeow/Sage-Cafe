'use strict';

window.CafeJournal=(()=>{
  const {esc,icon}=KazamiUI;
  const {labels}=CafePractice;
  const planters={eju:'assets/planter-eju.webp','eju-general':'assets/planter-general.webp',toefl:'assets/planter-toefl.webp'};
  const planterPalette=Object.values(planters);
  const pot=(track,index=0)=>{
    const image=Object.hasOwn(planters,track)?planters[track]:planterPalette[index%planterPalette.length];
    return '<img class="herb-pot" src="'+image+'" alt="" width="280" height="206">';
  };
  const letters='ABCD';
  const dateFormat=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Tokyo',year:'numeric',month:'numeric',day:'numeric'});
  const date=value=>dateFormat.format(new Date(value));
  let opened=null;
  const canRead=()=>CafePractice.allowed()||(Kazami.rehearsing&&document.querySelector('meta[name="cafe-practice-api"]')?.content==='v1');

  function shelf(bookmarks=false){
    if(!canRead())return '';
    if(bookmarks)return '<div class="study-bookmarks">'+
      '<button class="study-mark mistake-mark" type="button" data-journal-open="book" aria-haspopup="dialog"><strong>错题集</strong><span>翻开原题，再试一次</span></button>'+
      '<button class="study-mark growth-mark" type="button" data-journal-open="garden" aria-haspopup="dialog"><strong>表现统计</strong><span>看看窗边的鼠尾草</span></button></div>';
    return '<div class="practice-shelf">'+
      '<button type="button" class="shelf-door notebook-door" data-journal-open="book" aria-haspopup="dialog">'+
      '<img src="assets/practice-notebook.webp" alt="" width="359" height="432"><span><strong>错题集</strong><small>翻开原题，再做一遍。</small></span>'+icon('chevron',18)+'</button>'+
      '<button type="button" class="shelf-door garden-door" data-journal-open="garden" aria-haspopup="dialog">'+
      '<span class="shelf-herbs" aria-hidden="true"><img class="shelf-sprig" src="assets/practice-sage.webp" alt="" width="174" height="400">'+pot('eju')+'</span>'+
      '<span><strong>表现统计</strong><small>看看窗边各科的鼠尾草。</small></span>'+icon('chevron',18)+'</button></div>';
  }
  function live(s){
    return opened===s&&Kazami.bookScope===s.scope&&document.querySelector('#sheet[open] #practice-pages');
  }
  function open(which){
    if(!canRead())return;
    const s={which,scope:Kazami.bookScope,days:7,track:'',page:1,serial:0,detailSerial:0,
      list:null,detail:null,view:'read',selected:null,posting:false,uncertain:false,error:'',detailError:''};
    opened=s;
    Desk.modal(which==='book'?'错题集':'表现统计','<div id="practice-pages"></div>');
    if(which==='book')void list(s);
    else void garden(s);
  }
  const button=(attr,label,cls='folio-button',disabled=false)=>'<button type="button" '+attr+' class="'+cls+'"'+(disabled?' disabled':'')+'>'+label+'</button>';
  const errorLine=(message,retry)=>'<p class="journal-error" role="status">'+esc(message)+' '+button('data-journal-action="'+retry+'"','再试一次','paper-link')+'</p>';
  const wait='<p class="journal-loading" role="status">正在翻手帐…</p>';

  function directory(s){
    const filters='<label class="book-filter">科目 <select data-book-track aria-label="错题科目"><option value="">全部科目</option>'+
      Object.entries(labels).map(([key,title])=>'<option value="'+key+'"'+(s.track===key?' selected':'')+'>'+title+'</option>').join('')+'</select></label>';
    let contents='';
    if(s.error)contents=errorLine(s.error,'list');
    else if(!s.list)contents=wait;
    else if(!s.list.total)contents='<p class="folio-quiet">'+(s.track?'这科还没有记下错题。':'黑板上第一次做错的题，会按日期收在这里。')+'</p>';
    else{
      contents='<p class="folio-count">共 '+s.list.total+' 道 · 最近的在前</p><ol class="folio-index">'+s.list.entries.map(e=>{
        const badge=e.review_correct===null?'待复习':e.review_correct?'已订正':'再练一次';
        return '<li><button type="button" data-book-item="'+esc(e.item_id)+'"'+(s.item===e.item_id?' aria-current="true"':'')+'>'+
          '<small>'+esc(labels[e.track])+' · '+esc(e.skill_label)+'</small><span lang="'+(e.track==='toefl'?'en':'ja')+'">'+esc(e.question)+'</span>'+
          '<em>'+esc(date(e.answered))+' · '+badge+'</em></button></li>';
      }).join('')+'</ol>';
      if(s.list.pages>1)contents+='<nav class="folio-turn" aria-label="错题目录翻页">'+
        button('data-book-page="'+(s.page-1)+'"','上一页','paper-link',s.page===1)+
        '<span>'+s.page+' / '+s.list.pages+'</span>'+button('data-book-page="'+(s.page+1)+'"','下一页','paper-link',s.page===s.list.pages)+'</nav>';
    }
    return '<section class="folio-leaf folio-contents"><div class="folio-nav-inner"><h3>错题目录</h3>'+filters+contents+'</div></section>';
  }
  function options(q,selected,key,editable,locked){
    const lang=q.track==='toefl'?'en':'ja';
    const rows=q.options.map((words,i)=>{
      const correct=key===i,marked=selected===i;
      const badge=correct?'正确答案':marked&&!editable?'所选答案':'';
      const radio=editable?'<input type="radio" name="review-choice" value="'+i+'"'+(marked?' checked':'')+(locked?' disabled':'')+'>':'';
      const tag=editable?'label':'div';
      return '<'+tag+' class="folio-option'+(correct?' correct':marked?' selected':'')+'">'+radio+
        '<b aria-hidden="true">'+letters[i]+'</b><span lang="'+lang+'">'+esc(words)+'</span>'+(badge?'<small>'+badge+'</small>':'')+'</'+tag+'>';
    }).join('');
    return editable?'<fieldset class="folio-options"><legend class="sr">选择重做答案</legend>'+rows+'</fieldset>':'<div class="folio-options">'+rows+'</div>';
  }
  function feedback(q,res){
    return '<div class="folio-evidence"><h4>原文依据</h4>'+res.evidence.map(e=>'<blockquote lang="'+(q.track==='toefl'?'en':'ja')+'">'+esc(e)+'</blockquote>').join('')+
      '<details><summary>看四个选项的解析</summary>'+res.choice_notes_zh.map(t=>'<p>'+esc(t)+'</p>').join('')+'</details></div>';
  }
  function record(s){
    if(s.detailError&&!s.detail)return errorLine(s.detailError,'detail');
    const q=s.detail;
    if(!q){
      if(s.item)return wait;
      return '<div class="folio-empty"><img src="assets/practice-notebook.webp" alt=""><p>这一页先给你留着。</p></div>';
    }
    const lang=q.track==='toefl'?'en':'ja';
    let content='<header class="folio-entry-head"><small>'+esc(labels[q.track])+' · '+esc(q.skill_label)+'</small><span>首答于 '+esc(date(q.answered))+'</span></header>'+
      (q.passage?'<blockquote class="folio-passage" lang="'+lang+'">'+esc(q.passage)+'</blockquote>':'')+
      '<h4 class="folio-question" lang="'+lang+'">'+esc(q.question)+'</h4>';
    if(s.view==='redo'){
      const frozen=s.posting||s.uncertain;
      content+='<form id="folio-redo">'+options(q,s.selected,null,true,frozen)+(s.detailError?'<p class="journal-error" role="status">'+esc(s.detailError)+'</p>':'')+
        '<div class="folio-actions"><button class="folio-button" type="submit"'+(s.selected===null||s.posting?' disabled':'')+'>'+
        (s.posting?'正在核对…':s.uncertain?'重新提交':'对答案')+'</button>'+button('data-journal-action="read"','返回原题','paper-link',s.posting)+'</div></form>';
    }else if(s.view==='original'||s.view==='graded'){
      const original=s.view==='original',result=original?q.result:s.reviewResult;
      content+='<p class="folio-annotation" role="status">'+(original?'第一次选了 '+letters[q.first_choice]+'，正确答案是 '+result.correct_option+'。':
        result.correct?'这次答对了，已经记下这次订正。':'这次选了 '+letters[s.selected]+'，正确答案是 '+result.correct_option+'。')+'</p>'+
        options(q,original?q.first_choice:s.selected,letters.indexOf(result.correct_option),false,false)+feedback(q,result)+
        '<div class="folio-actions">'+button('data-journal-action="redo"','再做一次')+(original?'':button('data-journal-action="original"','看首次作答','paper-link'))+'</div>';
    }else{
      if(q.latest_review)content+='<p class="folio-annotation">上次重做选了 '+letters[q.latest_review.choice]+' · '+(q.latest_review.correct?'已订正':'可以再练一次')+'</p>';
      content+='<div class="folio-actions">'+button('data-journal-action="redo"','重做这道题')+button('data-journal-action="original"','看首次作答与解析','paper-link')+'</div>';
    }
    return content;
  }
  const plantingOffsets=[.38,-.48,-.08,.24,-.19,.13];
  const plantTag=index=>String(index+1).padStart(2,'0');
  function gardenWindow(subjects){
    const plants=subjects.map((row,index)=>{
      const fraction=row.attempts?Math.min(1,row.correct/row.attempts):0;
      const offset=subjects.length===1?0:plantingOffsets[index%plantingOffsets.length];
      const x=subjects.length===1?42:6+88*(index+.5)/subjects.length;
      const shoots=fraction>0?(fraction>=.75?3:fraction>=.4?2:1):0;
      return '<div class="herb-specimen" style="--x:'+x+'%;--offset:'+offset+';--growth:'+fraction+'">'+
        '<div class="herb-stems'+(row.attempts&&!row.correct?' has-seed':'')+'">'+
        '<img src="assets/practice-sage.webp" alt="">'.repeat(shoots)+'</div>'+pot(row.track,index)+
        '<span class="herb-tag">'+plantTag(index)+'</span></div>';
    });
    return '<div class="garden-window"><div class="herb-sill" tabindex="0" role="region" aria-label="窗台上的鼠尾草">'+
      '<div class="garden-tray" aria-hidden="true" style="--pot-count:'+subjects.length+'">'+plants.join('')+'</div></div></div>';
  }
  function gardenLegend(subjects){
    if(!subjects.length)return '';
    const rows=subjects.map(({track,label,attempts,correct},index)=>{
      const name=Object.hasOwn(labels,track)?labels[track]:label||track;
      const rate=attempts?Math.round(100*correct/attempts)+'%':'尚未练习';
      return '<li><span class="specimen-number">'+plantTag(index)+'</span><div><strong>'+esc(name)+'</strong>'+
        '<span class="specimen-result">'+rate+' · 答对 '+correct+' / '+attempts+' 题</span></div></li>';
    });
    return '<ol class="garden-legend" role="list" aria-label="各科首答表现">'+rows.join('')+'</ol>';
  }
  function stats(s){
    const ranges=[[7,'近 7 天'],[30,'近 30 天'],[0,'全部']];
    const header='<div class="garden-heading"><h3>窗边的鼠尾草</h3><div class="garden-periods" role="group" aria-label="统计时段">'+
      ranges.map(([days,name])=>button('data-garden-days="'+days+'" aria-pressed="'+(s.days===days)+'"',name,'period-button')).join('')+'</div></div>';
    if(s.error)return header+errorLine(s.error,'garden');
    if(!s.report)return header+wait;
    const sum=s.report.subjects.reduce((a,r)=>({attempts:a.attempts+r.attempts,correct:a.correct+r.correct}),{attempts:0,correct:0});
    return header+'<p class="garden-note">'+(sum.attempts?'这段时间首次作答 '+sum.attempts+' 题，答对 '+sum.correct+' 题。首答正确率越高，鼠尾草长得越茂盛。':'这段时间还没有首次作答记录。')+'</p>'+
      gardenWindow(s.report.subjects)+gardenLegend(s.report.subjects)+
      '<section class="garden-week"><h4>这七天的练习</h4><ul>'+s.report.week.map(d=>'<li class="'+(d.attempts?'leaf-day ink':'leaf-day')+'" title="'+esc(d.day)+' · 答对 '+d.correct+' / '+d.attempts+' 题">'+
      '<time datetime="'+esc(d.day)+'">'+Number(d.day.slice(5,7))+'/'+Number(d.day.slice(8))+'</time>'+icon('leaflet',21)+'<span>'+d.attempts+' 题</span>'+
      '<span class="sr">答对 '+d.correct+' 题</span></li>').join('')+'</ul></section><p class="garden-caption">按日本日期记录。每道黑板题只算第一次交卷，错题重做另存。</p>';
  }
  function paint(s,focus=''){
    const el=live(s);if(!el)return;
    const previous=document.activeElement;
    if(!focus&&el.contains(previous)){
      const attribute=['data-book-track','data-garden-days','data-book-item','data-book-page','data-journal-action']
        .find(name=>previous.hasAttribute(name));
      if(attribute)focus='['+attribute+'="'+CSS.escape(previous.getAttribute(attribute))+'"]';
    }
    el.innerHTML=s.which==='book'?'<div class="journal-binding">'+directory(s)+'<section id="folio-entry" class="folio-leaf folio-entry" tabindex="-1">'+record(s)+'</section></div>':
      '<section class="practice-garden">'+stats(s)+'</section>';
    if(focus)el.querySelector(focus)?.focus({preventScroll:focus!=='#folio-entry'});
  }
  async function list(s){
    const serial=++s.serial;
    s.detailSerial++;s.item='';s.detail=null;s.list=null;s.error='';s.detailError='';paint(s);
    try{
      const data=await CafePractice.request('mistakes',{track:s.track||null,page:s.page},s.scope);
      if(!live(s)||s.serial!==serial)return;
      s.list=data;s.page=data.page;
      if(data.entries.length)await detail(s,data.entries[0].item_id);
      else paint(s);
    }catch{if(live(s)&&s.serial===serial){s.error='目录暂时没翻开。';paint(s);}}
  }
  async function detail(s,id,focus=false){
    const version=++s.detailSerial;
    Object.assign(s,{item:id,detail:null,detailError:'',view:'read',posting:false,selected:null,uncertain:false});
    paint(s);
    try{
      const q=await CafePractice.request('mistake',{item_id:id},s.scope);
      if(!live(s)||s.detailSerial!==version)return;
      s.detail=q;paint(s,focus?'#folio-entry':'');
    }catch{if(live(s)&&s.detailSerial===version){s.detailError='这一页暂时没打开。';paint(s);}}
  }
  async function garden(s){
    const serial=++s.serial;
    s.report=null;s.error='';paint(s);
    try{
      const report=await CafePractice.request('performance',{days:s.days},s.scope);
      if(!live(s)||s.serial!==serial)return;
      s.report=report;paint(s);
    }catch{if(live(s)&&s.serial===serial){s.error='这次的记录暂时没取到。';paint(s);}}
  }
  async function submit(s){
    if(Kazami.rehearsing||s.posting||s.view!=='redo'||s.selected===null)return;
    const version=s.detailSerial,id=s.item,attempt=s.attempt;
    s.posting=true;s.detailError='';paint(s);
    try{
      const res=await CafePractice.request('review',{item_id:id,attempt_id:attempt,choice:s.selected},s.scope);
      if(!live(s)||s.detailSerial!==version||s.attempt!==attempt)return;
      const index=s.list.entries.find(entry=>entry.item_id===id);
      if(index)index.review_correct=res.correct;
      s.detail.latest_review={choice:s.selected,correct:res.correct};
      s.reviewResult=res;s.view='graded';s.posting=false;paint(s,'#folio-entry');
    }catch{
      if(live(s)&&s.detailSerial===version&&s.attempt===attempt){
        s.posting=false;s.uncertain=true;s.detailError='刚才没收到回音，再交一次就好。';paint(s);
      }
    }
  }
  document.addEventListener('click',event=>{
    const b=event.target.closest('button');if(!b)return;
    if(b.dataset.journalOpen){open(b.dataset.journalOpen);return;}
    const s=opened;if(!s||!live(s)||!b.closest('#practice-pages'))return;
    if(b.hasAttribute('data-garden-days')){s.days=Number(b.dataset.gardenDays);void garden(s);return;}
    if(b.dataset.bookItem){void detail(s,b.dataset.bookItem,true);return;}
    if(b.dataset.bookPage){s.page=Number(b.dataset.bookPage);void list(s);return;}
    const act=b.dataset.journalAction;
    if(act==='list')void list(s);
    else if(act==='detail')void detail(s,s.item);
    else if(act==='garden')void garden(s);
    else if(act==='redo'){
      Object.assign(s,{view:'redo',attempt:crypto.randomUUID(),selected:null,detailError:'',uncertain:false,posting:false});paint(s,'input[name=review-choice]');
    }else if(act==='read'||act==='original'){s.view=act;s.detailError='';paint(s,'#folio-entry');}
  });
  document.addEventListener('change',event=>{
    const s=opened;if(!s||!live(s))return;
    if(event.target.matches('[data-book-track]')){s.track=event.target.value;s.page=1;void list(s);}
    else if(event.target.name==='review-choice'&&s.view==='redo'&&!s.posting&&!s.uncertain){
      s.selected=Number(event.target.value);event.target.form.querySelector('[type=submit]').disabled=false;
    }
  });
  document.addEventListener('submit',event=>{
    if(event.target.id==='folio-redo'){event.preventDefault();if(opened&&live(opened))void submit(opened);}
  });
  return {shelf};
})();
