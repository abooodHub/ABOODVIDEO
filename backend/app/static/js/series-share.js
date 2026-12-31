document.addEventListener('DOMContentLoaded', () => {
    const el = id => document.getElementById(id);
    const dialog = el('series-share-dialog');
    if (!dialog) return;
    const status = el('series-share-status'), url = el('series-share-url');
    const list = el('series-share-episodes'), create = el('series-share-create');
    const copy = el('series-share-copy'), copyEmbeds = el('series-embed-copy'), download = el('series-embed-json');
    let target = null, episodes = [];
    function csrf() {
        const key = (document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=';
        const cookie = document.cookie.split('; ').find(v => v.startsWith(key));
        return cookie ? decodeURIComponent(cookie.slice(key.length)) : '';
    }
    async function request(path, post = false) {
        const response = await fetch(path, {method:post ? 'POST' : 'GET', credentials:'include', cache:'no-store',
            headers:post ? {'X-CSRF-Token':csrf()} : {}});
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر تنفيذ الطلب');
        return data;
    }
    async function copyText(text) {
        try { await navigator.clipboard.writeText(text); }
        catch (_) {
            const field = document.createElement('textarea'); field.value = text; dialog.append(field);
            field.select(); const ok = document.execCommand('copy'); field.remove();
            if (!ok) throw new Error('تعذر النسخ');
        }
        status.textContent = 'تم النسخ.';
    }
    function selected() {
        const ids = new Set([...list.querySelectorAll('input:checked')].map(c => c.value));
        return episodes.filter(e => ids.has(e.id)).map(e => ({title:e.title, season:e.season, episode:e.episode,
            embed_url:location.origin + e.embed_path}));
    }
    function update() {
        const n = selected().length;
        copyEmbeds.disabled = download.disabled = !n;
        el('series-selection-share').disabled = !n || n > 50;
    }
    function setLink(data) {
        url.value = data.share_url ? location.origin + data.share_url : '';
        copy.disabled = !url.value; create.hidden = !!url.value || !target;
        if (data.password_required) status.textContent = 'الرابط الحالي محمي بكلمة مرور.';
    }
    el('sd-share-series').addEventListener('click', async () => {
        target = null; episodes = []; list.replaceChildren(); url.value = ''; copy.disabled = true;
        create.hidden = true; status.textContent = 'جاري تحميل بيانات المشاركة…'; update(); dialog.showModal();
        try {
            const name = new URLSearchParams(location.search).get('s') || '';
            const data = await request('/api/v1/admin/series-folders/share-target?name=' + encodeURIComponent(name));
            target = data.series_id; episodes = data.episodes;
            const seasonSelect = el('season-share-select'), seasonButton = el('season-share-create');
            seasonSelect.replaceChildren(...(data.seasons || []).map(s => new Option('الموسم ' + s.number, s.id)));
            seasonButton.disabled = !seasonSelect.value;
            for (const ep of episodes) {
                const label = document.createElement('label'), box = document.createElement('input');
                box.type = 'checkbox'; box.value = ep.id; box.checked = true;
                box.addEventListener('change', update);
                label.append(box, document.createTextNode('م' + ep.season + ' · حلقة ' + (ep.episode ?? '—') + ' · ' + ep.title));
                list.append(label);
            }
            if (target) {
                const existing = await request('/api/v1/drive/shares/target/series/' + target);
                setLink(existing);
            } else create.hidden = true;
            status.textContent = !target ? 'لا يوجد سجل مسلسل فريد لإنشاء رابط الصفحة. روابط التضمين متاحة أدناه.'
                : url.value ? (status.textContent.includes('كلمة مرور') ? status.textContent : 'رابط الصفحة موجود.') : '';
            update();
        } catch (err) { status.textContent = err.message; }
    });
    el('season-share-create').addEventListener('click', async () => {
        const button = el('season-share-create'), id = el('season-share-select').value;
        if (!id) return;
        button.disabled = true;
        try {
            const data = await request('/api/v1/admin/series-folders/season-share/' + id, true);
            await copyText(location.origin + data.share_url);
            if (data.password_required) status.textContent = 'تم نسخ الرابط المحمي بكلمة مرور.';
        } catch (e) { status.textContent = e.message; }
        finally { button.disabled = false; }
    });
    el('series-selection-share').addEventListener('click', async () => {
        const ids = [...list.querySelectorAll('input:checked')].map(c => c.value);
        try {
            const response = await fetch('/api/v1/admin/series-folders/selection-share', {
                method:'POST', credentials:'include', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf()},
                body:JSON.stringify({ids})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر إنشاء الرابط');
            await copyText(location.origin + data.share_url);
            status.textContent = 'تم نسخ رابط الحلقات المحددة، صالح لمدة 30 يومًا.';
        } catch (e) { status.textContent = e.message; }
    });
    el('series-share-close').addEventListener('click', () => dialog.close());
    create.addEventListener('click', async () => {
        if (!target) return;
        create.disabled = true;
        try {
            const data = await request('/api/v1/admin/series-folders/share-create/' + target, true);
            setLink(data); status.textContent = 'رابط صفحة الحلقات جاهز.';
        } catch (err) { status.textContent = err.message; }
        finally { create.disabled = false; }
    });
    copy.addEventListener('click', () => copyText(url.value).catch(e => { status.textContent = e.message; }));
    for (const [id, checked] of [['series-share-all', true], ['series-share-none', false]]) {
        el(id).addEventListener('click', () => { list.querySelectorAll('input').forEach(c => { c.checked = checked; }); update(); });
    }
    copyEmbeds.addEventListener('click', () => copyText(selected().map(e => e.embed_url).join('\n'))
        .catch(e => { status.textContent = e.message; }));
    download.addEventListener('click', () => {
        const blob = new Blob([JSON.stringify(selected(), null, 2)], {type:'application/json'});
        const objectUrl = URL.createObjectURL(blob), a = document.createElement('a');
        a.href = objectUrl; a.download = 'series-episodes.json'; a.click(); URL.revokeObjectURL(objectUrl);
    });
});
