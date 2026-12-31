document.addEventListener('DOMContentLoaded', () => {
    const byId = id => document.getElementById(id);
    const dialog = byId('series-folder-dialog'), form = byId('series-folder-form');
    if (!dialog || !form) return;
    const select = byId('series-folder-select'), name = byId('series-folder-name');
    const preview = byId('series-folder-preview'), status = byId('series-folder-status');
    const check = byId('series-folder-check'), apply = byId('series-folder-apply');
    let folders = [], plan = null, busy = false;
    const token = () => {
        const key = (document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=';
        const cookie = document.cookie.split('; ').find(v => v.startsWith(key));
        return cookie ? decodeURIComponent(cookie.slice(key.length)) : '';
    };
    async function request(path, body) {
        const response = await fetch('/api/v1/admin/series-folders' + path, {
            method: body ? 'POST' : 'GET', credentials: 'include', cache: 'no-store',
            headers: body ? {'Content-Type':'application/json', 'X-CSRF-Token':token()} : {},
            body: body ? JSON.stringify(body) : undefined
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر تنفيذ الطلب');
        return data;
    }
    function reset() {
        plan = null; preview.hidden = true; preview.replaceChildren(); apply.disabled = true; status.textContent = '';
    }
    function setBusy(value) {
        busy = value; check.disabled = value; select.disabled = value; name.disabled = value;
        apply.disabled = value || !plan || plan.name_conflict || !plan.rows.some(r => !r.reason);
    }
    select.addEventListener('change', () => {
        reset(); name.value = folders.find(f => f.id === select.value)?.name || '';
    });
    name.addEventListener('input', reset);
    byId('close-series-folder').addEventListener('click', () => { if (!busy) dialog.close(); });
    dialog.addEventListener('cancel', e => { if (busy) e.preventDefault(); });
    byId('open-series-folder').addEventListener('click', async () => {
        reset(); select.replaceChildren(new Option('اختر مجلدًا', '')); name.value = '';
        dialog.showModal(); setBusy(true); status.textContent = 'جاري جلب المجلدات…';
        try {
            folders = await request('');
            folders.forEach(f => select.add(new Option(f.name + ' · ' + f.unassigned + ' فيديو', f.id)));
            const folder = byId('open-series-folder').dataset.folder;
            if (folder && folders.some(f => f.id === folder)) {
                select.value = folder; select.dispatchEvent(new Event('change'));
            } else if (folder) { status.textContent = 'لا توجد حلقات غير مرتبطة في هذا المجلد.'; return; }
            status.textContent = folders.length ? '' : 'لا توجد مجلدات تحتوي فيديوهات غير مرتبطة بمسلسل.';
        } catch (e) { status.textContent = e.message; }
        finally { setBusy(false); }
    });
    form.addEventListener('submit', async e => {
        e.preventDefault(); if (busy || !select.value || !name.value.trim()) return;
        reset(); setBusy(true);
        try {
            plan = await request('/preview', {folder_id:select.value, title:name.value.trim()});
            const list = document.createElement('ul');
            plan.rows.forEach(r => {
                const row = document.createElement('li');
                row.textContent = 'م' + r.season + ' · حلقة ' + (r.episode ?? '—') + ' · ' + r.title
                    + (r.reason ? ' · ' + r.reason : '');
                list.appendChild(row);
            });
            preview.appendChild(list); preview.hidden = false;
            const count = plan.rows.filter(r => !r.reason).length;
            status.textContent = plan.name_conflict ? 'يوجد مسلسل بهذا الاسم. اختر اسمًا آخر.'
                : count + ' حلقة قابلة للربط من ' + plan.rows.length + '. تُترك العناصر المتعارضة دون تغيير.';
        } catch (err) { status.textContent = err.message; }
        finally { setBusy(false); }
    });
    apply.addEventListener('click', async () => {
        if (!plan || busy) return;
        setBusy(true);
        try {
            const result = await request('/apply', {folder_id:select.value, title:name.value.trim(), digest:plan.digest, confirm:true});
            if (document.getElementById('work-library')) {
                dialog.close();
                document.dispatchEvent(new CustomEvent('work-open', {detail:result.title}));
            } else window.location.assign('/admin/series/detail?s=' + encodeURIComponent(result.title));
        } catch (err) { status.textContent = err.message; reset(); status.textContent = err.message; setBusy(false); }
    });
});
