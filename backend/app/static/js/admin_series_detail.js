window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* ABOODVIDEO Admin Series Detail (Phase 9). */
document.addEventListener('DOMContentLoaded', () => {
    const name = new URLSearchParams(window.location.search).get('s');
    const loading = document.getElementById('sd-loading');
    const feedback = document.getElementById('sd-feedback');

    const statusLabels = { READY: window.AVi18n.t('جاهز'), PROCESSING: window.AVi18n.t('قيد المعالجة'), FAILED: window.AVi18n.t('فشل'), CANCELLED: window.AVi18n.t('ملغى'), UPLOADING: window.AVi18n.t('جارٍ الرفع'), UPLOADED: window.AVi18n.t('تم الرفع'), QUEUED: window.AVi18n.t('بالانتظار'), PROBING: window.AVi18n.t('فحص المصدر'), VERIFYING: window.AVi18n.t('تحقق') };
    const fmtBytes = (bytes) => {
        if (!bytes) return '0 B';
        const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(1024));
        return (bytes / Math.pow(1024, i)).toFixed(i >= 3 ? 1 : 2) + ' ' + sizes[i];
    };
    const el = (tag, text, cls = []) => { const e = document.createElement(tag); if (text !== '') e.textContent = String(text); e.classList.add(...cls); return e; };
    const search = document.getElementById('sd-episode-search');
    const filter = document.getElementById('sd-status-filter');
    const count = document.getElementById('sd-filter-count');
    let allVideos = [], seasonNums = [];
    async function loadVideos() {
        const items = [];
        let total = Infinity, page = 1;
        while (items.length < total) {
            const response = await fetch('/api/v1/admin/videos?series_name=' + encodeURIComponent(name)
                + '&limit=100&sort=date&direction=desc&page=' + page++, {credentials:'include',cache:'no-store'});
            if (!response.ok) throw new Error();
            const data = await response.json();
            total = data.total;
            if (!data.items.length) break;
            items.push(...data.items);
        }
        return items;
    }
    const selected = new Set();
    const bulk = document.getElementById('work-bulk');
    const message = document.getElementById('work-bulk-status');
    const master = document.getElementById('work-select-all');
    const clear = document.getElementById('work-clear');
    function updateSelection() {
        const boxes = [...document.querySelectorAll('.work-episode-check')];
        for (const box of boxes) {
            box.checked = selected.has(box.value);
            box.closest('tr').classList.toggle('episode-picked', box.checked);
        }
        function state(input, rows) {
            const n = rows.filter(c => c.checked).length;
            input.disabled = !rows.length;
            input.checked = n > 0 && n === rows.length;
            input.indeterminate = n > 0 && n < rows.length;
        }
        state(master, boxes);
        document.querySelectorAll('.season-select').forEach(c => state(c, [...c.closest('.season-block').querySelectorAll('.work-episode-check')]));
        document.getElementById('selection-label').textContent = boxes.length === allVideos.length ? 'تحديد الكل' : 'تحديد نتائج البحث';
        document.getElementById('selected-count').textContent = selected.size + ' من ' + allVideos.length + ' محددة';
        clear.disabled = !selected.size;
        bulk.disabled = !selected.size || selected.size > 500;
        document.getElementById('episode-edit').hidden = !selected.size;
        message.textContent = selected.size > 500 ? 'الحد الأقصى للتعديل 500 حلقة في الدفعة.' : '';
    }
    function toggleRows(root, checked) {
        root.querySelectorAll('.work-episode-check').forEach(c => checked ? selected.add(c.value) : selected.delete(c.value));
        updateSelection();
    }
    master.onchange = () => toggleRows(document, master.checked);
    clear.onclick = () => { selected.clear(); updateSelection(); };
    document.getElementById('work-refresh').onclick = () => load();
    bulk.onclick = async () => {
        const season = document.getElementById('work-season').value;
        const start = document.getElementById('work-start').value;
        if (!season && !start) { message.textContent = 'حدد الموسم أو بداية الترقيم'; return; }
        if ((season && (!Number.isInteger(+season) || +season < 1 || +season > 9999)) ||
            (start && (!Number.isInteger(+start) || +start < 1 || +start + selected.size - 1 > 99999))) {
            message.textContent = 'راجع الأرقام المدخلة'; return;
        }
        if (!confirm('تطبيق التغييرات على ' + selected.size + ' حلقة؟')) return;
        const tokenName = (document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=';
        const token = document.cookie.split('; ').find(c => c.startsWith(tokenName));
        bulk.disabled = true;
        try {
            const res = await fetch('/api/v1/admin/series-folders/organize', {
                method:'POST', credentials:'include', headers:{'Content-Type':'application/json','X-CSRF-Token':token ? decodeURIComponent(token.slice(tokenName.length)) : ''},
                body:JSON.stringify({name, ids:[...selected], season:season ? +season : null, start:start ? +start : null})
            });
            const result = await res.json();
            if (!res.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'تعذر التعديل');
            selected.clear(); await load(); updateSelection(); message.textContent = 'تم تحديث الحلقات';
        } catch (e) { message.textContent = e.message; }
        finally { bulk.disabled = !selected.size; }
    };
    setInterval(() => {
        if (!document.hidden && !selected.size && !document.querySelector('dialog[open], input:focus, select:focus, textarea:focus')) load();
    }, 60000);
    function applyFilters() {
        const term = (search?.value || '').trim().toLocaleLowerCase();
        const status = filter?.value || '';
        const matching = allVideos.filter(v => (!term || (String(v.title) + ' ' + (v.episode_number ?? '')).toLocaleLowerCase().includes(term))
            && (!status || (status === 'PROCESSING' ? ['PROCESSING','QUEUED','PROBING','VERIFYING','UPLOADING','UPLOADED'].includes(v.status) : v.status === status)));
        if (count) count.textContent = matching.length + ' من ' + allVideos.length + ' حلقة';
        renderSeasons(matching, seasonNums);
        const valid = new Set(allVideos.map(v => String(v.id)));
        for (const id of selected) if (!valid.has(id)) selected.delete(id);
        updateSelection();
    }
    search?.addEventListener('input', applyFilters);
    filter?.addEventListener('change', applyFilters);

    async function load() {
        if (!name) {
            loading.textContent = window.AVi18n.t('لم يتم تحديد مسلسل.');
            return;
        }
        try {
            const [seriesRes, videos] = await Promise.all([
                fetch('/api/v1/admin/videos/series', { credentials: 'include', cache: 'no-store' }),
                loadVideos(),
            ]);
            if (!seriesRes.ok) throw new Error();
            const allSeries = await seriesRes.json();
            const info = (Array.isArray(allSeries) ? allSeries : []).find(s => s.name === name);

            document.title = `${name} | ABOODVIDEO`;
            loading.classList.add('hidden');
            document.getElementById('sd-detail').classList.remove('hidden');
            document.getElementById('sd-title').textContent = name;
            document.getElementById('sd-poster').textContent = name.trim().charAt(0);

            const ready = videos.filter(v => v.status === 'READY').length;
            const processing = videos.filter(v => ['PROCESSING', 'QUEUED', 'PROBING', 'VERIFYING'].includes(v.status)).length;
            allVideos = videos;
            seasonNums = [...new Set(videos.map(v => v.season_number).filter(Boolean))].sort((a, b) => a - b);
            document.getElementById('sd-subtitle').textContent = window.AVi18n.tpl`مسلسل · ${seasonNums.length || (videos.length ? 1 : 0)} موسم · ${videos.length} حلقة`;
            const badges = document.getElementById('sd-badges');
            badges.replaceChildren(
                el('span', window.AVi18n.tpl`${ready} جاهز`, ['badge', 'badge-quality']),
                el('span', window.AVi18n.tpl`${processing} قيد المعالجة`, ['badge', 'status-processing']),
                info ? el('span', window.AVi18n.tpl`حجم الملفات المخزنة ${fmtBytes(videos.reduce((n,v) => n + (v.stored_total_size_bytes || v.source_size_bytes || 0), 0))}`, ['badge', 'badge-muted']) : el('span', '', ['hidden']),
            );
            const lastSeason = seasonNums.at(-1) || 1;
            const nextEpisode = Math.floor(Math.max(0, ...videos.filter(v => (v.season_number || 1) === lastSeason).map(parseNaturalEpisode))) + 1;
            document.getElementById('sd-upload-link').href = `/admin/upload?series=${encodeURIComponent(name)}&season=${lastSeason}&episode=${nextEpisode}`;

            applyFilters();
        } catch (_) {
            loading.textContent = window.AVi18n.t('تعذر تحميل بيانات المسلسل.');
        }
    }

    function parseNaturalEpisode(v) {
        if (v.episode_number != null) return parseFloat(v.episode_number) || 0;
        const m = (v.title || '').match(/(?:الحلقة|الحلقه|EP|Episode|E)[\s_.:-]*([0-9]+(?:\.[0-9]+)?)/i);
        if (m) return parseFloat(m[1]) || 0;
        const num = (v.title || '').match(/\b([0-9]+(?:\.[0-9]+)?)\b/);
        if (num) return parseFloat(num[1]) || 0;
        return 0;
    }

    function renderSeasons(videos, seasonNums) {
        const container = document.getElementById('sd-seasons');
        container.replaceChildren();

        const groups = seasonNums.length
            ? [...seasonNums, ...(videos.some(v => !v.season_number) ? [null] : [])].map(n => ({ num: n, items: videos.filter(v => (v.season_number || null) === n).sort((a, b) => parseNaturalEpisode(a) - parseNaturalEpisode(b)) })).filter(g => g.items.length)
            : [{ num: null, items: videos.sort((a, b) => parseNaturalEpisode(a) - parseNaturalEpisode(b)) }];

        if (!videos.length) {
            container.appendChild(el('div', allVideos.length ? 'لا توجد حلقات تطابق البحث.' : window.AVi18n.t('لا توجد حلقات مرفوعة لهذا المسلسل بعد.'), ['empty-state']));
            return;
        }

        for (const group of groups) {
            const block = el('section', '', ['season-block']);
            const header = el('div', '', ['season-header']);
            header.append(
                el('h2', group.num ? window.AVi18n.tpl`الموسم ${group.num}` : window.AVi18n.t('حلقات بدون موسم'), ['season-title']),
                el('span', window.AVi18n.tpl`${group.items.length} حلقة`, ['badge', 'badge-muted']),
            );
            const tableCard = el('div', '', ['table-card']);
            const table = document.createElement('table');
            const thead = document.createElement('thead');
            const headRow = document.createElement('tr');
            for (const label of [window.AVi18n.t('الحلقة'), window.AVi18n.t('العنوان'), window.AVi18n.t('الحالة'), window.AVi18n.t('الجودة'), window.AVi18n.t('الترجمة'), window.AVi18n.t('الحجم'), window.AVi18n.t('الإجراءات')]) {
                headRow.appendChild(el('th', label));
            }
            const check = document.createElement('input');
            check.type = 'checkbox'; check.className = 'season-select';
            check.setAttribute('aria-label','تحديد كل نتائج الموسم ' + (group.num || 'غير المصنف'));
            check.onchange = () => toggleRows(table, check.checked);
            const selectLabel = el('label', 'تحديد الموسم', ['season-choice']);
            selectLabel.prepend(check);
            header.append(selectLabel);
            thead.appendChild(headRow);
            const tbody = document.createElement('tbody');
            tbody.replaceChildren(...group.items.map(v => {
                const tr = document.createElement('tr');
                const quality = (v.available_renditions || []).map(r => r.quality)
                    .sort((a, b) => parseInt(b, 10) - parseInt(a, 10))[0] || null;
                const detail = el('a', window.AVi18n.t('تفاصيل'), ['btn', 'btn-sm']);
                detail.href = `/admin/videos/detail?v=${encodeURIComponent(String(v.id))}`;
                tr.append(
                    (() => {
                        const td = el('td', '');
                        const c = document.createElement('input'); c.type = 'checkbox'; c.className = 'work-episode-check';
                        c.value = String(v.id); c.checked = selected.has(c.value); c.setAttribute('aria-label', 'تحديد ' + v.title);
                        c.onchange = () => { if (c.checked) selected.add(c.value); else selected.delete(c.value); updateSelection(); };
                        td.append(c, document.createTextNode(' ' + (v.episode_number || '—'))); return td;
                    })(),
                    el('td', v.title),
                    el('td', '', []),
                    el('td', quality ? (quality === '2160p' ? '4K' : quality) : '—'),
                    el('td', v.subtitle_count ? window.AVi18n.tpl`${v.subtitle_count} مسار` : window.AVi18n.t('بدون')),
                    el('td', fmtBytes(v.stored_total_size_bytes || v.source_size_bytes)),
                    (() => { const td = el('td', ''); td.appendChild(detail); return td; })(),
                );
                tr.children[1].dir = 'auto';
                tr.children[5].dir = 'ltr';
                const statusTd = tr.children[2];
                statusTd.appendChild(el('span', statusLabels[v.status] || v.status, ['badge', `status-${String(v.status).toLowerCase()}`]));
                return tr;
            }));
            table.append(thead, tbody);
            tableCard.appendChild(table);
            block.append(header, tableCard);
            if (group.items.length > 25) {
                const pager = el('div', '', ['series-pager']);
                const prev = el('button', 'السابق', ['btn','btn-secondary']);
                const next = el('button', 'التالي', ['btn','btn-secondary']);
                const label = el('span', ''); label.setAttribute('aria-live','polite');
                let page = 0;
                const pages = Math.ceil(group.items.length / 25);
                function showPage() {
                    [...tbody.rows].forEach((row, index) => { row.hidden = Math.floor(index / 25) !== page; });
                    prev.disabled = page === 0; next.disabled = page === pages - 1;
                    label.textContent = (page + 1) + ' / ' + pages;
                }
                prev.addEventListener('click', () => { if (page > 0) { page--; showPage(); } });
                next.addEventListener('click', () => { if (page + 1 < pages) { page++; showPage(); } });
                pager.append(prev, label, next); block.append(pager); showPage();
            }
            container.appendChild(block);
        }
    }

    load();
});
