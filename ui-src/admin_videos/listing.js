async function loadVideos() {
    const searchEl = document.getElementById('search-input');
    const q = searchEl ? searchEl.value.trim() : '';
    const params = new URLSearchParams({ page: String(libraryPage), limit: String(PAGE_SIZE) });
    if (q) params.set('q', q);
    if (initFromUrl.uncategorized) params.set('uncategorized', 'true');
    for (const [id, key] of [
        ['status-filter', 'status_filter'],
        ['visibility-filter', 'visibility'],
        ['quality-filter', 'quality'],
        ['subtitle-filter', 'subtitled'],
        ['category-filter', 'category'],
        ['series-filter', 'series_name'],
        ['season-filter', 'season_number'],
    ]) {
        const value = document.getElementById(id)?.value.trim();
        if (value) params.set(key, value);
    }
    const [sort, direction] = document.getElementById('sort-select').value.split(':');
    params.set('sort', sort);
    params.set('direction', direction || 'desc');
    const tbody = document.getElementById('videos-tbody');
    try {
        const res = await fetch(`/api/v1/admin/videos?${params}`, { credentials: 'include', cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        currentVideos = data.items;
        libraryTotal = data.total;
        const hubCount = document.getElementById('hubVideosCount');
        if (hubCount) hubCount.textContent = String(libraryTotal);
        renderTable(data.items);
        document.getElementById('page-info').textContent = window.AVi18n.tpl`صفحة ${libraryPage} من ${Math.max(1, Math.ceil(libraryTotal / PAGE_SIZE))} · ${libraryTotal} فيديو`;
        document.getElementById('prev-page').disabled = libraryPage <= 1;
        document.getElementById('next-page').disabled = libraryPage * PAGE_SIZE >= libraryTotal;
    } catch (_) {
        showLibraryMessage(window.AVi18n.t('تعذر تحميل المكتبة. تحقق من الاتصال ثم أعد المحاولة.'), true);
        if (tbody) tbody.innerHTML = window.AVi18n.t('<tr><td colspan="10" class="table-empty-cell">تعذر التحميل — أعد المحاولة</td></tr>');
    }
}

/* ---------------- Rendering ---------------- */

function renderTable(videos) {
    const tbody = document.getElementById('videos-tbody');
    const cards = document.getElementById('videos-cards');
    if (!tbody || !cards) return;
    const cardMode = libraryView === 'cards';
    document.querySelector('.table-card').classList.toggle('hidden', cardMode);
    cards.classList.toggle('hidden', !cardMode);
    document.getElementById('view-table').classList.toggle('is-selected', !cardMode);
    document.getElementById('view-table').setAttribute('aria-pressed', String(!cardMode));
    document.getElementById('view-cards').classList.toggle('is-selected', cardMode);
    document.getElementById('view-cards').setAttribute('aria-pressed', String(cardMode));

    if (videos.length === 0) {
        const row = document.createElement('tr');
        const cell = createElement('td', window.AVi18n.t('لا توجد فيديوهات مطابقة للفلاتر الحالية.'));
        cell.colSpan = 10;
        row.appendChild(cell);
        tbody.replaceChildren(row);
        const empty = document.createElement('div');
        empty.className = 'empty-state';
        empty.innerHTML = window.AVi18n.t('<div class="empty-state-title">لا توجد فيديوهات هنا</div>') +
            window.AVi18n.t('<p class="empty-state-desc">جرّب تعديل الفلاتر. لإضافة فيديو جديد، استخدم قسم الرفع والاستيراد.</p>');
        cards.replaceChildren(empty);
        return;
    }

    const groupKey = document.getElementById('group-select').value;
    const sorted = groupKey ? [...videos].sort((a, b) => String(a[groupKey] || '').localeCompare(String(b[groupKey] || ''), 'ar')) : videos;
    const rows = [];
    const cardNodes = [];
    let previousGroup = null;

    for (const video of sorted) {
        const group = groupKey ? (video[groupKey] || window.AVi18n.t('بدون تصنيف')) : null;
        if (groupKey && group !== previousGroup) {
            const groupRow = document.createElement('tr');
            const groupCell = createElement('td', group, ['group-heading']);
            groupCell.colSpan = 10;
            groupRow.appendChild(groupCell);
            rows.push(groupRow);
            cardNodes.push(createElement('h3', group, ['group-heading']));
            previousGroup = group;
        }

        const [visibilityLabel, visibilityClass] = visibilityLabels[video.visibility] || ['-', 'badge-private'];
        const quality = topQuality(video);

        /* --- table row --- */
        const row = document.createElement('tr');

        const selectCell = document.createElement('td');
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.className = 'video-select';
        checkbox.dataset.id = video.id;
        checkbox.checked = selectedVideoIds.has(video.id);
        checkbox.setAttribute('aria-label', window.AVi18n.tpl`تحديد ${video.title}`);
        selectCell.appendChild(checkbox);

        const videoCell = document.createElement('td');
        const cellWrap = document.createElement('div');
        cellWrap.className = 'video-cell';
        const thumb = document.createElement('div');
        thumb.className = 'video-thumb';
        thumb.dataset.poster = video.status === 'READY' ? String(video.id) : '';
        const titleBox = document.createElement('div');
        const titleLink = createElement('a', '', ['video-title-link']);
        titleLink.href = `/admin/videos/detail?v=${encodeURIComponent(String(video.id))}`;
        const titleStrong = createElement('strong', video.title);
        titleLink.appendChild(titleStrong);
        titleBox.append(titleLink, createElement('small', video.source_filename, ['muted-line']));
        cellWrap.append(thumb, titleBox);
        videoCell.appendChild(cellWrap);

        const statusCell = document.createElement('td');
        const statusStack = document.createElement('div');
        const statusLabel = video.status === 'READY' && quality === '2160p' ? window.AVi18n.t('4K جاهز') : (statusLabels[video.status] || video.status);
        statusStack.append(
            createElement('span', statusLabel, ['badge', `status-${video.status.toLowerCase()}`]),
            createElement('span', visibilityLabel, ['badge', visibilityClass]),
        );
        statusCell.appendChild(statusStack);

        const location = [video.category, video.series_name, video.season_number ? window.AVi18n.tpl`م${video.season_number}` : '', video.episode_number ? window.AVi18n.tpl`ح${video.episode_number}` : ''].filter(Boolean).join(' · ') || '—';
        const locationCell = createElement('td', location);

        const qualityCell = createElement('td', quality ? (quality === '2160p' ? '4K' : quality) : '—');

        const subsCell = createElement('td', video.subtitle_count ? window.AVi18n.tpl`${video.subtitle_count} مسار` : window.AVi18n.t('بدون'));
        if (!video.subtitle_count) subsCell.className = 'muted-line';

        const sizeCell = createElement('td', formatBytes(video.source_size_bytes));
        const viewsCell = createElement('td', String(video.view_count));
        const dateCell = createElement('td', formatDate(video.created_at));

        const actionsCell = document.createElement('td');
        actionsCell.className = 'video-actions';
        if (video.status === 'READY') {
            const preview = createElement('a', window.AVi18n.t('معاينة'), ['btn', 'btn-sm']);
            preview.href = `/admin/videos/${encodeURIComponent(String(video.id))}/watch`;
            preview.target = '_blank';
            preview.rel = 'noopener';
            actionsCell.appendChild(preview);

            if (video.share_id) {
                const embedBtn = createElement('button', window.AVi18n.t('تضمين'), ['btn', 'btn-sm']);
                embedBtn.type = 'button';
                embedBtn.dataset.action = 'open-embed';
                embedBtn.dataset.id = String(video.id);
                actionsCell.appendChild(embedBtn);
            }
        }
        const menuBtn = createElement('button', '⋮', ['btn', 'btn-sm']);
        menuBtn.type = 'button';
        menuBtn.dataset.action = 'open-menu';
        menuBtn.dataset.id = String(video.id);
        menuBtn.setAttribute('aria-haspopup', 'menu');
        menuBtn.setAttribute('aria-label', window.AVi18n.tpl`إجراءات ${video.title}`);
        actionsCell.appendChild(menuBtn);

        row.append(selectCell, videoCell, statusCell, locationCell, qualityCell, subsCell, sizeCell, viewsCell, dateCell, actionsCell);
        rows.push(row);

        /* --- card --- */
        const card = document.createElement('article');
        card.className = 'video-card';
        const art = document.createElement('div');
        art.className = 'video-card-art';
        if (video.status === 'READY' && video.active_generation_id) {
            const poster = document.createElement('img');
            poster.src = `/api/v1/admin/videos/${encodeURIComponent(String(video.id))}/poster`;
            poster.alt = window.AVi18n.tpl`صورة الفيديو: ${video.title}`;
            poster.loading = 'lazy';
            art.appendChild(poster);
        } else {
            art.appendChild(createElement('span', '▶', ['video-card-art-icon']));
        }
        const cardHeader = document.createElement('div');
        cardHeader.className = 'video-card-header';
        const cardSelect = checkbox.cloneNode();
        cardSelect.checked = checkbox.checked;
        const cardTitle = createElement('h3', '');
        const cardTitleLink = createElement('a', video.title, ['video-title-link']);
        cardTitleLink.href = `/admin/videos/detail?v=${encodeURIComponent(String(video.id))}`;
        cardTitle.appendChild(cardTitleLink);
        cardHeader.append(cardSelect, cardTitle);

        const cardBadges = document.createElement('div');
        cardBadges.className = 'card-badges';
        cardBadges.append(
            createElement('span', statusLabel, ['badge', `status-${video.status.toLowerCase()}`]),
            createElement('span', visibilityLabel, ['badge', visibilityClass]),
            quality ? createElement('span', quality === '2160p' ? '4K' : quality, ['badge', 'badge-quality']) : createElement('span', window.AVi18n.t('بدون جودات'), ['badge', 'badge-muted']),
        );

        const cardActions = document.createElement('div');
        cardActions.className = 'video-actions';
        const cardDetailsBtn = createActionButton(window.AVi18n.t('تفاصيل'), 'details-video', video.id, ['btn', 'btn-secondary', 'btn-sm']);
        cardActions.append(cardDetailsBtn);
        if (video.status === 'READY' && video.share_id) {
            const cardEmbedBtn = createElement('button', window.AVi18n.t('تضمين'), ['btn', 'btn-sm']);
            cardEmbedBtn.type = 'button';
            cardEmbedBtn.dataset.action = 'open-embed';
            cardEmbedBtn.dataset.id = String(video.id);
            cardActions.append(cardEmbedBtn);
        }
        const cardMenuBtn = menuBtn.cloneNode(true);
        cardActions.append(cardMenuBtn);

        card.append(
            art, cardHeader, cardBadges,
            createElement('p', location, ['muted-line']),
            createElement('p', window.AVi18n.tpl`${formatBytes(video.source_size_bytes)} · ${video.subtitle_count ? video.subtitle_count + window.AVi18n.t(' ترجمة') : window.AVi18n.t('بدون ترجمة')} · ${video.view_count} مشاهدة`, ['muted-line']),
            cardActions,
        );
        cardNodes.push(card);
    }

    tbody.replaceChildren(...rows);
    cards.replaceChildren(...cardNodes);
    attachThumbs(document);
    updateBulkBar();
}
