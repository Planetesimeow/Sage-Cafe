'use strict';
window.SageHome=(()=>{
  const U=KazamiUI,K=Kazami,R=ScoreRules;
  const {esc,icon,action,emptyPanel,schoolStamp}=U;
  const groupIcon=key=>({EJU:'notes',TOEFL:'volume',N1:'book'})[key]||'medal';
  const groupTone=key=>({EJU:'sage',TOEFL:'plum',N1:'honey'})[key]||'earth';
  function header(glyph,title,control=''){
    return '<div class="panel-head"><div class="section-title">'+icon(glyph,22)+'<h2>'+esc(title)+'</h2></div>'+control+'</div>';
  }
  function examStamp(e){return e?.type==='EJU'?K.sessionName(e.session):e?.date?K.dateLabel(e.date,true):'日期待定';}
  function scoreDisplay(e){
    if(!e || e.phase!=='已出分')return {value:'—',max:'',caption:e?e.phase:'待录入'};
    if(e.type==='EJU'){
      const marks=Object.entries(R.ejuLimits).filter(([key])=>R.has(e.scores[key]));
      if(!marks.length)return {value:'—',max:'',caption:'已出分，分项待录入'};
      const [subject,max]=marks[0];const rest=marks.slice(1).map(([k])=>k+' '+e.scores[k]);
      return {value:e.scores[subject],max,caption:subject+(rest.length?' · '+rest.join(' · '):'')};
    }
    return {value:R.has(e.score)?e.score:'—',max:e.type==='N1'?180:e.type==='TOEFL'?({'1–6':6,'0–120':120}[e.scale]||''):e.maxScore,
      caption:e.type==='N1'?R.n1Result(e):e.type==='TOEFL'?'单次成绩 · '+(e.format||'形式待补'):'正式总分'};
  }
  function scores(book){
    const english=EnglishView.selected(book);
    const extra=new Map(book.exams.filter(e=>e.type==='其他'&&!EnglishView.family(e)).map(e=>[R.examKey(e),e.examName]));
    const keys=[...R.standard,...extra.keys()];
    const cards=keys.map(key=>{
      const isEnglish=key==='TOEFL',e=isEnglish?EnglishView.latest(book.exams,english):R.last(book.exams,key),display=scoreDisplay(e);
      const label=isEnglish?(english==='ielts'?'IELTS 雅思':e?.type==='其他'?e.examName:'TOEFL iBT'):(R.names[key]||extra.get(key));
      const act=e?'exam-view':isEnglish&&english==='ielts'?'score-ielts':'score-add';
      const card='<button type="button" class="score-card '+groupTone(key)+'" data-action="'+act+'" data-id="'+esc(e?.id||key)+'" aria-label="'+esc(label+(e?' 成绩详情':' 录入成绩'))+'"><span class="score-name">'+icon(groupIcon(key),19)+'<b>'+esc(label)+'</b></span>'+
        '<span class="score-figure">'+esc(display.value)+(display.max?'<small>/ '+esc(display.max)+'</small>':'')+'</span><span class="score-caption">'+esc(display.caption)+'</span><span class="score-date">'+esc(e?examStamp(e):'添加第一份成绩')+'</span></button>';
      return isEnglish?'<div class="score-english-tile" data-tour="english">'+card+EnglishView.toggle(english,'scores')+'</div>':card;
    }).join('');
    return '<section class="panel scores-panel">'+header('medal','我的标化成绩',action('score-add','录入成绩',{id:'EJU',cls:'text-btn',icon:'plus'}))+'<p class="panel-sub">各项最近一次正式成绩</p><div class="score-grid">'+cards+'</div></section>';
  }
  function orderOf(book){
    const obj=new Map(book.schools.map(s=>[s.id,s]));return book.prefs.order.map(id=>obj.get(id)).filter(Boolean);
  }
  function rank(book){
    const {result,manual,list}=DirectoryUI.groups(book);
    const shown=(manual?list.filter(g=>Number.isFinite(g.position)):list).slice(0,3);
    const theme=SchoolStages.forBook(book),rows=shown.map(g=>DirectoryUI.groupCard(g,book,theme)).join('');
    const controls=action('brew-open','调配咖啡',{cls:'brew-entry',icon:'cup',size:15});
    const basis=manual?'手动顺位':result.projected.length?'按共同指标暂排':'按综合分排序';
    return '<section class="panel priority-panel">'+header('flag','志望顺位',controls)+'<div class="rank-mode"><span>'+basis+' · 前三所学校</span>'+action('school-new','选大学',{cls:'text-btn',icon:'search',size:14})+'</div>'+
      (rows?'<div class="rank-list grouped-ranks">'+rows+'</div>':emptyPanel('去大学名录挑个想读的专业，回来看看它排在哪儿。',action('school-new','查找大学与专业')))+
      (list.length>3?'<a class="rank-more" href="#schools">查看全部 '+list.length+' 所志望校</a>':'')+
      (manual&&book.schools.length?action('rank-edit','手动排序',{cls:'text-btn rank-more',icon:'menu',size:13}):'')+'</section>';
  }
  const sharedStatus=state=>'<span class="result-tag '+state+'">'+icon(state==='met'?'check':state==='below'?'flag':'clock',13)+esc(R.stateText[state])+'</span>';
  function oneLine(report){
    if(report.summary)return report.summary;
    const {key,rows,exam}=report;
    if(!exam)return '尚未录入对应考试';
    const issue=rows.find(r=>r.state===report.state);
    const score=report.pass?rows.find(r=>r.expected.startsWith('至少 ')):issue;
    if(score?.expected.startsWith('至少 ')){
      const current=parseFloat(score.actual),min=parseFloat(score.expected.slice(3));
      if(Number.isFinite(current)&&Number.isFinite(min)){
        const label=key==='TOEFL'?(score.actual.includes('MyBest')?'MyBest':score.actual.includes('报告对照分')?'报告对照分':'单次'):score.label.replace(/分数$/,'').replace(/^N1 /,'');
        const scale=key==='TOEFL'?(score.expected.match(/（.*?）/)||[''])[0]:'';
        const gap=current<min?' · 还差 '+Number((min-current).toFixed(4))+' 分':'';
        return label+' '+current+' · 要求 '+min+scale+gap;
      }
    }
    if(!report.pass&&issue)return issue.label+' · '+issue.actual+' / '+issue.expected;
    if(key==='N1')return 'N1 合格 · '+(R.has(exam.score)?exam.score+' 分':'已登记');
    if(key==='EJU')return examStamp(exam)+' · '+exam.subjects.join('、');
    return rows.at(-1)?.actual||examStamp(exam);
  }
  function particulars(s,report){
    return '<div class="rule-detail"><div class="evidence-source"><b>'+esc(report.label||R.nameFor(report.key,s))+'</b> · '+(report.exam?esc((report.selected?'已选考次 ':'匹配考次 ')+examStamp(report.exam)):'尚无考次')+'</div>'+
      report.rows.map(r=>'<div class="rule-line"><span>'+esc(r.label)+'</span><span><small>要求</small> '+esc(r.expected)+'<br><small>当前</small> '+esc(r.actual)+'</span>'+sharedStatus(r.state)+'</div>').join('')+
      (report.selected&&!report.pass&&report.matches.length?'<p class="hint">另有 '+report.matches.length+' 次成绩符合要求，可在志望档案里改选。</p>':'')+'</div>';
  }
  function wish(book){
    const s=book.schools.find(r=>r.id===book.prefs.wish),btn=action('wish-choose',s?'切换心愿':'选择心愿',{cls:'text-btn',icon:'star'});
    if(!s)return '<section class="panel wish-panel" id="wish-panel">'+header('star','心愿校对照',btn)+emptyPanel('想先为哪所学校做准备？选好心愿校，就能逐项对照成绩。',book.schools.length?btn:action('school-new','添加志望'))+'</section>';
    const groups=R.groups(s,book.exams),count=groups.filter(g=>g.state==='met').length;
    const rows=groups.map(g=>{
      const english=g.routeIds?.length;
      const view=english?EnglishView.routeView(book,s,g):null;
      const hint=view?view.hint:g.summary||g.reports.map(oneLine).join(' / ');
      const proof=view?(view.chosen.proofNotes||[]).map(note=>'<p class="dir-note">'+esc(note)+'</p>').join('')+DirectorySchedule.evidence(g.evidence):'';
      const entry=view?'<div class="detail-actions">'+view.control+'<button type="button" class="soft" data-action="score-english" data-id="'+esc(s.id)+'" data-route="'+esc(g.routeIds[0])+'" data-option="'+esc(view.chosen.optionId||'')+'">录入英语证明</button>'+action('school-view','查看校方要项',{id:s.id,cls:'text-btn'})+'</div>':'';
      const shown=view?[view.chosen]:g.reports;
      return '<details class="wish-rule"'+(view?' data-english-group="'+esc(g.routeIds[0])+'"':'')+'><summary><span class="rule-symbol">'+icon(groupIcon(g.reports[0].key),16)+'</span><span class="rule-overview"><b>'+esc(g.title)+'</b><small>'+esc(hint)+'</small></span>'+sharedStatus(g.state)+icon('chevron',13)+'</summary>'+entry+shown.map(r=>particulars(s,r)).join('')+proof+'</details>';
    }).join('');
    const perRoute=s.directory?.routes.length>1&&groups.some(g=>{const ids=g.scopeRoutes||g.routeIds;return ids&&ids.length<s.directory.routes.length;});
    const scope=perRoute?'<p class="panel-sub">你关注了几条招生路线。展开准备报考的那一轮，就能逐项核对。</p>':'';
    const skin=SchoolStages.forBook(book).school(s);
    return '<section class="panel wish-panel '+skin.className+'" id="wish-panel">'+skin.art+header('star','心愿校对照',btn)+'<div class="wish-ident"><div><button class="wish-school" data-action="school-view" data-id="'+esc(s.id)+'">'+esc(s.name)+'</button><small>'+esc(s.faculty)+' · '+esc(s.year)+' 年度</small></div>'+skin.badges+(groups.length?'<span class="wish-total"><b>'+count+'</b> / '+groups.length+' 项已满足</span>':'')+'</div>'+scope+(rows?'<div class="wish-list">'+rows+'</div>':(s.directory&&!s.customRequirements?emptyPanel(UniversityDirectory.reviewStatus(UniversityDirectory.forProgram(s),book.entryYear).label+'。本届已核实的标化要求会列在这里。',action('school-view','查看专业资料',{id:s.id})):emptyPanel('这页还缺标化要求。可以对着当年的募集要项补上。',action('school-edit','填写要求',{id:s.id}))))+'</section>';
  }
  return {header,scores,rank,wish,scoreDisplay,orderOf,examStamp,groupIcon};
})();
