'use strict';

window.IslandDesk = (() => {
  const {icon, action, esc} = KazamiUI;
  const H = IslandHours;
  const weekday = new Intl.DateTimeFormat('zh-CN',{weekday:'long',timeZone:'Asia/Tokyo'});
  let spoken = '', idleTimer=0, idleKey='', idleReader=null;
  const speechKey = scene => (scene.follows ? scene.segment : scene.period.id) + '/' + scene.index;

  function windowPanel(dueToday) {
    const choices = H.periods.map(period =>
      '<button type="button" class="hour-stop" data-action="hour-set" data-id="' + period.id +
      '" aria-pressed="false" aria-label="' + period.name + '，' + period.range + '，手动切换" title="' +
      period.name + ' · ' + period.range + ' 日本时间">' + icon(period.icon,20) + '<span>' + period.name + '</span></button>'
    ).join('');
    return '<div class="island-window" id="island-window">' +
      '<section class="hero island-hero" aria-labelledby="hero-title"><img class="scene-art" alt="">' +
      '<div class="hero-copy"><div class="hero-date"><span class="scene-time-symbol"></span><strong class="scene-name"></strong><span class="scene-range"></span><i></i><span class="tokyo-date"></span></div>' +
      '<h1 id="hero-title"></h1><p class="scene-description"></p><div class="hero-actions">' +
      action('new-record','新建记录',{cls:'hero-btn',icon:'plus'}) +
      '<button type="button" class="hero-link" data-action="goto-calendar">' + icon('calendar',16) +
      '<span>今日日历</span><span class="today-count"' + (dueToday ? '' : ' hidden') + '>' + dueToday + '</span></button>' +
      '<button type="button" class="hero-link board-jump" data-action="goto-blackboard">' + icon('pen',16) + '<span>去小黑板</span></button></div></div>' +
      '<span class="place">' + icon('pin',14) + '<span class="scene-place"></span></span></section>' +
      '<section class="island-hours" aria-label="岛上时刻"><div class="hours-heading"><strong>岛上时刻</strong>' +
      '<span class="clock-readout"><time class="tokyo-time"></time> JST</span></div>' +
      '<div id="study-clock">'+StudyJournal.controls()+'</div>' +
      '<div class="hour-stops" role="group" aria-label="手动选择时段">' + choices + '</div>' +
      '<div class="hours-playback"><button type="button" role="switch" aria-checked="true" class="hour-follow" data-action="hour-follow" aria-label="跟随日本时间">' +
      '<span class="switch-track" aria-hidden="true"><i></i></span><span>跟随日本时间</span></button>' +
      '<button type="button" class="opening-replay" data-action="opening-replay">' + icon('play',13) + '<span>重看开场</span></button></div></section></div>';
  }

  function readerPanel() {
    return '<section class="panel reader-panel" id="island-reader">' +
      '<button type="button" class="reader-portrait" data-action="reader-talk" aria-label="和栞说句话，看看她的新动作" title="和栞打个招呼"><span class="portrait-stage"><span class="portrait-figure"><img alt=""><span class="portrait-accent" aria-hidden="true"></span></span></span></button>' +
      '<div class="reader-kicker">' + icon('sprig',15) + '咖啡厅的神秘店员</div>' +
      '<button type="button" class="motion-toggle" data-action="reader-motion" aria-label="栞的动态效果" aria-pressed="false"><span class="motion-icon" aria-hidden="true"></span><span class="motion-label" aria-hidden="true">播放</span></button><h2>栞 <small lang="ja">しおり</small></h2>' +
      '<p class="reader-duty"></p><p class="reader-note" aria-live="polite"></p><div class="reader-controls">' +
      '<button type="button" hidden class="soft sprig-invitation" data-action="sage-inspect">'+icon('spark',15)+'看看那片叶子</button>'+action('reader-note','翻开栞的便笺',{cls:'soft',icon:'leaflet',size:14})+'</div></section>';
  }

  function idle(reader,key){
    if(idleReader===reader && idleKey===key && idleTimer)return;
    clearTimeout(idleTimer);idleReader=reader;idleKey=key;
    if(!reader){idleTimer=0;return;}
    idleTimer=setTimeout(()=>{
      idleTimer=0;
      if(!reader.isConnected)return;
      const portrait=reader.querySelector('.reader-portrait').getBoundingClientRect();
      const inView=portrait.bottom>0&&portrait.top<window.innerHeight&&portrait.right>0&&portrait.left<window.innerWidth;
      if(!window.CafeTour?.active && !document.hidden && inView && ShioriMotion.enabled() && !document.querySelector('dialog[open]') && !reader.querySelector('[data-aside]')){
        spoken='';H.nextState(true);sync();
      }else idle(reader,key);
    },45000+Math.floor(Math.random()*30001));
  }

  function background(period) {
    const motifs = document.getElementById('island-paper');
    if (!motifs || motifs.dataset.period === period.id) return;
    const shapes = [[23,28,-15,28],[156,101,12,22],[57,198,-5,17],[239,248,8,23]];
    const glyphs = shapes.map(([x,y,angle,size],i) =>
      '<g transform="translate(' + x + ' ' + y + ') rotate(' + angle + ')">' +
      icon(period.motifs[i % period.motifs.length],size) + '</g>').join('');
    motifs.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" focusable="false">' +
      '<defs><pattern id="island-pattern" patternUnits="userSpaceOnUse" width="298" height="284">' +
      glyphs + '</pattern></defs><rect width="100%" height="100%" fill="url(#island-pattern)"/></svg>';
    motifs.dataset.period = period.id;
  }

  function syncDescription(scene = H.view()) {
    const node=document.querySelector('#island-window .scene-description');
    if (!node) return;
    const text=ShioriGreetings.description(scene);
    if (node.textContent!==text) node.textContent=text;
  }

  function sync(scene = H.view()) {
    const {period,state,index,follows} = scene;
    const root = document.documentElement;
    if (root.dataset.period !== period.id) {
      root.dataset.period = period.id;
      background(period);
      document.querySelector('meta[name="theme-color"]').content = getComputedStyle(root).getPropertyValue('--sky-chrome').trim();
    }
    const frame = document.getElementById('island-window');
    if (!frame) { ShioriGreetings.leave(); idle(null,''); ShioriMotion.detach(); BrewAdvice.detach(); return; }
    CafeBlackboard.sync(period);
    syncDescription(scene);
    if (frame.dataset.period !== period.id) {
      const art = frame.querySelector('.scene-art');
      art.src = period.image;
      art.alt = period.scenery;
      frame.querySelector('#hero-title').textContent = period.title;
      frame.querySelector('.scene-place').textContent = period.place;
      frame.querySelector('.scene-name').textContent = period.name;
      frame.querySelector('.scene-range').textContent = period.range;
      frame.querySelector('.scene-time-symbol').innerHTML = icon(period.icon,18);
      for (const button of frame.querySelectorAll('.hour-stop')) {
        button.setAttribute('aria-pressed',String(button.dataset.id === period.id));
      }
      frame.dataset.period = period.id;
    }
    if (frame.dataset.mode !== (follows ? 'auto' : 'manual')) {
      frame.dataset.mode = follows ? 'auto' : 'manual';
      frame.querySelector('.hour-follow').setAttribute('aria-checked',String(follows));
    }
    if (frame.dataset.day !== scene.date) {
      frame.querySelector('.tokyo-date').textContent = Kazami.dateLabel(scene.date) + ' ' +
        weekday.format(new Date(scene.date + 'T12:00:00Z'));
      frame.dataset.day = scene.date;
    }
    const time = frame.querySelector('.tokyo-time');
    if (time.dateTime !== scene.date + 'T' + scene.time + ':00+09:00') {
      time.textContent = scene.time;
      time.dateTime = scene.date + 'T' + scene.time + ':00+09:00';
    }
    const reader = document.getElementById('island-reader');
    const key = period.id + '/' + index;
    if (reader.dataset.state !== key) {
      const image = reader.querySelector('.reader-portrait img');
      image.alt = '栞穿着' + period.outfit + '，' + state.pose + '。';
      image.src = state.image;
      reader.querySelector('.reader-duty').textContent = state.name;
      reader.dataset.state = key;
      ShioriMotion.show(reader,key);
    }
    const leafLine=SageDiscovery.observe(reader,scene);
    const reply = spoken === speechKey(scene);
    const ordinary = ShioriGreetings.line(scene,reply,Boolean(leafLine));
    const quote = '“' + (leafLine || ordinary) + '”';
    BrewAdvice.sync(reader,speechKey(scene),quote,Boolean(leafLine)||reply);
    idle(reader,key);
  }

  function talk() {
    BrewAdvice.interact();
    H.nextState();
    const now=H.view();spoken=speechKey(now);
    sync(now);
  }
  function change(actionName,id) {
    spoken = '';
    if (actionName === 'period') H.choose(id);
    else if (actionName === 'follow') H.toggleFollow();
    else H.nextState();
    sync();
  }

  function noteIntro() {
    const {period,state} = H.view();
    return '<p class="note-scene">' + icon(period.icon,16) + esc(period.name + ' · ' + state.name) + '</p>';
  }
  return {windowPanel,readerPanel,sync,syncDescription,talk,change,noteIntro};
})();
