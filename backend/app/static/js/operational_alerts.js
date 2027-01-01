(() => {
  const box = document.getElementById('consoleOperationalAlerts');
  if (!box) return;
  const list = document.getElementById('consoleAlertList');
  let busy = false, storage = [], processing = null, failures = 0;
  const status = document.getElementById('consoleAlertStatus');
  const refreshButton = document.getElementById('consoleAlertRefresh');
  const t = value => window.AVi18n?.t(value) || value;
  async function read(url) {
    const response = await fetch(url, {cache:'no-store', credentials:'same-origin'});
    if (!response.ok) throw new Error();
    return response.json();
  }
  function render() {
    list.replaceChildren();
    for (const message of storage) {
      const li = document.createElement('li'); li.textContent = message; list.append(li);
    }
    if (processing?.failed_count) {
      const li = document.createElement('li');
      li.textContent = 'مهام معالجة فاشلة خلال 24 ساعة · ' + processing.failed_count;
      list.append(li);
      for (const item of processing.items) {
        const row = document.createElement('li'), link = document.createElement('a');
        link.href = '/admin/videos/detail?v=' + encodeURIComponent(item.video_id);
        link.textContent = item.title; row.append(link); list.append(row);
      }
    }
    const count = storage.length + (processing?.failed_count || 0);
    document.getElementById('consoleAlertCount').textContent = count;
    box.hidden = !count && !failures;
    status.textContent = failures ? t('تعذر تحديث بعض التنبيهات') : t('آخر تحديث') + ' · ' + new Date().toLocaleTimeString();
  }
  async function refresh() {
    if (busy || document.hidden) return;
    busy = true; refreshButton.disabled = true;
    const [a, b] = await Promise.allSettled([
      read('/api/v1/admin/storage/operational-alerts'), read('/api/v1/admin/console-activity')
    ]);
    if (a.status === 'fulfilled') storage = a.value.alerts || [];
    if (b.status === 'fulfilled') processing = b.value;
    failures = Number(a.status === 'rejected') + Number(b.status === 'rejected');
    render(); busy = false; refreshButton.disabled = false;
  }
  refreshButton.addEventListener('click', refresh);
  box.addEventListener('toggle', () => { if (box.open) refresh(); });
  refresh(); setInterval(refresh, 300000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();
