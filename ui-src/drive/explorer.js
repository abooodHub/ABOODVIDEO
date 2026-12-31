/* @include items.mjs */
function getAdminPosterUrl(videoId) {
        const id = typeof videoId === 'string' ? videoId.trim() : '';
        if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) {
            return '';
        }
        return `/api/v1/admin/videos/${encodeURIComponent(id)}/poster`;
    }

    function renderExplorer(data) {
        const isTrash = (state.contentFilter === 'trash'
            || data.current_scope?.type === 'trash'
            || data.current_scope?.id === 'trash');

        // 1. Navigation Active Link States
        if (elements.navLibraryLink) elements.navLibraryLink.classList.toggle('is-active', !isTrash);
        if (elements.navTrashLink) elements.navTrashLink.classList.toggle('is-active', isTrash);
        if (elements.trashBanner) elements.trashBanner.classList.toggle('is-hidden', !isTrash);
        if (elements.btnNewDropdown) elements.btnNewDropdown.disabled = isTrash;
        if (elements.btnQuickTrash) elements.btnQuickTrash.classList.toggle('is-active', isTrash);

        // 2. Breadcrumbs
        renderBreadcrumbs(data.breadcrumbs || []);

        const scope = state.currentScopeType;
        const folder = scope === 'folder' && state.currentScopeId !== 'root';
        elements.menuItemNewSeries?.classList.toggle('is-hidden', isTrash || !(folder || scope === 'root'));
        elements.menuItemNewSeason?.classList.toggle('is-hidden', isTrash || scope !== 'series');
        const convert = document.getElementById('open-series-folder');
        if (convert) {
            convert.hidden = isTrash || !folder;
            convert.dataset.folder = state.currentScopeId;
            const files = document.getElementById('library-files');
            files.setAttribute('aria-current', isTrash ? 'false' : 'page');
            elements.btnQuickTrash.setAttribute('aria-current', isTrash ? 'page' : 'false');
        }

        document.dispatchEvent(new CustomEvent('library-scope', {detail:{scope, data, isTrash}}));
        // 4. Items List & Sorting
        let rawItems = [];
        if (isTrash) {
            const trashItems = Array.isArray(data.trash_items) ? data.trash_items : [];
            const scopedItems = Array.isArray(data.items) ? data.items : [];
            rawItems = (trashItems.length ? trashItems : scopedItems).slice();
        } else if (Array.isArray(data.items) && data.items.length > 0) {
            rawItems = data.items.slice();
        } else {
            rawItems = [
                ...(data.folders || []).map(f => ({ ...f, type: 'folder', type_label: window.AVi18n.t('مجلد') })),
                ...(data.series || []).map(s => ({ ...s, type: 'series', type_label: window.AVi18n.t('مسلسل') })),
                ...(data.seasons || []).map(sn => ({ ...sn, type: 'season', type_label: window.AVi18n.t('موسم') })),
                ...(data.videos || []).map(v => ({ ...v, type: 'video' })),
                ...(data.trash_items || []),
            ];
        }
        let items = rawItems.map(it => normalizeItem(it)).filter(Boolean);
        scopeFind.parentElement.hidden = isTrash;
        const term = isTrash ? '' : scopeFind.value.trim().toLocaleLowerCase();
        if (term && !data.server_paged) items = items.filter(item =>
            [item.name, item.filename, item.series_name].some(value => value?.toLocaleLowerCase().includes(term)));
        if (!isTrash && !data.server_paged) items = sortItems(items, state.sortKey, state.sortAsc);
        const totalItems = isTrash || data.server_paged ? (data.total_items ?? items.length) : items.length;
        const pageCount = Math.max(1, isTrash || data.server_paged ? (data.pages || 1) : Math.ceil(items.length / state.pageSize));
        if (data.server_paged) state.page = data.page || 1;
        state.page = Math.min(state.page, pageCount);
        const pageStart = (state.page - 1) * state.pageSize;
        state.visibleItems = isTrash || data.server_paged ? items : items.slice(pageStart, pageStart + state.pageSize);
        if (elements.pagination) elements.pagination.hidden = totalItems <= state.pageSize;
        if (elements.pageInfo) {
            const first = items.length ? pageStart + 1 : 0;
            const last = Math.min(pageStart + state.pageSize, totalItems);
            elements.pageInfo.textContent = window.AVi18n.tpl`عرض ${first}–${last} من ${totalItems.toLocaleString((document.documentElement.lang === 'en' ? 'en-US' : 'ar'))}`;
        }
        if (elements.prevPage) elements.prevPage.disabled = state.page <= 1;
        if (elements.nextPage) elements.nextPage.disabled = state.page >= pageCount;

        // 5. Update Badge
        elements.itemCountBadge.textContent = window.AVi18n.tpl`${totalItems} عنصر`;

        // 6. Populate Table
        elements.tableBody.innerHTML = '';
        syncSelectAllCheckboxes();
        if (items.length === 0) {
            const filtered = !isTrash && (term || state.contentFilter !== 'all' || state.searchQuery);
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td colspan="10">
                    <div class="empty-state">
                        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>
                        <h4>${isTrash ? window.AVi18n.t('سلة المحذوفات فارغة') : filtered ? window.AVi18n.t('لا توجد نتائج ضمن الفلتر الحالي') : window.AVi18n.t('هذا المجلد فارغ')}</h4>
                        <p>${isTrash ? window.AVi18n.t('لا توجد عناصر محذوفة حالياً.') : filtered ? window.AVi18n.t('قد توجد عناصر مستبعدة بسبب نوع المحتوى أو البحث.') : window.AVi18n.t('قم برفع ملف فيديو أو إنشاء مجلد جديد لبدء التنظيم.')}</p>
                        ${filtered ? window.AVi18n.t('<button type="button" class="btn btn-secondary" id="showAllEmptyResults">إظهار الكل وإلغاء البحث</button>') : ''}
                    </div>
                </td>
            `;
            elements.tableBody.appendChild(tr);
            tr.querySelector('#showAllEmptyResults')?.addEventListener('click', () => {
                if (term) {
                    scopeFind.value = '';
                    renderExplorer(data);
                    return;
                }
                state.searchQuery = '';
                if (elements.searchInput) elements.searchInput.value = '';
                setFilterScope('all', true);
            });
            updateMultiActionBar();
            return;
        }

        let previousGroup;
        state.visibleItems.forEach(item => {
            const group = item.type === 'video' ? 'video' : 'container';
            if (!isTrash && previousGroup !== group) {
                const header = elements.tableBody.insertRow();
                header.className = 'library-group';
                const cell = header.insertCell();
                cell.colSpan = 10;
                const label = group === 'video' ? window.AVi18n.t('الفيديوهات والحلقات') : window.AVi18n.t('التنظيم');
                const count = state.visibleItems.filter(entry => (entry.type === 'video') === (group === 'video')).length;
                cell.textContent = label + '  ·  ' + count;
                previousGroup = group;
            }
            const tr = document.createElement('tr');
            tr.className = 'drive-row';
            tr.dataset.id = item.id;
            tr.dataset.type = item.type;
            if (state.selectedItems.has(selectionKey(item))) {
                tr.classList.add('is-selected');
            }

            // Drag and Drop (only when not in trash)
            if (!isTrash) {
                tr.draggable = true;
                tr.addEventListener('dragstart', (e) => handleDragStart(e, item));
                if (['folder', 'series', 'season'].includes(item.type)) {
                    tr.addEventListener('dragover', handleDragOver);
                    tr.addEventListener('dragleave', handleDragLeave);
                    tr.addEventListener('drop', (e) => handleDrop(e, item));
                }
            }

            // Click row to navigate (folders, series, seasons) or open details
            tr.addEventListener('click', (e) => {
                if (e.target.closest('a.library-preview-link')) return;
                if (e.target.closest('.drive-checkbox') || e.target.closest('.action-dots-btn') || e.target.closest('.video-detail-link') || e.target.closest('.dropdown-menu')) {
                    return;
                }
                if (isTrash) {
                    toggleSelectItem(item, tr);
                    return;
                }

                const isTitleClick = !!e.target.closest('.name-primary');
                const isIconClick = !!e.target.closest('.name-icon-wrap');

                if (item.type === 'video' && item.location_path && (isTitleClick || isIconClick)) {
                    state.searchQuery = '';
                    if (elements.searchInput) elements.searchInput.value = '';
                    loadScope(item.folder_id || 'root', item.folder_id ? 'folder' : 'root');
                    return;
                }

                if (item.type === 'video' && (isTitleClick || isIconClick)) {
                    window.location.href = `/watch/${item.id}`;
                    return;
                }

                if (['folder', 'series', 'season'].includes(item.type)) {
                    loadScope(item.id, item.type);
                    return;
                }

                // Select the row. Details open from the explicit link.
                selectSingleRow(item, tr);
            });

            // Secondary subtitle calculation
            let subtitleText = '';
            if (isTrash) {
                subtitleText = window.AVi18n.tpl`المكان السابق: ${item.previous_location || window.AVi18n.t('مكتبة المحتوى')}`;
            } else if (item.location_path) {
                subtitleText = item.location_path;
            } else if (item.type === 'folder') {
                subtitleText = item.items_count != null ? window.AVi18n.tpl`مجلد · ${item.items_count} عنصر` : window.AVi18n.t('مجلد');
            } else if (item.type === 'series') {
                subtitleText = window.AVi18n.tpl`${item.seasons_count || 0} مواسم · ${item.episodes_count || 0} حلقة`;
            } else if (item.type === 'season') {
                subtitleText = window.AVi18n.tpl`${item.episodes_count || 0} حلقة · ${item.size_formatted || '—'}`;
            } else {
                if (item.series_name) {
                    const s = item.season_number ? `S${String(item.season_number).padStart(2, '0')}` : '';
                    const ep = item.episode_number ? `E${String(item.episode_number).padStart(2, '0')}` : '';
                    subtitleText = `${item.series_name} · ${s}${ep}`;
                } else {
                    subtitleText = [item.quality, item.duration_formatted, item.has_subtitles && window.AVi18n.t('الترجمة')].filter(Boolean).join(' · ') || window.AVi18n.t('فيديو');
                }
            }

            // Type Label
            const typeLabel = item.type_label || item.type;

            // Policy badge
            let policyHtml = '—';
            if (!isTrash && item.allow_download_policy) {
                const pol = item.allow_download_policy.toLowerCase();
                const polText = pol === 'allow' ? window.AVi18n.t('مسموح') : pol === 'deny' ? window.AVi18n.t('معطل') : window.AVi18n.t('موروث');
                policyHtml = `<span class="policy-badge policy-${pol}">${polText}</span>`;
            }

            // Quality badge
            let qualityHtml = '—';
            if (item.quality) {
                qualityHtml = `<span class="quality-badge quality-${item.quality.toLowerCase()}">${escapeHtml(item.quality)}</span>`;
            }

            // Subtitle badge
            let subHtml = '—';
            if (item.has_subtitles) {
                subHtml = `<span class="quality-badge">${escapeHtml(item.subtitles_count || window.AVi18n.t('نعم'))}</span>`;
            }

            // Checkbox
            const isChecked = state.selectedItems.has(selectionKey(item));
            const posterUrl = item.type === 'video' ? getAdminPosterUrl(item.id) : '';
            const previewLink = posterUrl && !isTrash;
            const posterTag = previewLink ? 'a' : 'div';
            const linkAttrs = previewLink
                ? `href="/admin/videos/detail?v=${encodeURIComponent(item.id)}" aria-label="${escapeHtml(item.name)}"`
                : 'aria-hidden="true"';
            const posterMarkup = item.type === 'video' ? `
                <${posterTag} class="drive-grid-poster${previewLink ? ' library-preview-link' : ''}" ${linkAttrs}>
                    <span class="drive-grid-poster-fallback">${getEntitySvg('video')}</span>
                    ${posterUrl ? `<img data-src="${escapeHtml(posterUrl)}?thumbnail=true" alt="" width="480" height="270" loading="lazy" decoding="async" draggable="false">` : ''}
                    ${item.duration_formatted && item.duration_formatted !== '—' ? `<span class="library-duration" dir="ltr">${escapeHtml(item.duration_formatted)}</span>` : ''}
                    ${item.quality ? `<span class="library-quality" dir="ltr">${escapeHtml(item.quality)}</span>` : ''}
                </${posterTag}>` : '';

            tr.innerHTML = window.AVi18n.tpl`
                <td class="col-check">
                    <input type="checkbox" class="drive-checkbox" ${isChecked ? 'checked' : ''} aria-label="تحديد ${escapeHtml(item.name)}" />
                </td>
                <td class="col-name">
                    <div class="name-cell-wrap">
                        ${posterMarkup}
                        <div class="name-icon-wrap icon-${item.type}">
                            ${getEntitySvg(item.type)}
                        </div>
                        <div class="name-text-group">
                            <bdi class="name-primary" dir="auto" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</bdi>
                            <span class="name-subtitle">${escapeHtml(subtitleText)}</span>
                        </div>
                    </div>
                </td>
                <td class="col-type"><span class="type-badge type-${item.type}">${escapeHtml(typeLabel)}</span></td>
                <td class="col-quality">${qualityHtml}</td>
                <td class="col-subtitles">${subHtml}</td>
                <td class="col-policy">${policyHtml}</td>
                <td class="col-size">${escapeHtml(item.size_formatted || '—')}</td>
                <td class="col-duration">${escapeHtml(item.duration_formatted || '—')}</td>
                <td class="col-date">${escapeHtml(isTrash ? (item.trashed_at || '—') : (item.created_at || '—'))}</td>
                <td class="col-actions">
                    ${item.type === 'video' && !isTrash ? `<a class="video-detail-link" href="/admin/videos/detail?v=${encodeURIComponent(item.id)}">${window.AVi18n.t('تفاصيل الفيديو')}</a>` : ''}
                    <button type="button" class="action-dots-btn" aria-label="خيارات">⋯</button>
                </td>
            `;

            const gridPoster = tr.querySelector('.drive-grid-poster img');
            if (gridPoster) {
                gridPoster.addEventListener('error', () => gridPoster.remove(), { once: true });
                gridPoster.src = gridPoster.dataset.src;
            }

            // Checkbox handler
            const checkbox = tr.querySelector('.drive-checkbox');
            checkbox.addEventListener('change', () => {
                toggleSelectItem(item, tr);
            });

            // Action Dots Handler
            const dotsBtn = tr.querySelector('.action-dots-btn');
            dotsBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                openContextMenu(e, item, dotsBtn);
            });

            // Row Right Click Context Menu Handler
            tr.addEventListener('contextmenu', (e) => {
                e.preventDefault();
                e.stopPropagation();
                const key = selectionKey(item);
                if (!state.selectedItems.has(key)) {
                    selectSingleRow(item, tr);
                }
                openUnifiedContextMenu(e, item);
            });

            elements.tableBody.appendChild(tr);
        });
        updateMultiActionBar();
    }
