(() => {
  const form = document.getElementById('viewer-policy');
  if (!form) return;
  const status = document.getElementById('viewer-policy-status');
  const button = form.querySelector('button');
  async function request(method, body) {
    const cookie = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const csrf = document.cookie.split(';').map(x => x.trim()).find(x => x.startsWith(cookie + '='))?.slice(cookie.length + 1) || '';
    const response = await fetch('/api/v1/admin/viewer-protection', {
      method, credentials: 'same-origin', cache: 'no-store',
      headers: {'Content-Type':'application/json', 'X-CSRF-Token':csrf},
      body: body ? JSON.stringify(body) : undefined
    });
    if (!response.ok) throw new Error();
    return response.json();
  }
  request('GET').then(policy => {
    form.elements.segment_pacing.checked = policy.segment_pacing;
    form.elements.watermark.checked = policy.watermark;
    form.elements.sharing_alerts.checked = policy.sharing_alerts;
    form.elements.device_threshold.value = policy.device_threshold;
    button.disabled = false;
  }).catch(() => { status.textContent = 'تعذر تحميل إعدادات حماية المشاهدين.'; });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    button.disabled = true;
    try {
      await request('PUT', {segment_pacing:form.elements.segment_pacing.checked, watermark:form.elements.watermark.checked,
        sharing_alerts:form.elements.sharing_alerts.checked,
        device_threshold:Number(form.elements.device_threshold.value)});
      status.textContent = 'تم حفظ إعدادات حماية المشاهدين.';
    } catch (_) { status.textContent = 'تعذر حفظ إعدادات حماية المشاهدين.'; }
    finally { button.disabled = false; }
  });
})();
