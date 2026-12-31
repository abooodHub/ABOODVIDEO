(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('object-storage')) return;
  const tr = s => window.AVi18n?.t(s) ?? s;
  const root = '/api/v1/admin/object-storage';
  const csrf = () => {
    const name = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie = document.cookie.split('; ').find(x => x.startsWith(name + '='));
    return cookie ? decodeURIComponent(cookie.slice(name.length + 1)) : '';
  };
  async function api(path = '', method = 'GET', body) {
    const res = await fetch(root + path, {method, credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf()},
      body: body === undefined ? undefined : JSON.stringify(body)});
    const data = await res.json();
    if (!res.ok) throw new Error(tr('تعذر تنفيذ عملية التخزين') + ' (' + res.status + ')');
    return data;
  }
  const status = text => { el('object-status').textContent = text; };
  const form = el('node-form');
  const policy = el('replication-policy');
  const copy = el('copy-form');
  let editing = null;
  let initial = true;
  let nodes = [];
  function options(select, rows, empty) {
    const previous = select.value;
    select.replaceChildren();
    if (empty) select.add(new Option(tr('بدون'), ''));
    rows.forEach(row => select.add(new Option(row.name || row.title, row.id)));
    if ([...select.options].some(o => o.value === previous)) select.value = previous;
  }
  function closeEditor() {
    editing = null;
    form.reset();
    form.hidden = true;
    for (const key of ['endpoint', 'bucket', 'region']) form.elements[key].readOnly = false;
  }
  function editNode(node) {
    closeEditor();
    editing = node?.id || null;
    form.hidden = false;
    el('node-heading').textContent = tr(editing ? 'تعديل المخزن' : 'إعداد المخزن');
    if (node) {
      for (const key of ['name', 'endpoint', 'bucket', 'region', 'cdn_base', 'cdn_key_id',
                         'storage_cost_gib_month', 'origin_cost_gib', 'cdn_cost_gib'])
        form.elements[key].value = node[key] ?? '';
      form.elements.capacity_gib.value = node.capacity_bytes ? node.capacity_bytes / 1073741824 : '';
      for (const key of ['endpoint', 'bucket', 'region']) form.elements[key].readOnly = true;
    }
    form.elements.access_key.required = !editing;
    form.elements.secret_key.required = !editing;
    form.elements.name.focus();
  }
  function button(text, handler) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'btn btn-secondary'; b.textContent = tr(text);
    b.addEventListener('click', async () => {
      b.disabled = true;
      try { await handler(); } catch (e) { status(e.message); }
      finally { b.disabled = false; }
    });
    return b;
  }
  function render(data) {
    nodes = data.nodes;
    const container = el('object-nodes');
    container.replaceChildren();
    if (!nodes.length) container.textContent = tr('لا توجد مخازن خارجية مضافة.');
    nodes.forEach(n => {
      const row = document.createElement('div');
      row.className = 'platform-panel';
      const label = document.createElement('p');
      label.textContent = n.name + ' · ' + n.bucket + ' · ' +
        (n.used_bytes / 1073741824).toFixed(2) + ' GiB · $' + n.estimated_usd.toFixed(4);
      row.append(label, button('تعديل', () => editNode(n)), ' ',
        button('اختبار الاتصال', async () => { await api('/nodes/' + n.id + '/test', 'POST'); status(tr('الاتصال سليم.')); }), ' ',
        button(n.enabled ? 'تعطيل' : 'تفعيل', async () => {
          await api('/nodes/' + n.id + '?enabled=' + !n.enabled, 'PATCH'); await refresh();
        }));
      container.append(row);
    });
    options(policy.elements.backup_node_id, nodes.filter(n => n.enabled), true);
    options(copy.elements.node_id, nodes.filter(n => n.enabled), false);
    if (initial) {
      policy.elements.auto_primary.checked = !!data.policy.auto_primary;
      policy.elements.database_backup.checked = !!data.policy.database_backup;
      policy.elements.backup_node_id.value = data.policy.backup_node_id || '';
      initial = false;
    }
    const backups = el('database-backups');
    backups.replaceChildren();
    if (!data.backups.length) backups.textContent = tr('لا توجد نسخ لقاعدة البيانات.');
    data.backups.forEach(b => {
      const row = document.createElement('p');
      row.textContent = b.day + ' · ' + (nodes.find(n => n.id === b.node_id)?.name || b.node_id) +
        ' · ' + b.status + (b.error ? ' · ' + b.error : '') + (b.object_key ? ' · ' + b.object_key : '');
      backups.append(row);
    });
    const jobs = el('object-jobs');
    jobs.replaceChildren();
    if (!data.jobs.length) jobs.textContent = tr('لا توجد مهام نقل.');
    data.jobs.forEach(j => {
      const row = document.createElement('p');
      row.textContent = j.video_id + ' · ' + (nodes.find(n => n.id === j.node_id)?.name || j.node_id) +
        ' · ' + j.status + (j.error ? ' · ' + j.error : '');
      if (j.status === 'FAILED') row.append(' ', button('إعادة المحاولة', async () => {
        await api('/jobs/' + j.id + '/retry', 'POST'); await refresh();
      }));
      jobs.append(row);
    });
  }
  async function refresh() { render(await api()); }
  el('node-new').addEventListener('click', () => editNode(null));
  el('node-cancel').addEventListener('click', closeEditor);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const raw = Object.fromEntries(new FormData(form));
    const body = {};
    for (const k of ['name', 'endpoint', 'bucket', 'region', 'access_key', 'secret_key',
                     'cdn_base', 'cdn_key_id', 'cdn_private_key']) {
      if (raw[k] && (!editing || !['endpoint', 'bucket', 'region'].includes(k))) body[k] = raw[k];
    }
    for (const k of ['capacity_gib', 'storage_cost_gib_month', 'origin_cost_gib', 'cdn_cost_gib'])
      body[k] = raw[k] ? Number(raw[k]) : null;
    if (editing && raw.clear_cdn) Object.assign(body, {cdn_base: null, cdn_key_id: null, cdn_private_key: null});
    try {
      await api(editing ? '/nodes/' + editing : '/nodes', editing ? 'PUT' : 'POST', body);
      closeEditor(); status(tr('تم حفظ المخزن.')); await refresh();
    } catch (e) { status(e.message); }
  });
  policy.addEventListener('submit', async event => {
    event.preventDefault();
    try {
      await api('/policy', 'PUT', {auto_primary: policy.elements.auto_primary.checked, database_backup: policy.elements.database_backup.checked,
        backup_node_id: policy.elements.backup_node_id.value || null});
      status(tr('تم حفظ السياسة.'));
    } catch (e) { status(e.message); }
  });
  copy.addEventListener('submit', async event => {
    event.preventDefault();
    const evict = copy.elements.evict_local.checked;
    if (evict && !window.confirm(tr('ستزال ملفات الجيل المحلية بعد التحقق من النسخة البعيدة. هل تريد المتابعة؟'))) return;
    try {
      await api('/copies', 'POST', {video_id: copy.elements.video_id.value,
        node_id: copy.elements.node_id.value, prefer: true, evict_local: evict});
      status(tr('تمت إضافة مهمة النسخ.')); await refresh();
    } catch (e) { status(e.message); }
  });
  Promise.all([refresh(), api('/videos').then(v => options(copy.elements.video_id, v, false))])
    .catch(e => status(e.message));
  setInterval(() => refresh().catch(e => status(e.message)), 15000);
})();
