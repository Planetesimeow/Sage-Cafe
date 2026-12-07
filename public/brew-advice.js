'use strict';
window.BrewAdvice=(()=>{
  const K=Kazami,R=ScoreRules,B=BrewRules;
  const topics={
    '综合科目':['文综','指给我看，统计图里哪一栏变得最快？'],
    '数学 1':['数学 1','先挑一道函数题，把解法讲给我听？'],
    '数学 2':['数学 2','把数学 2 的那道错题翻出来，先和我说说第一步？'],
    '日本语':['EJU 日本语','今天读一小段日语，再试着概括成一句？'],
    '记述':['EJU 记述','先借你两行纸，一行写主张，一行写支持它的理由？'],
    '理科合计':['理科合计','挑一道上回失分的理科题看看？']
  };
  const under=(v,t)=>Number((t-v).toFixed(2));
  function canTakeEju(s,exams,day){
    const year=Number(day.slice(0,4)),month=day.slice(0,7),end=s.deadline?.slice(0,7);
    const terms=s.allSessions?[year+'-06',year+'-11',(year+1)+'-06',(year+1)+'-11']:s.sessions;
    return terms.some(term=>{
      if(term<month||(end&&term>end))return false;
      const recorded=exams.filter(e=>e.type==='EJU'&&e.session===term);
      if(recorded.some(e=>['已参加','已出分'].includes(e.phase)))return false;
      return !recorded.length||recorded.some(e=>!e.date||(e.date>=day&&(!s.deadline||e.date<=s.deadline)));
    });
  }
  function ideas(book,day=K.today(),demo=K.mode==='demo'){
    if(!book.prefs.brew?.active)return [];
    const result=B.ranking(book,book.prefs.brew,demo);
    const groups=window.UniversityDirectory?.rankedGroups(result,book);
    const ranked=groups?groups.filter(g=>g.rank&&g.rank<=3).flatMap(g=>g.items.filter(r=>r.score!==null).map(r=>({...r,rank:g.rank}))):result.ordered.filter(r=>r.rank<=3);
    const tips=[];
    for(const {school:record,rank} of ranked){
      const s=record.directory&&!record.deadline?{...record,deadline:DirectorySchedule.applicationEnd(record)}:record;
      if(['结束申请','入学手续完成','合格'].includes(s.stage))continue;
      const add=(key,line,priority)=>tips.push({key:s.id+'/'+key,line,priority,rank});
      const forthcoming=s.interview&&s.interview>=day&&s.interviewState!=='已参加';
      const practice=book.tasks.find(t=>t.schoolId===s.id&&!t.done&&t.kind==='practice'&&(t.topic==='学校面试'||/面试|面接/.test(t.title)));
      if(forthcoming){
        const confirmed=s.interviewState==='已获资格';
        add('interview/'+s.interview,(confirmed?s.name+'的面试在'+K.dateLabel(s.interview)+'。':s.name+'预告了'+K.dateLabel(s.interview)+'的面试。')+'等咖啡凉一点，用日语把志望理由说半分钟给我听？',confirmed&&K.dayDelta(s.interview,day)<=7?0:3);
      }else if(practice&&s.stage!=='等待结果'&&(!s.interview||(s.interview>=day&&s.interviewState!=='已参加'))){
        add('practice/'+practice.id,'你给'+s.name+'留了一次面试练习。先来一句「为什么想读这个学部」，我当你的第一位听众。',3);
      }
      const canStudy=s.stage==='准备出愿'&&(!s.deadline||s.deadline>day);
      const interviewOpen=s.stage!=='等待结果'&&(!s.interview||(s.interview>=day&&s.interviewState!=='已参加'));
      const reflection=book.tasks.filter(t=>{
        if(t.schoolId!==s.id||t.kind!=='practice'||!t.done||!t.next?.trim())return false;
        const stamp=(t.finished||t.updated||'').slice(0,10),age=K.dateOK(stamp)?K.dayDelta(day,stamp):Infinity;
        if(age<0||age>35)return false;
        return t.topic==='学校面试'?interviewOpen:canStudy&&(t.topic!=='EJU'||canTakeEju(s,book.exams,day));
      }).sort((a,b)=>(b.finished||b.updated||'').localeCompare(a.finished||a.updated||''))[0];
      if(reflection){
        const words=Array.from(reflection.next.trim()),excerpt=words.slice(0,30).join('')+(words.length>30?'…':'');
        add('reflection/'+reflection.id+'/'+excerpt,'上回为'+s.name+'练习时，你写了「'+excerpt+'」。今天从这里接着练，好吗？',2);
      }
      if(!canStudy)continue;
      for(const group of R.groups(s,book.exams)){
        if(group.state==='met'||group.reports.some(rep=>rep.matches.length))continue;
        for(const rep of group.reports){
          if(rep.key==='EJU'&&!canTakeEju(s,book.exams,day))continue;
          if(rep.key==='N1'&&s.n1To&&s.n1To<day)continue;
          if(rep.key==='TOEFL'&&s.ibtTo&&s.ibtTo<day)continue;
          const route=group.reports.length>1?'如果选用'+(rep.label||R.nameFor(rep.key,s))+'，':'';
          const official=rep.exam?.phase==='已出分';
          const eligible=rep.rows.filter(r=>['采用考次','认可考试日期','考试形式','出题语言'].includes(r.label)).every(r=>r.state==='met');
          if(official&&eligible){
            for(const row of rep.rows){
              if(row.state!=='below'||row.current==null||row.minimum==null)continue;
              const subject=row.label.replace(/分数$/,'');
              const topic=rep.key==='EJU'?topics[subject]:rep.key==='TOEFL'?['托福','翻开最近一份错题，挑最想补的一道？']:rep.key==='N1'?['N1','把昨天卡住的日语句子一起再读一遍？']:null;
              if(topic){
                if(rep.key==='EJU'&&['综合科目','数学 1','数学 2','日本语'].includes(subject)&&!rep.exam.subjects.includes(subject))continue;
                add(rep.key+'/'+subject+'/'+row.current+'/'+row.minimum,route+'离'+s.name+'的'+topic[0]+'要求还差 '+under(row.current,row.minimum)+' 分。'+topic[1],1);
              }else if(rep.key==='EJU'&&row.label==='指定科目合计'){
                add('sum/'+row.current+'/'+row.minimum,route+s.name+'看的几科合计还差 '+under(row.current,row.minimum)+' 分。把上次各科的错题摆出来，挑一科先练？',2);
              }
            }
          }
          if(rep.key==='EJU'&&!group.reports.some(x=>x.key!=='EJU'&&x.exam)&&(s.allSessions||s.sessions.length)){
            const sittings=book.exams.filter(e=>e.type==='EJU'&&e.phase==='已出分'&&(s.allSessions||s.sessions.includes(e.session))&&(s.lang==='不限'||e.lang===s.lang));
            for(const subject of s.subjects.filter(k=>['数学 1','数学 2','综合科目'].includes(k))){
              if(sittings.some(e=>e.subjects.includes(subject)&&R.has(e.scores[subject])))continue;
              const [label,invitation]=topics[subject];
              add('missing/'+subject,route+s.name+'的'+label+'还没有可对照的成绩。'+invitation,4);
            }
          }
        }
      }
    }
    return tips.sort((a,b)=>a.priority-b.priority||a.rank-b.rank);
  }
  const delay=19000,duration=15000,cooldown=9*60000;
  let card,key='',base='',spoken=false,seen=false,timer,ending,observer,current=null,quietUntil=0,activeBook='';
  const memory=new Map();
  function history(){
    const tag=(window.CafeAccount?.cacheKey('asides.')||'sage-cafe.shiori-asides.v1.')+K.mode;
    if(!memory.has(tag)){
      let v;try{v=JSON.parse(sessionStorage.getItem(tag));}catch{}
      memory.set(tag,{at:Number(v?.at)||0,day:typeof v?.day==='string'?v.day:'',used:Array.isArray(v?.used)?v.used.filter(x=>typeof x==='string'):[]});
    }
    const h=memory.get(tag);if(h.day!==K.today()){h.day=K.today();h.used=[];}
    return [tag,h];
  }
  const allowed=()=>card?.isConnected&&seen&&!window.CafeTour?.active&&!document.hidden&&!document.querySelector('dialog[open]')&&!spoken&&window.Desk?.book.prefs.brew.active;
  function write(){
    const el=card?.querySelector('.reader-note');if(!el)return;
    const phrase=current?'“'+current.line+'”':base;
    if(el.textContent!==phrase)el.textContent=phrase;
    if(current)el.dataset.aside='true';else delete el.dataset.aside;
  }
  function dismiss(){clearTimeout(ending);current=null;write();}
  function arm(){
    clearTimeout(timer);timer=null;
    if(!allowed()){if(current)dismiss();return;}
    if(current)return;
    const [,h]=history();
    timer=setTimeout(offer,Math.max(delay,h.at+cooldown-Date.now(),quietUntil-Date.now()));
  }
  function offer(){
    timer=null;
    if(!allowed()){arm();return;}
    const [tag,h]=history(),tip=ideas(Desk.book).find(t=>!h.used.includes(t.key));
    if(!tip){quietUntil=Date.now()+3*60000;arm();return;}
    h.at=Date.now();h.used.push(tip.key);
    try{sessionStorage.setItem(tag,JSON.stringify(h));}catch{}
    current=tip;write();ending=setTimeout(()=>{dismiss();arm();},duration);
  }
  function detach(){
    clearTimeout(timer);timer=null;clearTimeout(ending);observer?.disconnect();current=null;card=null;key='';seen=false;
  }
  function sync(next,scene,line,isReply){
    if(activeBook!==K.mode){activeBook=K.mode;quietUntil=0;}
    const changed=card!==next||key!==scene;
    base=line;spoken=isReply;
    if(changed){
      detach();card=next;key=scene;
      if('IntersectionObserver' in window){
        observer=new IntersectionObserver(entries=>{if(card!==next)return;seen=entries.at(-1).intersectionRatio>=.36;arm();},{threshold:[0,.36]});
        observer.observe(card);
      }else seen=true;
    }
    if(spoken&&current)dismiss();write();
    if(changed||spoken||(!current&&!timer))arm();
  }
  function interact(){if(!window.Desk?.book.prefs.brew.active)return;quietUntil=Date.now()+35000;if(current)dismiss();arm();}
  document.addEventListener('visibilitychange',arm);
  const sheet=document.getElementById('sheet');
  if(sheet)new MutationObserver(arm).observe(sheet,{attributes:true,attributeFilter:['open']});
  return {ideas,sync,detach,interact};
})();
