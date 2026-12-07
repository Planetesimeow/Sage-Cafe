'use strict';
window.AdmissionWindows = (() => {
  const jst = new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Tokyo', year:'numeric', month:'2-digit', day:'2-digit'});
  const phaseOrder = {open:0, upcoming:1, closed:2, unknown:3};
  const channels = {post:'post', using_post:'post', postal:'post', hand_delivery:'hand_delivery', using_hand_delivery:'hand_delivery'};
  const definitions = {
    web_open:['opening','网申开放'], application_opens:['opening','网申开放'], paper_open:['opening','纸质出愿开放'],
    mail_open:['paper_open','开始收件'], web_close:['online','网申截止'], application_closes:['online','网申截止'],
    documents_arrive:['paper','材料必着'], hand_delivery_close:['paper','现场递交截止','hand_delivery'],
    postmark:['paper','邮寄以当日邮戳为准','post'], hand_in:['paper','现场递交截止','hand_delivery'],
    english_direct_arrive:['proof','英语电子成绩直送到校'], toefl_dispatch_request:['prerequisite','办理托福直送'],
    fee_close:['fee','报名费截止'], fee_payment:['fee','报名费截止']
  };

  function dateText(event) {
    const [year, month, day] = event.at.slice(0,10).split('-');
    const time = event.precision === 'date' ? '' : (event.precision === 'approximate_minute' ? ' 约 ' : ' ') + event.at.slice(11,16);
    return year + '年' + Number(month) + '月' + Number(day) + '日' + time;
  }

  function endpoint(raw, route) {
    const spec = definitions[raw.code];
    if (!spec || !raw.at) return null;
    const [stage, defaultLabel, fixedChannel] = spec;
    const channel = fixedChannel || (raw.gates?.includes('using_post') ? 'post' : '');
    let label = defaultLabel;
    if (raw.code === 'documents_arrive' && channel) label = '邮寄必着';
    if (raw.cutoff_type === 'online_form_creation') label = '志愿票制作截止';
    if (raw.code === 'web_open' && route.events.some(e => e.cutoff_type === 'online_form_creation')) label = '可制作志愿票';
    if (stage === 'online' && raw.label_zh.includes('在线材料')) label = '网申及在线材料截止';
    if (stage === 'online' && raw.label_zh.includes('线上缴费')) label = '网申与缴费截止';
    if (raw.mode === 'personal') label = '个人缴费期限的校方上限';
    const references = (raw.evidence || []).map(ref => ({
      source:window.DirectoryRoutes.sources?.[ref.source_id]?.url || route.source,
      pages:ref.pdf_pages || [], sourceId:ref.source_id
    }));
    const date = dateText(raw), text = label + ' ' + date;
    return {code:raw.code, progressKey:raw.sharedKey || raw.id, label, stage, channel, at:raw.at, precision:raw.precision, cutoffType:raw.cutoff_type,
      timeZone:'Asia/Tokyo', date, text, condition:raw.condition || '', note:raw.time_note_zh || '',
      personal:raw.mode === 'personal', source:references[0]?.source || route.source,
      pages:references[0]?.pages || [], references};
  }

  function compare(event, now, today) {
    if (event.precision === 'date') return today.localeCompare(event.at.slice(0,10));
    return now.getTime() - Date.parse(event.at);
  }

  function selectedChannel(fact, selected) {
    if (channels[selected]) return channels[selected];
    const marked = [...new Set((fact.conditions || []).map(x => channels[x]).filter(Boolean))];
    return marked.length === 1 ? marked[0] : '';
  }

  function entryFor(route, links) {
    const destination = route.destinationSelection;
    if (route.unitKind === 'entry_class') {
      const confirmed = links.some(l => l.level === 'post_admission_destination');
      return {kind:confirmed ? 'class' : 'facultyOnly', text:confirmed
        ? '实际报考' + route.unit + '，出愿时指定后期志望，前期课程结束后进入对应去向。'
        : '关联到' + route.unit + '所在的学部，本专业作为后期去向尚待核对。'};
    }
    if (destination && !destination.required_at_application && destination.binding_after_preliminary_course_completion) {
      const detail = (destination.groups || []).map(g => g.note_zh).filter(Boolean).join(' ');
      return {kind:'faculty', text:detail || ('按' + (route.facultyJa || route.unit) + '统一报考，入学后分配学科。')};
    }
    return {kind:'direct', text:''};
  }

  function deadlineText(items) {
    const groups = new Map();
    for (const item of items) {
      const key = item.at + '|' + item.precision;
      if (!groups.has(key)) groups.set(key, {date:item.date, labels:[]});
      groups.get(key).labels.push(item.label);
    }
    return [...groups.values()].map(g => g.labels.join('、') + ' ' + g.date).join(' / ');
  }

  function registeredInWindow(stamp, start, online, now, today) {
    if (typeof stamp !== 'string' || !/^\d{4}-\d{2}-\d{2}(?:T(?:[01]\d|2[0-3]):[0-5]\d)?$/.test(stamp)) return false;
    const day = stamp.slice(0,10);
    if (day < start.at.slice(0,10) || day > today || (online && day > online.at.slice(0,10))) return false;
    const calendarDate = new Date(day + 'T00:00:00+09:00');
    if (!Number.isFinite(calendarDate.getTime()) || jst.format(calendarDate) !== day) return false;
    if (stamp.length === 10) return true;
    const instant = Date.parse(stamp + ':00+09:00');
    return instant <= now.getTime() && (start.precision !== 'minute' || instant >= Date.parse(start.at))
      && (!online || online.precision !== 'minute' || instant <= Date.parse(online.at));
  }

  function routeWindow(route, links, now, today, options) {
    const fact = options.routeFacts?.[route.id] || {};
    const events = route.events.map(raw => endpoint(raw, route)).filter(Boolean);
    const channel = selectedChannel(fact, options.channels?.[route.id] || options.channel);
    const endpoints = events.filter(e => !e.channel || !channel || e.channel === channel);
    const start = endpoints.find(e => e.stage === 'opening');
    const online = endpoints.find(e => e.stage === 'online');
    const paperStart = endpoints.find(e => e.stage === 'paper_open');
    const documents = endpoints.filter(e => e.stage === 'paper');
    const entry = entryFor(route, links);
    const notes = [...new Set(endpoints.flatMap(e => [e.note, e.personal ? e.condition : '']).filter(Boolean))];
    if (entry.text) notes.unshift(entry.text);
    const row = {id:route.id, routeId:route.id, unit:route.unit, unitJa:route.unitJa, route:route.route,
      round:route.roundLabel, roundCode:route.round, year:route.year, linkLevels:[...new Set(links.map(l => l.level))],
      entryKind:entry.kind, unitText:entry.text || route.unit, channel, start, endpoints, notes,
      source:route.source, pages:route.pages, phase:'unknown', label:'出愿时间待核', deadline:'', sort:''};
    if (!start || !(online || documents.length)) return row;

    // A closed mandatory online step prevents a new application even if a later hand-in is possible.
    const registered = registeredInWindow(fact.registered, start, online, now, today);
    const onlineDone = online && options.eventProgress?.[online.progressKey]?.done === true;
    const completing = online && (registered || onlineDone) && documents.length;
    const targets = online && !completing ? [online] : documents;
    row.phase = compare(start, now, today) < 0 ? 'upcoming'
      : targets.every(e => compare(e, now, today) > 0) ? 'closed' : 'open';
    row.label = {open:'出愿中', upcoming:'尚未开放', closed:'本轮已截止'}[row.phase];
    const todayUnknown = targets.some(e => e.precision === 'date' && e.at.slice(0,10) === today);
    const handStillOpen = targets.some(e => e.channel === 'hand_delivery' && compare(e, now, today) <= 0);
    if (row.phase === 'open' && todayUnknown && !handStillOpen) row.label = '今日截止（时刻未公布）';
    if (row.phase === 'open' && completing && compare(online, now, today) > 0) {
      row.label = todayUnknown ? '已网申 · 今日交件截止' : '已网申 · 材料受理中';
    } else if (row.phase === 'closed' && online && documents.some(e => compare(e, now, today) <= 0)) {
      row.label = '网申已截止';
    } else if (start.precision === 'approximate_minute' && today === start.at.slice(0,10)) {
      row.label = '今日开放（约 ' + start.at.slice(11,16) + '）';
    }
    const compact = online ? [online, ...documents] : documents;
    const details = [];
    if (row.phase === 'upcoming') details.push(start.label + ' ' + start.date);
    if (row.phase === 'open' && paperStart && compare(paperStart, now, today) < 0) {
      details.push('可' + (online?.cutoffType === 'online_form_creation' ? '制作志愿票' : '网申') + '，' + paperStart.date + '起收件');
    }
    details.push(deadlineText(compact));
    row.deadline = details.join(' · ') + '（日本时间）';
    row.sort = row.phase === 'upcoming' ? start.at : targets.map(e => e.at).sort().at(-1);
    return row;
  }

  function routesFor(program, now = new Date(), options = {}) {
    if (!(now instanceof Date)) { options = now || {}; now = options.now || new Date(); }
    const today = jst.format(now);
    const groups = new Map();
    for (const link of UniversityDirectory.linksForYear(program,options.year??window.Kazami?.entryYear??SageIntakes.defaultYear)) {
      if (options.routeIds && !options.routeIds.includes(link.offeringId)) continue;
      if (!groups.has(link.offeringId)) groups.set(link.offeringId, []);
      groups.get(link.offeringId).push(link);
    }
    const rows = [];
    for (const [id, links] of groups) {
      const route = window.DirectoryRoutes?.byId?.[id];
      if (!route) continue;
      const row = routeWindow(route, links, now, today, options);
      Object.assign(row, {state:row.phase, dateText:row.deadline});
      rows.push(row);
    }
    return rows.sort((a,b) => phaseOrder[a.phase] - phaseOrder[b.phase]
      || Number(a.entryKind === 'facultyOnly') - Number(b.entryKind === 'facultyOnly')
      || (a.phase === 'closed' ? b.sort.localeCompare(a.sort) : a.sort.localeCompare(b.sort)));
  }

  function summary(program, now = new Date(), options = {}) {
    if (!(now instanceof Date)) { options=now||{}; now=options.now||new Date(); }
    const rows = routesFor(program, now, options);
    const best = rows[0];
    const units = [...new Set(rows.filter(row => row.entryKind === 'class').map(row => row.unit))];
    const entry = units.length ? '入学后分流 · 实际报考 ' + units.join('／')
      : (rows.find(row => row.entryKind === 'faculty' || row.entryKind === 'facultyOnly')?.unitText || '');
    const phase = best?.phase || 'unknown';
    const round = best?.round && best.round !== '本轮' ? best.round + ' · ' : '';
    const year = options.year??window.Kazami?.entryYear??SageIntakes.defaultYear;
    const choose = options.routeIds?.length===0 && UniversityDirectory.linksForYear(program,year).length>0;
    const label = best ? round + best.label : choose ? '请选择本届招生路线' : UniversityDirectory.reviewStatus(program,year).label;
    const deadline = best?.deadline || '';
    return {phase, label, deadline, entry, rows, state:phase, dateText:deadline, unitText:entry || best?.unit || '',
      routeId:best?.id || '', otherCount:Math.max(0,rows.length-1), routes:rows};
  }

  return {summary, routesFor};
})();
