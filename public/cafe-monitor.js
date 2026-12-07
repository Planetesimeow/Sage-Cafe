(() => {
  const toggle = document.getElementById('auto-refresh');
  const form = document.querySelector('.filters');
  const pref = 'sage-cafe-monitor-refresh';
  try { toggle.checked = sessionStorage.getItem(pref) === 'on'; } catch {}
  toggle.closest('label').hidden = false;
  let lastLoad = Date.now();
  function refresh() {
    if (!toggle.checked || document.hidden || Date.now() - lastLoad < 60000) return;
    const query = new URLSearchParams(location.search);
    if (form.elements.source.value !== (query.get('source') || '') ||
        form.elements.level.value !== (query.get('level') || '') ||
        form.contains(document.activeElement) || document.querySelector('details[open]')) return;
    lastLoad = Date.now();
    location.reload();
  }
  toggle.addEventListener('change', () => {
    lastLoad = Date.now();
    try { sessionStorage.setItem(pref, toggle.checked ? 'on' : 'off'); } catch {}
  });
  window.setInterval(refresh, 5000);
  document.addEventListener('visibilitychange', refresh);
})();
