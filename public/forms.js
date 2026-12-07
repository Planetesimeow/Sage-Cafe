'use strict';
window.Sheets = (() => {
  const K=Kazami,D=Desk,U=KazamiUI,{esc,icon,badge,options,action,titleOf,schoolStamp}=U;
  const S={};let pendingDelete=null;
  const form=()=>document.querySelector('#sheet form');
  const find=(col,key)=>D.book[col].find(r=>r.id===key);
  const input=(name,value='',type='text',attrs='')=>'<input type="'+type+'" name="'+name+'" value="'+esc(value)+'" '+attrs+'>';
  const area=(name,value='',attrs='')=>'<textarea name="'+name+'" '+attrs+'>'+esc(value)+'</textarea>';
  const select=(name,items,value,empty)=>'<select name="'+name+'">'+options(items,value,empty)+'</select>';
  const field=(label,control,hint='')=>'<label class="field"><span>'+esc(label)+'</span>'+control+(hint?'<small>'+esc(hint)+'</small>':'')+'</label>';
  const cb=(name,label,on=false,value='yes')=>'<label class="checkbox"><input type="checkbox" name="'+name+'" value="'+esc(value)+'" '+(on?'checked':'')+'>'+esc(label)+'</label>';
  const group=(title,body)=>'<section class="subform"><h3>'+esc(title)+'</h3>'+body+'</section>';
  const grid=(a,b)=>'<div class="form-grid">'+a+b+'</div>';
  const row=(a,b)=>'<div class="data-row"><span>'+esc(a)+'</span><strong>'+esc(b)+'</strong></div>';
  const block=(a,b)=>'<section class="detail-block"><h3>'+esc(a)+'</h3>'+b+'</section>';
  const subjects=(name,values)=>'<div class="checkset">'+K.subjects.map(x=>cb(name,x,values.includes(x),x)).join('')+'</div>';
  const bk=(title,content)=>D.modal(title,'<div class="detail">'+content+'</div>');
  const actions=(...buttons)=>'<div class="detail-actions">'+buttons.join('')+'</div>';
  const lookupSchools=()=>D.book.schools.map(s=>[s.id,s.name+' · '+s.faculty]);
  function openForm(title,body,onSave,opt={}){
    const del=opt.remove?action('remove-'+opt.remove[0],'删除',{cls:'danger',id:opt.remove[1]}):'';
    D.modal(title,'<form class="form">'+body+'<p class="errorline" role="alert" hidden></p><div class="form-actions">'+del+action('close','取消',{cls:'button'})+'<button type="submit" class="primary">'+esc(opt.submit||'保存')+'</button></div></form>');
    form().addEventListener('submit',event=>{event.preventDefault();try{onSave(new FormData(event.currentTarget),event.currentTarget);}catch(error){const line=form()?.querySelector('.errorline');if(line){line.hidden=false;line.textContent=error.message;line.scrollIntoView({block:'nearest'});}else D.toast(error.message);}});
  }
  function saved(col,rec,msg,view=''){
    K.save(col,rec);D.render();if(view)S[view](rec.id);else D.close();D.toast(K.issue||msg);
  }
  function togglePart(box,on){box.hidden=!on;box.querySelectorAll('input,select,textarea').forEach(el=>el.disabled=!on);}
  function text(fd,n){return String(fd.get(n)||'').trim();}
  function taskForm(key='',kind='todo',schoolId='',defaults={}){
    const old=key?find('tasks',key):null;
    const t=old||K.task({kind,schoolId,due:K.today(),...defaults});
    const types=[['todo','手续'],['practice','练习'],['wait','等待反馈']];
    const topics=['EJU','托福','雅思','JLPT N1','学校面试','校内笔试','小论文','其他练习'];
    const body=field('名称',input('title',t.title,'text','required maxlength="120" autofocus placeholder="例如，核对成绩单的寄送地址"'))+
      grid(field('记录类型',select('kind',types,t.kind)),field('安排日期（日本时间）',input('due',t.due,'date')))+
      field('关联志望',select('schoolId',lookupSchools(),t.schoolId,'通用 · 不关联志望'))+
      '<div id="practice-topic">'+field('练习主题',select('topic',topics,t.topic||'EJU'))+'</div>'+
      field('内容与材料',area('notes',t.notes,'maxlength="3000" placeholder="把题目、材料清单，或面试想用的那段理由书夹在这里。"' ))+
      (old?.done&&t.kind==='practice'?field('练习复盘',area('feedback',t.feedback,'maxlength="2000"'))+field('下次改进',input('next',t.next,'text','maxlength="200"')):'');
    openForm(old?'编辑记录':kind==='practice'?'安排练习':'新增待办',body,fd=>{
      const title=text(fd,'title');if(!title)throw Error('请给这张便笺起个名字。');
      const k=text(fd,'kind');saved('tasks',{...t,title,kind:k,due:text(fd,'due'),schoolId:text(fd,'schoolId'),topic:k==='practice'?text(fd,'topic'):'',notes:text(fd,'notes'),feedback:fd.has('feedback')?text(fd,'feedback'):t.feedback,next:fd.has('next')?text(fd,'next'):t.next},'便笺已保存');
    },{remove:old?['tasks',key]:null});
    const f=form(),update=()=>togglePart(f.querySelector('#practice-topic'),f.elements.kind.value==='practice');f.elements.kind.onchange=update;update();
  }
  S['task-new']=()=>taskForm();S['practice-new']=()=>taskForm('','practice');S['task-edit']=k=>taskForm(k);
  S['task-view']=key=>{
    const t=find('tasks',key);if(!t)return;
    const sc=find('schools',t.schoolId);
    bk(t.title,'<div>'+badge(U.kindLabel[t.kind],t.kind==='practice'?'blue':t.kind==='wait'?'copper':'green')+' '+badge(t.done?'已完成':'未完成')+'</div>'+
      block('便笺',row('安排日期',t.due?K.dateLabel(t.due,true)+' · JST':'待定')+row('关联志望',sc?sc.name+' · '+sc.faculty:'通用')+(t.topic?row('主题',t.topic):''))+
      (t.notes?block('内容与材料','<p class="copy">'+esc(t.notes)+'</p>'):'')+
      (t.done&&t.kind==='practice'?block('练习复盘','<p class="copy">'+esc(t.feedback||'这次练习已完成。')+'</p>'+(t.next?row('下次改进',t.next):'')):'')+
      actions(action('toggle-task',t.done?'重新打开':t.kind==='practice'?'完成并写复盘':'标为完成',{id:key,cls:'primary',icon:'check'}),action('task-edit','编辑',{id:key,icon:'pen'}),sc?action('school-view','打开志望',{id:sc.id,icon:'campus'}):''));
  };
  S['practice-finish']=key=>{
    const t=find('tasks',key);if(!t)return;
    openForm('完成这次练习','<p class="dialog-note">'+esc(t.title)+'</p>'+field('哪一句卡住了，或哪道题做对了？',area('feedback',t.feedback,'maxlength="2000" autofocus placeholder="可以留空，直接记为完成"'))+
      field('下次想怎么练？',input('next',t.next,'text','maxlength="200" placeholder="例如，再录一次开头，把读过的那本书讲具体"'))+
      field('安排下次练习（可选）',input('again','','date'),'选好下一次的日期，栞会在书桌上放一张新便笺。'),fd=>{
        const next=text(fd,'next'),again=text(fd,'again'),feedback=text(fd,'feedback');
        K.change(b=>{const current=b.tasks.find(x=>x.id===key);if(!current)throw Error('这条练习已移除。');if(current.done)throw Error('这条练习已经记录过。');
          const stamp=new Date().toISOString();Object.assign(current,{done:true,finished:stamp,updated:stamp,feedback,next});
          if(again)b.tasks.push(K.task({title:next||current.title,kind:'practice',topic:current.topic,due:again,schoolId:current.schoolId,notes:current.notes,updated:stamp}));
        });D.close();D.render();D.toast(again?'复盘已收好，下次练习已安排':'练习已收入练习本');
      },{submit:'保存复盘'});
  };
  function extraRow(rule={}){
    return '<div class="extra-rule-row">'+field('考试名称',input('extraName',rule.name||'','text','maxlength="50" placeholder="例如 IELTS Academic"'))+
      grid(field('满分',input('extraMax',rule.max||'','number','min="0.01" max="1000000" step="any"')),field('最低总分（可选）',input('extraMin',rule.min||'','number','min="0" step="any"')))+
      '<button type="button" class="text-btn" data-remove-extra>移除这条要求</button></div>';
  }
  function extractExtras(fd){
    const names=fd.getAll('extraName'),maxes=fd.getAll('extraMax'),mins=fd.getAll('extraMin'),out=[],seen=new Set();
    names.forEach((n,i)=>{
      const name=n.trim(),max=maxes[i],min=mins[i];if(!name&&!max&&!min)return;
      if(!name||!max||Number(max)<=0||min!==''&&Number(min)>Number(max))throw Error('其他标化需要名称及满分，最低分不能高于满分。');
      const key=ScoreRules.extraKey(name);
      if(seen.has(key))throw Error('同一考试名称只需填写一次。');seen.add(key);out.push({name,max,min});
    });return out;
  }
  function dateRange(start,end,from,to){
    return grid(field('认可考试起日（可选）',input(start,from,'date')),field('认可考试末日（可选）',input(end,to,'date')));
  }
  function schoolForm(key='',fromBrew=false){
    const old=key?find('schools',key):null, s=old||K.school({year:String(K.entryYear),route:'外国人留学生入试'});
    const ejuBody=cb('allSessions','要项未限制 EJU 考次',s.allSessions)+'<div id="eju-sessions-rule">'+field('采用的 EJU 考次',input('sessions',s.sessions.join('，'),'text','placeholder="2026-06，2026-11"'),'多个考次用逗号分开。尚待核对时留空。')+'</div>'+
      cb('anySubjects','要项未限定报考科目',s.anySubjects)+'<div id="eju-subjects-rule"><div class="field"><span>必须具备的科目</span>'+subjects('subjects',s.subjects)+'</div>'+
      '<details><summary>可选科目组合</summary><div class="subform"><div class="field"><span>从以下科目中任选</span>'+subjects('electives',s.electives)+'</div>'+field('至少选择几科',select('electiveCount',['1','2','3'],String(s.electiveCount)))+'</div></details></div>'+
      grid(field('出题语言（日本语科目除外）',select('lang',['不限','日语','英语'],s.lang)),field('出愿所需凭据',select('proof',['正式成绩','准考证可出愿'],s.proof)))+
      field('日本语门槛（不含记述，可选）',input('jpMin',s.jpMin,'number','min="0" max="400" step="1"'))+
      '<details><summary>其他分项与指定科目合计</summary><div class="subform"><div class="form-grid">'+Object.entries(ScoreRules.ejuLimits).filter(([k])=>k!=='日本语').map(([k,max])=>field(k+'最低分',input('min:'+k,s.ejuMins[k]||'','number','min="0" max="'+max+'" step="1"'))).join('')+'</div>'+
      field('指定科目合计最低分',input('sumMin',s.sumMin,'number','min="0" max="850" step="1"'))+
      '<div class="field"><span>计入合计的项目</span><div class="checkset">'+Object.keys(ScoreRules.ejuLimits).map(k=>cb('sumParts',k,s.sumParts.includes(k),k)).join('')+'</div></div></div></details>';
    const english=grid(field('门槛计分制',select('scale',['1–6','0–120'],s.scale)),field('要项所列最低分（可选）',input('min',s.min,'number','min="0" step="0.5"')))+
      '<div class="checkset">'+cb('mybest','接受 MyBest',s.mybest)+cb('home','接受家庭版',s.home)+'</div>'+
      grid(field('提交方式',select('delivery',['上传成绩单','机构送分','机构送分并上传'],s.delivery)),field('提交进度',select('sent',K.deliveryStates,s.sent)))+dateRange('ibtFrom','ibtTo',s.ibtFrom,s.ibtTo);
    const n1Body=field('校方要求的 N1 最低总分（可选）',input('n1Min',s.n1Min,'number','min="0" max="180" step="1"'),'只要求 N1 合格时，留空即可。')+dateRange('n1From','n1To',s.n1From,s.n1To);
    const catalog=s.directory?cb('customRequirements','自行维护标化要求（默认沿用所选路线）',s.customRequirements):field('大学类型',select('sector',Object.entries(UniversityDirectory.typeLabels),s.sector,'待核对'));
    const uniNames='<datalist id="brew-university-names">'+SageUniversityIndex.map(r=>'<option value="'+esc(r.university)+'"></option>').join('')+'</datalist>';
    const fields=catalog+uniNames+grid(field('大学',input('name',s.name,'text','required maxlength="80" autofocus list="brew-university-names" placeholder="大学名称"')),field('学部 / 学科',input('faculty',s.faculty,'text','required maxlength="100" placeholder="学部或学科名称"')))+
      grid(field('入学年度',input('year',s.year,'number',s.directory?'readonly':'min="2000" max="2100" required')),field('选拔方式',input('route',s.route,'text','required maxlength="100"')))+
      grid(field('正式进度',select('stage',K.stages,s.stage)),field('标记颜色',select('color',[['green','草木绿'],['blue','风青蓝'],['copper','陶土棕'],['violet','藤花紫']],s.color)))+
      cb('star','重点志望',s.star)+
      group('募集要项',field('官方链接',input('source',s.source,'url','placeholder="https://…"'))+field('页码或段落',input('page',s.page,'text','maxlength="200" placeholder="例如，第 7 页 · 出愿资格"')))+
      group('考试要求',cb('eju','使用 EJU',s.eju)+'<div class="subform" id="eju-rule">'+ejuBody+'</div>'+cb('toefl','使用 TOEFL iBT',s.toefl)+'<div class="subform" id="ibt-rule">'+english+'</div>'+cb('n1','使用 JLPT N1',s.n1)+'<div class="subform" id="n1-rule">'+n1Body+'</div><div id="jp-or">'+cb('jpAlternative','要项允许 EJU 或 N1 整项择一',s.jpAlternative)+'</div>'+
        '<details '+(s.extras.length?'open':'')+'><summary>其他标化要求</summary><div id="extra-rules">'+s.extras.map(extraRow).join('')+'</div><button type="button" class="text-btn" id="add-extra-rule">添加一项考试要求</button></details>')+
      group('最近的手续截止',grid(field('截止日期（日本时间）',input('deadline',s.deadline,'date')),field('截止时间（可选）',input('deadlineTime',s.deadlineTime,'time')))+field('截止类型',select('deadlineKind',['网申截止','材料必着','当日邮戳有效','缴费截止','入学手续截止'],s.deadlineKind))+
        '<div id="post-rule" class="subform">'+field('自行预留的邮程天数',input('lead',s.lead||'','number','min="0" max="60" step="1"'),'按自然日倒推建议寄出日，与学校规定的到达日分别显示。')+cb('mailed','材料已寄出',s.mailed)+'</div>')+
      field('已提交的志望理由书',area('statement',s.statement,'maxlength="6000" placeholder="把交给学校的那一版贴在这里，下回练面试时就能翻到。"'));
    openForm(old?'编辑志望':'添加志望',fields,fd=>{
      const name=text(fd,'name'),faculty=text(fd,'faculty'),route=text(fd,'route');if(!name||!faculty||!route)throw Error('请填写大学、学部和选拔方式。');
      const sessions=[...new Set(text(fd,'sessions').split(/[，,、;；\s]+/).filter(Boolean))];if(sessions.some(x=>!K.sessionOK(x)))throw Error('EJU 考次请使用 YYYY-06 或 YYYY-11。');
      const url=text(fd,'source');if(url&&!K.usableURL(url))throw Error('募集要项链接应使用 https 或 http。');
      const fixed=fd.getAll('subjects'),choices=fd.getAll('electives'),count=Number(text(fd,'electiveCount')||1);
      if(choices.some(u=>fixed.includes(u)))throw Error('请将同一科目放入必选或自选中的一组。');if(choices.length&&choices.length<count)throw Error('自选科目数少于要求的数量。');
      const min=text(fd,'min'),scale=text(fd,'scale');if(min&&!validScore(min,scale))throw Error('请按所选计分制填写托福门槛。');
      const ejuMins=Object.fromEntries([...fd.entries()].filter(([k,v])=>k.startsWith('min:')&&v!=='').map(([k,v])=>[k.slice(4),v]));
      const sumParts=fd.getAll('sumParts'),sumMin=text(fd,'sumMin');
      if(sumMin&&(!sumParts.length||Number(sumMin)>sumParts.reduce((n,k)=>n+ScoreRules.ejuLimits[k],0)))throw Error('请核对合计项目和可达到的最高分。');
      if(sumMin&&((sumParts.includes('数学 1')&&sumParts.includes('数学 2'))||(sumParts.includes('综合科目')&&sumParts.includes('理科合计'))))throw Error('合计项目必须能在同一考次取得。');
      for(const [from,to]of [['ibtFrom','ibtTo'],['n1From','n1To']])if(text(fd,from)&&text(fd,to)&&text(fd,from)>text(fd,to))throw Error('认可考试日期的末日须在起日之后或同日。');
      const next={...s,ejuMins,sumMin,sumParts,n1:fd.has('n1'),n1Min:text(fd,'n1Min'),n1From:text(fd,'n1From'),n1To:text(fd,'n1To'),ibtFrom:text(fd,'ibtFrom'),ibtTo:text(fd,'ibtTo'),
        jpAlternative:fd.has('eju')&&fd.has('n1')&&fd.has('jpAlternative'),extras:extractExtras(fd),name,faculty,year:text(fd,'year'),route,stage:text(fd,'stage'),color:text(fd,'color'),star:fd.has('star'),
        source:url,page:text(fd,'page'),eju:fd.has('eju'),allSessions:fd.has('allSessions'),anySubjects:fd.has('anySubjects'),sessions,subjects:fixed,electives:choices,electiveCount:count,jpMin:text(fd,'jpMin'),lang:text(fd,'lang'),proof:text(fd,'proof'),
        toefl:fd.has('toefl'),scale,min,home:fd.has('home'),mybest:fd.has('mybest'),delivery:text(fd,'delivery'),sent:text(fd,'sent'),deadline:text(fd,'deadline'),
        deadlineTime:text(fd,'deadlineTime'),deadlineKind:text(fd,'deadlineKind'),lead:Number(text(fd,'lead')||0),mailed:fd.has('mailed'),statement:text(fd,'statement')};
      next.customRequirements=fd.has('customRequirements');next.sector=s.directory?s.sector:text(fd,'sector');
      if(old)next.brew=BrewRules.sameIdentity(old,next);
      if(!next.toefl)next.toeflId='';if(!next.eju)next.ejuId='';if(!next.n1)next.n1Id='';
      if(fromBrew){K.save('schools',next);D.render();BrewCounter.counter(true);D.toast('志望已加入调配');}
      else saved('schools',next,'志望已保存','school-view');
    },{remove:old?['schools',key]:null});
    const currentForm=form();
    if(s.directory)for(const fieldName of ['name','faculty','year','route'])currentForm.elements[fieldName].readOnly=true;
    if(fromBrew)currentForm.querySelector('[data-action="close"]').dataset.action='brew-return';
    const f=form(),update=()=>{togglePart(f.querySelector('#eju-rule'),f.elements.eju.checked);togglePart(f.querySelector('#eju-sessions-rule'),f.elements.eju.checked&&!f.elements.allSessions.checked);togglePart(f.querySelector('#eju-subjects-rule'),f.elements.eju.checked&&!f.elements.anySubjects.checked);togglePart(f.querySelector('#ibt-rule'),f.elements.toefl.checked);togglePart(f.querySelector('#n1-rule'),f.elements.n1.checked);togglePart(f.querySelector('#jp-or'),f.elements.n1.checked&&f.elements.eju.checked);togglePart(f.querySelector('#post-rule'),f.elements.deadlineKind.value==='材料必着');};
    f.querySelector('#add-extra-rule').onclick=()=>{f.querySelector('#extra-rules').insertAdjacentHTML('beforeend',extraRow());f.querySelector('#extra-rules .extra-rule-row:last-child input').focus();};
    f.querySelector('#extra-rules').onclick=event=>{const b=event.target.closest('[data-remove-extra]');if(b)b.closest('.extra-rule-row').remove();};
    f.elements.eju.onchange=update;f.elements.allSessions.onchange=update;f.elements.anySubjects.onchange=update;f.elements.n1.onchange=update;f.elements.toefl.onchange=update;f.elements.deadlineKind.onchange=update;update();
  }
  S['dir-manual']=()=>schoolForm();S['school-edit']=key=>schoolForm(key);
  S['school-view']=key=>{
    const s=find('schools',key);if(!s)return;
    const matching=ScoreRules.keys(s).map(key=>{
      const a=K.assess(s,key,D.book.exams),label=ScoreRules.nameFor(key,s);
      const supported=!!ScoreRules.binding[key];
      return block(label+' 要求',a.rows.map(r=>row(r.label,r.expected)).join('')+row('考次匹配',a.label)+(a.selected?row('已选记录',titleOf(a.selected)):'')+
        (key==='TOEFL'?row('送分 / 提交',s.sent):'')+(supported?action('choose-'+key.toLowerCase(),'选择考次'+(key==='TOEFL'?'与送分进度':''),{id:s.id,icon:'notes'}):''));
    }).join('')+AdmissionEnglish.groups(s,D.book.exams).map(g=>block(g.title,row('英语证明',g.summary)+row('考次匹配',ScoreRules.stateText[g.state]))).join('');
    const ended=['入学手续完成','结束申请'].includes(s.stage);
    const schedule=(s.deadline?row(s.deadlineKind,K.dateLabel(s.deadline,true)+(s.deadlineTime?' '+s.deadlineTime:'')+' JST'):'<p class="hint">还没有手动登记的手续截止日。</p>')+
      (s.deadline&&s.deadlineKind==='材料必着'&&s.lead?row('建议寄出日',K.dateLabel(K.shift(s.deadline,-s.lead))+(s.mailed?' · 已寄出':' · 自行预留 '+s.lead+' 天')):'')+
      (s.interview?row('面试安排',K.dateLabel(s.interview)+' '+(s.time||'时间待定')+' JST · '+s.interviewState):'')+
      actions(action('school-interview',s.interview?'编辑面试安排':'登记学校面试',{id:key,icon:'mic'}),action('school-task','新增手续',{id:key,icon:'plus'}));
    bk(s.name+' · '+s.faculty,'<div class="card-top">'+schoolStamp(s)+'<div><b>'+esc(s.year)+' 年度</b><small>'+esc(s.route)+'</small></div>'+badge(s.stage,s.color)+action('school-stage','更新进度',{id:key,cls:'text-btn'})+'</div>'+
      DirectoryUI.profile(s)+actions(action('school-edit','编辑志望',{id:key,cls:'primary',icon:'pen'}),action('school-star',s.star?'取消重点':'设为重点',{id:key,icon:'star'}),action('wish-set',D.book.prefs.wish===s.id?'收起心愿标记':'设为心愿校',{id:key,icon:'sprig'}),action('school-brew','调配资料',{id:key,icon:'cup'}),action(UniversityDirectory.directoryMode(D.book)?'brew-open':'rank-edit','调整志望顺位',{icon:'menu'}))+
      (s.source?'<p class="hint"><a href="'+U.safeHref(s.source)+'" target="_blank" rel="noopener noreferrer">查看官方募集要项</a> '+esc(s.page)+'</p>':s.directory?'':'<p class="hint">在「编辑志望」里可以夹上当年度募集要项的链接和页码。</p>')+
      (matching||(s.directory?'':'<p class="hint">尚未登记考试要求。</p>'))+block(s.directory?'手动补充的手续与面试':'日程与手续',schedule)+
      block('面试准备',(s.statement?'<p class="copy">'+esc(s.statement)+'</p>':'<p class="hint">把交给学校的那版理由书夹进志望资料，下次面试练习就能照着读。</p>')+actions(action('school-practice','安排一次面试练习',{id:key,icon:'pen'})))+
      (ended?'<p class="hint">本志望已经归档，可在编辑中调整进度。</p>':''));
  };
  S['school-stage']=key=>{
    const s=find('schools',key),mode=K.bookKey;if(!s)return;
    openForm('这个专业走到哪一步了？','<p class="dialog-note">'+esc(s.name+' · '+s.faculty)+'</p>'+
      field('出愿进度',select('stage',K.stages,s.stage),'收到面试通知或合格通知时，就来这里记一笔。'),fd=>{
      const stage=text(fd,'stage');if(K.bookKey!==mode||!K.stages.includes(stage))return;
      K.change(book=>{const target=book.schools.find(r=>r.id===key);if(target){target.stage=stage;target.updated=new Date().toISOString();}});
      D.render();if(find('schools',key))S['school-view'](key);else D.close();
      D.toast(stage==='合格'?'恭喜！栞替你盖好了金桂章。':'记好了，这张志望卡已经换上新的记号。');
    },{submit:'记下这一步'});
  };
  S['school-star']=key=>{const s=find('schools',key);if(s)saved('schools',{...s,star:!s.star},s.star?'重点标记已收起':'已加入重点志望','school-view');};
  S['school-task']=key=>taskForm('','todo',key);
  S['school-practice']=key=>{const s=find('schools',key);if(s)taskForm('','practice',key,{topic:'学校面试',title:'练习 '+s.name+' 的志望理由',notes:s.statement?'本次练习引用的理由书\n'+s.statement:'用日语说说，是什么让你想读这个学部？'});};
  S['school-interview']=key=>{
    const s=find('schools',key);if(!s)return;
    openForm('登记学校面试', '<p class="dialog-note">'+esc(s.name+' · '+s.faculty)+'</p>'+grid(field('日期（日本时间）',input('day',s.interview,'date')),field('开始时间（可选）',input('time',s.time,'time')))+field('安排状态',select('status',K.interviewStates,s.interviewState),'学校预告的面试可以先圈在日历上，收到资格通知后再改状态。日期留空会清除这项安排。'),fd=>{
      saved('schools',{...s,interview:text(fd,'day'),time:text(fd,'time'),interviewState:text(fd,'status')},'面试安排已保存','school-view');
    });
  };
  function choose(key,type){
    const s=find('schools',key);if(!s)return;
    const a=K.assess(s,type,D.book.exams),items=D.book.exams.filter(e=>e.type===type).map(e=>{
      const assessment=K.assess({...s,ejuId:'',toeflId:'',n1Id:''},type,[e]);
      return [e.id,titleOf(e)+' · '+(assessment.pass?'可用':assessment.label)];
    });
    const old=s[ScoreRules.binding[type]];
    openForm(type+' · 选用考次','<p class="dialog-note">'+esc(s.name+' · '+s.faculty)+'</p>'+field('本志望使用的考试记录',select('choice',items,old,'暂未选定'),'可以先保存计划考次，卡面会继续显示尚缺的条件。')+
      (type==='TOEFL'?field(s.delivery+'进度',select('sent',K.deliveryStates,s.sent),'按实际办理情况记录。已有成绩时仍可保留“待办理”。'):'')+
      (a.matches.length?'':'<p class="hint">可在「考试与练习」录入新的考次。</p>'),fd=>{
        const next={...s};next[ScoreRules.binding[type]]=text(fd,'choice');if(type==='TOEFL')next.sent=text(fd,'sent');
        saved('schools',next,'选用记录已保存','school-view');
      });
    if(type==='TOEFL')form().elements.choice.addEventListener('change',()=>{form().elements.sent.value=form().elements.choice.value===old?s.sent:'待办理';});
  }
  S['choose-eju']=k=>choose(k,'EJU');S['choose-toefl']=k=>choose(k,'TOEFL');S['choose-n1']=k=>choose(k,'N1');
  function validScore(v,scale) {const n=Number(v);return v!=='' && Number.isFinite(n) && (scale==='1–6'?n>=1&&n<=6&&Number.isInteger(n*2):n>=0&&n<=120&&Number.isInteger(n));}
  function examForm(key='',initial='EJU',phaseAtOpen='计划报考',preset={}) {
    const old=key?find('exams',key):null,e=K.exam(old?{...old,...preset}:{type:initial,date:'',phase:phaseAtOpen,...preset});
    const y=Number(K.today().slice(0,4));const sessions=[...new Set([e.session,...[y-2,y-1,y,y+1,y+2].flatMap(year=>[year+'-06',year+'-11'])])].filter(Boolean).sort().map(x=>[x,K.sessionName(x)]);
    const scoreFields=[['日本语',400],['记述',50],['综合科目',200],['数学 1',200],['数学 2',200],['理科合计',200]].map(([k,max])=>'<div data-score="'+k+'">'+field(k+'（0–'+max+'）',input('s:'+k,e.scores[k]||'','number','min="0" max="'+max+'" step="1"'))+'</div>').join('');
    const eju=field('EJU 考次',input('session',e.session,'text','list="eju-sessions" placeholder="YYYY-06 或 YYYY-11"')+'<datalist id="eju-sessions">'+options(sessions,e.session)+'</datalist>')+'<div class="field"><span>本次报考的科目</span>'+subjects('subjects',e.subjects)+'</div>'+
      field('非日本语科目的出题语言',select('lang',['日语','英语'],e.lang))+cb('ticket','已取得本次准考证',e.ticket)+
      '<div id="eju-scores" class="subform"><h3>成绩单分项</h3><div class="form-grid">'+scoreFields+'<div data-score="日本语">'+
      field('日语读解分项（可选，0–200）',input('ejuReading',e.type==='EJU'?e.readingScore:'','number','min="0" max="200" step="1"'),'填好考试日期和读解分数，小黑板就可以按这次成绩挑题。')+'</div></div></div>';
    const english=grid(field('考试形式',select('format',['考场版','家庭版'],e.format,e.format?'':'请选择考试形式')),field('成绩单计分制',select('scale',['1–6','0–120'],e.scale,e.scale?'':'请选择成绩单分制'))) +
      '<div id="ibt-scores" class="form-grid">'+field('正式单次总分',input('score',e.score,'number','min="0" step="0.5"'))+
      field('当次阅读分项（可选）',input('ibtReading',e.type==='TOEFL'?e.readingScore:'','number','step="0.5"'),'照所选分制填写，小黑板可以按这个分数挑题。')+
      field('报告中的 MyBest（可选）',input('best',e.best,'number','min="0" step="0.5"'))+field('报告列出的另一计分制总分（可选）',input('alternate',e.alternate,'number','min="0" step="0.5"'),'照成绩单填写，可用于采用另一分制的志望。')+'</div>';
    const n1=field('成绩单记载的合否',select('result',['待核对','合格','不合格'],e.result))+
      field('N1 总分（0–180）',input('n1score',e.type==='N1'?e.score:'','number','min="0" max="180" step="1"'))+
      '<details '+(Object.keys(e.parts).length?'open':'')+'><summary>三个分项成绩（可选）</summary><div class="form-grid">'+ScoreRules.sections.map(k=>field(k+'（0–60）',input('n1:'+k,e.parts[k]||'','number','min="0" max="60" step="1"'))).join('')+'</div></details>';
    const other=field('考试名称',input('examName',e.examName,'text','maxlength="50" placeholder="例如 IELTS Academic"'))+
      field('成绩单满分',input('maxScore',e.maxScore,'number','min="0.01" max="1000000" step="any"'))+
      '<div id="other-score">'+field('正式总分',input('otherScore',e.type==='其他'?e.score:'','number','min="0" step="any"'))+'</div>';
    const body=grid(field('考试类型',old||e.officialId?input('type',e.type,'text','readonly'):select('type',K.types,e.type)),field('考试进度',select('phase',K.phases,e.phase)))+
      field(e.examRegion==='cn'?'考试日期（北京时间）':'考试日期（日本时间）',input('date',e.date,'date',preset.officialId?'readonly':''),e.officialId?ExamRegistration.place(e.officialId):'')+'<section id="eju-form" class="subform">'+eju+'</section><section id="ibt-form" class="subform">'+english+'</section><section id="n1-form" class="subform">'+n1+'</section><section id="other-form" class="subform">'+other+'</section>'+field('备注',area('notes',e.notes,'maxlength="3000"'));
    openForm(old?'编辑考次':phaseAtOpen==='已出分'?'录入成绩':'录入考试',body,fd=>{
      const type=text(fd,'type'),phase=text(fd,'phase'),date=text(fd,'date'),session=text(fd,'session'),subs=fd.getAll('subjects'),scale=text(fd,'scale');
      const scores={},parts={};let score='',readingScore='',best='',alternate='',result='待核对',examName='',maxScore='';
      if(type==='EJU') {
        if(!K.sessionOK(session))throw Error('请填写 EJU 考次，例如 2026-06 或 2026-11。');if(date&&!date.startsWith(session))throw Error('EJU 日期应属于所选考次月份。');
        const science=subs.filter(x=>['物理','化学','生物'].includes(x));
        if(subs.includes('数学 1')&&subs.includes('数学 2'))throw Error('一场 EJU 只能选择一种数学课程。');
        if(science.length&&subs.includes('综合科目'))throw Error('同一次 EJU 的理科和综合科目需要择一。');
        if(science.length && science.length!==2)throw Error('理科请从物理、化学、生物中选两科。');
        if(phase!=='计划报考'&&!subs.length)throw Error('请记录本次报考的科目。');
        if(phase==='已出分')for(const [n,v] of fd.entries())if(n.startsWith('s:')&&v!=='')scores[n.slice(2)]=String(v);
        if(phase==='已出分'&&subs.includes('日本语')){
          readingScore=text(fd,'ejuReading');
          if(readingScore!==''&&(!Number.isInteger(Number(readingScore))||Number(readingScore)<0||Number(readingScore)>200))throw Error('读解分项应为 0 至 200 的整数。');
        }
      }else if(type==='TOEFL'){
        if(!text(fd,'format')||!scale)throw Error('请按成绩单补齐考试形式与分制。');
        if(!date && phase!=='计划报考')throw Error('请填写托福考试日期。');
        if(phase==='已出分'){score=text(fd,'score');best=text(fd,'best');alternate=text(fd,'alternate');if(!validScore(score,scale)||(best&&!validScore(best,scale))||(alternate&&!validScore(alternate,scale==='1–6'?'0–120':'1–6')))throw Error('请按所选计分制填写正式成绩。');}
        if(phase==='已出分'){
          readingScore=text(fd,'ibtReading');
          if(readingScore!==''&&(!validScore(readingScore,scale)||(scale==='0–120'&&Number(readingScore)>30)))throw Error('请按成绩单上的阅读分制填写，旧制满分为 30。');
        }
      }
      if(type==='N1'){
        if(phase!=='计划报考'&&!date)throw Error('请填写这次 N1 考试的日期。');
        if(phase==='已出分'){
          score=text(fd,'n1score');result=text(fd,'result');
          for(const k of ScoreRules.sections){const n=text(fd,'n1:'+k);if(n!=='')parts[k]=n;}
          const values=Object.values(parts).map(Number);
          if(values.length===3){const total=values.reduce((n,x)=>n+x,0);if(score==='')score=String(total);else if(total!==Number(score))throw Error('三个分项之和与总分不一致。');}
          if(score==='')throw Error('请填写正式总分，或填齐三个分项。');
          if(!Number.isInteger(Number(score))||Number(score)<0||Number(score)>180)throw Error('N1 总分应为 0 至 180 的整数。');
          const sum=values.reduce((n,x)=>n+x,0);
          if(sum>Number(score)||sum+(3-values.length)*60<Number(score))throw Error('分项与总分超出可达到的范围。');
          if(result==='合格'&&(Number(score)<100||values.some(n=>n<19)))throw Error('该分数与 N1 合格结果不一致，请核对成绩单。');
          if(result==='不合格'&&values.length===3&&Number(score)>=100&&values.every(n=>n>=19))throw Error('分项与所填合否不一致，请核对成绩单。');
        }
      }
      if(type==='其他'){
        examName=text(fd,'examName');maxScore=text(fd,'maxScore');
        if(!examName||!ScoreRules.has(maxScore)||Number(maxScore)<=0)throw Error('请填写考试名称和成绩单满分。');
        if(phase!=='计划报考'&&!date)throw Error('请填写考试日期。');
        if(phase==='已出分'){score=text(fd,'otherScore');if(!ScoreRules.has(score)||Number(score)<0||Number(score)>Number(maxScore))throw Error('请填写满分范围内的正式成绩。');}
      }
      const linked=e.officialId&&date===e.date&&type===e.type&&(type!=='TOEFL'||text(fd,'format')==='考场版');
      const next={...e,officialId:linked?e.officialId:'',examRegion:linked?e.examRegion:'',type,phase,date,session,subjects:subs,parts,result,examName,maxScore,scores,readingScore,lang:text(fd,'lang'),ticket:type==='EJU'&&phase!=='计划报考'&&fd.has('ticket'),scale,format:text(fd,'format'),score,best,alternate,notes:text(fd,'notes')};
      saved('exams',next,'考试已保存，志望匹配已更新','exam-view');
    },{remove:old?['exams',key]:null});
    const f=form(),update=()=>{
      const type=f.elements.type.value,isEju=type==='EJU',scored=f.elements.phase.value==='已出分';
      togglePart(f.querySelector('#eju-form'),isEju);togglePart(f.querySelector('#ibt-form'),type==='TOEFL');togglePart(f.querySelector('#n1-form'),type==='N1'&&scored);togglePart(f.querySelector('#other-form'),type==='其他');togglePart(f.querySelector('#other-score'),type==='其他'&&scored);
      togglePart(f.querySelector('#eju-scores'),isEju&&scored);togglePart(f.querySelector('#ibt-scores'),type==='TOEFL'&&scored);
      const modern=f.elements.scale.value==='1–6';
      Object.assign(f.elements.ibtReading,{min:modern?'1':'0',max:modern?'6':'30',step:modern?'0.5':'1'});
      const subs=[...f.querySelectorAll('input[name="subjects"]:checked')].map(x=>x.value);
      f.querySelectorAll('[data-score]').forEach(x=>{const n=x.dataset.score;const use=n==='记述'?subs.includes('日本语'):n==='理科合计'?subs.some(z=>['物理','化学','生物'].includes(z)):subs.includes(n);togglePart(x,isEju&&scored&&use);});
    };
    f.addEventListener('change',update);update();
  }
  S['official-confirm']=key=>{
    const row=ExamRegistration.lookup(key),book=K.read();
    if(!row||row.withdrawn)return;
    const existing=ExamRegistration.record(book,row);
    if(existing){if(existing.phase!=='计划报考')return S['exam-view'](existing.id);}
    const f=ExamRegistration.feed(row),preset={id:existing?.id||'official-'+key,officialId:key,examRegion:f.region,date:row.date,phase:'已报名'};
    if(f.type==='EJU')preset.session=row.date.slice(0,7);
    if(f.type==='TOEFL'){preset.format='考场版';preset.scale=existing?.scale||'1–6';}
    examForm(existing?.id||'',f.type,'已报名',preset);
  };
  S['score-add']=type=>examForm('',K.types.includes(type)?type:'EJU','已出分');S['exam-new']=()=>examForm();S['exam-ibt']=()=>examForm('','TOEFL');S['exam-edit']=key=>examForm(key);
  S['score-english']=(id,button)=>{
    const s=find('schools',id),group=s&&AdmissionEnglish.groups(s,[]).find(g=>g.routeIds.includes(button.dataset.route));
    if(!group)return;
    const tests=new Map(group.reports.map(r=>[r.optionId,r.label]));
    englishForm(tests,button.dataset.option,'录入这条路线接受的英语证明');
  };
  S['score-ielts']=()=>englishForm(new Map([['ielts','IELTS 雅思']]),'ielts','记下这次雅思成绩');
  function englishForm(tests,preferred,title){
    const variants={
      ielts_academic:[['','成绩单未注明'],[' 考场版 全科','考场全科'],[' 单科重考','单科重考'],[' Online 全科','线上全科']],
      ielts:[['','成绩单未注明'],[' Academic 考场版 全科','学术类考场全科'],[' Academic 单科重考','学术类单科重考'],[' General Training','培训类']],
      toeic_lr:[['','成绩单未注明'],[' 公开考试','公开考试'],[' IP','团体 IP 考试']]
    };
    const baseNames={ielts_academic:'IELTS Academic',ielts:'IELTS',toeic_lr:'TOEIC L&R',toeic_ip_lr:'TOEIC L&R IP',duolingo_english_test:'Duolingo English Test'};
    const maxima={ielts_academic:'9',ielts:'9',toeic_lr:'990',toeic_ip_lr:'990',duolingo_english_test:'160'};
    const body=field('成绩单上的考试',select('englishTest',[...tests],tests.has(preferred)?preferred:tests.keys().next().value))+'<div id="english-variant"></div>';
    openForm(title,body,fd=>{
      const key=text(fd,'englishTest');if(!tests.has(key))return;
      if(key==='toefl_ibt'){examForm('','TOEFL','已出分');return;}
      const variant=String(fd.get('variant')||'');
      examForm('','其他','已出分',{examName:(baseNames[key]||tests.get(key))+variant,maxScore:maxima[key]||''});
    },{submit:'填写成绩'});
    const f=form(),el=f.querySelector('#english-variant');
    function refresh(){const entries=variants[f.elements.englishTest.value];el.innerHTML=entries?field('报告形式',select('variant',entries,'')):'';}
    f.elements.englishTest.onchange=refresh;refresh();
  }
  S['exam-view']=key=>{
    const e=find('exams',key);if(!e)return;
    const pairs=D.book.schools.map(s=>[s,ScoreRules.matchExam(s,e)]).filter(([,report])=>report);
    const details=e.type==='EJU'?row('科目',e.subjects.join('、')||'待定')+row('出题语言',e.lang)+row('准考证',e.ticket?'已取得':'未登记')+Object.entries(e.scores).filter(([,v])=>v!=='').map(([n,v])=>row(n,v)).join(''):
      e.type==='N1'?row('总分',e.score?e.score+' / 180':'待出分')+row('合否',ScoreRules.n1Result(e))+Object.entries(e.parts).map(([k,v])=>row(k,v+' / 60')).join(''):e.type==='其他'?row('总分',(e.score||'—')+' / '+e.maxScore):row('形式',e.format)+row('计分制',e.scale)+(e.score?row('单次成绩',e.score):'')+(e.best?row('MyBest',e.best):'')+(e.alternate?row('另一计分制总分',e.alternate):'');
    const reading=e.readingScore?row(e.type==='EJU'?'日语读解':'当次阅读',e.readingScore+' / '+(e.type==='EJU'?'200':e.scale==='1–6'?'6':'30')):'';
    bk(titleOf(e),'<div>'+badge(e.phase,'green')+'</div>'+block('考试记录',row('考试日期',K.dateLabel(e.date,true))+(e.officialId?row('考区与场次',ExamRegistration.place(e.officialId)):'')+details+reading+'<p class="hint">'+(e.type==='EJU'?'<a href="https://www.jasso.go.jp/ryugaku/eju/about/eju_guide/index.html" target="_blank" rel="noopener noreferrer">JASSO 考试科目说明</a>':e.type==='N1'?'<a href="https://www.jlpt.jp/sp/e/guideline/results.html" target="_blank" rel="noopener noreferrer">JLPT 成绩与合否说明</a>':e.type==='其他'?'':'<a href="https://www.ets.org/toefl/test-takers/ibt/scores/understand-scores.html" target="_blank" rel="noopener noreferrer">ETS 成绩说明</a>')+'</p>')+
      block('这次考试可以用在哪些志望',pairs.length?pairs.map(([s,a])=>'<div class="data-row">'+action('school-view',s.name+' · '+s.faculty,{id:s.id,cls:'text-btn'})+badge(a.label,a.pass?'green':'no')+'</div>').join(''):'<p class="hint">选一个接受这类考试的志望，再回来看看这份成绩能用在哪里。</p>')+
      (e.notes?block('备注','<p class="copy">'+esc(e.notes)+'</p>'):'')+actions(action('exam-edit','编辑考次',{id:key,cls:'primary',icon:'pen'})));
  };
  for(const col of ['schools','exams','tasks']){
    S['remove-'+col]=key=>{const current=find(col,key);if(!current)return;pendingDelete=[col,key];const name=current.name||current.title||titleOf(current);
      bk('删除这条记录','<p class="copy">确认从当前手帐删除「'+esc(name)+'」？</p>'+(col==='schools'?'<p class="hint">已关联的便笺和练习会保留在手帐中。</p>':'')+actions(action('close','取消'),action('confirm-remove','确认删除',{cls:'danger'})));};
  }
  S['confirm-remove']=()=>{if(!pendingDelete)return;K.remove(...pendingDelete);pendingDelete=null;D.close();D.render();D.toast('记录已删除');};
  S['new-record']=()=>bk('新建记录',[
    ['task-new','手续或等候','记一件要办的手续，或一封还在等的回信。','mail'],['practice-new','练习便笺','给下一道 EJU 题、一次口语或面试练习留个位置。','pen'],
    ['exam-new','考试记录','按考次记录 EJU、托福、N1 等标化成绩。','notes'],['school-new','新增志望','去名录挑专业，把想跟进的招生路线带回来。','campus']
  ].map(([a,l,desc,i])=>'<button class="archive-choice" data-action="'+a+'"><strong>'+icon(i,17)+' '+l+'</strong><small>'+desc+'</small></button>').join(''));
  S['wish-choose']=()=>{
    const b=D.book;
    if(!b.schools.length){bk('选择心愿校','<p class="hint">先去名录挑一个想读的专业，再把它放到窗边。</p>'+actions(action('school-new','添加志望',{cls:'primary',icon:'plus'})));return;}
    openForm('选择心愿校',field('在窗边展示的志望',select('wish',lookupSchools(),b.prefs.wish,'暂不选择'),'这份志望会留在首页，方便随时拿成绩来对照。'),fd=>{
      K.setWish(text(fd,'wish'));D.close();D.render();D.toast('心愿校已更新');
    });
  };
  S['wish-set']=key=>{K.setWish(D.book.prefs.wish===key?'':key);D.render();S['school-view'](key);D.toast('心愿校已更新');};
  S['rank-edit']=()=>{
    const b=D.book;if(!b.schools.length){bk('调整志望顺位','<p class="hint">先给校册添一个志望，就可以排顺序了。</p>'+actions(action('school-new','添加志望',{cls:'primary'})));return;}
    const ids=b.prefs.order.slice(), choices=new Map(b.schools.map(s=>[s.id,s]));
    const rankLabel=s=>s.name+' · '+s.faculty+' · '+s.year+' 年度';
    openForm('调整志望顺位','<p class="hint">保存后按手动顺位展示前三个志望。咖啡配方会保留，可随时切回。</p><div id="rank-rows" class="rank-manager"></div><div id="rank-add"></div>',()=>{
      K.setOrder(ids);D.close();D.render();D.toast('志望顺位已保存');
    });
    const f=form();function draw(){
      const rows=f.querySelector('#rank-rows'),add=f.querySelector('#rank-add');
      rows.innerHTML=ids.length?ids.map((id,i)=>'<div class="rank-edit-row"><b class="rank-place">'+(i+1)+'</b><span>'+esc(rankLabel(choices.get(id)))+'</span>'+
        [['up','上移',i===0],['down','下移',i===ids.length-1],['drop','移出',false]].map(([act,label,disabled])=>'<button type="button" class="button" data-move="'+act+'" data-key="'+esc(id)+'" '+(disabled?'disabled':'')+' aria-label="'+esc(label+' '+choices.get(id).name)+'">'+label+'</button>').join('')+'</div>').join(''):'<p class="hint">顺位表还空着，从下面挑一个志望放到第一格吧。</p>';
      const rest=[...choices].filter(([id])=>!ids.includes(id)).map(([id,s])=>[id,rankLabel(s)]);
      add.innerHTML=rest.length?field('待排序的志望',select('addRank',rest,'','选择一个志望'))+'<button type="button" class="text-btn" data-append-rank>加入顺位</button>':'';
    }
    f.addEventListener('click',ev=>{
      const add=ev.target.closest('[data-append-rank]'),b=ev.target.closest('[data-move]');if(!add&&!b)return;
      if(add){const key=f.elements.addRank?.value;if(key&&!ids.includes(key))ids.push(key);}
      else{const i=ids.indexOf(b.dataset.key);if(i<0)return;const direction=b.dataset.move;
        if(direction==='drop')ids.splice(i,1);else{const j=i+(direction==='up'?-1:1);if(j>=0&&j<ids.length)[ids[i],ids[j]]=[ids[j],ids[i]];}}
      draw();
    });draw();
  };
  S.archive=()=>{
    const mode=K.mode;bk('存档与备份','<p class="hint">手帐收在这个浏览器里。出发前导出一份，换到新设备时再导入。</p>'+
      block('入学年度','<div class="intake-choices">'+SageIntakes.years.map(year=>'<button class="chip '+(year===K.entryYear?'active':'')+'" type="button" aria-pressed="'+(year===K.entryYear)+'" data-action="switch-intake" data-id="'+year+'">'+year+' 年 4 月入学</button>').join('')+'</div>'+
        (K.entryYear!==SageIntakes.legacyYear&&K.hasBook(mode,SageIntakes.legacyYear)?'<p class="hint">可以从 '+SageIntakes.legacyYear+' 手帐带入志望和已有日期的出分记录。申请进度和便笺仍收在原册。</p>'+action('carry-intake','带入上一届志望和成绩',{icon:'book'}):''))+
      [['personal','我的手帐','留给你自己的那一本，收好成绩、志望和练习。'],['demo','体验手帐','用真实学校和一份模拟成绩单试写几页。2027 册也能体验校方日程。']].map(([v,l,d])=>'<button class="archive-choice '+(v===mode?'selected':'')+'" data-action="switch-book" data-id="'+v+'"><strong>'+l+(v===mode?' · 使用中':'')+'</strong><small>'+d+'</small></button>').join('')+
      block('当前手帐备份',row('内容',D.book.schools.length+' 个志望 · '+D.book.exams.length+' 次考试 · '+D.book.tasks.length+' 张便笺')+actions(action('export','导出 JSON',{icon:'import'}),'<label class="button file-button" role="button" tabindex="0">'+icon('layers',16)+'导入 JSON<input type="file" id="import-book" accept=".json,application/json"></label>')+'<p class="hint">导入会按记录编号合并，保留较新的修改。</p>'));
    const input=document.querySelector('#import-book');
    input.parentElement.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();input.click();}};
    input.onchange=async()=>{const f=input.files?.[0];if(!f)return;try{
      if(f.size>8*1024*1024)throw Error('存档超过 8 MB。');const pkg=JSON.parse(await f.text());
      if(!['sage-cafe','kazami-academy'].includes(pkg.format) || !['personal','demo'].includes(pkg.bookType))throw Error('请选择从鼠尾草咖啡厅导出的 JSON 备份。');
      const incoming=K.validateBook(pkg.data,pkg.entryYear??SageIntakes.legacyYear);
      if(pkg.entryYear!=null&&pkg.entryYear!==incoming.entryYear)throw Error('备份内外的入学年度不一致。');
      bk('导入手帐备份','<p class="copy">将 '+incoming.schools.length+' 个志望、'+incoming.exams.length+' 次考试和 '+incoming.tasks.length+' 张便笺合并到「'+incoming.entryYear+' 年入学 · '+(pkg.bookType==='demo'?'体验手帐':'我的手帐')+'」。</p>'+actions(action('archive','返回'),'<button type="button" id="apply-import" class="primary">确认合并</button>'));
      document.querySelector('#apply-import').onclick=()=>{D.setBookMode(pkg.bookType,incoming.entryYear);K.merge(incoming);D.render();D.toast(K.issue||'存档已合并');};
    }catch(err){bk('无法导入','<p class="copy">'+esc(err instanceof SyntaxError?'文件中的 JSON 无法读取。':err.message)+'</p>'+actions(action('archive','返回存档')));}};
  };
  S['switch-book']=v=>{D.setBookMode(v);D.toast(v==='personal'?'已打开我的手帐':'已打开体验手帐');};
  S['switch-intake']=value=>{const year=Number(value);if(!SageIntakes.years.includes(year))return;D.setBookMode(K.mode,year);S.archive();D.toast('已打开 '+year+' 年入学手帐');};
  S['carry-intake']=()=>{const result=K.carryPrevious();D.render();S.archive();D.toast(result.schools||result.exams?'带入 '+result.schools+' 个志望、'+result.exams+' 次成绩':'可以带入的志望和成绩都已经在这里了');};
  S.export=()=>{const data=JSON.stringify({format:'sage-cafe',bookType:K.mode,entryYear:K.entryYear,exported:new Date().toISOString(),data:K.read()},null,2);const url=URL.createObjectURL(new Blob([data],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='鼠尾草咖啡厅-'+(K.mode==='demo'?'体验':'个人')+'-'+K.entryYear+'-'+K.today()+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);D.toast('备份已导出');};
  return S;
})();
