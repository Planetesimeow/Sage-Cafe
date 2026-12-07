'use strict';
window.AdmissionActions = (() => {
  // These labels record the applicant's own action. They never set an admission result.
  const rules = [
    [['web_close', 'application_closes'], 'web', '待网申', '已网申', 1],
    [['fee_close', 'fee_payment', 'second_fee'], 'payment', '待缴费', '已缴费', 2],
    [['first_enrolment_fee', 'second_enrolment_fee'], 'payment', '待缴入学手续费用', '已缴入学手续费用', 2],
    [['documents_arrive', 'enrollment_post'], 'arrival', '待确认材料送达', '已确认材料送达', 1],
    [['qualification_late_arrive'], 'arrival', '待补交并确认资格证明送达', '已确认资格证明送达', 1],
    [['postmark', 'first_enrolment_mail', 'second_enrolment_mail'], 'postmark', '待按有效邮戳寄出', '已按有效邮戳寄出', 1],
    [['hand_in', 'hand_delivery_close'], 'hand_delivery', '待现场递交', '已现场递交', 2],
    [['portfolio'], 'hand_delivery', '待现场提交作品', '已现场提交作品', 2],
    [['enrolment_close', 'enrolment_a', 'enrolment_b', 'enrollment'], 'enrollment', '待办入学手续', '已办妥入学手续', 2],
    [['enrollment_in_person'], 'enrollment', '待到校办入学手续', '已到校办妥手续', 2],
    [['enrolment_web_close'], 'web', '待登记入学手续', '已网上登记入学手续', 2],
    [['eligibility_inquiry'], 'inquiry', '待咨询出愿资格', '已向学校咨询', 2],
    [['select_eju_session'], 'selection', '待回复使用考次', '已回复使用考次', 2],
    [['toefl_send_request', 'toefl_dispatch_request'], 'score_request', '待向 ETS 申请送分', '已向 ETS 申请送分', 2],
    [['english_direct_arrive'], 'score_arrival', '待确认英语成绩到校', '已确认英语成绩到校', 2],
    [['gather', 'practical_check_in', 'exam_check_in'], 'check_in', '待到场', '已到场', 3],
    [['interview', 'interview_window'], 'interview', '待参加本人面试', '已参加面试', 4],
    [['written', 'first_exam', 'second_exam', 'exam', 'essay', 'practical'], 'exam', '待参加考试', '已参加考试', 4]
  ];

  const byCode = new Map(rules.flatMap(([codes, kind, pendingLabel, doneLabel, priority]) =>
    codes.map(code => [code, {kind, pendingLabel, doneLabel, priority}])
  ));
  const notices = new Map([
    ...['web_open', 'mail_open', 'paper_open', 'application_opens', 'enrolment_open'].map(code => [code, '校方开放办理']),
    ...['result', 'first_result', 'results', 'result_a', 'result_b'].map(code => [code, '校方公布结果']),
    ['provisional_b', '校方公布暂定结果'],
    ['ticket_dispatch', '校方寄出准考证'],
    ['first_result_dispatch', '校方寄送一审通知'],
    ['ticket_available', '准考证开放打印，考前须打印']
  ]);

  function notice(pendingLabel) {
    return {kind:'notice', actionable:false, key:'', priority:9, pendingLabel, doneLabel:'', tracksMail:false};
  }

  function fromSource(event, source) {
    return event.evidence?.some(ref => ref.source_id === source) === true;
  }

  function canTrackPost(event) {
    // 同一 must_arrive 也用于现场最迟入室、到校递交及电子直送，不能单凭此字段启用邮递。
    if (event.cutoff_type === 'hand_or_post_must_arrive') return true;
    if (event.cutoff_type !== 'must_arrive') return false;
    switch (event.code) {
      case 'documents_arrive':
        // 海洋大要项 PDF 26/33、东大 7/8、横滨市立 3、一桥 9/10/13。
        return ['kai-guide-2027','utokyo-guide-2027','ycu-guide-2027','hit-guide-2027']
          .some(source => fromSource(event, source)) || /邮寄/.test(event.label_zh || '');
      case 'enrollment_post':
        return true; // 一桥 PDF 18/19，须先符合邮寄手续条件。
      case 'qualification_late_arrive':
        return fromSource(event, 'utokyo-guide-2027'); // PDF 5，取得证明后 2–3 日内寄出。
      case 'enrolment_close':
        // 海洋大 PDF 39 明示邮寄。东大 PDF 15 仅写必着，具体渠道另行通知。
        return fromSource(event, 'kai-guide-2027');
      case 'enrollment':
        return fromSource(event, 'onomichi-guide-2027'); // PDF 11，材料允许邮寄或持参。
      default:
        return false;
    }
  }

  // sharedKey includes institution, intake, route, round, time, gates, channel and notice semantics.
  // An individual deadline also binds the applicant's registration input even when the cap is unchanged.
  function describe(row, registered) {
    const event = row?.event || row;
    const code = event?.code;
    const rule = byCode.get(code);
    if (!rule) return notice(notices.get(code) || '校方日程');
    const base = event.sharedKey || event.id;
    if (!base) return notice('待核对校方事件');
    let key = base;
    if (event.mode === 'personal') {
      const anchor = row.registered || registered;
      if (!anchor || !event.at) return notice('待登记本人网申时间');
      key += '|' + anchor + '|' + event.at;
    }
    const action = {...rule, actionable:true, key, tracksMail:canTrackPost(event)};
    const label = event.label_zh || '';
    if (event.cutoff_type === 'online_form_creation') {
      action.pendingLabel = '待制作志愿票';
      action.doneLabel = '已制作志愿票';
    } else if (code === 'application_closes' && label.includes('缴费')) {
      action.pendingLabel = '待网申及缴费';
      action.doneLabel = '已网申并缴费';
    } else if (code === 'web_close' && label.includes('在线材料')) {
      action.pendingLabel = '待网申及提交材料';
      action.doneLabel = '已网申并提交材料';
    } else if (code === 'enrollment' || event.cutoff_type === 'hand_or_post_must_arrive') {
      // 尾道 PDF 11、横滨市立 PDF 4/5：缴入学费用和递交文件，两项均须办妥。
      action.pendingLabel = '待缴费及确认材料送达';
      action.doneLabel = '已缴费并确认材料送达';
      action.mailedLabel = '材料已寄出，待核对送达及缴费';
    } else if (code === 'enrolment_close' && event.cutoff_type === 'must_arrive') {
      action.pendingLabel = '待确认入学手续材料送达';
      action.doneLabel = '已确认入学手续材料送达';
    }
    return action;
  }
  return {describe};
})();
