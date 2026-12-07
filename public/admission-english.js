'use strict';
window.AdmissionEnglish = (() => {
  const labels = {
    toefl_ibt:'TOEFL iBT', toefl_itp_level_1:'TOEFL ITP Level 1',
    toeic_lr:'TOEIC L&R', toeic_ip_lr:'TOEIC L&R IP',
    ielts:'IELTS', ielts_academic:'IELTS Academic', duolingo_english_test:'Duolingo English Test',
    eiken:'实用英语技能检定（英检）', gtec:'GTEC', gtec_3_skills:'GTEC 三技能',
    gtec_for_students:'GTEC for STUDENTS', gtec_4_skills:'GTEC 四技能', gtec_cbt:'GTEC CBT（旧制）',
    teap_4_skills:'TEAP 四技能', teap_cbt_4_skills:'TEAP CBT 四技能', cambridge_english:'剑桥英语资格考试'
  };
  const familyOf = id => id.split('_')[0];
  const numeric = value => (typeof value === 'number' || typeof value === 'string' && value.trim() !== '') &&
    Number.isFinite(Number(value)) && Number(value) >= 0;
  const dayOK = day => typeof day === 'string' && /^\d{4}-\d\d-\d\d$/.test(day) &&
    Number.isFinite(Date.parse(day+'T12:00:00Z')) && new Date(day+'T12:00:00Z').toISOString().slice(0,10) === day;
  const row = (label,expected,actual,state) => ({label,expected,actual:String(actual),state});
  const manual = (label,expected,exam,actual) => row(label,expected,actual || (exam?'尚待对照成绩单':'尚无考次'),exam?'unknown':'missing');
  const noExam = '尚无考次';
  const scaleName = {band_6:'1–6',points_120:'0–120'};
  const fold = name => String(name || '').normalize('NFKC').toLowerCase().replace(/&|＆/g,'and')
    .replace(/級/g,'级').replace(/準/g,'准').replace(/公開/g,'公开').replace(/試験/g,'考试').replace(/試/g,'试')
    .replace(/學/g,'学').replace(/術/g,'术').replace(/類/g,'类').replace(/檢/g,'检').replace(/實/g,'实')
    .replace(/[®™\s（）()\[\]【】\/·・.,，:：_‐‑–—-]/g,'');

  // Only exam names and an explicit, finite set of qualifiers constitute form evidence.
  // Notes, incidental words and unrecognized suffixes cannot confirm eligibility.
  const aliases = {
    toefl:['toefl','托福','トーフル'], toeic:['toeic','托业','托業','トーイック'], ielts:['ielts','雅思'],
    eiken:['実用英語技能検定','实用英语技能检定','实用英語技能検定','eiken','英検','英检'],
    duolingo:['duolingoenglishtest','多邻国英语测试','多邻国英语考试','多邻国英语测验','det'],
    gtec:['gtec'], teap:['teap'], cambridge:['cambridgeenglishqualifications','cambridgeenglish','剑桥英语资格考试','剑桥英语']
  };
  const qualifierNames = {
    academic:['academicmodule','academic','学术类','学术','a类','アカデミックモジュール','アカデミック'],
    general:['generaltraining','培训类','培训','g类','ジェネラル・トレーニング'],
    full:['完整四科','完整考次','一次全科','四科同场','非单科重考','非单项重考','非osr','nonosr','withoutoneskillretake','withoutosr','fulltest','fullsitting','全科','四科'],
    osr:['oneskillretake','osr','单科重考','单项重考','单科重测'],
    center:['testcentre','testcenter','atcentre','atcenter','inperson','考点版','考点','考场版','考场','线下','紙筆','纸笔考试','纸笔','纸考','会場','cdi'],
    computer:['computerbased','computer','机考'],
    online:['ieltsonline','online','atwhereyoulive','家庭版','在家','线上版','线上','网考'],
    lr:['listeningandreadingtest','listeningandreading','listeningreading','landr','lr','听读考试','听读','听力与阅读'],
    ip:['institutionalprogram','institutionalprogramme','団体特別受験制度','团体特别考试','团体考试','团体','ip'],
    public:['公开考试','公开测试','公开考次','公开テスト','publicprogram','publictest','public','非ip','nonip','公开'],
    itp1:['itplevel1','itp一级','itp1级','itp1'], itp:['itp'], ibt:['ibt'],
    official:['officialscorecertificate','officialscore','official','官方成绩','官方','検定版','检定版'],
    ordinary:['普通成绩','普通','通常スコア','ordinaryscore','ordinary'],
    cbt:['cbt'], scbt:['scbt'], sinterview:['sinterview'], traditional:['従来型','传统型','传统'],
    three:['3skills','3skill','3技能','三技能','三项'], four:['4skills','4skill','4技能','四技能','四项'],
    students:['forstudents'], cse:['csescore','cse'], scale:['englishscale','scale','量表分'],
    pass:['已合格','合格证书','合格証明書','合格','passed','pass'], fail:['不合格','未合格','未通过','failed'],
    g1:['grade1','1级','一级'], pre1:['gradepre1','pre1','准1级','准一级'],
    g2:['grade2','2级','二级'], pre2plus:['gradepre2plus','pre2plus','准2级plus','准2级+','准二级plus'],
    pre2:['gradepre2','pre2','准2级','准二级'], g3:['grade3','3级','三级'], g4:['grade4','4级','四级'], g5:['grade5','5级','五级'],
    invalid:['模拟考试','模拟','模考','模擬','练习','练习题','practice','mock','sample','prediction','预测','非正式','unofficial','essentials','bridge','青少年','junior','iba','speakingandwriting','sandw','单项成绩','reading','listening']
  };
  function dictionary(words){
    return Object.entries(words).flatMap(([id,names])=>names.map(name=>[fold(name),id]))
      .sort((a,b)=>b[0].length-a[0].length);
  }
  const familyWords=dictionary(aliases), qualifierWords=dictionary(qualifierNames);
  const conflicts=[['academic','general'],['full','osr'],['public','ip'],['center','online'],['official','ordinary'],['pass','fail'],['three','four']];
  const grades=['g5','g4','g3','pre2','pre2plus','g2','pre1','g1'];
  function description(exam){
    if(exam?.type==='TOEFL')return {family:'toefl',flags:new Set(['ibt']),native:true,remainder:''};
    if(exam?.type!=='其他')return null;
    let text=fold(exam.examName);
    const family=familyWords.find(([word])=>text.startsWith(word));
    if(!family)return null;
    text=text.slice(family[0].length);
    const flags=new Set();
    while(text){
      const part=qualifierWords.find(([word])=>text.startsWith(word));
      if(!part)break;
      flags.add(part[1]);text=text.slice(part[0].length);
    }
    const conflict=conflicts.some(pair=>pair.every(v=>flags.has(v)))||grades.filter(v=>flags.has(v)).length>1;
    return {family:family[1],base:family[0],flags,remainder:text,conflict,native:false};
  }

  function closeOf(route){
    const events=route.events||[];
    const close=events.find(e=>e.code==='web_close'||e.code==='application_closes')||
      events.find(e=>e.code==='documents_arrive'||e.code==='hand_delivery_close');
    const day=close?.at?.slice(0,10);
    return dayOK(day)?day:'';
  }
  function yearsBefore(day,years){
    const year=Number(day.slice(0,4))-years, result=String(year).padStart(4,'0')+day.slice(4);
    return dayOK(result)?result:result.slice(0,8)+'28';
  }
  function dates(option,route,exam){
    const day=exam?.date, valid=dayOK(day), close=closeOf(route);
    let from=option.test_on_or_after||'',to=option.test_on_or_before||'';
    const years=option.valid_within_years_of_application_close;
    if(years){
      if(!close||!Number.isInteger(years)||years<=0)
        return [manual('认可考试日期','按本路线出愿截止日回溯 '+years+' 年',exam,'截止日待核对')];
      from=[from,yearsBefore(close,years)].sort().at(-1);
      to=[to,close].filter(Boolean).sort()[0];
    }
    const expected=from&&to?from+' 至 '+to:from?from+' 起':to?'截至 '+to:'登记正式考试日期';
    const state=!exam?'missing':!valid?'unknown':from&&day<from||to&&day>to?'below':'met';
    const lines=[row(from||to?'认可考试日期':'考试日期',expected,valid?day:exam?'日期待核对':noExam,state)];
    // A result from after application cannot establish the qualification at submission.
    // Do not invent an institution-wide validity period where only a lower bound is published.
    if(valid&&close&&day>close&&(!to||close<to))
      lines.push(row('本轮出愿截止','最迟 '+close+' 出愿时已有成绩',day+' 才考试','below'));
    if(valid&&exam.phase==='已出分'&&window.Kazami?.today&&day>Kazami.today())
      lines.push(manual('成绩日期','以已经举行的考试及正式报告为准',exam,'考试日期尚未到'));
    return lines;
  }

  const validBand=(value,low,max,step)=>numeric(value)&&Number(value)>=low&&Number(value)<=max&&Number.isInteger(Number(value)/step);
  function scoreLine(label,gate,value,actual,ready){
    const min=gate?.value;
    const expected=gate?'至少 '+min:'有正式成绩，校方未设固定最低分';
    if(value==null)return row(label,expected,actual,ready?'unknown':'missing');
    return {...row(label,expected,actual,gate&&value<min?'below':'met'),current:value,...(gate?{minimum:min}:{})};
  }
  function ibtScore(option,exam){
    const gates=option.minimum_any_of||[],ranges=option.minimum_test_date_ranges||[];
    let accepted=gates;
    if(ranges.length){
      const range=dayOK(exam?.date)&&ranges.find(r=>(!r.start||exam.date>=r.start)&&(!r.end||exam.date<=r.end));
      if(!range)return manual('托福总分','按考试日期选用校方规定的分制和门槛',exam);
      accepted=gates.filter(g=>g.scale===range.scale);
      if(!accepted.length)return manual('托福总分','核对该考试日期适用的门槛',exam);
    }
    const gateText=accepted.map(g=>g.value+'（'+(scaleName[g.scale]||g.scale)+'）').join(' 或 ');
    if(!accepted.length&&option.numeric_minimum_status!=='any_score_accepted'||
      accepted.some(g=>g.operator!=='gte'||g.metric!=='overall'||!numeric(g.value)||!scaleName[g.scale]))
      return manual('托福总分','核对校方正式总分标准',exam);
    const goal=gateText?'至少 '+gateText:'有正式单次成绩，校方未设固定最低分';
    if(!exam||exam.phase!=='已出分')return row('托福总分',goal,exam?.phase||noExam,'missing');
    if(!Object.values(scaleName).includes(exam.scale))return manual('托福总分',goal,exam,'报告分制待核对');
    const native=exam.scale==='1–6'?'band_6':'points_120',alternate=native==='band_6'?'points_120':'band_6';
    const modes=option.score_types||[];
    const values=[];
    function add(field,scale,source){
      const raw=exam[field];if(!validBand(raw,scale==='band_6'?1:0,scale==='band_6'?6:120,scale==='band_6'?.5:1))return;
      const gate=accepted.find(g=>g.scale===scale);
      if(!accepted.length||gate)values.push({value:Number(raw),scale,source,gate});
    }
    if(modes.includes('test_date')){add('score',native,'单次');if(accepted.length)add('alternate',alternate,'报告对照分');}
    if(modes.includes('mybest'))add('best',native,'MyBest');
    if(!values.length){
      const cross=accepted.length&&accepted.every(g=>g.scale!==native);
      return manual('托福总分',goal,exam,cross?'请补录成绩单所列另一分制的单次总分':'缺少适用的正式成绩或分制需核对');
    }
    const v=values.find(x=>!x.gate||x.value>=x.gate.value)||values[0];
    const item=scoreLine('托福总分',v.gate,v.value,v.value+'（'+v.source+'，'+scaleName[v.scale]+' 分制）',true);
    item.expected=goal;return item;
  }

  // Scales explicitly identifiable from a submitted score. Historical GTEC variants and
  // Cambridge examinations have several possible maxima: do not treat an arbitrary scale as official.
  const scales={
    band_9:{max:[9],low:1,step:.5},points_990:{max:[990],low:10,step:5},
    det:{max:[160],low:10,step:5},itp_level_1:{max:[677],low:310},
    teap:{max:[400],low:80},teap_cbt:{max:[800]},
    gtec_4_skills:{max:[840,1080,1280,1400]},gtec_3_skills:{max:[810]},
    gtec_legacy_cbt:{max:[1400]},cambridge_scale:{max:[150,170,190,210,230],low:80}
  };
  function otherScore(option,exam){
    const gates=option.minimum_any_of||[];
    const gate=gates[0], byTest={ielts_academic:'band_9',ielts:'band_9',toeic_lr:'points_990',toeic_ip_lr:'points_990',duolingo_english_test:'det'};
    const scale=scales[gate?.scale||byTest[option.test]];
    if(!scale||gates.length>1||gate&&(gate.operator!=='gte'||gate.metric!=='overall'||!numeric(gate.value))||
      !gate&&option.numeric_minimum_status!=='any_score_accepted')return manual('正式总分','按校方认可的考试与分制核对',exam);
    const ready=exam?.phase==='已出分', max=Number(exam?.maxScore);
    if(!ready)return scoreLine('正式总分',gate,null,exam?.phase||noExam,false);
    const valid=scale.max.includes(max)&&validBand(exam.score,scale.low||0,max,scale.step||1);
    const actual=valid?exam.score+' / '+max:!scale.max.includes(max)?'请核对成绩单满分（已录 '+(exam.maxScore||'—')+'）':'正式总分缺失或不符合该分制';
    return scoreLine('正式总分',gate,valid?Number(exam.score):null,actual,true);
  }

  function formRows(option,exam,desc,options){
    const id=option.test,flags=desc?.flags||new Set(),family=familyOf(id),lines=[];
    const check=(label,expected,yes,no,reason)=>lines.push(row(label,expected,exam?reason||exam.examName||exam.format:noExam,
      !exam?'missing':no?'below':yes?'met':'unknown'));
    if(desc?.remainder||desc?.conflict)lines.push(manual('考试名称','按正式考试类型、版本及形式辨认',exam,'名称含未确认或互相矛盾的说明'));
    if(flags.has('invalid'))check('成绩类别','正式且属于该考试的成绩',false,true,'练习成绩、单项或其他考试不适用');
    if(id==='toefl_ibt'){
      if(exam&&!desc.native){lines.push(manual('考试资料','在 TOEFL iBT 类型中记录形式、分制与单次成绩',exam));return lines;}
      const mode=exam?.format==='考场版'?'test_center':exam?.format==='家庭版'?'home_edition':'';
      const allowed=option.verified_delivery_modes||[], denied=option.excluded_modes||[];
      const names=allowed.map(m=>({test_center:'考场版',home_edition:'家庭版'})[m]||m);
      check('托福形式',names.join(' / ')+(option.unlisted_delivery_mode==='needs_confirmation'?'，其他形式须向校方核对':''),
        !!mode&&allowed.includes(mode),!!mode&&denied.includes(mode),exam?.format||'形式待核对');
      const scoreTypes=option.score_types||[];
      lines.push(row('认可成绩',scoreTypes.includes('mybest')?'单次或报告列出的 MyBest':'仅正式单次成绩',
        !exam?noExam:exam.phase!=='已出分'?exam.phase:scoreTypes.includes('mybest')&&numeric(exam.best)?'已录报告 MyBest':numeric(exam.score)?'已录单次总分':'单次总分待核对',
        !exam||exam.phase!=='已出分'?'missing':numeric(exam.score)||scoreTypes.includes('mybest')&&numeric(exam.best)?'met':'unknown'));
      return lines;
    }
    if(family==='ielts'){
      const academicOnly=id==='ielts_academic', modules=option.supported_modules||[];
      const accepted=academicOnly?flags.has('academic'):flags.has('academic')&&modules.includes('academic')||flags.has('general')&&modules.includes('general_training');
      check('雅思类别',academicOnly?'学术类（Academic）':'学术类或培训类',accepted,academicOnly&&flags.has('general'));
      if(option.excluded_modes?.includes('one_skill_retake'))check('雅思考次','同次完整考试（不采用 One Skill Retake）',
        flags.has('full'),flags.has('osr'),flags.has('osr')?'单科重考':flags.has('full')?'完整考次':'请确认全科或单科重考');
      if(option.excluded_modes?.includes('ielts_online'))check('雅思形式','考点考试（不采用 IELTS Online）',
        flags.has('center'),flags.has('online'),flags.has('online')?'IELTS Online':flags.has('center')?'考点考试':'请确认考点或 IELTS Online');
      else if(flags.has('online'))lines.push(manual('雅思形式','本路线未明确列出 IELTS Online，向校方核对',exam,'IELTS Online'));
      if(flags.has('osr')&&!option.excluded_modes?.includes('one_skill_retake'))
        lines.push(manual('雅思考次','本路线未明确列出单科重考，向校方核对',exam,'单科重考'));
    }else if(family==='toeic'){
      check('托业类别','Listening & Reading',flags.has('lr'),flags.has('invalid'),flags.has('lr')?'L&R':'听读类别待核对');
      const ip=id==='toeic_ip_lr';
      check('施考方式',ip?'IP 团体特别考试':'公开考试',flags.has(ip?'ip':'public'),flags.has(ip?'public':'ip'),
        flags.has('ip')?'IP 团体特别考试':flags.has('public')?'公开考试':'请确认公开考试或 IP');
    }else if(id==='toefl_itp_level_1'){
      check('托福类别','TOEFL ITP Level 1',flags.has('itp1'),!!desc?.native);
    }else if(family==='gtec'){
      const cbtLater=flags.has('cbt')&&options.some(o=>o.after_that_date_rule===id&&o.test_on_or_before&&dayOK(exam?.date)&&exam.date>o.test_on_or_before);
      const specific={gtec_3_skills:'three',gtec_for_students:'students',gtec_cbt:'cbt'};
      if(specific[id])check('GTEC 类别',labels[id],flags.has(specific[id]),flags.has('four'));
      if(id==='gtec_4_skills')check('GTEC 类别','四技能（含适用日期后的 CBT）',flags.has('four')||cbtLater,flags.has('three')||flags.has('students'));
      if(option.allowed_formats)check('GTEC 形式','检定版或 CBT',flags.has('official')||flags.has('cbt'),flags.has('ordinary'));
      if(option.official_score_only)check('成绩类别','Official Score',flags.has('official'),flags.has('ordinary'));
      if(option.ordinary_score_condition&&!flags.has('official'))lines.push(manual('成绩类别及主办方','官方成绩，或由本人在籍学校实施的普通成绩',exam));
    }else if(family==='cambridge'&&exam){
      const qualification=desc.base==='cambridgeenglishqualifications'||desc.base==='剑桥英语资格考试';
      if(!qualification)lines.push(manual('考试种类','Cambridge English Qualifications 资格考试',exam,'具体资格考试名称待核对'));
    }else if(family==='teap'){
      const cbt=id==='teap_cbt_4_skills';
      check('TEAP 类别',labels[id],flags.has('four')&&flags.has('cbt')===cbt,flags.has('three')||!cbt&&flags.has('cbt'));
      if(flags.has('cse'))check('成绩类别','TEAP 的正式量表总分',false,true,'记录为 CSE 分数');
    }
    if(option.conditional_on)lines.push(manual('团体考试主办方','以成绩证明书核实由本人在籍学校实施',exam));
    return lines;
  }

  function gradeRows(option,exam,desc){
    const flags=desc?.flags||new Set(), grade=grades.find(x=>flags.has(x)), min={pre_1:'pre1',pre_2:'pre2'}[option.minimum_grade];
    const name={g5:'5 级',g4:'4 级',g3:'3 级',pre2:'准 2 级',pre2plus:'准 2 级 Plus',g2:'2 级',pre1:'准 1 级',g1:'1 级'};
    const expected=min?name[min]+'或以上的合格证书':'任一级别的合格证书',ready=exam?.phase==='已出分';
    let state=!ready?'missing':flags.has('fail')?'below':!grade||!flags.has('pass')?'unknown':min&&grades.indexOf(grade)<grades.indexOf(min)?'below':'met';
    if(option.minimum_grade&&!min)state='unknown';
    const actual=!exam?noExam:!ready?exam.phase:flags.has('fail')?'不合格':grade?name[grade]+(flags.has('pass')?'合格':'，合格结果待核对'):'请核对取得级别和合格证书';
    const lines=[row('英检级别',expected,actual,state)];
    if(option.allowed_formats){
      const allowed={traditional:'traditional',cbt:'cbt',s_cbt:'scbt',s_interview:'sinterview'};
      const known=option.allowed_formats.some(f=>flags.has(allowed[f]));
      lines.push(row('英检形式','传统型、CBT、S-CBT 或 S-Interview',exam?(known?'已记录认可形式':'请核对考试形式'):noExam,!exam?'missing':known?'met':'unknown'));
    }
    return lines;
  }

  const optionKeys=new Set(['test','metric','numeric_minimum_status','minimum_any_of','minimum_test_date_ranges','score_types',
    'verified_delivery_modes','unlisted_delivery_mode','excluded_modes','test_on_or_after','test_on_or_before','valid_within_years_of_application_close',
    'supported_modules','minimum_grade','allowed_formats','conditional_on','official_score_only','ordinary_score_condition','after_that_date_rule','evidence']);
  const proofBySource={
    'utokyo-guide-2027':{
      toefl_ibt:'须由 ETS 电子直送，并提交能确认东京大学代码 9259 和 16 位预约编号的材料。',
      ielts_academic:'须由考试机构电子直送，并附校方要求的直送凭据。'
    },
    'ycu-guide-2027':{
      toefl_ibt:'出愿前向 ETS 办理直送，并附本人 Test Taker Score Report。',
      ielts_academic:'出愿前办理 TRF 直送，并附本人成绩单副本或 eTRF 打印件。',
      toeic_lr:'提交带二维码的官方成绩证明，未发行该凭证的考区按要项提交规定的原件。',
      eiken:'按英检证书种类登记共享资料，并附校方指定的打印件。报名资格所列级别及 CSE 例外须对照要项。',
      gtec:'提交大学提交用 Official Score Certificate，并填写资格核对表。'
    },
    'rit-guide-2027':{
      toefl_ibt:'在网申系统填写预约编号，并提交本人的 Test Taker Score Report。',
      ielts_academic:'提交 Test Report Form，并在网申系统填写成绩报告编号。',
      toeic_lr:'提交正式成绩证明或电子版正式成绩证明。',
      eiken:'提交合格证书。使用数字证书者还须上传预览 PDF 并填写共享码。',
      duolingo_english_test:'提交官方认证证书，并在出愿期限内使大学可在线查看成绩。'
    }
  };
  function proofFor(route,option){
    const specific=proofBySource[route.sourceId]?.[option.test],policy=route.scores?.english?.proof_policy_zh;
    const note=specific||policy||'按校方要项核对并提交本场考试的正式成绩证明。';
    const arrival=route.events?.find(e=>e.code==='english_direct_arrive');
    return arrival?.at?note+' 电子成绩到校截止 '+arrival.at.slice(0,10)+'。':note;
  }
  function evidence(route){
    const native=route.scores?.english?.evidence||[];
    const extra=route.sourceId==='rit-guide-2027'?[{source_id:route.sourceId,pdf_pages:[14]}]:[];
    return native.length?[...native,...extra]:(route.evidence||[]);
  }
  function applicable(option,desc){
    const id=option.test;
    if(!desc||desc.family!==familyOf(id))return false;
    if(id==='toefl_ibt')return desc.native||!desc.flags.has('itp')&&!desc.flags.has('itp1');
    if(id==='toefl_itp_level_1')return !desc.native&&!desc.flags.has('ibt');
    if(id==='toeic_ip_lr')return !desc.flags.has('public');
    return true;
  }
  function evaluate(s,route,option,exam,desc,application){
    const options=route.scores.english.options||[],id=option.test;
    const conditions=dates(option,route,exam);
    conditions.push(...formRows(option,exam,desc,options));
    if(id==='eiken')conditions.push(...gradeRows(option,exam,desc));
    else if(id==='toefl_ibt'){
      conditions.push(ibtScore(option,desc&&!desc.native?null:exam));
    }else conditions.push(otherScore(option,exam));
    if(!labels[id]||Object.keys(option).some(key=>!optionKeys.has(key))||
      option.conditional_on&&option.conditional_on!=='administered_by_enrolled_school'||
      option.ordinary_score_condition&&option.ordinary_score_condition!=='administered_by_enrolled_school'){
      conditions.push(manual('其他校方条件','对照原要项核实本考试的附加条件',exam));
    }
    const proofNotes=[proofFor(route,option)];
    if(application){
      const bound=exam&&id==='toefl_ibt'&&exam.id===s.toeflId&&s.sent&&s.sent!=='待办理';
      const actual=bound?'此托福考次的送分状态为「'+s.sent+'」，仍须核对日期及规定附件':'尚未逐项登记该考次的送分及规定附件';
      conditions.push(manual('出愿凭据',proofNotes[0],exam,exam?actual:noExam));
    }
    const state=!exam?'missing':conditions.some(r=>r.state==='below')?'below':exam.phase!=='已出分'?'missing':
      conditions.some(r=>r.state==='unknown')?'unknown':conditions.some(r=>r.state==='missing')?'missing':'met';
    return {key:id==='toefl_ibt'?'TOEFL':'english:'+id,optionId:id,label:labels[id]||id,exam,rows:conditions,state,
      pass:state==='met',met:conditions.filter(r=>r.state==='met').length,proofNotes,evidence:evidence(route)};
  }
  const order={met:0,unknown:1,missing:2,below:3};
  function optionReport(s,route,option,records,application){
    const pool=records.filter(x=>applicable(option,x.desc)).map(x=>evaluate(s,route,option,x.exam,x.desc,application))
      .sort((a,b)=>order[a.state]-order[b.state]||Number(b.exam.phase==='已出分')-Number(a.exam.phase==='已出分')||
        b.met-a.met||String(b.exam.date||'').localeCompare(String(a.exam.date||''))||String(b.exam.updated||'').localeCompare(String(a.exam.updated||'')));
    const bound=option.test==='toefl_ibt'&&pool.find(x=>x.exam.id===s.toeflId);
    // In the score view any genuinely usable score satisfies an alternative; in the
    // application view honor an explicitly bound TOEFL attempt for this school.
    const best=(application&&bound)||pool[0]||evaluate(s,route,option,null,null,application);
    return {...best,selected:bound&&best.exam===bound.exam?bound.exam:undefined,matches:pool.filter(r=>r.pass).map(r=>r.exam)};
  }
  function canonical(value){
    if(Array.isArray(value))return value.map(canonical).sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
    if(!value||typeof value!=='object')return value;
    return Object.fromEntries(Object.keys(value).filter(k=>k!=='evidence').sort().map(k=>[k,canonical(value[k])]));
  }
  function signature(route,records){
    const rule=route.scores?.english,options=rule?.options||[],close=closeOf(route);
    const relative=options.some(o=>o.valid_within_years_of_application_close)?close:'';
    // Identical published rules share a card. Split when an actual recorded exam was
    // taken between the two rounds' submission deadlines, or the relative window differs.
    const late=close?records.filter(x=>dayOK(x.exam.date)&&x.exam.date>close&&options.some(o=>
      applicable(o,x.desc)&&(!o.test_on_or_before||close<o.test_on_or_before))).map(x=>x.exam.date).sort():[];
    const submission=route.events?.find(e=>e.code==='english_direct_arrive')?.at||'';
    return JSON.stringify([canonical(rule||{}),relative,late,submission]);
  }
  function routeLabel(route){
    const parts=[route.unit,route.route,route.roundLabel!=='本轮'?route.roundLabel:''].filter(Boolean);
    return parts.join(' · ')||route.id;
  }
  function summarize(reports,state){
    const report=reports.find(r=>r.state===state&&r.exam);
    if(!report)return state==='unknown'?'参见校方要项核对本路线的英语要求':'请补录'+(reports.length<=3?' '+reports.map(r=>r.label).join(' 或 '):'一项校方认可的英语成绩（共 '+reports.length+' 种选择）');
    const date=dayOK(report.exam.date)?report.exam.date:'';
    if(state==='met'){
      const score=report.rows.find(r=>r.label==='托福总分'||r.label==='正式总分'||r.label==='英检级别');
      return [report.label,score?.actual,date].filter(Boolean).join(' · ');
    }
    const issue=report.rows.find(r=>r.state===state);
    return [report.label,issue?.label,issue?.actual,issue?.state==='below'?issue.expected:''].filter(Boolean).join(' · ');
  }
  function groups(s,exams,application=false){
    if(!s?.directory||s.customRequirements||!window.DirectorySchedule)return [];
    const routes=DirectorySchedule.linksFor(s);
    if(!routes.length)return [];
    // ScoreRules already supplies this item, including the Hitotsubashi date-specific scale.
    if(s.toefl&&routes.every(r=>r.scores?.english?.options?.length===1&&r.scores.english.options[0].test==='toefl_ibt')
      &&routes.every(r=>JSON.stringify(r.scores.english)===JSON.stringify(routes[0].scores.english)))return [];
    const records=(Array.isArray(exams)?exams:[]).map(exam=>({exam,desc:description(exam)})).filter(x=>x.desc);
    const grouped=new Map();
    for(const route of routes){
      if(route.scores?.english?.requirement==='not_required')continue;
      const sig=signature(route,records);
      if(!grouped.has(sig))grouped.set(sig,[]);
      if(!grouped.get(sig).some(r=>r.id===route.id))grouped.get(sig).push(route);
    }
    return Array.from(grouped.values(),batch=>{
      const route=batch[0],rule=route.scores?.english,options=rule?.options||[];
      const reports=options.map(o=>optionReport(s,route,o,records,application));
      if(rule?.requirement!=='one_of'||rule.option_coverage!=='complete'||!reports.length){
        const review=row('已收录要求','核对校方英语证明的完整条件','此路线的规则尚不完整','unknown');
        if(!reports.length)reports.push({key:'english:unverified',optionId:null,label:'英语证明',exam:null,rows:[review],
          state:'unknown',pass:false,met:0,selected:undefined,matches:[],proofNotes:[],evidence:evidence(route)});
        else for(const r of reports){r.rows.push(review);r.pass=false;r.state='unknown';r.matches=[];}
      }
      const observed=reports.filter(r=>r.exam),states=observed.length?observed.map(r=>r.state):reports.map(r=>r.state);
      const state=Object.keys(order).find(k=>states.includes(k))||'unknown';
      const routeIds=batch.map(r=>r.id),routeLabels=batch.map(routeLabel);
      const shortLabels=batch.map(r=>{
        const others=routes.filter(other=>!routeIds.includes(other.id));
        return [r.roundLabel!=='本轮'&&r.roundLabel,r.unit,r.route].find(value=>value&&
          others.every(other=>![other.roundLabel,other.unit,other.route].includes(value)))||routeLabel(r);
      });
      const tag=routeIds.length<routes.length?' · '+[...new Set(shortLabels)].join(' / '):'';
      const title=(reports.length>1?'英语证明（择一）':reports[0].label)+tag;
      const refs=Array.from(new Map(batch.flatMap(evidence).map(ref=>[JSON.stringify(ref),ref])).values());
      const notes=[...new Set([rule?.proof_policy_zh,...reports.flatMap(r=>r.proofNotes)].filter(Boolean))];
      return {title,state,reports,routeIds,routeLabels,summary:summarize(reports,state),proofNotes:notes,evidence:refs};
    });
  }
  return {groups,familyOf:exam=>description(exam)?.family||''};
})();
