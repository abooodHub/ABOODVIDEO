(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('review-scan')) return;
  const tr = text => window.AVi18n?.t(text) ?? text;
  const chosen = new Map();
  const limit = 25;
  let offset = 0, total = 0, busy = false, loaded = false;
  const make = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const bytes = value => {
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
    let n = Number(value) || 0, i = 0;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
    return n.toFixed(i ? 2 : 0) + ' ' + units[i];
  };
  const csrf = () => {
    const name = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie = document.cookie.split('; ').find(part => part.startsWith(name + '='));
    return cookie ? decodeURIComponent(cookie.slice(name.length + 1)) : '';
  };
  async function request(url, method = 'GET') {
    const response = await fetch(url, {method, credentials: 'same-origin', cache: 'no-store',
      headers: {'Accept': 'application/json', 'X-CSRF-Token': csrf()}});
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }
  function totals() {
    const rows = el('review-totals');
    rows.replaceChildren();
    const items = [...chosen.values()];
    const facts = [
      ['المجلدات المحددة', items.length],
      ['عدد الملفات', items.reduce((n, x) => n + x.file_count, 0)],
      ['حجم الملفات', bytes(items.reduce((n, x) => n + x.size_bytes, 0))],
      ['المساحة المخصصة تقديريًا', bytes(items.reduce((n, x) => n + x.allocated_bytes_estimate, 0))]
    ];
    for (const [label, value] of facts) {
      const row = make('div');
      row.append(make('dt', tr(label)), make('dd', String(value)));
      rows.append(row);
    }
    el('review-clear').disabled = !items.length;
  }
  function controls() {
    el('review-scan').disabled = busy;
    el('review-prev').disabled = busy || !loaded || offset === 0;
    el('review-next').disabled = busy || !loaded || offset + limit >= total;
  }
  function renderItems(items) {
    const list = el('review-items');
    list.replaceChildren();
    if (!items.length) list.append(make('p', tr('لا توجد مجلدات مرشحة في هذه الصفحة.'), 'platform-muted'));
    for (const item of items) {
      const row = make('label', null, 'storage-review-row');
      const check = make('input');
      check.type = 'checkbox';
      check.value = item.video_id;
      check.disabled = !item.complete;
      check.checked = chosen.has(item.video_id);
      check.addEventListener('change', () => {
        if (check.checked) chosen.set(item.video_id, item);
        else chosen.delete(item.video_id);
        totals();
      });
      const info = make('span');
      const id = make('bdi', item.video_id);
      const meta = make('small', bytes(item.size_bytes) + ' · ' + item.file_count + ' ' + tr('ملف'));
      info.append(id, meta);
      if (!item.complete) info.append(make('small', tr('الفحص غير مكتمل')));
      row.append(check, info);
      list.append(row);
    }
  }
  function renderJobs(jobs) {
    const list = el('review-jobs');
    list.replaceChildren();
    if (!jobs.length) list.append(make('p', tr('لا توجد مهام نقل مسجلة.'), 'platform-muted'));
    const states = {PENDING:'في الانتظار', RUNNING:'قيد النقل', COMPLETE:'مكتمل', FAILED:'فشل'};
    for (const job of jobs) {
      const row = make('div', null, 'storage-review-row');
      const info = make('span');
      info.append(make('bdi', job.video_id), make('small', tr(states[job.status] || job.status)));
      row.append(info);
      if (job.status === 'FAILED') {
        const retry = make('button', tr('إعادة المحاولة'), 'btn btn-secondary');
        retry.type = 'button';
        retry.addEventListener('click', async () => {
          retry.disabled = true;
          try {
            await request('/api/v1/admin/object-storage/jobs/' + job.id + '/retry', 'POST');
            await scan(false);
          } catch (error) {
            el('review-status').textContent = tr('تعذرت إعادة المحاولة') + ' (' + error.message + ')';
            retry.disabled = false;
          }
        });
        row.append(retry);
      }
      list.append(row);
    }
  }
  async function scan(reset, requestedOffset = offset) {
    if (busy) return;
    busy = true; controls();
    if (reset) { chosen.clear(); totals(); requestedOffset = 0; }
    el('review-status').textContent = tr('جارٍ فحص التخزين…');
    try {
      const data = await request('/api/v1/admin/storage/review?offset=' + requestedOffset + '&limit=' + limit);
      const review = data.review;
      offset = requestedOffset; total = review.total; loaded = true;
      renderItems(review.items); renderJobs(data.jobs);
      el('review-page').textContent = total ? (offset + 1) + '–' + Math.min(offset + limit, total) + ' / ' + total : '0';
      el('review-status').textContent = review.complete ? tr('اكتمل فحص الصفحة الحالية.') : tr('الفحص غير مكتمل. بعض الملفات غير متاحة.');
      el('review-status').dataset.state = review.complete ? 'ok' : 'error';
    } catch (error) {
      el('review-status').textContent = tr('تعذر فحص التخزين') + ' (' + error.message + ')';
      el('review-status').dataset.state = 'error';
      loaded = false;
      el('review-items').replaceChildren();
      chosen.clear(); totals();
    } finally { busy = false; controls(); }
  }
  el('review-scan').addEventListener('click', () => scan(true));
  el('review-prev').addEventListener('click', () => scan(false, Math.max(0, offset - limit)));
  el('review-next').addEventListener('click', () => scan(false, offset + limit));
  el('review-clear').addEventListener('click', () => {
    chosen.clear(); totals();
    el('review-items').querySelectorAll('input[type=checkbox]').forEach(input => { input.checked = false; });
  });
  totals(); controls();
})();
