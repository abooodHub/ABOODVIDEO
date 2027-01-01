(() => {
  'use strict';
  const t = value => window.AVi18n?.t(value) || value;
  const el = id => document.getElementById('health-' + id);
  if (!el('start')) return;
  let cursor = null, complete = false, running = false, started = false, controller;
  let videos = 0, page = 0, issues = [], counts = {ok:0,missing:0,invalid:0,unknown:0};
  const pageSize = 30;
  const reasons = {
    playlist_missing:'قائمة التشغيل مفقودة', segment_missing:'مقطع مفقود',
    incomplete_playlist:'قائمة غير مكتملة', segment_count:'عدد مقاطع غير صالح',
    external_storage:'تخزين خارجي', unmanaged_path:'مسار غير مدعوم',
    unsupported_generation:'جيل غير مدعوم', playlist_too_large:'قائمة كبيرة',
    unsupported_segment:'صيغة مقطع غير مدعومة', read_error:'تعذر القراءة',
    subtitle_missing:'ملف ترجمة مفقود', subtitle_invalid:'ترجمة غير صالحة',
    no_ready_quality:'لا توجد جودة جاهزة', encrypted_segments:'مقاطع مشفرة',
    encrypted_key_unavailable:'مفتاح غير متاح', segment_invalid:'رأس مقطع غير صالح'
  };
  function filtered() {
    return el('filter').value ? issues.filter(i => i.status === el('filter').value) : issues;
  }
  function render() {
    const rows = filtered(), pages = Math.max(1, Math.ceil(rows.length / pageSize));
    page = Math.min(page, pages - 1);
    const list = el('issues');
    list.replaceChildren();
    for (const issue of rows.slice(page * pageSize, (page + 1) * pageSize)) {
      const row = document.createElement('li'), link = document.createElement('a');
      link.href = '/admin/videos/detail?v=' + encodeURIComponent(issue.video_id);
      link.textContent = issue.title;
      const note = document.createElement('small');
      note.textContent = [issue.quality, reasons[issue.reason] ? t(reasons[issue.reason]) : issue.reason, issue.recommendation].filter(Boolean).join(' · ');
      row.append(link, note); list.append(row);
    }
    el('page').textContent = rows.length ? (page + 1) + ' / ' + pages : '—';
    el('prev').disabled = page === 0;
    el('next').disabled = page + 1 >= pages;
    el('start').disabled = running || complete;
    el('stop').disabled = !running;
    el('reset').disabled = running || !started;
    el('deep').disabled = started;
    el('start').textContent = t(started && !complete ? 'استكمال الفحص' : 'بدء الفحص');
  }
  function status(prefix) {
    el('status').textContent = t(prefix) + ' · فُحصت ' + videos + ' حلقة · سليمة ' + counts.ok +
      ' · مفقودة ' + counts.missing + ' · غير صالحة ' + counts.invalid + ' · تعذر فحصها ' + counts.unknown;
  }
  async function scan() {
    if (running || complete) return;
    running = true; started = true; controller = new AbortController(); render(); status('جارٍ الفحص');
    try {
      do {
        const query = new URLSearchParams({limit: el('deep').checked ? '1' : '10'});
        if (el('deep').checked) query.set('deep','true');
        if (cursor) query.set('after', cursor);
        const response = await fetch('/api/v1/admin/quality-review/integrity?' + query,
          {credentials:'same-origin', cache:'no-store', signal:controller.signal});
        if (!response.ok) throw new Error(t('تعذر فحص الملفات'));
        const data = await response.json();
        if (data.next && data.next === cursor) throw new Error(t('تعذر متابعة الفحص'));
        videos += data.videos;
        for (const key of Object.keys(counts)) counts[key] += data.counts[key] || 0;
        issues.push(...data.issues);
        cursor = data.next;
        complete = !cursor;
        status(complete ? 'اكتمل الفحص' : 'جارٍ الفحص'); render();
      } while (!complete && !controller.signal.aborted);
      if (!complete) status('توقف الفحص');
    } catch (error) {
      status(error.name === 'AbortError' ? 'توقف الفحص' : 'تعذر الفحص، يمكنك الاستكمال');
    } finally { running = false; render(); }
  }
  el('start').addEventListener('click', scan);
  el('stop').addEventListener('click', () => controller?.abort());
  el('reset').addEventListener('click', () => {
    if (running) return;
    cursor = null; complete = started = false; videos = page = 0; issues = [];
    counts = {ok:0,missing:0,invalid:0,unknown:0};
    el('status').textContent = ''; render();
  });
  el('filter').addEventListener('change', () => { page = 0; render(); });
  el('prev').addEventListener('click', () => { if (page > 0) page--; render(); });
  el('next').addEventListener('click', () => { page++; render(); });
  render();
})();
