'use strict';
window.Kazami = (() => {
  const id = () => globalThis.crypto?.randomUUID?.() || 'k' + Date.now().toString(36) + Math.random().toString(36).slice(2);
  const types = [...ScoreRules.standard,'其他'];
  const subjects = ['日本语','综合科目','数学 1','数学 2','物理','化学','生物'];
  const stages = ['准备出愿','已出愿','一次选考通过','校内考与面试','等待结果','合格','入学手续完成','结束申请'];
  const phases = ['计划报考','已报名','已参加','已出分'];
  const deliveryStates = ['待办理','已办理','校方已确认'];
  const interviewStates = ['学校预告','已获资格','已参加'];
  const colors = ['green','blue','copper','violet'];
  const collections = ['schools','exams','tasks'];
  const prefix = 'kazami-academy.v1.';
  const bookStorage=()=>window.CafeAccount?.storage??localStorage;
  const practiceTracks=['eju','eju-general','toefl'];
  function practiceRange(values){
    const selected=practiceTracks.filter(track=>Array.isArray(values)&&values.includes(track));
    return selected.length?selected:[...practiceTracks];
  }
  const officialKey=value=>typeof value==='string'&&/^(?:(?:eju|jlpt)-jp-20\d{2}-[12]|toefl-jp-20\d{2}-\d{2}-\d{2}|toefl-cn-20\d{2}-\d{2}-\d{2}-(?:am|pm))$/.test(value)?value:'';
  function examChoices(value){
    const result={};
    for(const [key,choice] of Object.entries(value||{})){
      if(!officialKey(key)||!choice||!['watch','skip','none'].includes(choice.status)||!dateOK(choice.date))continue;
      result[key]={status:choice.status,date:choice.date,updated:field(choice.updated,40)};
    }
    return result;
  }
  const newPrefs=()=>({toeflRegion:'jp',examRegionAt:'',examChoices:{},practiceRange:[...practiceTracks],practiceAt:'',order:[],wish:'',orderAt:'',wishAt:'',brew:BrewRules.recipe(),brewAt:'',routeFacts:{},eventProgress:{},englishView:'',englishAt:'',luckySchool:'',luckyAt:''});
  const empty = (entryYear=SageIntakes.defaultYear) => ({version:1,entryYear,schools:[],exams:[],tasks:[],prefs:{...newPrefs(),brew:BrewRules.recipe({active:true})}});
  const today = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  function shift(day, amount) {
    const d = new Date(day + 'T12:00:00Z');
    d.setUTCDate(d.getUTCDate()+amount);
    return d.toISOString().slice(0,10);
  }
  const dayDelta = (a,b=today()) => Math.round((Date.parse(a+'T12:00:00Z')-Date.parse(b+'T12:00:00Z'))/86400000);
  function dateLabel(value,withYear=false) {
    if (!value) return '日期待定';
    const [year,month,day]=value.split('-').map(Number);
    return (withYear ? year+'年' : '') + month+'月'+day+'日';
  }
  const dateOK = s => typeof s==='string' && /^\d{4}-\d\d-\d\d$/.test(s) && !Number.isNaN(Date.parse(s+'T12:00:00Z')) && new Date(s+'T12:00:00Z').toISOString().slice(0,10)===s;
  const sessionOK = s => /^\d{4}-(06|11)$/.test(s);
  const sessionName = s => s && sessionOK(s) ? s.slice(0,4)+'年'+(+s.slice(5))+'月' : '考次待定';
  const usableURL = s => {try {const u=new URL(s);return ['http:','https:'].includes(u.protocol)?u.href:''}catch{return ''}};
  const field = (value,len=3000) => typeof value==='string'?value.slice(0,len):'';
  const pick = (value,choices,fallback) => choices.includes(value)?value:fallback;
  function numericMap(raw, allowed) {
    const out={};
    for(const key of allowed)if(raw && raw[key]!=='' && raw[key]!=null && Number.isFinite(Number(raw[key])))out[key]=String(raw[key]).slice(0,9);
    return out;
  }
  const safeDate=s=>dateOK(s)?s:'';
  function school(raw={},entryYear=Number(raw.year)||yearFor(mode)) {
    const directory=window.UniversityDirectory?.ref(raw.directory,entryYear)||null,customRequirements=raw.customRequirements===true;
    if(directory&&!customRequirements)raw={...raw,eju:false,toefl:false,n1:false,anySubjects:false,allSessions:false,subjects:[],electives:[],sessions:[],sumMin:'',sumParts:[],jpMin:'',ejuMins:{},lang:'不限',min:'',ibtFrom:'',ibtTo:'',mybest:false,home:false,...DirectorySchedule.requirements(directory)};
    if(directory?.followNew){
      raw={...raw,route:directory.routes.length?directory.routes.map(id=>{
        const r=DirectoryRoutes.byId[id];return [r.unit,r.route,r.roundJa].filter(Boolean).join(' · ');
      }).join(' / '):UniversityDirectory.reviewStatus(UniversityDirectory.programs.get(directory.programId),entryYear).label};
    }
    const brew=BrewRules.notes(raw.brew);
    return {
      id:field(raw.id)||id(), name:field(raw.name,80), faculty:field(raw.faculty,100), year:directory?String(entryYear):field(raw.year,12), route:field(raw.route,100),
      bulletinRoute:raw.bulletinRoute?.name?{name:field(raw.bulletinRoute.name,140),round:field(raw.bulletinRoute.round,100)}:null,
      directory,customRequirements,sector:pick(raw.sector,['national','public','private'],''),
      stage:pick(raw.stage,stages,stages[0]), color:pick(raw.color,colors,colors[0]), star:raw.star===true,
      n1:raw.n1===true,n1Min:field(raw.n1Min,5),n1Id:field(raw.n1Id,100),n1From:safeDate(raw.n1From),n1To:safeDate(raw.n1To),
      ibtFrom:safeDate(raw.ibtFrom),ibtTo:safeDate(raw.ibtTo),jpAlternative:raw.jpAlternative===true,
      sumMin:field(raw.sumMin,8),sumParts:(Array.isArray(raw.sumParts)?[...new Set(raw.sumParts)]:[]).filter(k=>Object.hasOwn(ScoreRules.ejuLimits,k)),
      ejuMins:numericMap(raw.ejuMins,Object.keys(ScoreRules.ejuLimits).filter(k=>k!=='日本语')),
      extras:(Array.isArray(raw.extras)?raw.extras:[]).filter(x=>x&&field(x.name,50).trim()&&Number(x.max)>0).map(x=>({name:field(x.name,50).trim(),min:field(x.min,12),max:field(x.max,12)})),
      eju:raw.eju===true,allSessions:raw.allSessions===true,anySubjects:raw.anySubjects===true,jpMin:field(raw.jpMin,5), sessions:(Array.isArray(raw.sessions)?raw.sessions:[]).filter(sessionOK),
      subjects:(Array.isArray(raw.subjects)?raw.subjects:[]).filter(x=>subjects.includes(x)),
      electives:(Array.isArray(raw.electives)?raw.electives:[]).filter(x=>subjects.includes(x)),electiveCount:Math.max(1,Math.min(3,Number(raw.electiveCount)||1)),
      lang:pick(raw.lang,['不限','日语','英语'],'不限'), proof:pick(raw.proof,['正式成绩','准考证可出愿'],'正式成绩'),
      toefl:raw.toefl===true, scale:pick(raw.scale,['1–6','0–120'],'1–6'), min:field(raw.min,8), mybest:raw.mybest===true,
      home:raw.home===true, delivery:pick(raw.delivery,['上传成绩单','机构送分','机构送分并上传'],'上传成绩单'),
      sent:pick(raw.sent,deliveryStates,deliveryStates[0]), ejuId:field(raw.ejuId,100), toeflId:field(raw.toeflId,100),
      deadline:dateOK(raw.deadline)?raw.deadline:'', deadlineKind:pick(raw.deadlineKind,['网申截止','材料必着','当日邮戳有效','缴费截止','入学手续截止'],'网申截止'),
      lead:Math.min(60,Math.max(0,Number(raw.lead)||0)),mailed:raw.mailed===true,deadlineTime:/^([01]\d|2[0-3]):[0-5]\d$/.test(raw.deadlineTime)?raw.deadlineTime:'',
      interview:dateOK(raw.interview)?raw.interview:'', time:/^([01]\d|2[0-3]):[0-5]\d$/.test(raw.time)?raw.time:'',
      interviewState:pick(raw.interviewState,interviewStates,interviewStates[0]),
      brew,brewAt:field(raw.brewAt,40)||(Object.keys(brew).length?field(raw.updated,40):''),statement:field(raw.statement,6000),source:usableURL(raw.source),page:field(raw.page,200),
      updated:field(raw.updated,40)
    };
  }
  function exam(raw={}) {
    const scores={};
    for (const key of [...subjects,'记述','理科合计']) if(raw.scores && Object.hasOwn(raw.scores,key)) scores[key]=field(raw.scores[key],5);
    return {id:field(raw.id)||id(),type:pick(raw.type,types,types[0]),date:dateOK(raw.date)?raw.date:'',
      officialId:officialKey(raw.officialId),examRegion:pick(raw.examRegion,['jp','cn'],''),
      session:sessionOK(raw.session)?raw.session:'',phase:pick(raw.phase,phases,phases[0]),ticket:raw.ticket===true,
      subjects:(Array.isArray(raw.subjects)?raw.subjects:[]).filter(s=>subjects.includes(s)),lang:pick(raw.lang,['日语','英语'],'日语'),
      scores,readingScore:['EJU','TOEFL'].includes(raw.type)?field(raw.readingScore,6):'',
      parts:numericMap(raw.parts,ScoreRules.sections),result:pick(raw.result,['待核对','合格','不合格'],'待核对'),
      examName:field(raw.examName,50).trim(),maxScore:field(raw.maxScore,12),scale:pick(raw.scale,['1–6','0–120'],raw.type==='TOEFL'&&raw.id?'':'1–6'),score:field(raw.score,8),best:field(raw.best,8),alternate:field(raw.alternate,8),
      format:pick(raw.format,['考场版','家庭版'],raw.type==='TOEFL'&&raw.id?'':'考场版'),notes:field(raw.notes),updated:field(raw.updated,40)};
  }
  function task(raw={}) {
    return {id:field(raw.id)||id(),title:field(raw.title,120),kind:pick(raw.kind,['todo','practice','wait'],'todo'),
      schoolId:field(raw.schoolId,100),due:dateOK(raw.due)?raw.due:'',notes:field(raw.notes),topic:field(raw.topic,40),
      feedback:field(raw.feedback,2000),next:field(raw.next,200),done:raw.done===true,finished:field(raw.finished,40),updated:field(raw.updated,40)};
  }
  const normalize = {schools:school,exams:exam,tasks:task};
  function validateBook(raw,fallbackYear=SageIntakes.legacyYear) {
    if (!raw || raw.version!==1 || !collections.every(k=>Array.isArray(raw[k])&&raw[k].length<=4000)) throw Error('不是可识别的考学手帐存档。');
    const year=raw.entryYear??fallbackYear;
    if(!SageIntakes.years.includes(year))throw Error('这份手帐的入学年度尚未收录。');
    const out=empty(year);
    for(const name of collections) {
      const seen=new Set();
      for(const rec of raw[name]){
        const primary=name==='schools'?'name':name==='tasks'?'title':'type';
        if(!rec || typeof rec.id!=='string' || !rec.id || rec.id.length>100 || seen.has(rec.id) || typeof rec[primary]!=='string' || !rec[primary].trim()) throw Error('存档有缺失或重复的记录，请核对文件。');
        if(name==='schools'&&raw.entryYear!=null&&rec.directory&&rec.year&&Number(rec.year)!==year)throw Error('这条名录志望的入学年度与手帐不符。');
        if(name==='exams' && !types.includes(rec.type)) throw Error('存档中的考试类型无法识别。');
        seen.add(rec.id);out[name].push(name==='schools'?school(rec,year):normalize[name](rec));
      }
    }
    const ids=new Set(out.schools.map(s=>s.id));
    if(raw.prefs && typeof raw.prefs==='object') {
      const prefs=raw.prefs;
      out.prefs={toeflRegion:pick(prefs.toeflRegion,['jp','cn'],'jp'),examRegionAt:field(prefs.examRegionAt,40),examChoices:examChoices(prefs.examChoices),practiceRange:practiceRange(prefs.practiceRange),practiceAt:field(prefs.practiceAt,40),order:[...new Set(Array.isArray(prefs.order)?prefs.order:[])].filter(key=>ids.has(key)),
        wish:ids.has(prefs.wish)?prefs.wish:'',orderAt:field(prefs.orderAt,40),wishAt:field(prefs.wishAt,40),brew:BrewRules.recipe(prefs.brew),brewAt:field(prefs.brewAt,40),routeFacts:DirectorySchedule.facts(prefs.routeFacts,year),eventProgress:DirectorySchedule.readProgress(prefs.eventProgress,year),
        englishView:pick(prefs.englishView,['toefl','ielts'],''),englishAt:field(prefs.englishAt,40),luckySchool:field(prefs.luckySchool,220),luckyAt:field(prefs.luckyAt,40)};
    } else out.prefs.order=out.schools.filter(s=>s.star).map(s=>s.id);
    return out;
  }
  // Stable sample IDs keep practice notes and bookmarks together when their sources change.
  const demoPrograms=[
    {id:'demo-a',school:'utokyo',faculty:'経済学部',department:'経済学科',round:'type1_main',unit:'文科二類',color:'green'},
    {id:'demo-b',school:'hit',faculty:'商学部',department:'経営学科',round:'main',color:'blue'},
    {id:'demo-c',school:'ycu',faculty:'国際教養学部',department:'国際教養学科',round:'second',color:'copper'}
  ];
  function sampleSchool(spec,year) {
    const directory=window.UniversityDirectory,registry=window.DirectoryRoutes;
    const university=directory?.schools.get(spec.school);
    const program=directory?.bySchool.get(spec.school)?.find(p=>p.selectable&&p.faculty===spec.faculty&&p.department===spec.department);
    if(!university?.selectable||!program||!registry)return null;
    const routes=directory.linksForYear(program,year).map(l=>registry.byId[l.offeringId]);
    const route=routes.find(r=>r.institutionId===spec.school&&r.round===spec.round&&(!spec.unit||r.unitJa===spec.unit));
    return school({id:spec.id,name:directory.schoolName(university),faculty:directory.majorName(program),year:String(year),
      route:route?[route.unit,route.route,route.roundLabel==='本轮'?'':route.roundLabel].filter(Boolean).join(' · '):directory.reviewStatus(program,year).label,
      directory:{schoolId:university.id,programId:program.id,routes:route?[route.id]:[],followNew:!route},sector:university.sector,
      color:spec.color,star:spec.id==='demo-a',source:route?.source,page:route?.pages.length?'第 '+route.pages.join('、')+' 页':''},year);
  }
  function makeDemo(year) {
    const book=empty(year),day=today();
    book.schools=demoPrograms.map(spec=>sampleSchool(spec,year)).filter(Boolean);
    const ids=new Set(book.schools.map(s=>s.id));
    book.prefs.order=[...ids];book.prefs.wish=book.schools[0]?.id||'';
    const schoolId=id=>ids.has(id)?id:'';
    // These are one fictional student's records. Application events always come from the chosen official route.
    book.exams=[
      exam({id:'demo-eju',type:'EJU',session:'2026-06',date:'2026-06-21',phase:'已出分',ticket:true,subjects:['日本语','综合科目','数学 1'],
        scores:{'日本语':'312','记述':'38','综合科目':'152','数学 1':'150'},lang:'日语',notes:'体验考生的模拟成绩。这一页留给 2026 年 6 月考次。'}),
      exam({id:'demo-ibt',type:'TOEFL',date:'2026-09-19',phase:'已出分',scale:'1–6',score:'4.5',format:'考场版',notes:'体验考生的模拟成绩，用来试试英语证明的对照。'}),
      exam({id:'demo-n1',type:'N1',date:'2026-07-05',phase:'已出分',score:'138',parts:{'语言知识':'49','读解':'48','听解':'41'},result:'合格',notes:'体验考生的模拟成绩，方便练习登记分项。'})
    ];
    book.tasks=[
      task({id:'demo-mail',kind:'todo',title:'给出愿材料列一张清单',schoolId:schoolId('demo-a'),due:day,notes:'体验便笺。今天是自己定的整理日。打开所选路线的募集要项，把要准备的材料写下来。'}),
      task({id:'demo-talk',kind:'practice',title:'用日语讲讲最想研究的问题',schoolId:schoolId('demo-c'),due:day,topic:'学校面试',notes:'体验练习。挑一篇最近读过的报道，用 90 秒说说它让你想研究什么。'}),
      task({id:'demo-wait',kind:'wait',title:'听听练习搭档对录音的意见',schoolId:schoolId('demo-b'),due:shift(day,1),notes:'体验便笺。和练习搭档约好明天碰头，看看开头哪一句最容易听懂。'})
    ];
    return book;
  }
  // Only exact, unchanged seed identities in the demonstration book are eligible for conversion.
  const legacyDemoNames={'demo-a':'青岚大学','demo-b':'风野理工大学','demo-c':'星庭大学'};
  function updateLegacyDemo(book,currentSchools=[]) {
    const legacy=book.schools.filter(s=>!s.directory&&Object.hasOwn(legacyDemoNames,s.id)&&s.name===legacyDemoNames[s.id]);
    if(!legacy.length)return false;
    const sample=makeDemo(book.entryYear),mapped=new Map();
    for(const old of legacy){
      const replacement=sample.schools.find(s=>s.id===old.id);
      const sameProgram=s=>s.directory?.programId===replacement.directory.programId;
      const existing=replacement&&(book.schools.find(sameProgram)||currentSchools.find(sameProgram));
      mapped.set(old.id,existing?.id||replacement?.id||'');
      const index=book.schools.indexOf(old);
      if(existing||!replacement)book.schools.splice(index,1);
      else book.schools[index]=replacement;
    }
    const relink=id=>mapped.has(id)?mapped.get(id):id;
    book.prefs.order=[...new Set(book.prefs.order.map(relink).filter(Boolean))];
    book.prefs.wish=relink(book.prefs.wish);
    for(const group of ['exams','tasks']){
      const seeds=new Map(sample[group].map(r=>[r.id,r]));
      book[group]=book[group].map(row=>{
        const replacement=seeds.get(row.id);
        if(replacement&&!row.updated)row=replacement;
        return group==='tasks'?{...row,schoolId:relink(row.schoolId)}:row;
      });
    }
    return true;
  }
  const assess=ScoreRules.assess;
  function setWish(key) {
    return change(book=>{book.prefs.wish=book.schools.some(s=>s.id===key)?key:'';book.prefs.wishAt=new Date().toISOString();});
  }
  function setBrew(value){return change(book=>{book.prefs.brew=BrewRules.recipe({...value,active:true});book.prefs.brewAt=new Date().toISOString();});}
  function setOrder(ids) {
    return change(book=>{const valid=new Set(book.schools.map(s=>s.id));book.prefs.order=[...new Set(ids)].filter(id=>valid.has(id));book.prefs.orderAt=new Date().toISOString();book.prefs.brew.active=false;book.prefs.brewAt=book.prefs.orderAt;});
  }
  const selectedYears={};
  const storageKey=(which,year)=>prefix+which+(year===SageIntakes.legacyYear?'':'.'+year);
  const memory={},protectedBooks=new Set();
  let issue='',rehearsal=null,mode='personal';
  function yearFor(which){
    if(selectedYears[which])return selectedYears[which];
    let year=SageIntakes.defaultYear;
    try{
      const saved=Number(bookStorage().getItem(prefix+which+'.year'));
      if(SageIntakes.years.includes(saved))year=saved;
      else if(bookStorage().getItem(prefix+which)!==null)year=SageIntakes.legacyYear;
      bookStorage().setItem(prefix+which+'.year',String(year));
    }catch{}
    selectedYears[which]=year;
    return year;
  }
  function write(key,book){
    memory[key]=book;
    if(protectedBooks.has(key))return;
    try{bookStorage().setItem(key,JSON.stringify(book));}
    catch{protectedBooks.add(key);issue='浏览器存储不可用，当前修改可导出备份。';}
  }
  try{
    const saved=bookStorage().getItem(prefix+'mode');
    if(saved==='demo'||(!saved&&!bookStorage().getItem(prefix+'personal')&&bookStorage().getItem(prefix+'demo')))mode='demo';
    if(!saved)bookStorage().setItem(prefix+'mode',mode);
  }catch{}
  function read(which=mode,year=yearFor(which)){
    const key=storageKey(which,year);
    if(rehearsal?.key===key)return rehearsal.book;
    if(protectedBooks.has(key)&&memory[key])return memory[key];
    try{
      const text=bookStorage().getItem(key);
      if(text){
        const raw=JSON.parse(text),loaded=validateBook(raw,year);
        if(loaded.entryYear!==year)throw Error('手帐年度不匹配。');
        memory[key]=loaded;
        const sampleUpdated=which==='demo'&&updateLegacyDemo(loaded);
        if(!raw.prefs&&sampleUpdated){loaded.prefs.order=loaded.schools.map(s=>s.id);loaded.prefs.wish=loaded.prefs.order[0]||'';}
        if(!raw.prefs||sampleUpdated)write(key,loaded);
        return loaded;
      }
    }catch{issue='此浏览器暂时无法读取原存档。当前记录可从存档菜单导出。';protectedBooks.add(key);}
    if(!memory[key])write(key,which==='demo'?makeDemo(year):empty(year));
    return memory[key];
  }
  function change(fn){
    const book=structuredClone(read()),key=storageKey(mode,book.entryYear);
    fn(book);
    if(rehearsal?.key===key)rehearsal.book=book;else{write(key,book);window.dispatchEvent(new Event('cafe-book-change'));}
    return book;
  }
  function beginRehearsal(){
    rehearsal={key:storageKey(mode,yearFor(mode)),book:structuredClone(read())};
    return ()=>{rehearsal=null;};
  }
  function select(which,year){
    if(year!==undefined&&!SageIntakes.years.includes(year))throw Error('尚未收录这个入学年度。');
    mode=which==='personal'?'personal':'demo';
    if(year!==undefined)selectedYears[mode]=year;
    try{bookStorage().setItem(prefix+'mode',mode);bookStorage().setItem(prefix+mode+'.year',String(yearFor(mode)));}catch{}
    return read();
  }
  function hasBook(which,year){
    const key=storageKey(which,year);
    try{return !!memory[key]||bookStorage().getItem(key)!==null;}catch{return !!memory[key];}
  }
  function carryPrevious(){
    const targetYear=yearFor(mode),prior=SageIntakes.legacyYear,added={schools:0,exams:0};
    if(targetYear===prior||!hasBook(mode,prior))return added;
    const previous=read(mode,prior);
    change(book=>{
      const ids=new Map(),stamp=new Date().toISOString();
      for(const old of previous.schools){
        const same=book.schools.find(s=>old.directory?s.directory?.programId===old.directory.programId:!s.directory&&s.name===old.name&&s.faculty===old.faculty);
        if(same){ids.set(old.id,same.id);continue;}
        const newId=book.schools.some(s=>s.id===old.id)?id():old.id;
        const next=school({id:newId,name:old.name,faculty:old.faculty,year:String(targetYear),route:'本届招生路线待核对',
          directory:old.directory?{...old.directory,routes:[],followNew:true}:null,sector:old.sector,star:old.star,color:old.color,brew:old.brew,updated:stamp},targetYear);
        book.schools.push(next);ids.set(old.id,newId);added.schools++;
      }
      if(!book.prefs.wish&&ids.has(previous.prefs.wish)){book.prefs.wish=ids.get(previous.prefs.wish);book.prefs.wishAt=stamp;}
      for(const key of previous.prefs.order){
        const next=ids.get(key);
        if(next&&!book.prefs.order.includes(next)){book.prefs.order.push(next);book.prefs.orderAt=stamp;}
      }
      if(!book.prefs.brewAt&&previous.prefs.brewAt){book.prefs.brew=BrewRules.recipe(previous.prefs.brew);book.prefs.brewAt=previous.prefs.brewAt;}
      for(const e of previous.exams)if(e.phase==='已出分'&&e.date&&!book.exams.some(item=>item.id===e.id)){
        book.exams.push(structuredClone(e));added.exams++;
      }
    });
    return added;
  }
  function latestSchoolProfile(record,other){
    if(!other)return record;
    const newer=other.brewAt>record.brewAt;
    const legacy=!record.brewAt&&!Object.keys(record.brew).length&&Object.keys(other.brew).length;
    return newer||legacy?{...record,brew:BrewRules.sameIdentity(other,record),brewAt:other.brewAt}:record;
  }
  function save(name,record) {
    return change(b=>{
      const value={...record,updated:new Date().toISOString()};
      const rec=name==='schools'?school(value,b.entryYear):normalize[name](value);
      const i=b[name].findIndex(x=>x.id===rec.id);
      if(i<0)b[name].push(rec);
      else b[name][i]=name==='schools'?latestSchoolProfile(rec,b[name][i]):rec;
    });
  }
  function removeSchools(ids) {
    const removed=new Set(ids);
    return change(b=>{
      b.schools=b.schools.filter(s=>!removed.has(s.id));
      const p=b.prefs,stamp=new Date().toISOString();
      if(removed.has(p.wish)){p.wish='';p.wishAt=stamp;}
      const order=p.order.filter(id=>!removed.has(id));
      if(order.length!==p.order.length){p.order=order;p.orderAt=stamp;}
      const liveRoutes=new Set(b.schools.flatMap(s=>s.directory?.routes||[]));
      for(const id of Object.keys(p.routeFacts))if(!liveRoutes.has(id))delete p.routeFacts[id];
      const liveEvents=DirectorySchedule.events(b);
      for(const [key,entry] of Object.entries(p.eventProgress)){
        const shared=liveEvents.find(row=>row.progressKey===key);
        if(shared)entry.routes=shared.routeIds.slice();
        else if(!entry.routes.some(id=>liveRoutes.has(id)))delete p.eventProgress[key];
      }
      for(const task of b.tasks)if(removed.has(task.schoolId)){task.schoolId='';task.updated=stamp;}
    });
  }
  function remove(name,key) {
    if(name==='schools')return removeSchools([key]);
    return change(b=>{
      b[name]=b[name].filter(x=>x.id!==key);
      if(name==='exams')for(const s of b.schools)for(const col of ['ejuId','toeflId','n1Id'])if(s[col]===key){s[col]='';if(col==='toeflId')s.sent=deliveryStates[0];s.updated=new Date().toISOString();}
    });
  }
  function merge(incoming) {
    if(incoming.entryYear!==yearFor(mode))throw Error('请把备份导入相同入学年度的手帐。');
    return change(b=>{
      if(mode==='demo'){incoming=structuredClone(incoming);updateLegacyDemo(incoming,b.schools);}
      for(const name of collections){
        const rows=new Map(b[name].map(r=>[r.id,r]));
        for(const r of incoming[name]){
          const old=rows.get(r.id);
          if(!old){rows.set(r.id,r);continue;}
          const newer=r.updated>old.updated;
          const record=newer?r:old;
          rows.set(r.id,name==='schools'?latestSchoolProfile(record,newer?old:r):record);
        }
        b[name]=[...rows.values()];
      }
      const p=incoming.prefs;
      if(p){
        if(p.examRegionAt>b.prefs.examRegionAt){b.prefs.toeflRegion=p.toeflRegion;b.prefs.examRegionAt=p.examRegionAt;}
        for(const [key,v] of Object.entries(examChoices(p.examChoices)))if(!b.prefs.examChoices[key]||v.updated>b.prefs.examChoices[key].updated)b.prefs.examChoices[key]=v;
        if(p.practiceAt>b.prefs.practiceAt){b.prefs.practiceRange=practiceRange(p.practiceRange);b.prefs.practiceAt=p.practiceAt;}
        if(p.englishAt>b.prefs.englishAt){b.prefs.englishView=p.englishView;b.prefs.englishAt=p.englishAt;}
        if(p.luckyAt>b.prefs.luckyAt){b.prefs.luckySchool=p.luckySchool;b.prefs.luckyAt=p.luckyAt;}
        for(const [id,v] of Object.entries(p.routeFacts||{}))if(!b.prefs.routeFacts[id]||v.updated>b.prefs.routeFacts[id].updated)b.prefs.routeFacts[id]=v;
        for(const [key,v] of Object.entries(p.eventProgress||{}))if(!b.prefs.eventProgress[key]||v.updated>b.prefs.eventProgress[key].updated)b.prefs.eventProgress[key]=v;
        if(p.brewAt>b.prefs.brewAt){b.prefs.brew=BrewRules.recipe(p.brew);b.prefs.brewAt=p.brewAt;}
        if(p.orderAt>b.prefs.orderAt || (!b.prefs.orderAt&&!b.prefs.order.length)){b.prefs.order=p.order.slice();b.prefs.orderAt=p.orderAt;}
        if(p.wishAt>b.prefs.wishAt || (!b.prefs.wishAt&&!b.prefs.wish)){b.prefs.wish=p.wish;b.prefs.wishAt=p.wishAt;}
      }
    });
  }
  return {practiceTracks,practiceRange,setWish,setOrder,setBrew,id,today,shift,dayDelta,dateLabel,dateOK,sessionOK,sessionName,usableURL,types,subjects,stages,phases,deliveryStates,interviewStates,colors,empty,school,exam,task,assess,validateBook,read,change,select,save,remove,removeSchools,merge,hasBook,carryPrevious,beginRehearsal,get rehearsing(){return !!rehearsal},get mode(){return mode},get entryYear(){return yearFor(mode)},get bookKey(){return storageKey(mode,yearFor(mode))},get bookScope(){return storageKey(mode,yearFor(mode)).slice(prefix.length)},get issue(){return issue},prefix};
})();
