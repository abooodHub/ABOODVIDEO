function copyItemToClipboard(item, action) {
        if (action === 'copy') {
            showToast(window.AVi18n.t('نسخ العناصر غير مدعوم حالياً؛ استخدم قص ثم لصق لنقل العنصر دون تكرار ملفات الوسائط.'), 'warning');
            return;
        }
        state.clipboard = {
            action: action,
            items: [{ id: item.id, type: item.type, name: item.name }]
        };
        const label = action === 'cut' ? window.AVi18n.t('قص') : window.AVi18n.t('نسخ');
        showToast(window.AVi18n.tpl`تم ${label} «${item.name}» إلى الحافظة`, 'info');
        updateEmptyContextMenuRules();
    }

    function copySelectedToClipboard(action) {
        if (action === 'copy') {
            showToast(window.AVi18n.t('نسخ العناصر غير مدعوم حالياً؛ استخدم قص ثم لصق لنقل العناصر دون تكرار ملفات الوسائط.'), 'warning');
            return;
        }
        const items = Array.from(state.selectedItems.values());
        if (!items.length) return;
        state.clipboard = {
            action: action,
            items: items.map(x => ({ id: x.id, type: x.type, name: x.name }))
        };
        const label = action === 'cut' ? window.AVi18n.t('قص') : window.AVi18n.t('نسخ');
        showToast(window.AVi18n.tpl`تم ${label} ${items.length} عنصر إلى الحافظة`, 'info');
        updateEmptyContextMenuRules();
    }

    async function executePaste() {
        if (!state.clipboard || !state.clipboard.items || !state.clipboard.items.length) {
            showToast(window.AVi18n.t('الحافظة فارغة'), 'warning');
            return;
        }
        if (state.clipboard.action !== 'cut') {
            showToast(window.AVi18n.t('عمليات اللصق المتاحة حالياً هي نقل العناصر المقصوصة فقط.'), 'warning');
            return;
        }
        const destinationId = state.currentScopeId === 'root' ? null : state.currentScopeId;
        const destinationType = state.currentScopeType || 'folder';

        // Cycle check: destination cannot be in clipboard items
        if (destinationId && state.clipboard.items.some(x => x.id === destinationId)) {
            showToast(window.AVi18n.t('لا يمكن نقل العنصر إلى داخل نفسه'), 'error');
            return;
        }

        try {
            await moveItems(state.clipboard.items, destinationId, destinationType);
            const count = state.clipboard.items.length;
            const action = state.clipboard.action;
            if (action === 'cut') {
                state.clipboard = null;
            }
            showToast(window.AVi18n.tpl`تم لصق ${count} عنصر بنجاح`, 'success');
            updateEmptyContextMenuRules();
        } catch (err) {
            console.error('Paste error:', err);
        }
    }

    // VIEW MODE TOGGLING
    const libraryViewKey = 'aboodvideo.library.view';
    function setViewMode(mode, remember = true) {
        if (remember) {
            try { localStorage.setItem(libraryViewKey, mode); } catch { /* Storage can be disabled. */ }
        }
        elements.btnViewList?.setAttribute('aria-pressed', String(mode === 'list'));
        elements.btnViewGrid?.setAttribute('aria-pressed', String(mode === 'grid'));
        document.querySelector('.drive-explorer')?.classList.toggle('show-grid', mode === 'grid');
        state.viewMode = mode;
        if (elements.tableContainer) {
            elements.tableContainer.classList.toggle('is-grid-view', mode === 'grid');
        }
        if (elements.btnViewList) elements.btnViewList.classList.toggle('is-active', mode === 'list');
        if (elements.btnViewGrid) elements.btnViewGrid.classList.toggle('is-active', mode === 'grid');
        updateEmptyContextMenuRules();
    }

    // =========================================================================
    // SOFT-DELETE & TRASH RESTORE / PERMANENT DELETE (NO confirm())
    // =========================================================================

    function renderSelectionPreview(id, items) {
        const list = document.getElementById(id);
        if (!list) return;
        list.replaceChildren();
        items.slice(0, 8).forEach(item => {
            const li = document.createElement('li');
            li.textContent = item.name || item.title || item.id;
            li.dir = 'auto';
            list.append(li);
        });
        if (items.length > 8) {
            const li = document.createElement('li');
            li.textContent = window.AVi18n.tpl`و ${items.length - 8} عناصر أخرى`;
            list.append(li);
        }
        list.hidden = !items.length;
    }
