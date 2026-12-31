async function loadTrashHubData() {
        const tbody = document.getElementById('trash-tbody');
        const loading = document.getElementById('trash-loading');
        const feedback = document.getElementById('trash-feedback');
        const content = document.getElementById('trash-content');
        const empty = document.getElementById('trash-empty');
        const countInd = document.getElementById('trashCountIndicator');
        const badge = document.getElementById('hubTrashCount');
        const btnEmpty = document.getElementById('btn-empty-trash');
        if (!tbody || !loading) return;

        loading.classList.remove('hidden');
        content.classList.add('hidden');
        empty.classList.add('hidden');

        try {
            const res = await fetch('/api/v1/drive/scope?content_filter=trash', { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error();
            const data = await res.json();
            const trashItems = Array.isArray(data?.trash_items) ? data.trash_items : [];
            const scopedItems = Array.isArray(data?.items) ? data.items : [];
            allTrashData = (trashItems.length ? trashItems : scopedItems).filter(item => item && item.id && item.type);
            loading.classList.add('hidden');

            const total = allTrashData.length;
            if (countInd) countInd.textContent = window.AVi18n.tpl`${total} عنصر في سلة المحذوفات`;
            if (badge) {
                badge.textContent = String(total);
                badge.classList.toggle('hidden', total === 0);
            }
            if (btnEmpty) btnEmpty.classList.toggle('hidden', total === 0);

            if (total === 0) {
                empty.classList.remove('hidden');
                return;
            }

            renderTrashTable(allTrashData);
            content.classList.remove('hidden');
        } catch (_) {
            loading.classList.add('hidden');
            if (feedback) {
                feedback.textContent = window.AVi18n.t('تعذر تحميل سلة المحذوفات — أعد المحاولة.');
                feedback.classList.remove('hidden');
            }
        }
    }

    function renderTrashTable(items) {
        const tbody = document.getElementById('trash-tbody');
        if (!tbody) return;

        tbody.replaceChildren(...items.map(item => {
            const tr = document.createElement('tr');
            tr.className = 'table-row-modern';

            const tdName = document.createElement('td');
            tdName.className = 'cell-video-main';
            const nameWrap = document.createElement('div');
            nameWrap.style.cssText = 'display:flex;align-items:center;gap:10px';
            const icon = document.createElement('div');
            icon.style.cssText = 'width:32px;height:32px;border-radius:6px;background:rgba(239,68,68,.15);color:#f87171;display:grid;place-items:center;flex-shrink:0';
            icon.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="23 7 16 12 23 17 23 7"/><rect width="14" height="14" x="1" y="5" rx="2"/></svg>';
            const textWrap = document.createElement('div');
            const title = createElement('div', item.name || window.AVi18n.t('عنصر محذوف'), ['video-row-title']);
            title.style.cssText = 'font-weight:600;color:#f8fafc';
            const location = createElement('div', window.AVi18n.tpl`الموقع السابق: ${item.previous_location || window.AVi18n.t('المكتبة')}`, ['video-row-filename']);
            location.style.cssText = 'font-size:11px;color:#94a3b8';
            textWrap.append(title, location);
            nameWrap.append(icon, textWrap);
            tdName.appendChild(nameWrap);

            const tdType = document.createElement('td');
            const typeBadge = createElement('span', window.AVi18n.t(item.type_label) || item.type || window.AVi18n.t('عنصر'), ['badge']);
            typeBadge.style.background = 'rgba(255,255,255,0.08)';
            tdType.appendChild(typeBadge);

            const tdSize = document.createElement('td');
            tdSize.className = 'cell-text-muted';
            tdSize.textContent = item.size_formatted || formatBytes(item.size_bytes);

            const tdDate = document.createElement('td');
            tdDate.className = 'cell-text-muted';
            tdDate.textContent = item.trashed_at || '—';

            const tdActions = document.createElement('td');
            tdActions.style.textAlign = 'left';

            const btnRestore = document.createElement('button');
            btnRestore.type = 'button';
            btnRestore.className = 'trash-restore-btn';
            btnRestore.innerHTML = window.AVi18n.t('<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg> استعادة');
            btnRestore.addEventListener('click', () => restoreTrashItem(item));

            const btnPurge = document.createElement('button');
            btnPurge.type = 'button';
            btnPurge.className = 'trash-purge-btn';
            btnPurge.innerHTML = window.AVi18n.t('<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg> حذف نهائي');
            btnPurge.addEventListener('click', () => purgeTrashItem(item));

            tdActions.append(btnRestore, btnPurge);
            tr.append(tdName, tdType, tdSize, tdDate, tdActions);
            return tr;
        }));
    }

    async function restoreTrashItem(item) {
        if (!confirm(window.AVi18n.tpl`هل أنت متأكد من استعادة "${item.name}" إلى المكتبة؟`)) return;
        try {
            await driveMutation('/api/v1/drive/restore', [{ id: item.id, type: item.type }]);
            showLibraryMessage(window.AVi18n.tpl`تمت استعادة "${item.name}" بنجاح ✓`);
            await Promise.all([loadTrashHubData(), loadVideos()]);
        } catch (error) {
            showLibraryMessage(window.AVi18n.tpl`تعذرت الاستعادة: ${window.AVi18n.t(error.message)}`, true);
        }
    }

    async function purgeTrashItem(item) {
        if (!confirm(window.AVi18n.tpl`تحذير نهائي: هل تريد حذف "${item.name}" بشكل دائم؟ لا يمكن التراجع عن هذا الإجراء.`)) return;
        try {
            await driveMutation('/api/v1/drive/trash/delete-permanent', [{ id: item.id, type: item.type }]);
            showLibraryMessage(window.AVi18n.tpl`تم الحذف النهائي لـ "${item.name}" ✓`);
            await loadTrashHubData();
        } catch (error) {
            showLibraryMessage(window.AVi18n.tpl`تعذر الحذف النهائي: ${window.AVi18n.t(error.message)}`, true);
        }
    }

    initContentHub();
    loadVideos();
