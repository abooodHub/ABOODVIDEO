(() => {
  'use strict';
  const tr = value => window.AVi18n?.t(value) ?? value;
  const byId = id => document.getElementById(id);
  const root = '/api/v1/auth/security';
  const message = byId('security-message');
  let pending = null;
  const csrf = () => {
    const name = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const entry = document.cookie.split('; ').find(x => x.startsWith(name + '='));
    return entry ? decodeURIComponent(entry.slice(name.length + 1)) : '';
  };
  async function api(path, method = 'GET', body) {
    const res = await fetch(root + path, {method, credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf()},
      body: body ? JSON.stringify(body) : undefined});
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : tr('تعذر تنفيذ العملية'));
    return data;
  }
  async function status() {
    const data = await api('');
    byId('factor-status').textContent = data.enabled ? tr('مفعّلة') + ' · ' + tr('رموز الاسترداد المتبقية') + ' ' + data.recovery_remaining : tr('غير مفعّلة');
    byId('factor-enroll').hidden = data.enabled;
    byId('factor-disable').hidden = !data.enabled;
  }
  function bind(id, handler) {
    byId(id).addEventListener('submit', async event => {
      event.preventDefault();
      const form = event.currentTarget;
      const button = form.querySelector('button');
      button.disabled = true;
      message.textContent = '';
      try { await handler(Object.fromEntries(new FormData(form))); form.reset(); }
      catch (err) { message.textContent = err.message; }
      finally { button.disabled = false; }
    });
  }
  bind('factor-enroll', async data => {
    const result = await api('/enroll', 'POST', data);
    pending = result.pending;
    byId('factor-secret').textContent = result.secret;
    byId('factor-uri').href = result.uri;
    byId('factor-confirm').hidden = false;
    byId('factor-enroll').hidden = true;
  });
  bind('factor-confirm', async data => {
    const result = await api('/confirm', 'POST', {...data, pending});
    pending = null;
    byId('factor-secret').textContent = '';
    byId('factor-uri').removeAttribute('href');
    byId('factor-confirm').hidden = true;
    const recovery = byId('factor-recovery');
    recovery.textContent = tr('احفظ رموز الاسترداد الآن، لن تظهر مجددًا.') + '\n' + result.recovery_codes.join('\n');
    recovery.hidden = false;
    await status();
  });
  byId('factor-cancel').addEventListener('click', () => {
    pending = null;
    byId('factor-secret').textContent = '';
    byId('factor-uri').removeAttribute('href');
    byId('factor-confirm').hidden = true;
    byId('factor-enroll').hidden = false;
  });
  bind('factor-disable', async data => {
    await api('/disable', 'POST', data);
    byId('factor-recovery').hidden = true;
    byId('factor-recovery').textContent = '';
    await status();
  });
  async function sessions() {
    const rows = await api('/sessions');
    const container = byId('security-sessions');
    container.replaceChildren();
    if (!rows.length) container.textContent = tr('لا توجد جلسات مسجلة.');
    rows.forEach(row => {
      const item = document.createElement('div');
      item.className = 'device-record' + (row.current ? ' is-current' : '');
      const agent = row.device || '';
      const browser = /Edg/.test(agent) ? 'Edge' : /Firefox/.test(agent) ? 'Firefox' :
        /Chrome/.test(agent) ? 'Chrome' : /Safari/.test(agent) ? 'Safari' : '';
      const platform = /Android|iPhone|iPad|Windows|Mac OS|Linux/.exec(agent)?.[0];
      const details = document.createElement('details');
      const title = document.createElement('summary');
      title.textContent = [row.current ? tr('الجلسة الحالية') : tr('جلسة أخرى'), browser, platform].filter(Boolean).join(' · ');
      const identity = document.createElement('small');
      identity.dir = 'ltr';
      identity.textContent = agent;
      details.append(title,identity);
      const meta = document.createElement('small');
      meta.dir = 'ltr';
      meta.textContent = [row.ip,new Date(row.created_at).toLocaleString()].join(' · ');
      item.append(details,meta);
      if (!row.current) {
        const button = document.createElement('button');
        button.className = 'btn btn-secondary';
        button.textContent = tr('إنهاء الجلسة');
        button.addEventListener('click', async () => {
          button.disabled = true;
          try { await api('/sessions/' + row.id, 'DELETE'); await sessions(); }
          catch (err) { message.textContent = err.message; button.disabled = false; }
        });
        item.append(' ', button);
      }
      container.append(item);
    });
  }
  async function protectionApi(path, method = 'GET', body) {
    const res = await fetch('/api/v1/admin/viewer-protection' + path, {method, credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf()},
      body: body ? JSON.stringify(body) : undefined});
    if (!res.ok) throw new Error(tr('تعذر تحميل إعدادات حماية المشاهدين أو حفظها'));
    return res.json();
  }
  async function protection() {
    const activity = await protectionApi('/activity');
    const activityBox = byId('security-activity');
    activityBox.replaceChildren();
    const summary = document.createElement('p');
    summary.textContent = tr('محاولات الدخول الفاشلة خلال 15 دقيقة') + ' · ' + activity.failed_logins_15m;
    activityBox.append(summary);
    activity.events.forEach(event => {
      const row = document.createElement('p');
      const label = event.action === 'ADMIN_NEW_DEVICE_LOGIN' ? tr('دخول إداري من جهاز جديد') : tr('فشل المصادقة الثنائية');
      row.textContent = new Date(event.at).toLocaleString() + ' · ' + label + (event.user_id ? ' · ' + event.user_id : '');
      activityBox.append(row);
    });
    const alerts = await protectionApi('/alerts');
    const box = byId('sharing-alerts');
    box.replaceChildren();
    if (!alerts.length) box.textContent = tr('لا توجد تنبيهات مسجلة.');
    alerts.forEach(alert => {
      const line = document.createElement('p');
      line.textContent = new Date(alert.at * 1000).toLocaleString() + ' · ' + tr('حساب مرجعي') + ' ' + alert.user_id + ' · ' + tr('بصمات أجهزة') + ' ' + alert.count;
      box.append(line);
    });
  }
  // Each section must report its own loading failure, including when the
  // account-factor section is currently hidden.
  status().catch(err => { byId('factor-status').textContent = err.message; });
  byId('security-refresh').addEventListener('click', async event => {
    const button = event.currentTarget;
    button.disabled = true;
    message.textContent = '';
    try { await sessions(); }
    catch (err) { message.textContent = err.message; }
    finally { button.disabled = false; }
  });
  sessions().catch(err => { byId('security-sessions').textContent = err.message; });
  protection().catch(err => {
    byId('security-activity').textContent = err.message;
    byId('sharing-alerts').textContent = err.message;
  });
})();
