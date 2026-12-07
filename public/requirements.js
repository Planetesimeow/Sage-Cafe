'use strict';
window.ScoreRules = (() => {
  const standard=['EJU','TOEFL','N1'];
  const ejuLimits={'日本语':400,'记述':50,'综合科目':200,'数学 1':200,'数学 2':200,'理科合计':200};
  const sections=['语言知识','读解','听解'];
  const names={EJU:'EJU',TOEFL:'TOEFL iBT',N1:'JLPT N1'};
  const has=v=>v!=='' && v!=null && Number.isFinite(Number(v));
  const extraKey=name=>'extra:'+String(name||'').normalize('NFKC').trim().toLowerCase();
  const examKey=e=>e.type==='其他'?extraKey(e.examName):e.type;
  function extras(s){return Array.isArray(s.extras)?s.extras:[];}
  function keys(s){return [...standard.filter(k=>({EJU:s.eju,TOEFL:s.toefl,N1:s.n1})[k]),...extras(s).map(r=>extraKey(r.name))];}
  function nameFor(key,s){return names[key]||extras(s).find(x=>extraKey(x.name)===key)?.name||'其他标化';}
  const typeName=e=>e.type==='其他'?e.examName:names[e.type]||e.type;
  const scoreDate=e=>e?.date||e?.session||'';
  const newest=(a,b)=>scoreDate(b).localeCompare(scoreDate(a))||(b.updated||'').localeCompare(a.updated||'');
  function last(exams,key){const sorted=exams.filter(e=>examKey(e)===key).sort(newest);return sorted.find(e=>e.phase==='已出分')||sorted[0];}
  function n1Result(e){
    if(e.phase!=='已出分')return '待出分';
    const known=sections.map(k=>e.parts?.[k]).filter(has);
    if(e.result==='不合格'||(has(e.score)&&Number(e.score)<100)||known.some(v=>Number(v)<19))return '不合格';
    if(e.result==='合格'||(known.length===3&&has(e.score)&&Number(e.score)>=100))return '合格';
    return '合否待核对';
  }
  const line=(label,expected,actual,state)=>({label,expected,actual,state});
  function threshold(label,value,min,qualifier=''){
    return {...line(label,'至少 '+min+qualifier,has(value)?String(value)+qualifier:'未录入',
      !has(value)?'missing':Number(value)>=Number(min)?'met':'below'), current:has(value)?Number(value):null,minimum:Number(min)};
  }
  function dateLine(date,from,to){
    if(!from&&!to)return [];
    const rule=(from||'不限')+' 至 '+(to||'不限');
    return [line('认可考试日期',rule,date||'日期待定',!date?'unknown':(from&&date<from)||(to&&date>to)?'below':'met')];
  }
  function ejuRows(s,e,application){
    const official=e?.phase==='已出分';
    const ticket=application && s.proof==='准考证可出愿' && !!e?.ticket && e.phase!=='计划报考';
    const evidence=official||ticket;
    const subjects=e?.subjects||[], marks=e?.scores||{};
    const isScience=k=>['物理','化学','生物'].includes(k);
    const got=k=>isScience(k)?marks['理科合计']:marks[k];
    const accepted=s.allSessions||s.sessions.includes(e?.session);
    const rows=[line('采用考次',s.allSessions?'要项未限制考次':s.sessions.length?s.sessions.join(' / '):'待核对',e?.session||'尚无考次',
      !s.allSessions&&!s.sessions.length?'unknown':!e?.session?'missing':accepted?'met':'below')];
    if(s.subjects.length){
      const actual=s.subjects.map(k=>subjects.includes(k)?k+(official&&!isScience(k)&&has(got(k))?' '+got(k):''):k+'未报考');
      if(official&&s.subjects.some(k=>isScience(k)&&subjects.includes(k))&&has(marks['理科合计']))actual.push('理科合计 '+marks['理科合计']);
      const enough=s.subjects.every(k=>subjects.includes(k)),known=s.subjects.every(k=>has(got(k)));
      rows.push(line('指定科目',s.subjects.join('、'),e?actual.join('、'):'暂无成绩',!e?'missing':!enough?'below':evidence&&(application||known)?'met':'missing'));
    }
    if(s.electives.length){
      const taken=s.electives.filter(x=>subjects.includes(x)), scored=taken.filter(k=>has(got(k)));
      rows.push(line('自选科目',s.electives.join(' / ')+' 中选 '+s.electiveCount,taken.join('、')||'暂无',
        !e?'missing':taken.length<s.electiveCount?'below':evidence&&(application||scored.length>=s.electiveCount)?'met':'missing'));
    }
    if(!s.subjects.length&&!s.electives.length){
      const hasMin=has(s.jpMin)||has(s.sumMin)||Object.values(s.ejuMins||{}).some(has);
      if(s.anySubjects){
        const usable=application?evidence&&subjects.length>0:official&&Object.values(marks).some(has);
        rows.push(line('报考科目','要项未限定科目',subjects.join('、')||'暂无',usable?'met':'missing'));
      }else if(!hasMin)rows.push(line('指定科目','待核对','尚未登记校方要求','unknown'));
    }
    const relevant=[...s.subjects,...s.electives,...(s.sumParts||[]),...Object.keys(s.ejuMins||{}),...(s.anySubjects?subjects:[])];
    if(s.lang!=='不限'&&relevant.some(x=>x!=='日本语'&&x!=='记述'))rows.push(line('出题语言',s.lang,e?.lang||'待录入',!e?'missing':s.lang===e.lang?'met':'below'));
    const minimums={...s.ejuMins};if(has(s.jpMin))minimums['日本语']=s.jpMin;
    for(const [key,min] of Object.entries(minimums))if(has(min))rows.push(threshold(key+'分数',official?marks[key]:'',min));
    if(has(s.sumMin)){
      const parts=s.sumParts||[], complete=official && parts.length && parts.every(k=>has(marks[k]));
      const total=complete?parts.reduce((n,k)=>n+Number(marks[k]),0):'';
      const sum=threshold('指定科目合计',total,s.sumMin);
      sum.expected+='（'+(parts.join('＋')||'科目待核对')+'）';if(!parts.length)sum.state='unknown';rows.push(sum);
    }
    rows.push(line(application?'出愿凭据':'成绩凭据',application?s.proof:'同一考次的正式成绩',official?'已出分':e?.ticket?'已取得准考证，尚待出分':e?.phase||'尚未录入',evidence?'met':'missing'));
    return rows;
  }
  function ibtRows(s,e) {
    const official=e?.phase==='已出分',rows=dateLine(e?.date,s.ibtFrom,s.ibtTo);
    rows.push(line('考试形式',s.home?'考场版或家庭版':'考场版',e?.format||'暂无',!e?'missing':!e.format?'unknown':s.home||e.format==='考场版'?'met':'below'));
    if(e&&!e.scale)rows.push(line('成绩单分制','核对正式成绩单','分制待补','unknown'));
    let value='',source='单次';
    if(official){
      if(has(s.min)&&s.scale!==e.scale){value=e.alternate;source='报告对照分';}
      else{value=e.score;if(s.mybest && has(e.best)&&(!has(value)||Number(e.best)>Number(value))){value=e.best;source='MyBest';}}
    }
    const scale=has(s.min)?s.scale:e?.scale||s.scale;
    const r=has(s.min)?threshold('托福总分',value,s.min):line('正式成绩','提交正式分数',has(value)?value:'暂无',has(value)?'met':'missing');
    r.expected+=(has(s.min)?'（'+scale+' 分制）':'');if(has(value))r.actual=value+'（'+source+'，'+scale+' 分制）';
    if(official&&has(s.min)&&s.scale!==e.scale&&!has(value)){r.actual='需要报告所列的另一计分制总分';r.state='unknown';}
    rows.push(r);return rows;
  }
  function n1Rows(s,e){
    const result=e?n1Result(e):'尚未录入';const rows=dateLine(e?.date,s.n1From,s.n1To);
    rows.push(line('N1 资格','N1 合格',result,result==='合格'?'met':result==='不合格'?'below':result==='合否待核对'?'unknown':'missing'));
    if(has(s.n1Min))rows.push(threshold('N1 总分',e?.phase==='已出分'?e.score:'',s.n1Min));
    return rows;
  }
  function customRows(s,key,e){
    const req=extras(s).find(x=>extraKey(x.name)===key);if(!req)return [];
    const same=!!e&&Number(e.maxScore)===Number(req.max),value=e?.phase==='已出分'&&same?e.score:'';
    const item=has(req.min)?threshold(req.name+' 总分',value,req.min):line('正式成绩','已出分',has(value)?value:'未录入',has(value)?'met':'missing');
    item.expected+='（满分 '+req.max+'）';if(e&&!same){item.actual='记录的满分为 '+e.maxScore;item.state='unknown';}
    return [item];
  }
  function evaluate(s,key,exam,application){
    let rows;
    const official=window.DirectorySchedule?.scoreRows(s,key,exam);
    if(official?.min)s={...s,...official};
    if(key==='EJU')rows=ejuRows(s,exam,application);
    else if(key==='TOEFL')rows=ibtRows(s,exam);
    else if(key==='N1')rows=n1Rows(s,exam);
    else rows=customRows(s,key,exam);
    if(official?.review)rows.push(line('校方附加条件',official.review,'需要分项或原件核对','unknown'));
    const state=rows.some(r=>r.state==='below')?'below':rows.some(r=>r.state==='unknown')?'unknown':rows.some(r=>r.state==='missing')?'missing':'met';
    return {key,exam,rows,state,pass:state==='met',met:rows.filter(r=>r.state==='met').length};
  }
  const binding={EJU:'ejuId',TOEFL:'toeflId',N1:'n1Id'};
  function compare(s,key,exams,application=false){
    const pool=exams.filter(e=>examKey(e)===key).sort(newest).map(e=>evaluate(s,key,e,application));
    const successes=pool.filter(item=>item.pass);
    const selected=pool.find(item=>binding[key] && item.exam.id===s[binding[key]]);
    const best=pool.slice().sort((a,b)=>Number(b.pass)-Number(a.pass)||Number(b.exam.phase==='已出分')-Number(a.exam.phase==='已出分')||b.met-a.met||newest(a.exam,b.exam))[0];
    return {...(selected||best||evaluate(s,key,null,application)),selected:selected?.exam,matches:successes.map(item=>item.exam)};
  }
  const stateText={met:'已满足',below:'未满足',unknown:'待核对',missing:'待补成绩'};
  function assess(s,key,exams){
    if(!keys(s).includes(key))return {required:false,label:'未列为要求',pass:false,matches:[]};
    const result=compare(s,key,exams,true);
    const first=result.rows.find(r=>r.state===result.state);
    return {...result,required:true,label:result.pass?(result.selected?'已选用考次':'有可用考次'):!result.exam?'待录入考试':(first?.label||'要求')+' · '+stateText[result.state]};
  }
  function groups(s,exams){
    const reports=keys(s).map(key=>compare(s,key,exams));
    const grouped=reports.map(r=>({title:nameFor(r.key,s),state:r.state,reports:[r]}));
    if(s.jpAlternative&&s.eju&&s.n1){
      const jp=reports.filter(r=>['N1','EJU'].includes(r.key)),order=['met','unknown','missing','below'];
      grouped.splice(0,grouped.length,{title:'EJU 或 JLPT N1',state:order.find(x=>jp.some(r=>r.state===x)),reports:jp},
        ...grouped.filter(g=>!jp.includes(g.reports[0])));
    }
    if(s.directory&&!s.customRequirements&&!s.eju){
      const variants=new Map();
      for(const r of DirectorySchedule.linksFor(s)){
        if(!r.scores.eju?.required)continue;
        const key=JSON.stringify(r.scores.eju);
        if(!variants.has(key))variants.set(key,[]);
        variants.get(key).push(r.id);
      }
      for(const routes of variants.values()){
        const branch=Kazami.school({...s,directory:{...s.directory,routes}});
        const report=compare(branch,'EJU',exams),units=routes.map(id=>UniversityDirectory.offerings.get(id)?.unit||id);
        grouped.push({title:'EJU · '+[...new Set(units)].join('／'),state:report.state,reports:[report],scopeRoutes:routes});
      }
    }
    return grouped.concat(AdmissionEnglish.groups(s,exams));
  }
  function matchExam(s,e){
    const key=examKey(e);
    if(keys(s).includes(key))return assess({...s,ejuId:'',toeflId:'',n1Id:''},key,[e]);
    const reports=AdmissionEnglish.groups(s,[e]).flatMap(g=>g.reports).filter(r=>r.exam?.id===e.id);
    if(!reports.length)return null;
    const report=reports.find(r=>r.pass)||reports[0];
    return {...report,label:report.pass?'成绩可用于所选英语路线':stateText[report.state]+' · 英语证明'};
  }
  return {standard,names,sections,ejuLimits,has,extraKey,examKey,keys,nameFor,typeName,last,newest,n1Result,assess,compare,groups,matchExam,binding,stateText};
})();
