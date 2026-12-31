(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const t = value => window.AVi18n?.t(value) || value;
  const devices = {desktop:'حاسوب',mobile:'جوال',tablet:'جهاز لوحي',tv:'تلفاز',other:'أخرى',unknown:'غير معروف'};
  let page = 1, requestId = 0;
  const bytes = n => {
    const units = ['B','KB','MB','GB','TB'];
    let i = 0;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
    return n.toFixed(i ? 1 : 0) + ' ' + units[i];
  };
  async function load() {
    const id = ++requestId, body = $('dimensions-body'), status = $('dimensions-status');
    const country = $('dimensions-country').value.trim().toUpperCase();
    if (country && !/^[A-Z]{2}$/.test(country)) {
      status.textContent = t('أدخل رمز بلد من حرفين'); return;
    }
    const params = new URLSearchParams({days: $('analytics-period-select').value, page});
    for (const [key, value] of [['country',country], ['device',$('dimensions-device').value],
      ['quality',$('dimensions-quality').value]]) if (value) params.set(key,value);
    status.textContent = t('جارٍ تحميل التقرير…');
    $('dimensions-prev').disabled = $('dimensions-next').disabled = true;
    try {
      const response = await fetch('/api/v1/admin/analytics/dimensions?' + params, {credentials:'same-origin',cache:'no-store'});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (id !== requestId) return;
      body.replaceChildren();
      for (const row of data.items) {
        const tr = document.createElement('tr');
        for (const value of [row.country,devices[row.device] ? t(devices[row.device]) : row.device,row.quality,row.sessions,row.views,row.visitors,bytes(row.traffic)]) {
          const td = document.createElement('td'); td.textContent = value; tr.append(td);
        }
        body.append(tr);
      }
      status.textContent = data.total ? page + ' / ' + Math.ceil(data.total / 50) : t('لا توجد بيانات للفترة المحددة');
      $('dimensions-prev').disabled = page <= 1;
      $('dimensions-next').disabled = page * 50 >= data.total;
    } catch (_) { if (id === requestId) { body.replaceChildren(); status.textContent = t('تعذر تحميل التقرير'); } }
  }
  const reset = () => { page = 1; load(); };
  $('dimensions-refresh').onclick = reset;
  $('dimensions-prev').onclick = () => { if (page > 1) { page--; load(); } };
  $('dimensions-next').onclick = () => { page++; load(); };
  $('analytics-period-select').addEventListener('change', reset);
  $('btn-refresh-analytics').addEventListener('click', reset);
  // Load on demand when the audience tab is opened.
  $('analytics-tab-audience').addEventListener('click', load);
  if (location.hash === '#audience') load();
})();
