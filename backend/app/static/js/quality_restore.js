(() => {
  'use strict';
  const panel = document.getElementById('quality-restore-panel');
  if (!panel) return;
  const id = new URLSearchParams(location.search).get('v');
  const get = name => document.getElementById('quality-restore-' + name);
  const select = get('select'), file = get('file'), confirm = get('confirm');
  const submit = get('submit'), progress = get('progress'), status = get('status');
  const base = '/api/v1/admin/quality-settings/video/' + encodeURIComponent(id || '');
  let loaded = false, sending = false;
  function update() {
    submit.disabled = sending || !select.value || !file.files.length || !confirm.checked;
  }
  async function load() {
    if (!id || loaded) return;
    loaded = true;
    status.textContent = 'جارٍ قراءة الجودات المحذوفة…';
    try {
      const res = await fetch(base + '/restorable', {credentials:'same-origin', cache:'no-store'});
      if (!res.ok) throw new Error();
      const data = await res.json();
      select.replaceChildren(new Option('اختر الجودة', ''));
      for (const q of data.qualities) select.add(new Option(q, q));
      select.disabled = !data.qualities.length;
      status.textContent = data.qualities.length ? 'اختر الجودة المطابقة لملفاتك.'
        : 'لا توجد جودة محذوفة مؤهلة للاستعادة لهذه الحلقة حاليًا.';
    } catch (_) {
      loaded = false;
      status.textContent = 'تعذر تحميل الجودات. أغلق القسم وافتحه للمحاولة مجددًا.';
    }
    update();
  }
  panel.addEventListener('toggle', () => { if (panel.open) load(); });
  for (const input of [select, file, confirm]) input.addEventListener('change', update);
  get('form').addEventListener('submit', event => {
    event.preventDefault();
    if (submit.disabled) return;
    const csrfName = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie = document.cookie.split('; ').find(x => x.startsWith(csrfName + '='));
    const data = new FormData();
    data.append('file', file.files[0]);
    data.append('confirmed', 'true');
    const xhr = new XMLHttpRequest();
    xhr.open('POST', base + '/restore?quality=' + encodeURIComponent(select.value));
    if (cookie) xhr.setRequestHeader('X-CSRF-Token', decodeURIComponent(cookie.slice(csrfName.length + 1)));
    sending = true; update(); progress.hidden = false; progress.value = 0;
    status.textContent = 'جارٍ رفع ملف الجودة…';
    xhr.upload.onprogress = e => {
      if (e.lengthComputable) progress.value = Math.round(100 * e.loaded / e.total);
    };
    xhr.upload.onload = () => { status.textContent = 'اكتمل الرفع، جارٍ التحقق من الجودة…'; };
    xhr.onload = () => {
      let result = {};
      try { result = JSON.parse(xhr.responseText); } catch (_) {}
      if (xhr.status >= 200 && xhr.status < 300 && result.restored) {
        status.textContent = 'تمت استعادة جودة ' + result.quality + '. حدّث الصفحة لعرضها.';
        select.remove(select.selectedIndex);
        file.value = ''; confirm.checked = false;
      } else {
        status.textContent = typeof result.detail === 'string' ? result.detail : 'تعذرت استعادة الجودة.';
      }
    };
    xhr.onerror = () => { status.textContent = 'انقطع الاتصال. تحقق من حالة الجودة قبل إعادة الرفع.'; };
    xhr.onloadend = () => { sending = false; progress.hidden = true; update(); };
    xhr.send(data);
  });
})();
