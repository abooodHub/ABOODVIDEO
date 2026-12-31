(() => {
  const dialog = document.getElementById('bulkQualityDialog');
  const open = document.getElementById('btnBulkQuality');
  if (!dialog || !open) return;
  const options = document.getElementById('bulkQualityOptions');
  const preview = document.getElementById('bulkQualityPreview');
  const remove = document.getElementById('bulkQualityDelete');
  const result = document.getElementById('bulkQualityResult');
  const confirmLabel = document.getElementById('bulkQualityConfirmLabel');
  const confirmText = document.getElementById('bulkQualityConfirmText');
  let items = [], digest = '', busy = false, revision = 0, timer, controller;
  const qualities = () => [...options.querySelectorAll('input:checked')].map(x => x.value);
  const bytes = n => n >= 1e9 ? (n / 1e9).toFixed(2) + ' GB'
    : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB'
    : n >= 1000 ? (n / 1000).toFixed(1) + ' KB' : n + ' B';
  function sync() {
    preview.disabled = busy || !qualities().length;
    remove.disabled = busy || !digest || confirmText.value.trim() !== 'حذف';
    confirmLabel.hidden = !digest;
    options.querySelectorAll('input').forEach(x => { x.disabled = busy; });
  }
  function invalidate() {
    revision++;
    clearTimeout(timer);
    if (controller) controller.abort();
    controller = null;
    digest = '';
    confirmText.value = '';
    result.replaceChildren();
    sync();
  }
  async function request(selected, confirm, hash, signal) {
    const csrfName = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie = document.cookie.split('; ').find(x => x.startsWith(csrfName + '='));
    const headers = {'Content-Type':'application/json'};
    if (cookie) headers['X-CSRF-Token'] = decodeURIComponent(cookie.slice(csrfName.length + 1));
    const response = await fetch('/api/v1/admin/quality-settings/selection/delete', {
      method:'POST', credentials:'include', headers, signal,
      body:JSON.stringify({items, qualities:selected, confirm, preview_digest:hash || null})
    });
    if (!response.ok) throw new Error(response.status === 409
      ? 'تغيرت الملفات أو العناصر المحددة. أعد الحسبة.'
      : 'تعذر تنفيذ الطلب. تحقق من صلاحياتك وحاول مجددًا.');
    return response.json();
  }
  function showSize(data, selected) {
    const total = document.createElement('strong');
    total.className = 'bulk-quality-total';
    total.textContent = 'المساحة المتوقع توفيرها · ' + bytes(data.size_bytes);
    const list = document.createElement('div');
    list.className = 'bulk-quality-sizes';
    for (const q of selected) {
      const entry = document.createElement('span');
      const label = document.createElement('bdi');
      label.textContent = q + ' · ' + bytes(data.quality_sizes?.[q] || 0);
      entry.append(label);
      list.append(entry);
    }
    const detail = document.createElement('small');
    detail.textContent = 'الفيديوهات ' + data.video_count + ' · ملفات قابلة للحذف ' +
      data.eligible_count + ' · ملفات مستثناة ' + data.skipped_count;
    result.replaceChildren(total, list, detail);
    if (data.skipped_count) {
      const note = document.createElement('small');
      note.textContent = 'تُستثنى الملفات غير الآمنة للحذف، ومنها آخر جودة متاحة للمشاهدة.';
      result.append(note);
    }
  }
  async function calculate(version, selected) {
    if (version !== revision || !dialog.open) return;
    controller = new AbortController();
    result.textContent = 'جارٍ حساب حجم الملفات…';
    try {
      const data = await request(selected, null, null, controller.signal);
      if (version !== revision) return;
      showSize(data, selected);
      if (data.eligible_count) digest = data.preview_digest;
    } catch (e) {
      if (version !== revision || e.name === 'AbortError') return;
      result.textContent = e.message;
    } finally {
      if (version === revision) { controller = null; sync(); }
    }
  }
  function schedule(immediate = false) {
    invalidate();
    const selected = qualities(), version = revision;
    if (!selected.length) return;
    if (immediate) calculate(version, selected);
    else {
      result.textContent = 'جارٍ حساب حجم الملفات…';
      timer = setTimeout(() => calculate(version, selected), 400);
    }
  }
  open.addEventListener('click', () => {
    const selected = [...(window.__abood_drive_state?.selectedItems.values() || [])];
    items = selected.filter(x => ['video','folder','series','season'].includes(x.type))
      .map(x => ({type:x.type, id:x.id}));
    if (!items.length) return;
    if (items.length > 500) { window.alert('اختر 500 عنصر أو أقل في كل عملية.'); return; }
    document.getElementById('bulkQualityScope').textContent = 'العناصر المحددة · ' + items.length;
    options.querySelectorAll('input').forEach(x => { x.checked = false; });
    invalidate();
    dialog.showModal();
  });
  options.addEventListener('change', () => schedule());
  preview.addEventListener('click', () => schedule(true));
  confirmText.addEventListener('input', sync);
  const close = () => { if (!busy) dialog.close(); };
  document.getElementById('bulkQualityClose').addEventListener('click', close);
  document.getElementById('bulkQualityCancel').addEventListener('click', close);
  dialog.addEventListener('cancel', e => { if (busy) e.preventDefault(); });
  dialog.addEventListener('close', invalidate);
  remove.addEventListener('click', async () => {
    if (remove.disabled) return;
    const selected = qualities(), hash = digest;
    busy = true; sync();
    try {
      const data = await request(selected, 'DELETE', hash);
      dialog.close();
      document.dispatchEvent(new CustomEvent('abv-quality-selection-changed'));
      window.alert('تم تحرير ' + bytes(data.removed_bytes) + ' · ملفات مؤجلة للتنظيف ' + data.pending_cleanup_count);
    } catch (e) {
      invalidate();
      result.textContent = e.message;
    } finally { busy = false; sync(); }
  });
  sync();
})();
