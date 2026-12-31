async function apiRequest(url, options = {}) {
        const silentError = Boolean(options.silentError);
        delete options.silentError;
        options.headers = options.headers || {};
        options.headers['Accept'] = 'application/json';
        const method = String(options.method || 'GET').toUpperCase();
        if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
            const csrfCookie = document.cookie
                .split(';')
                .map(part => part.trim())
                .find(part => part.startsWith((document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '='));
            if (csrfCookie && !options.headers['X-CSRF-Token']) {
                options.headers['X-CSRF-Token'] = decodeURIComponent(csrfCookie.slice(((document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=').length));
            }
        }
        if (options.body && typeof options.body === 'object') {
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(options.body);
        }

        try {
            const res = await fetch(url, options);
            if (!res.ok) {
                const errData = await res.json().catch(() => ({}));
                throw new Error(window.AVi18n.t(errData.detail) || `Request failed (${res.status})`);
            }
            return await res.json();
        } catch (err) {
            if (err.name === 'AbortError') throw err;
            console.error('API Error:', err);
            if (!silentError) showToast(window.AVi18n.t(err.message) || window.AVi18n.t('حدث خطأ في الاتصال بالخادم'), 'error');
            throw err;
        }
    }

    // =========================================================================
    // SVG ICONS (LOCAL, NO EMOJIS)
    // =========================================================================

    function getEntitySvg(type) {
        switch (type) {
            case 'folder':
                return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>';
            case 'series':
                return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>';
            case 'season':
                return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polygon points="10 8 16 12 10 16 10 8"/></svg>';
            case 'video':
            case 'حلقة':
            default:
                return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>';
        }
    }

    // =========================================================================
    // NAVIGATION & SCOPE LOADING
    // =========================================================================

    async function loadTreeData() {
        try {
            const data = await apiRequest('/api/v1/drive/tree');
            state.treeData = data;
            if (elements.trashCountBadge && typeof data.trash_count === 'number') {
                elements.trashCountBadge.textContent = String(data.trash_count);
                elements.trashCountBadge.classList.toggle('is-hidden', data.trash_count === 0);
            }
            if (elements.navTrashCountBadge && typeof data.trash_count === 'number') {
                elements.navTrashCountBadge.textContent = String(data.trash_count);
                elements.navTrashCountBadge.classList.toggle('hidden', data.trash_count === 0);
            }
        } catch (e) {
            console.error('Failed to load tree metadata', e);
        }
    }

    function selectionKey(item) {
        return `${item.type}:${item.id}`;
    }

    function scopeUrl() {
        const params = new URLSearchParams();
        if (state.currentScopeId !== 'root') params.set('id', state.currentScopeId);
        if (state.currentScopeType !== 'root') params.set('type', state.currentScopeType);
        params.set('filter', state.contentFilter);
        if (state.searchQuery) params.set('q', state.searchQuery);
        if (state.contentFilter === 'trash') { params.set('page', String(state.page)); params.set('limit', String(state.pageSize)); }
        else if (!state.searchQuery && ['content','all'].includes(state.contentFilter)) {
            params.set('paged', 'true');
            params.set('page', String(state.page));
            params.set('limit', String(state.pageSize));
            params.set('sort', state.sortKey);
            params.set('direction', state.sortAsc ? 'asc' : 'desc');
            if (scopeFind.value.trim()) params.set('scope_q', scopeFind.value.trim());
        }
        return `/api/v1/drive/scope?${params.toString()}`;
    }

    const scopeFind = document.getElementById('scopeFind');
    let requestId = 0;
    let scopeController = null;
    async function loadScope(scopeId, scopeType, query, retainSelection = false, refreshTree = true) {
        const request = ++requestId;
        scopeController?.abort();
        const controller = new AbortController();
        scopeController = controller;
        if (scopeId !== state.currentScopeId || scopeType !== state.currentScopeType) scopeFind.value = '';
        const nextScopeId = scopeId || 'root';
        const nextScopeType = scopeType || 'root';
        const nextQuery = query === undefined ? state.searchQuery : query;
        if (nextScopeId !== state.currentScopeId || nextScopeType !== state.currentScopeType || nextQuery !== state.searchQuery) state.page = 1;
        state.currentScopeId = nextScopeId;
        state.currentScopeType = nextScopeType;
        state.searchQuery = nextQuery;

        if (!retainSelection) clearSelection();
        closeAllDropdowns();

        try {
            const data = await apiRequest(scopeUrl(), {signal: controller.signal});
            if (request !== requestId) return null;
            if ((state.contentFilter === 'trash' || data.server_paged) && state.page > Math.max(1, data.pages || 1)) {
                state.page = Math.max(1, data.pages || 1);
                return await loadScope(state.currentScopeId, state.currentScopeType);
            }
            state.currentData = data;
            renderExplorer(data);
            if (refreshTree) await loadTreeData();
            return data;
        } catch (err) {
            if (err.name !== 'AbortError' && request === requestId) console.error('Failed to load scope:', err);
            return null;
        } finally {
            if (scopeController === controller) scopeController = null;
        }
    }

    // =========================================================================
    // RENDERING
    // =========================================================================

    function renderBreadcrumbs(breadcrumbs) {
        elements.breadcrumbContainer.innerHTML = '';
        if (!breadcrumbs || breadcrumbs.length === 0) return;

        breadcrumbs.forEach((crumb, idx) => {
            const isLast = (idx === breadcrumbs.length - 1);
            const wrap = document.createElement('div');
            wrap.className = 'crumb-item-wrap';

            // Button for crumb title
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = `crumb-btn ${isLast ? 'is-current' : ''}`;
            btn.textContent = crumb.type === 'root' ? window.AVi18n.t('مكتبة المحتوى') :
                crumb.name || window.AVi18n.t('مكتبة المحتوى');
            if (!isLast) {
                btn.addEventListener('click', () => {
                    if (crumb.type === 'trash') {
                        setFilterScope('trash');
                    } else {
                        if (state.contentFilter === 'trash') state.contentFilter = 'content';
                        loadScope(crumb.id, crumb.type);
                    }
                });

                // Support Drag & Drop onto parent breadcrumbs
                btn.addEventListener('dragover', (e) => {
                    e.preventDefault();
                    e.dataTransfer.dropEffect = 'move';
                    btn.classList.add('drag-over');
                });
                btn.addEventListener('dragleave', () => {
                    btn.classList.remove('drag-over');
                });
                btn.addEventListener('drop', async (e) => {
                    e.preventDefault();
                    btn.classList.remove('drag-over');
                    try {
                        const rawData = e.dataTransfer.getData('application/json');
                        if (!rawData) return;
                        const items = JSON.parse(rawData);
                        await moveItems(items, crumb.id === 'root' ? 'root' : crumb.id, crumb.type || 'folder');
                    } catch (err) {
                        console.error('Breadcrumb drop error:', err);
                    }
                });
            }
            wrap.appendChild(btn);

            // Sibling jump dropdown (if more than 1 sibling exists)
            if (crumb.siblings && crumb.siblings.length > 1) {
                const jumpBtn = document.createElement('button');
                jumpBtn.type = 'button';
                jumpBtn.className = 'crumb-jump-btn';
                jumpBtn.title = window.AVi18n.t('تخطي سريع للعناصر المجاورة');
                jumpBtn.innerHTML = '<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg>';

                const jumpMenu = document.createElement('div');
                jumpMenu.className = 'crumb-jump-menu';

                crumb.siblings.forEach(sib => {
                    const isSelectedSib = (sib.id === crumb.id);
                    const sibItem = document.createElement('button');
                    sibItem.type = 'button';
                    sibItem.className = `dropdown-item ${isSelectedSib ? 'is-active' : ''}`;
                    sibItem.innerHTML = `${getEntitySvg(sib.type)}<span>${escapeHtml(sib.name)}</span>`;
                    sibItem.addEventListener('click', (e) => {
                        e.stopPropagation();
                        wrap.classList.remove('is-open');
                        loadScope(sib.id, sib.type);
                    });
                    jumpMenu.appendChild(sibItem);
                });

                jumpBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    const wasOpen = wrap.classList.contains('is-open');
                    closeAllDropdowns();
                    if (!wasOpen) wrap.classList.add('is-open');
                });

                wrap.appendChild(jumpBtn);
                wrap.appendChild(jumpMenu);
            }

            elements.breadcrumbContainer.appendChild(wrap);

            if (!isLast) {
                const sep = document.createElement('span');
                sep.className = 'crumb-separator';
                sep.textContent = '›';
                elements.breadcrumbContainer.appendChild(sep);
            }
        });
    }
