async function loadFoldersTree() {
    const tree = document.getElementById('folders-tree');
    if (!tree) return;
    try {
        const [seriesRes, videosRes] = await Promise.all([
            fetch('/api/v1/admin/videos/series', { credentials: 'include', cache: 'no-store' }),
            fetch('/api/v1/admin/videos?limit=100&sort=title&direction=asc', { credentials: 'include', cache: 'no-store' }),
        ]);
        const series = seriesRes.ok ? await seriesRes.json() : [];
        const videos = videosRes.ok ? (await videosRes.json()).items : [];
        const categories = [...new Set(videos.map(v => v.category).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'ar'));
        const uncategorized = videos.filter(v => !v.category && !v.series_name).length;

        tree.replaceChildren();
        tree.appendChild(createElement('div', window.AVi18n.t('المجلدات'), ['tree-group-title']));
        const allBtn = createElement('button', window.AVi18n.t('كل الفيديوهات'), ['tree-item']);
        allBtn.type = 'button';
        allBtn.addEventListener('click', () => applyTreeFilter({}));
        tree.appendChild(allBtn);
        const uncBtn = createElement('button', window.AVi18n.t('غير مصنف'), ['tree-item']);
        uncBtn.type = 'button';
        uncBtn.appendChild(createElement('span', String(uncategorized), ['tree-count']));
        uncBtn.addEventListener('click', () => {
            initFromUrl.uncategorized = true;
            document.getElementById('category-filter').value = '';
            document.getElementById('series-filter').value = '';
            libraryPage = 1;
            loadVideos();
        });
        tree.appendChild(uncBtn);
        for (const cat of categories) {
            const count = videos.filter(v => v.category === cat).length;
            const btn = createElement('button', cat, ['tree-item']);
            btn.type = 'button';
            btn.appendChild(createElement('span', String(count), ['tree-count']));
            btn.addEventListener('click', () => applyTreeFilter({ category: cat }));
            tree.appendChild(btn);
        }

        tree.appendChild(createElement('div', window.AVi18n.t('المسلسلات'), ['tree-group-title']));
        if (!series.length) {
            tree.appendChild(createElement('div', window.AVi18n.t('لا توجد مسلسلات بعد'), ['empty-hint-sm']));
        }
        for (const s of (Array.isArray(series) ? series : [])) {
            const wrap = document.createElement('div');
            const head = document.createElement('div');
            head.style.display = 'flex';
            head.style.alignItems = 'center';
            const toggle = createElement('button', '▸', ['tree-toggle']);
            toggle.type = 'button';
            toggle.setAttribute('aria-label', window.AVi18n.tpl`توسيع ${s.name}`);
            const btn = createElement('button', s.name, ['tree-item']);
            btn.type = 'button';
            btn.style.flex = '1';
            btn.appendChild(createElement('span', window.AVi18n.tpl`${s.episodes} حلقة`, ['tree-count']));
            btn.addEventListener('click', () => applyTreeFilter({ series_name: s.name }));
            const children = document.createElement('div');
            children.className = 'tree-children';
            children.hidden = true;
            toggle.addEventListener('click', () => {
                children.hidden = !children.hidden;
                toggle.textContent = children.hidden ? '▸' : '▾';
                if (!children.hidden && !children.dataset.loaded) {
                    children.dataset.loaded = '1';
                    loadSeasons(s.name, children);
                }
            });
            head.append(toggle, btn);
            wrap.append(head, children);
            tree.appendChild(wrap);
        }
    } catch (_) {
        tree.replaceChildren(createElement('div', window.AVi18n.t('تعذر تحميل شجرة التنظيم'), ['empty-hint-sm']));
    }
}

async function loadSeasons(name, container) {
    try {
        const res = await fetch(`/api/v1/admin/videos?series_name=${encodeURIComponent(name)}&limit=100&sort=date&direction=asc`, { credentials: 'include', cache: 'no-store' });
        if (!res.ok) throw new Error();
        const items = (await res.json()).items;
        const seasons = [...new Map(items.filter(v => v.season_number).map(v => [v.season_number, v.season_number])).keys()].sort((a, b) => a - b);
        container.replaceChildren();
        if (!seasons.length) {
            container.appendChild(createElement('div', window.AVi18n.t('بدون مواسم محددة'), ['empty-hint-sm']));
            return;
        }
        for (const season of seasons) {
            const count = items.filter(v => v.season_number === season).length;
            const btn = createElement('button', window.AVi18n.tpl`الموسم ${season}`, ['tree-item']);
            btn.type = 'button';
            btn.appendChild(createElement('span', window.AVi18n.tpl`${count} حلقة`, ['tree-count']));
            btn.addEventListener('click', () => applyTreeFilter({ series_name: name, season_number: season }));
            container.appendChild(btn);
        }
    } catch (_) {
        container.replaceChildren(createElement('div', window.AVi18n.t('تعذر التحميل'), ['empty-hint-sm']));
    }
}

function applyTreeFilter({ category = '', series_name = '', season_number = '' }) {
    initFromUrl.uncategorized = false;
    document.getElementById('category-filter').value = category;
    document.getElementById('series-filter').value = series_name;
    document.getElementById('season-filter').value = season_number || '';
    libraryPage = 1;
    loadVideos();
    if (window.innerWidth <= 1100) document.body.classList.remove('folders-open');
}

/* ---------------- Bulk ---------------- */
