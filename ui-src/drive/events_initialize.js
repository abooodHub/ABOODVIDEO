document.addEventListener('click', (e) => {
            if (!e.target.closest('.dropdown-wrapper') && !e.target.closest('.crumb-item-wrap')) {
                closeAllDropdowns();
            }
        });

        // Topbar: Unified New Dropdown
        if (elements.btnNewDropdown) elements.btnNewDropdown.addEventListener('click', (e) => {
            e.stopPropagation();
            const isOpen = elements.newDropdownWrap.classList.contains('is-open');
            closeAllDropdowns();
            if (!isOpen) elements.newDropdownWrap.classList.add('is-open');
        });

        if (elements.menuItemNewFolder) elements.menuItemNewFolder.addEventListener('click', openCreateFolderModal);
        if (elements.menuItemNewSeries) elements.menuItemNewSeries.addEventListener('click', openCreateSeriesModal);
        if (elements.menuItemNewSeason) elements.menuItemNewSeason.addEventListener('click', openCreateSeasonModal);

        // Filter Dropdown
        if (elements.btnFilterDropdown) elements.btnFilterDropdown.addEventListener('click', (e) => {
            e.stopPropagation();
            const isOpen = elements.filterDropdownWrap.classList.contains('is-open');
            closeAllDropdowns();
            if (!isOpen) elements.filterDropdownWrap.classList.add('is-open');
        });

        if (elements.filterDropdownMenu) elements.filterDropdownMenu.querySelectorAll('.dropdown-item').forEach(itemBtn => {
            itemBtn.addEventListener('click', () => {
                setFilterScope(itemBtn.dataset.filter);
            });
        });

        // Sort Dropdown
        if (elements.btnSortDropdown) elements.btnSortDropdown.addEventListener('click', (e) => {
            e.stopPropagation();
            const isOpen = elements.sortDropdownWrap.classList.contains('is-open');
            closeAllDropdowns();
            if (!isOpen) elements.sortDropdownWrap.classList.add('is-open');
        });

        if (elements.sortDropdownMenu) elements.sortDropdownMenu.querySelectorAll('.dropdown-item').forEach(itemBtn => {
            itemBtn.addEventListener('click', () => {
                state.sortKey = itemBtn.dataset.sort;
                state.page = 1;
                elements.currentSortLabel.textContent = itemBtn.textContent;
                if (elements.sortDropdownMenu) elements.sortDropdownMenu.querySelectorAll('.dropdown-item').forEach(x => x.classList.remove('is-active'));
                itemBtn.classList.add('is-active');
                closeAllDropdowns();
                if (state.currentData?.server_paged) loadScope(state.currentScopeId, state.currentScopeType);
                else if (state.currentData) renderExplorer(state.currentData);
            });
        });

        // Search Input
        scopeFind.addEventListener('input', () => {
            state.page = 1;
            clearSelection();
            if (state.currentData?.server_paged) {
                clearTimeout(scopeTimer);
                scopeTimer = setTimeout(() => loadScope(state.currentScopeId, state.currentScopeType, undefined, true, false), 300);
            } else if (state.currentData) renderExplorer(state.currentData);
        });
        let scopeTimer = null;
        let searchTimer = null;
        if (elements.searchInput) elements.searchInput.addEventListener('input', (e) => {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(() => {
                loadScope(state.currentScopeId, state.currentScopeType, e.target.value.trim(), false, false);
            }, 300);
        });

        // Sidebar Navigation Links
        if (elements.navLibraryLink) elements.navLibraryLink.addEventListener('click', (e) => {
            e.preventDefault();
            document.body.classList.remove('sidebar-open');
            setFilterScope('content');
        });

        if (elements.navTrashLink) elements.navTrashLink.addEventListener('click', (e) => {
            e.preventDefault();
            document.body.classList.remove('sidebar-open');
            setFilterScope('trash');
        });

        if (elements.prevPage) elements.prevPage.addEventListener('click', () => {
            if (state.page <= 1 || !state.currentData) return;
            state.page -= 1;
            if (state.contentFilter === 'trash' || state.currentData.server_paged) loadScope(state.currentScopeId, state.currentScopeType);
            else renderExplorer(state.currentData);
        });
        if (elements.nextPage) elements.nextPage.addEventListener('click', () => {
            if (!state.currentData) return;
            state.page += 1;
            if (state.contentFilter === 'trash' || state.currentData.server_paged) loadScope(state.currentScopeId, state.currentScopeType);
            else renderExplorer(state.currentData);
        });

        // Trash Banner Actions
        if (elements.btnRestoreAllTrash) elements.btnRestoreAllTrash.addEventListener('click', async () => {
            elements.btnRestoreAllTrash.disabled = true;
            try {
                const items = await collectAllCurrentTrashItems();
                if (items.length) await restoreItems(items.map(x => ({id: x.id, type: x.type})));
            } catch (err) { showToast(window.AVi18n.t(err.message) || window.AVi18n.t('تعذّر قراءة السلة.'), 'error'); }
            finally { elements.btnRestoreAllTrash.disabled = false; }
        });

        if (elements.btnEmptyTrash) elements.btnEmptyTrash.addEventListener('click', async () => {
            elements.btnEmptyTrash.disabled = true;
            try { promptPermanentDelete(await collectAllCurrentTrashItems()); }
            catch (err) { showToast(window.AVi18n.t(err.message) || window.AVi18n.t('تعذّر قراءة السلة.'), 'error'); }
            finally { elements.btnEmptyTrash.disabled = false; }
        });

        // Select All Checkbox
        for (const checkbox of [elements.selectAllCheckbox, elements.mobileSelectAllCheckbox]) {
            checkbox.addEventListener('change', (e) => selectAllVisible(e.target.checked));
        }

        // Multi Action Bar Buttons
        if (elements.btnCancelSelection) elements.btnCancelSelection.addEventListener('click', clearSelection);
        if (elements.btnMultiMove) elements.btnMultiMove.addEventListener('click', () => {
            const items = Array.from(state.selectedItems.values());
            openMoveDestinationPicker(items);
        });
        if (elements.btnMultiTrash) elements.btnMultiTrash.addEventListener('click', () => {
            const items = Array.from(state.selectedItems.values());
            promptTrashConfirmation(items);
        });
        if (elements.btnMultiRestore) elements.btnMultiRestore.addEventListener('click', () => {
            const items = Array.from(state.selectedItems.values()).map(x => ({ id: x.id, type: x.type }));
            restoreItems(items);
        });
        if (elements.btnMultiPermanentDelete) elements.btnMultiPermanentDelete.addEventListener('click', () => {
            const items = Array.from(state.selectedItems.values());
            promptPermanentDelete(items);
        });
        if (elements.btnMultiShare) elements.btnMultiShare.addEventListener('click', () => {
            const items = Array.from(state.selectedItems.values());
            if (items.length > 0) openShareModal(items[0]);
        });

        // Context Menu Action Listeners
        if (elements.ctxMenuOpen) {
            elements.ctxMenuOpen.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) loadScope(state.contextTarget.id, state.contextTarget.type);
            });
        }
