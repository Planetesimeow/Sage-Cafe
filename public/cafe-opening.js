'use strict';

window.CafeOpening = (() => {
  const scenes = {
    dawn:{
      background:'assets/opening-dawn-bg.webp', first:'assets/opening-dawn-first.webp', actor:'assets/opening-dawn-shiori.webp',
      place:'咖啡厅阁楼', action:'栞掀动被子，撑起身来，揉了揉眼睛。', line:'早……等我一下，我这就起来。'
    },
    morning:{
      background:'assets/opening-morning-bg.webp', actor:'assets/opening-morning-shiori.webp',
      place:'香草温室', action:'栞从温室走来，摊开手递来一枝鼠尾草。', line:'刚摘的鼠尾草。你闻闻？'
    },
    noon:{
      background:'assets/opening-noon-bg.webp', first:'assets/opening-noon-first.webp', actor:'assets/opening-noon-shiori.webp',
      place:'云栖岛面包摊', action:'栞提着装满面包的篮子跑过来，在你面前站住。', line:'接一下篮子！底下那个面包还烫呢。'
    },
    afternoon:{
      background:'assets/opening-afternoon-bg.webp', actor:'assets/opening-afternoon-shiori.webp',
      place:'咖啡厅窗边', action:'栞俯身把一杯刚冲好的咖啡递到桌边。', line:'你的咖啡。那本书读到哪儿了？'
    },
    dusk:{
      background:'assets/opening-dusk-bg.webp', actor:'assets/opening-dusk-shiori.webp',
      place:'归帆码头', action:'栞迎着码头的风转过身，递来一封刚收到的信。', line:'刚才那班船，捎来一封给你的信。'
    },
    blue:{
      background:'assets/opening-blue-bg.webp', actor:'assets/opening-blue-shiori.webp',
      place:'玻璃回廊', action:'栞托着一只打开的玻璃瓶，抬头看萤火虫飞出来。', line:'嘘，瓶口那只也要飞了。'
    },
    night:{
      background:'assets/opening-night-bg.webp', first:'assets/opening-night-first.webp', actor:'assets/opening-night-shiori.webp',
      place:'店门口的草坪', action:'栞拿着黄铜望远镜从草地走近，俯身把镜筒递给你。', line:'靠近一点。看见那两颗挨着的星星了吗？'
    }
  };
  const filmTime = 6000;
  const dialog = document.getElementById('cafe-opening');
  const background = dialog.querySelector('.opening-background');
  const actor = dialog.querySelector('.opening-last img');
  const first = dialog.querySelector('.opening-first');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let current = null;

  const nextFrame = () => new Promise(resolve => requestAnimationFrame(resolve));
  function loadImage(img, source) {
    img.fetchPriority = 'high';
    img.src = source;
    if (typeof img.decode === 'function') return img.decode();
    if (img.complete) return img.naturalWidth ? Promise.resolve() : Promise.reject();
    return new Promise((resolve,reject) => {
      img.onload = resolve;
      img.onerror = reject;
    });
  }
  function finish(run = current) {
    if (!run || current !== run) return;
    current = null;
    clearTimeout(run.timer);
    if (dialog.open) dialog.close();
    document.documentElement.classList.remove('showing-cafe-opening');
    dialog.removeAttribute('data-state');
    dialog.removeAttribute('data-paired');
    for (const img of [background,actor,first]) {
      img.onload = null;
      img.onerror = null;
      img.removeAttribute('src');
    }
    if (run.opener?.isConnected) run.opener.focus({preventScroll:true});
  }
  async function play(opener = null) {
    if (current || typeof dialog.showModal !== 'function' || document.querySelector('dialog[open]')) return;
    const {period} = IslandHours.view();
    const scene = scenes[period.id];
    if (!scene) return;
    const run = {opener,timer:0};
    current = run;
    dialog.dataset.period = period.id;
    dialog.dataset.motion = !reduced.matches && ShioriMotion.enabled() ? 'on' : 'still';
    const paired = Boolean(scene.first) && dialog.dataset.motion === 'on';
    first.hidden = !paired;
    dialog.toggleAttribute('data-paired',paired);
    dialog.dataset.state = 'loading';
    dialog.setAttribute('aria-describedby','opening-loading');
    dialog.querySelector('#opening-setting').textContent = period.name + ' · ' + scene.place;
    dialog.querySelector('#opening-action').textContent = scene.action;
    dialog.querySelector('#opening-line').textContent = scene.line;
    try {
      dialog.showModal();
      document.documentElement.classList.add('showing-cafe-opening');
      const firstReady = paired ? loadImage(first,scene.first).catch(() => {
        if (current === run) {first.hidden=true; dialog.removeAttribute('data-paired');}
      }) : Promise.resolve();
      await Promise.all([loadImage(background,scene.background),loadImage(actor,scene.actor),firstReady]);
      if (current !== run) return;
      dialog.style.setProperty('--actor-ratio',String(actor.naturalWidth / actor.naturalHeight));
      if (!first.hidden) dialog.style.setProperty('--first-ratio',String(first.naturalWidth / first.naturalHeight));
      dialog.style.setProperty('--film-time',filmTime+'ms');
      await nextFrame();
      if (current !== run) return;
      dialog.setAttribute('aria-describedby','opening-setting opening-action opening-line');
      dialog.dataset.state = 'playing';
      // Let the first frame reach the screen before starting the six visible seconds.
      await nextFrame();
      if (current === run) run.timer = setTimeout(() => finish(run),filmTime);
    } catch {
      finish(run);
    }
  }
  dialog.querySelector('.opening-skip').addEventListener('click',() => finish());
  dialog.addEventListener('cancel',event => {event.preventDefault(); finish();});
  dialog.addEventListener('close',() => {if (!dialog.open) finish();});
  window.addEventListener('pagehide',() => finish());
  window.addEventListener('hashchange',() => finish());
  document.addEventListener('visibilitychange',() => {if (document.hidden) finish();});
  reduced.addEventListener('change',e => {
    if (e.matches && current) {dialog.dataset.motion = 'still';first.hidden=true;}
  });
  // A tab opened in the background gets its first scene when the visitor sees it.
  if (document.hidden) {
    const whenVisible = () => {
      if (document.hidden) return;
      document.removeEventListener('visibilitychange',whenVisible);
      play();
    };
    document.addEventListener('visibilitychange',whenVisible);
  } else {
    play();
  }
  return {play};
})();
