(() => {
  const form = document.getElementById('series-quality-form');
  if (!form) return;
  let name = new URLSearchParams(location.search).get('s');
  const options = document.getElementById('series-quality-options');
  const status = document.getElementById('series-quality-status');
  const save = document.getElementById('series-quality-save');
  const remove = document.getElementById('series-quality-delete');
  let url = '/api/v1/admin/quality-settings/series?name=' + encodeURIComponent(name || '');
  let deleteUrl = '/api/v1/admin/quality-settings/series/delete?name=' + encodeURIComponent(name || '');
  let saved = '';
  let info = null;
  let generation = 0;
  const total = document.getElementById('series-quality-total');
  const note = document.getElementById('series-quality-estimate-note');
  const dialog = document.getElementById('qualityConfirmDialog');
  const confirmInput = document.getElementById('qualityConfirmInput');
  const confirmButton = document.getElementById('qualityConfirmSubmit');
  confirmInput?.addEventListener('input', () => { confirmButton.disabled = confirmInput.value.trim() !== 'حذف'; });
  confirmButton?.addEventListener('click', () => {
    if (confirmInput.value.trim() === 'حذف') dialog.close('delete');
  });
  function confirmDelete(preview) {
    if (!dialog) return Promise.resolve(false);
    document.getElementById('qualityConfirmSummary').textContent =
      preview.eligible_count + ' ملف · ' + formatBytes(preview.size_bytes) + ' · '
      + preview.skipped_count + ' مستثنى.';
    confirmInput.value = ''; confirmButton.disabled = true;
    dialog.returnValue = '';
    return new Promise(resolve => {
      dialog.addEventListener('close', () => resolve(dialog.returnValue === 'delete'), {once:true});
      dialog.showModal(); confirmInput.focus();
    });
  }
  const formatBytes = bytes => bytes >= 1e9
    ? (bytes / 1e9).toFixed(2) + ' GB'
    : (bytes / 1e6).toFixed(1) + ' MB';
  function updateEstimate() {
    if (!info) return;
    remove.disabled = !selection().length;
    const selected = selection();
    const bytes = selected.reduce((sum, q) => sum + (info.size_bytes[q] || 0), 0);
    const unknown = selected.reduce((sum, q) => sum + (info.unknown_size_counts[q] || 0), 0);
    total.textContent = unknown && !bytes ? 'غير متاح' : formatBytes(bytes);
    note.textContent = (unknown ? 'هناك ' + unknown + ' حلقة لم يتوفر حجم مستقل لجودتها. ' : '')
      + 'التعطيل وحده لا يحرر مساحة. زر حذف الملفات يفحص الحجم قبل التأكيد.';
  }
  const selection = () => [...options.querySelectorAll('input:checked')].map(x => x.value);
  const changed = () => { save.disabled = JSON.stringify(selection()) === saved; updateEstimate(); };
  function render(data) {
    info = data;
    options.replaceChildren();
    for (const quality of data.available_qualities) {
      const label = document.createElement('label');
      const input = document.createElement('input');
      input.type = 'checkbox'; input.value = quality;
      input.checked = data.disabled_qualities.includes(quality);
      const title = document.createElement('strong'); title.textContent = quality;
      const count = document.createElement('small');
      count.textContent = (data.ready_counts[quality] || 0) + ' حلقة جاهزة · '
        + (data.size_bytes[quality] ? formatBytes(data.size_bytes[quality]) : 'حجم غير متاح');
      label.append(input, title, count);
      options.append(label);
    }
    saved = JSON.stringify(selection()); changed();
  }
  async function load() {
    const current = ++generation;
    info = null; options.replaceChildren(); save.disabled = true; remove.disabled = true;
    status.textContent = 'جارٍ تحميل الجودات…';
    try {
      const response = await fetch(url, {credentials:'include',cache:'no-store'});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (current !== generation) return;
      render(data);
      status.textContent = name ? 'حدد الجودات للتعطيل أو لحذف ملفاتها من العمل.' : 'حدد الجودات ثم اضغط حذف ملفات الجودات المحددة.';
    } catch (_) { if (current === generation) status.textContent = 'تعذر تحميل إعدادات الجودات. أعد تحميل الصفحة للمحاولة.'; }
  }
  options.addEventListener('change', changed);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const current = generation;
    save.disabled = true;
    try {
      const csrfName = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
      const cookie = document.cookie.split('; ').find(x => x.startsWith(csrfName + '='));
      const headers = {'Content-Type':'application/json'};
      if (cookie) headers['X-CSRF-Token'] = decodeURIComponent(cookie.slice(csrfName.length + 1));
      const response = await fetch(url, {method:'PUT', credentials:'include',headers,
        body:JSON.stringify({disabled_qualities:selection()})});
      if (!response.ok) {
        if (response.status === 422) throw new Error('يجب إبقاء جودة متاحة واحدة على الأقل.');
        throw new Error('تعذر حفظ الإعدادات.');
      }
      const data = await response.json();
      if (current !== generation) return;
      render(data);
      status.textContent = 'تم الحفظ. لم تُحذف أي ملفات.';
    } catch (error) { if (current === generation) { status.textContent = error.message || 'تعذر الحفظ.'; changed(); } }
  });
  remove.addEventListener('click', async () => {
    const qualities = selection();
    if (!qualities.length) return;
    const current = generation, target = deleteUrl;
    remove.disabled = true;
    const csrfName = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie = document.cookie.split('; ').find(x => x.startsWith(csrfName + '='));
    const headers = {'Content-Type':'application/json'};
    if (cookie) headers['X-CSRF-Token'] = decodeURIComponent(cookie.slice(csrfName.length + 1));
    const request = async confirm => {
      const response = await fetch(target,
        {method:'POST', credentials:'include', headers, body:JSON.stringify({qualities, confirm})});
      if (!response.ok) throw new Error('تعذر تنفيذ الطلب. قد تكون الملفات مرتبطة بتخزين خارجي أو مهمة معالجة.');
      return response.json();
    };
    try {
      status.textContent = 'جارٍ فحص الملفات…';
      const preview = await request(null);
      if (current !== generation) return;
      if (!preview.eligible_count) {
        status.textContent = 'لا توجد ملفات محلية مؤهلة للحذف. قد تكون مرتبطة بنسخ تخزين أو لا توجد جودة بديلة.';
        return;
      }
      if (!await confirmDelete(preview)) { status.textContent = 'أُلغي الحذف.'; return; }
      if (current !== generation) return;
      const result = await request('DELETE');
      if (current !== generation) return;
      await load();
      status.textContent = 'تم تحرير ' + formatBytes(result.removed_bytes) + '. ملفات مؤجلة للتنظيف ' +
        result.pending_cleanup_count + '، مستثناة ' + result.skipped_count + '.';
    } catch (error) { status.textContent = error.message; }
    finally { updateEstimate(); }
  });
  function handleSeriesQuality(event) {
    const wrapper = document.getElementById('quality-series-tools');
    const message = document.getElementById('quality-series-note');
    if (!wrapper || !message) return;
    const detail = event.detail;
    name = typeof detail === 'string' ? detail : detail?.name;
    const videoId = detail?.id || wrapper.dataset.videoId;
    if (!name && videoId) {
      const base = '/api/v1/admin/quality-settings/video/' + encodeURIComponent(videoId);
      url = base + '/qualities';
      deleteUrl = base + '/delete';
      wrapper.hidden = false;
      save.hidden = true; save.style.display = 'none';
      document.getElementById('series-quality-title').textContent = 'حذف جودات هذا الفيديو';
      wrapper.querySelector('.series-quality-panel > div > p').textContent = 'حدد الجودات التي تريد حذف ملفاتها من هذا الفيديو.';
      message.textContent = 'تخص الأدوات هذا الفيديو فقط.';
      load();
      return;
    }
    if (!name) { message.textContent = 'تعذر تحديد الفيديو.'; return; }
    url = '/api/v1/admin/quality-settings/series?name=' + encodeURIComponent(name);
    deleteUrl = '/api/v1/admin/quality-settings/series/delete?name=' + encodeURIComponent(name);
    wrapper.hidden = false;
    message.textContent = 'أدوات الحذف الجماعي تخص جميع حلقات ' + name + '.';
    load();
  }
  document.addEventListener('abv-series-quality', handleSeriesQuality);
  document.addEventListener('abv-series-quality-reset', () => {
    generation++; info = null; options.replaceChildren(); save.disabled = true; remove.disabled = true;
  });
  const wrapper = document.getElementById('quality-series-tools');
  if (wrapper && Object.hasOwn(wrapper.dataset, 'seriesName')) {
    handleSeriesQuality({detail: {name: wrapper.dataset.seriesName, id: wrapper.dataset.videoId}});
  } else if (name && !wrapper) load();
})();


