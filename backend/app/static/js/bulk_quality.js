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
  const endpoint = '/api/v1/admin/quality-settings/selection/jobs';
  const pendingKey = 'abv-quality-delete-job';
  let items = [], digest = '', busy = false;
  const qualities = () => [...options.querySelectorAll('input:checked')].map(x => x.value);
  const bytes = n => n >= 1e9 ? (n / 1e9).toFixed(2) + ' GB'
    : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB'
    : n >= 1000 ? (n / 1000).toFixed(1) + ' KB' : n + ' B';
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  function sync() {
    preview.disabled = busy || !qualities().length;
    remove.disabled = busy || !digest || confirmText.value.trim() !== 'حذف';
    confirmLabel.hidden = !digest;
    options.querySelectorAll('input').forEach(x => { x.disabled = busy; });
    document.getElementById('bulkQualityClose').disabled = busy;
    document.getElementById('bulkQualityCancel').disabled = busy;
  }
  function invalidate() {
    digest = '';
    confirmText.value = '';
    result.replaceChildren();
    sync();
  }
  function headers() {
    const name = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie = document.cookie.split('; ').find(x => x.startsWith(name + '='));
    const h = {'Content-Type':'application/json'};
    if (cookie) h['X-CSRF-Token'] = decodeURIComponent(cookie.slice(name.length + 1));
    return h;
  }
  function errorFor(status) {
    if (status === 401 || status === 403) return 'انتهت الجلسة أو لا تملك صلاحية تنفيذ العملية.';
    if (status === 409) return 'تغيرت الملفات أو توجد عملية أخرى جارية. أعد الحسبة بعد انتهائها.';
    if (status === 404) return 'تعذر العثور على العملية. تحقق من حالتها قبل إعادة الحذف.';
    return 'تعذر الاتصال بالخادم. تحقق من حالة العملية قبل إعادة المحاولة.';
  }
  async function sendJob(id, selected, confirm, hash) {
    const body = JSON.stringify({job_id:id, items, qualities:selected, confirm, preview_digest:hash || null});
    for (let attempt = 0; attempt < 3; attempt++) {
      let response;
      try {
        response = await fetch(endpoint, {method:'POST', credentials:'include', headers:headers(), body});
      } catch (e) {
        if (attempt === 2) throw new Error(errorFor(0));
        await sleep(1000 * (attempt + 1));
        continue; // Same job ID makes retries idempotent.
      }
      if (!response.ok) {
        const error = new Error(errorFor(response.status));
        error.terminal = response.status >= 400 && response.status < 500;
        throw error;
      }
      return response.json();
    }
  }
  async function waitJob(id) {
    let failures = 0;
    for (;;) {
      await sleep(2500);
      let response;
      try {
        response = await fetch(endpoint + '/' + encodeURIComponent(id), {credentials:'include', cache:'no-store'});
      } catch (e) {
        if (++failures < 6) continue;
        throw new Error(errorFor(0));
      }
      if (response.status >= 500 && ++failures < 6) continue;
      if (!response.ok) throw new Error(errorFor(response.status));
      failures = 0;
      const job = await response.json();
      if (job.status === 'completed') return job.result;
      if (job.status === 'failed') {
        const error = new Error(errorFor(job.error_code));
        error.terminal = true;
        throw error;
      }
      if (job.status === 'unknown') throw new Error(errorFor(0));
    }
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
  async function calculate() {
    if (busy || !qualities().length) return;
    const selected = qualities(), id = crypto.randomUUID();
    invalidate();
    busy = true; sync();
    result.textContent = 'جارٍ حساب مساحة الملفات على الخادم… قد تستغرق العملية عدة دقائق.';
    try {
      await sendJob(id, selected, null, null);
      const data = await waitJob(id);
      showSize(data, selected);
      if (data.eligible_count) digest = data.preview_digest;
    } catch (e) { result.textContent = e.message; }
    finally { busy = false; sync(); }
  }
  function finish(data) {
    sessionStorage.removeItem(pendingKey);
    dialog.close();
    document.dispatchEvent(new CustomEvent('abv-quality-selection-changed'));
    window.alert('تم تحرير ' + bytes(data.removed_bytes) + ' · ملفات مؤجلة للتنظيف ' + data.pending_cleanup_count);
  }
  open.addEventListener('click', () => {
    if (busy) return;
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
  options.addEventListener('change', invalidate);
  preview.addEventListener('click', calculate);
  confirmText.addEventListener('input', sync);
  const close = () => { if (!busy) dialog.close(); };
  document.getElementById('bulkQualityClose').addEventListener('click', close);
  document.getElementById('bulkQualityCancel').addEventListener('click', close);
  dialog.addEventListener('cancel', e => { if (busy) e.preventDefault(); });
  dialog.addEventListener('close', invalidate);
  remove.addEventListener('click', async () => {
    if (remove.disabled) return;
    const selected = qualities(), hash = digest, id = crypto.randomUUID();
    busy = true; sync();
    sessionStorage.setItem(pendingKey, id);
    result.textContent = 'جارٍ تنفيذ الحذف المؤكد على الخادم…';
    try {
      await sendJob(id, selected, 'DELETE', hash);
      finish(await waitJob(id));
    } catch (e) {
      digest = '';
      if (e.terminal) sessionStorage.removeItem(pendingKey);
      result.textContent = e.message + (e.terminal ? '' : ' رقم العملية محفوظ في هذه الجلسة.');
    } finally { busy = false; sync(); }
  });
  // Recover the status after a refresh without submitting another deletion.
  const pending = sessionStorage.getItem(pendingKey);
  if (pending) {
    busy = true;
    dialog.showModal(); sync();
    result.textContent = 'جارٍ التحقق من حالة عملية الحذف السابقة…';
    waitJob(pending).then(finish).catch(e => {
      if (e.terminal) sessionStorage.removeItem(pendingKey);
      result.textContent = e.message + ' تحقق من حالة الملفات قبل بدء عملية جديدة.';
    }).finally(() => { busy = false; sync(); });
  }
  sync();
})();
