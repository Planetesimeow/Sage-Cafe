(() => {
  'use strict';

  // The source field stays on the catalogue row. Only its illustration is shared.
  const designs = [
    {
      id: 'literature', label: '语言、文学与人文', motif: '打开的精装书',
      fields: ['语言、文学与人文'],
      ink: 'M3 7.5q7-2.1 13 2 6-4.1 13-2v17q-7-1.7-13 2-6-3.7-13-2z M16 10v16',
      gold: 'M6.2 11.2q3.4-.5 6.7 1.5m-6.7 2.8q3.6-.4 6.7 1.5m7.5-5.9v6l1.9-1.6 2 1V9',
      terms: /文学|文學|人文|言語|语言|歴史|历史|外国語|外国语|国語|国文|哲学|哲學/
    },
    {
      id: 'math', label: '数学与统计', motif: '带细链的单片眼镜',
      fields: ['数学与统计'],
      ink: 'M22.7 12.8a8.5 8.5 0 1 1-17 0 8.5 8.5 0 1 1 17 0z M21.7 16.7l2.7 1.1',
      gold: 'M8.8 12.1a5.6 5.6 0 0 1 5.4-5.1 M23.9 18.2c4 1.2 4.3 5.4 1.7 7.1-2.6 1.7-5.7.9-7.1 2.8 M17.9 27.6a1.1 1.1 0 1 0-2.2 0 1.1 1.1 0 1 0 2.2 0z',
      terms: /数学|數學|数理|數理|統計|统计/
    },
    {
      id: 'engineering', label: '工程与建筑', motif: '制图圆规',
      fields: ['工程与建筑'],
      ink: 'M14 10.5 6.2 27l2.2-1.6L17 12m.8-1.4 7.9 16.3-2.7-1.7-7.2-13 M18.7 8.7a2.9 2.9 0 1 1-5.8 0 2.9 2.9 0 0 1 5.8 0z M15.8 5.7V2.9',
      gold: 'M7 18q9 5.7 18 0 M22.3 17l2.7 1-.9 2.6',
      terms: /建築|建筑|機械|机械|電気|电气|電子工|土木|航空|ロボ|工学|工學|工程/
    },
    {
      id: 'computing', label: '计算机与数据', motif: '集成电路芯片',
      fields: ['计算机与数据'],
      ink: 'M8.5 7.8h15v16.4h-15z M12 4v3.8m4-3.8v3.8m4-3.8v3.8m-8 16.4V28m4-3.8V28m4-3.8V28 M4.5 12h4m-4 4h4m-4 4h4m15-8h4m-4 4h4m-4 4h4',
      gold: 'M12 11.6h8V20h-8z M13.1 14.3h2.1v2.9h3.2',
      terms: /情報|情報処理|データ|コンピュータ|計算機|计算机|信息科学|人工智能|数据科学/
    },
    {
      id: 'science', label: '物理、化学与基础理学', motif: '刻度烧瓶',
      fields: ['理学综合', '物理与地球科学', '化学'],
      ink: 'M12 4.6h8m-6.7.5v7.2L6 24.2q-1.2 2.2 1.7 2.2h16.6q2.9 0 1.7-2.2l-7.3-11.9V5.1',
      gold: 'M10.6 18.8q2.7 1.6 5.6.1t5.7.1 M12.4 22.7h1.1m5 .8h1.1 M16.1 9h2.5',
      terms: /物理|化学|化學|地球|地質|地质|天文|理学|理學/
    },
    {
      id: 'life', label: '生物与生命科学', motif: '双叶标本',
      fields: ['生命科学'],
      ink: 'M7.2 25.8q10.1-3.5 14.7-18.4 M14 20.4C10.4 11.2 17 5.2 26.2 4.6c-.5 7.3-2.8 15.3-12.2 15.8z M11.5 22.2c-6-.1-7.6-4.3-7.9-8.5 4.7-.6 8.5 2.3 9.3 6.7',
      gold: 'M17.1 15l3.5-1.2m-1.7-2.1-.5-2.8 M7.5 17.7l4.1 3.6',
      terms: /生命|生物|バイオ|遺伝|遗传/
    },
    {
      id: 'medicine', label: '医学、护理与临床', motif: '听诊器',
      fields: ['医学', '医学保健其他', '临床与康复', '护理与助产', '牙医学', '医疗管理'],
      ink: 'M5.7 6.2v4.6c0 4 2.7 7.4 6.4 7.4s6.5-3.4 6.5-7.4V6.2m-6.5 12v2.4c0 4 2.6 6.4 6.4 6.4s6.6-2.5 6.6-6.4v-2.5',
      gold: 'M5.7 6.5 8 5.2m10.6 1.3-2.2-1.3 M28.3 14.9a3.2 3.2 0 1 1-6.4 0 3.2 3.2 0 1 1 6.4 0z',
      terms: /医療|医療系|医学|醫學|看護|护理|歯学|齿学|牙医|康复|リハビリ|療法|助産|助产|保健/
    },
    {
      id: 'pharmacy', label: '药学', motif: '药臼与研杵',
      fields: ['药学'],
      ink: 'M4 13.4h24c-.7 6.4-4.8 9.8-11.9 9.8S4.7 19.8 4 13.4z M13.3 23.4l-1.1 3.4h7.6l-1.2-3.4 M15.9 13.1 23 5.8q1.4-1.3 2.6 0t-.2 2.7l-4.8 4.7',
      gold: 'M8 16.8q1.2 2 3.5 2.9 M8 26.8h16',
      terms: /薬|药|藥|製薬|制药/
    },
    {
      id: 'animals', label: '兽医与动物护理', motif: '动物爪印',
      fields: ['兽医学', '动物护理'],
      ink: 'M8.1 21.3c.8-2 3-3.2 4.7-5.6 2-2.8 4.6-2.8 6.7 0 1.7 2.4 3.8 3.5 4.5 5.6.9 2.3-1 4.1-3.6 3.4q-4.5-1.3-8.7 0c-2.6.7-4.4-1.1-3.6-3.4z',
      gold: 'M9.1 13.4c1.3 3.7-2.4 5.2-3.8 1.5-1.4-3.5 2.4-5.1 3.8-1.5z M14.5 8.9c.6 4.1-3.4 5.1-4 1.1-.7-3.8 3.3-4.9 4-1.1z M20.9 9.8c-.4 4-4.5 3.5-4-.5.5-3.8 4.4-3.6 4 .5z M26.5 14.6c-1.4 3.7-5 2.1-3.7-1.4 1.3-3.5 5.1-2.2 3.7 1.4z',
      terms: /獣医|兽医|獸醫|動物|动物/
    },
    {
      id: 'food', label: '农林、食物与生活', motif: '谷穗',
      fields: ['农林水产', '食物与营养', '生活与家政'],
      ink: 'M7 27 24.8 5.9 M18.2 14.5c-2.7-3.2-1.7-6.6.5-8.7 2.1 2.7 2.8 5.5-.5 8.7z M13.7 19.7c-3.5-2.1-4.1-5.1-2.7-8.2 2.7 1.5 4.8 4.1 2.7 8.2z',
      gold: 'M19.4 13.3c1-3.3 4.1-4.4 8-3.8-.5 3.5-3.1 5.9-8 3.8z M14.1 19c2.1-3.2 5.2-3.5 8.9-2.4-1.5 3.4-4.8 4.7-8.9 2.4z M24.5 6l1.7-3',
      terms: /農|农|林学|水産|水产|栄養|营养|營養|食物|食品|家政|生活科/
    },
    {
      id: 'education', label: '教育与教员培养', motif: '讲台黑板',
      fields: ['教育'],
      ink: 'M4.4 6.5h23.2v15H4.4z M3.4 22h25.2M15 22v3.8m-5.3 2 5.3-2 5.5 2',
      gold: 'M8.7 16.7l3-6.4 3 6.4m-4.9-2.1h3.7m4.3-3.4h5m-5 3.7H21',
      terms: /教育|教員|教员|保育|児童|儿童|幼児|幼儿/
    },
    {
      id: 'business', label: '经济、经管与旅游', motif: '算盘',
      fields: ['经济与商科', '经营、管理与旅游'],
      ink: 'M3.8 6.4h24.4v19.2H3.8z M4.9 13.8h22.2 M9.4 7.5v17m6.5-17v17m6.5-17v17',
      gold: 'M7.7 10.5h3.5m3 7.4h3.5m-3.5 3h3.5m3-10.5h3.5m-3.5 8h3.5m-16.5.5h3.5',
      terms: /経済|经济|經濟|経営|经营|商学|商學|会計|会计|金融|観光|观光|旅遊|旅游|ビジネス/
    },
    {
      id: 'law', label: '法律、政治与国际关系', motif: '双盘天平',
      fields: ['法律', '政治与国际关系'],
      ink: 'M16 5v20.1m-5.7 2h11.4M5 10.7l11-2.4 11 2.4 M7 11l-3.1 7h6.3L7 11zm17.8 0-3.2 7h6.4z',
      gold: 'M3.7 18.5q3.3 4.4 6.8 0m10.9 0q3.6 4.4 6.8 0 M13.2 25.3h5.6',
      terms: /法学|法學|法律|政治|国際関係|国际关系|国際社会/
    },
    {
      id: 'society', label: '社会、福利与心理', motif: '相对的对话气泡',
      fields: ['社会与福利', '心理学'],
      ink: 'M5 16.8a6 6 0 0 1-1.2-3.5c0-4.1 4.2-7.2 9.4-7.2s9.4 3.1 9.4 7.2-4.2 7.2-9.4 7.2a12 12 0 0 1-3-.4l-5.5 3.1z',
      gold: 'M23.7 13.6c3 .9 4.8 3 4.8 5.3 0 1.2-.5 2.4-1.5 3.3l.7 3.5-4.3-2a10 10 0 0 1-3 .3c-2.3 0-4.4-.6-5.8-1.9 M8.5 12.9h1m2.2 0h1m2.2 0h1',
      terms: /社会|社會|福祉|福利|心理/
    },
    {
      id: 'arts', label: '艺术与设计', motif: '调色盘和画笔',
      fields: ['艺术与设计'],
      ink: 'M18.6 6.7C12 4.8 5.4 8.8 4.2 15.5c-1.1 6.3 3.2 11 9.1 11.1 3.2.1 4.2-1.6 3.7-3.5-.5-2.1.7-3.3 3-3.3 3.1 0 5.1-1.1 5.3-3.8',
      gold: 'm17.3 16.8 8.4-12.2 1.4 1.2-8.3 12.3z M18.6 18.2q-.8 3.3-4.5 3 0-3.1 3.1-4.3 M8.7 16.1h.2m1.4-4.1h.2m3.6-2.2h.2',
      terms: /芸術|艺术|藝術|美術|美术|デザイン|设计|音楽|音乐|舞踊/
    },
    {
      id: 'media', label: '媒体与传播', motif: '桌上广播话筒',
      fields: ['媒体与传播'],
      ink: 'M11.7 8a4.3 4.3 0 0 1 8.6 0v7.5a4.3 4.3 0 0 1-8.6 0z M7.6 14.6v1.2a8.4 8.4 0 0 0 16.8 0v-1.2 M16 24.2V28m-5 0h10',
      gold: 'M12.5 9.2h3.5m-3.5 3.6h3.5m1.7-3.6h1.7m-1.7 3.6h1.7',
      terms: /メディア|媒体|傳播|传播|放送|新聞|新闻|ジャーナリズム/
    },
    {
      id: 'sports', label: '体育与运动', motif: '带翼跑鞋',
      fields: ['体艺与体育'],
      ink: 'M7 16.5q2.1 2.4 5.3 1.3l3.6-2.8q2.1 4.1 5.3 5.6l5.4 1.8q1.4.8.3 3.1H7.1q-2 0-2-2.2v-2.8',
      gold: 'M13.4 14.8C10.5 9 7.1 7.6 3.8 7.5c.9 4.2 2.9 7.2 7 8.4 M7.2 11.7l3.9 3.6 M17.2 17.3l-2.1 1.5m4.6.4-1.9 1.5',
      terms: /スポーツ|体育|體育|運動|运动/
    },
    {
      id: 'transport', label: '航海与物流', motif: '带缆绳的船锚',
      fields: ['航海与海事', '物流与信息工程'],
      ink: 'M18.8 6.3a2.8 2.8 0 1 1-5.6 0 2.8 2.8 0 0 1 5.6 0z M16 9v17M10 12.5h12 M4.8 17.8c.4 4.7 4.4 8.3 11.2 9.6 6.9-1.3 10.8-4.9 11.2-9.6',
      gold: 'M3.7 21.8l.9-4.6 4 2.1m14.4 0 4.1-2.1.9 4.6 M16 14.4c5 .4 6.5 3.5 4.8 5.2-1.4 1.5-4.4.7-5.7 2.7',
      terms: /航海|海事|海洋交通|物流/
    },
    {
      id: 'liberal', label: '跨学科与通识', motif: '四芒罗盘',
      fields: ['跨学科与通识'],
      ink: 'M26.7 16a10.7 10.7 0 1 1-21.4 0 10.7 10.7 0 1 1 21.4 0z M16 3.4v3.1m0 19v3.1m-12.6-12.6h3.1m19 0h3.1',
      gold: 'M21.1 10.8l-3.2 7.1-7.1 3.2 3.3-7.1z M14.1 14l3.8 3.9',
      terms: /総合|综合|綜合|教養|教养|通识|学際|学际|リベラルアーツ/
    },
    {
      id: 'unknown', label: '方向待确认', motif: '待题签的纸页',
      fields: ['方向待确认'],
      ink: 'M8.3 4.8h12.1l4.1 4.1v17.7H8.3z M20.4 5.6v4.2h3.2',
      gold: 'M12 14.1h8.3m-8.3 4h6.1m-6.1 4h2.6'
    }
  ];

  const normalize = text => typeof text === 'string' ? text.normalize('NFKC').trim() : '';
  const byId = new Map(designs.map(design => [design.id, design]));
  const fieldIds = new Map();
  for (const design of designs) {
    for (const field of design.fields) fieldIds.set(field, design.id);
    fieldIds.set(design.label, design.id);
  }
  // Specific labels outrank broad Japanese endings such as 工学 and 医学.
  const nameOrder = [
    'pharmacy', 'animals', 'transport', 'computing', 'math', 'education', 'medicine',
    'law', 'society', 'media', 'sports', 'food', 'life', 'literature', 'business',
    'engineering', 'science', 'arts', 'liberal'
  ];
  function category(field, programmeName) {
    const fieldName = normalize(field);
    if (byId.has(fieldName)) return fieldName;
    if (fieldIds.has(fieldName)) return fieldIds.get(fieldName);
    const name = normalize(programmeName) || fieldName;
    return nameOrder.find(id => byId.get(id).terms.test(name)) || 'unknown';
  }

  const sectorNames = new Map([
    ['国立', 'national'], ['國立', 'national'], ['国立大学', 'national'], ['national', 'national'],
    ['公立', 'public'], ['公立大学', 'public'], ['public', 'public'],
    ['私立', 'private'], ['私立大学', 'private'], ['private', 'private']
  ]);
  function typeClass(type) {
    return sectorNames.get(normalize(type).toLowerCase()) || 'unknown';
  }

  // Layered flat glazes and translucent facets stay crisp at list-row sizes and
  // need no document-global SVG ids, external styles, fonts or image requests.
  const materials = {
    national: {
      ink: '#fff5db', gold: '#ffce85',
      body: '<path d="M32 2C41 2 51 8 55 17c6 12 4 26-4 36-4 5-12 8-19 10-8-2-15-5-19-10-8-10-10-24-4-36C13 8 23 2 32 2Z" fill="#594356" stroke="#6f573e" stroke-width="1.3"/><path d="M32 4C46 5 55 15 56 29c1 15-7 26-24 31C15 55 7 44 8 29 9 15 18 5 32 4Z" fill="#dab77c"/><path d="M32 7C45 8 52 17 53.3 29c1.1 13-5.6 23.5-21.3 28.2C16.3 52.5 9.6 42 10.7 29 12 17 19 8 32 7Z" fill="#735b79" stroke="#57455e" stroke-width="1.2"/><path d="M11 28C13 15 21 9 32 8c5 .6 8.8 1.6 12.5 4.5C30 10.7 18.2 16 11 28Z" fill="#b59bb2" opacity=".73"/><path d="M17 46c5.1 7.1 10.5 9 15 10.3 6.4-1.9 12.4-5.2 16.3-11.7" stroke="#bb9caa" fill="none" stroke-width="1.1"/><path d="M11.3 18.5Q16 8 28.5 5.6" stroke="#fff1cc" stroke-width="1.35" fill="none" stroke-linecap="round"/>'
    },
    public: {
      ink: '#fff9e1', gold: '#f6cc88',
      body: '<path d="M32 2 50 8l9 13-2.4 22C54 51 45 58 32 63 19 58 10 51 7.4 43L5 21 14 8Z" fill="#677058" stroke="#665d43" stroke-width="1.3"/><path d="m32 4 16.5 6 8 12-2.4 20C51 50.4 43 56.2 32 60 21 56.2 13 50.4 9.9 42l-2.4-20 8-12Z" fill="#d0b882"/><path d="m32 7 14.8 5.3L53.5 23l-2 18c-2.5 6.9-9.3 12.7-19.5 16.6-10.2-3.9-17-9.7-19.5-16.6l-2-18 6.7-10.7Z" fill="#527462" stroke="#3d5e50" stroke-width="1.25"/><path d="m12 23.3 6.2-9.5L32 8.6l9.8 3.5c-13.3.4-22.4 5.7-29.8 11.2Z" fill="#a6b89c" opacity=".78"/><path d="M16 44q5 7.2 16 11.3Q42 52 48 44" stroke="#9eaf91" stroke-width="1.2" fill="none"/><path d="m9.4 20.9 7.2-10.2L29 6.3" fill="none" stroke="#f7edbe" stroke-width="1.3" stroke-linecap="round"/>'
    },
    private: {
      ink: '#49445c', gold: '#805728',
      body: '<path d="M31.4 2 48.7 8.3 59 22.4l-1.8 18.9L46.4 54 32 62 17.6 54 6.8 41.3 5 22.4 15.2 8.3Z" fill="#cedadd" fill-opacity=".34" stroke="#827e8f" stroke-width="1.5"/><path d="m31.4 2 1.1 9.7-15 4L15.2 8.3Z" fill="#f4fbf8" fill-opacity=".87"/><path d="m32.5 11.7 16.2-3.4 3.6 10.6Z" fill="#d9cfe0" fill-opacity=".78"/><path d="m5 22.4 12.5-6.7-5 15.6Z" fill="#c2d9d9" fill-opacity=".78"/><path d="m5 22.4 7.5 8.9 4.1 12.2-9.8-2.2Z" fill="#b8bbd4" fill-opacity=".66"/><path d="m59 22.4-6.7-3.5-1.4 20.5 6.3 1.9Z" fill="#a3abba" fill-opacity=".48"/><path d="m16.6 43.5 15.5 9.6L32 62 17.6 54Z" fill="#b6acc6" fill-opacity=".74"/><path d="m32.1 53.1 18.8-13.7L46.4 54 32 62Z" fill="#bccfd0" fill-opacity=".7"/><path d="m17.5 15.7 15-4 19.8 7.2-1.4 20.5-18.8 13.7-15.5-9.6-4.1-12.2Z" fill="#f9f4ee" fill-opacity=".53" stroke="#bcafb6" stroke-opacity=".78" stroke-width=".85"/><path d="m15.2 8.3-6.3 11.4 9.2-4.5M33 3.6l14.1 5.2m3.2 35.5-4.7 7.5-8.7 5.8" stroke="#fffdf3" stroke-opacity=".96" stroke-linecap="round" stroke-width="1.55" fill="none"/>'
    },
    unknown: {
      ink: '#605f55', gold: '#82724e',
      body: '<path d="M32 3 51 10 58 23l-3 22-10 10-13 7-13-7L9 45 6 23l7-13Z" fill="#e5dfd0" stroke="#a29b89" stroke-width="1.6"/><path d="m32 7 16.6 6 5.8 11-2.5 19-9.3 9.1-10.6 5.8-10.6-5.8L12 43l-2.4-19 5.8-11Z" fill="none" stroke="#b8af9d" stroke-dasharray="2.8 2.1" stroke-width="1.25"/>'
    }
  };

  function badge(type, categoryId, size = 40) {
    const design = byId.get(categoryId) || byId.get('unknown');
    const sector = typeClass(type);
    const { ink, gold, body } = materials[sector];
    const dimension = Number.isFinite(size) ? Math.min(256, Math.max(12, size)) : 40;
    return '<svg class="discipline-badge discipline-badge-' + sector + '" data-discipline="' + design.id +
      '" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false" width="' + dimension +
      '" height="' + dimension + '" viewBox="0 0 64 64">' + body +
      '<g transform="translate(12.25 10.5) scale(1.24)" fill="none" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="' + design.ink + '" stroke="' + ink + '" stroke-width="2.05"/>' +
      '<path d="' + design.gold + '" stroke="' + gold + '" stroke-width="1.85"/></g></svg>';
  }

  const categories = Object.freeze(designs.map(({ id, label, motif, fields }) =>
    Object.freeze({ id, label, motif, fields: Object.freeze(fields.slice()) })
  ));
  window.DisciplineBadges = Object.freeze({ categories, category, badge, typeClass });
})();
