function applySort(key, asc) {
            if (key !== undefined) state.sortKey = key;
            if (asc !== undefined) state.sortAsc = asc;
            state.page = 1;
            if (elements.sortDropdownMenu) {
                if (elements.sortDropdownMenu) elements.sortDropdownMenu.querySelectorAll('.dropdown-item').forEach(x => {
                    const isMatch = (x.dataset.sort === state.sortKey);
                    x.classList.toggle('is-active', isMatch);
                    if (isMatch && elements.currentSortLabel) {
                        elements.currentSortLabel.textContent = x.textContent;
                    }
                });
            }
            updateEmptyContextMenuRules();
            closeAllContextMenus();
            if (state.currentData?.server_paged) loadScope(state.currentScopeId, state.currentScopeType);
            else if (state.currentData) renderExplorer(state.currentData);
        }

        if (elements.sortByName) elements.sortByName.addEventListener('click', () => applySort('name', state.sortAsc));
        if (elements.sortByDate) elements.sortByDate.addEventListener('click', () => applySort('date', state.sortAsc));
        if (elements.sortBySize) elements.sortBySize.addEventListener('click', () => applySort('size', state.sortAsc));
        if (elements.sortByType) elements.sortByType.addEventListener('click', () => applySort('type', state.sortAsc));
        if (elements.sortDirAsc) elements.sortDirAsc.addEventListener('click', () => applySort(state.sortKey, true));
        if (elements.sortDirDesc) elements.sortDirDesc.addEventListener('click', () => applySort(state.sortKey, false));

        // View Mode buttons
        if (elements.btnViewList) elements.btnViewList.addEventListener('click', () => setViewMode('list'));
        if (elements.btnViewGrid) elements.btnViewGrid.addEventListener('click', () => setViewMode('grid'));
        if (elements.viewModeList) elements.viewModeList.addEventListener('click', () => { setViewMode('list'); closeAllContextMenus(); });
        if (elements.viewModeGrid) elements.viewModeGrid.addEventListener('click', () => { setViewMode('grid'); closeAllContextMenus(); });

        if (elements.btnQuickTrash) elements.btnQuickTrash.addEventListener('click', () => { if (state.contentFilter === 'trash') setFilterScope('content'); else setFilterScope('trash'); });

        // Keep both context menus inside the library content viewport.
        const driveContent = document.querySelector('.drive-content');
        if (driveContent) {
            [elements.emptyContextMenu, elements.unifiedContextMenu].forEach(menu => {
                if (menu && menu.parentElement !== driveContent) driveContent.appendChild(menu);
            });
        }

        // Right-Click Canvas Listener (Empty Area)
        document.addEventListener('contextmenu', (e) => {
            if (e.target.closest('.drive-row') || e.target.closest('.modal-card') || e.target.closest('.details-drawer') || e.target.closest('.sidebar') || e.target.closest('.drive-topbar')) {
                return;
            }
            if (e.target.closest('.drive-content')) {
                e.preventDefault();
                e.stopPropagation();
                openEmptyAreaContextMenu(e);
            }
        });

        // Close context menus on outside click or scroll
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.context-menu') && !e.target.closest('.action-dots-btn')) {
                closeAllContextMenus();
            }
        });
        window.addEventListener('scroll', () => closeAllContextMenus(), { passive: true });
        if (elements.tableContainer) {
            elements.tableContainer.addEventListener('scroll', () => closeAllContextMenus(), { passive: true });
        }

        // Submenu hover positioning logic (check left boundary in RTL)
        document.querySelectorAll('.menu-item-has-submenu').forEach(parentItem => {
            parentItem.addEventListener('mouseenter', () => {
                const submenu = parentItem.querySelector('.context-submenu');
                if (!submenu) return;
                submenu.style.display = 'flex';
                const rect = submenu.getBoundingClientRect();
                if (rect.left < 10) {
                    parentItem.classList.add('flip-submenu');
                } else {
                    parentItem.classList.remove('flip-submenu');
                }
                if (rect.bottom > window.innerHeight - 10) {
                    submenu.style.top = 'auto';
                    submenu.style.bottom = '0';
                } else {
                    submenu.style.top = '-6px';
                    submenu.style.bottom = 'auto';
                }
                submenu.style.display = '';
            });
        });

        // Global Keyboard Shortcuts (F2, Del, Ctrl+A, Ctrl+C, Ctrl+X, Ctrl+V, Esc, F5, Menu Navigation)
        document.addEventListener('keydown', (e) => {
            const tag = (e.target.tagName || '').toLowerCase();
            const isInput = tag === 'input' || tag === 'textarea' || tag === 'select' || e.target.isContentEditable;

            // Escape
            if (e.key === 'Escape') {
                if (closeAllContextMenus()) {
                    e.preventDefault();
                    return;
                }
                if (closeActiveModal()) {
                    e.preventDefault();
                    return;
                }
                if (state.selectedItems.size > 0) {
                    e.preventDefault();
                    clearSelection();
                    return;
                }
                return;
            }

            // Keyboard navigation inside open context menu
            const activeMenu = document.querySelector('.context-menu.is-open');
            if (activeMenu) {
                if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                    e.preventDefault();
                    const items = Array.from(activeMenu.querySelectorAll('.menu-item:not(.is-disabled):not(.is-hidden)'));
                    if (!items.length) return;
                    const focused = activeMenu.querySelector('.menu-item:focus') || activeMenu.querySelector('.menu-item.is-focused');
                    let idx = items.indexOf(focused);
                    if (e.key === 'ArrowDown') {
                        idx = (idx + 1) % items.length;
                    } else {
                        idx = (idx - 1 + items.length) % items.length;
                    }
                    items.forEach(it => it.classList.remove('is-focused'));
                    items[idx].classList.add('is-focused');
                    items[idx].focus();
                    return;
                } else if (e.key === 'Enter') {
                    const focused = activeMenu.querySelector('.menu-item:focus') || activeMenu.querySelector('.menu-item.is-focused');
                    if (focused) {
                        e.preventDefault();
                        focused.click();
                        return;
                    }
                }
            }

            // If user is typing in form field / search, don't hijack editing keys
            if (isInput) return;

            // F5: Refresh
            if (e.key === 'F5') {
                e.preventDefault();
                loadScope(state.currentScopeId, state.currentScopeType, undefined, true);
                showToast(window.AVi18n.t('تم تحديث المحتوى بنجاح'), 'info');
                return;
            }

            // F2: Rename
            if (e.key === 'F2') {
                e.preventDefault();
                if (state.selectedItems.size === 1) {
                    const item = Array.from(state.selectedItems.values())[0];
                    openRenameModal(item);
                } else if (state.contextTarget) {
                    openRenameModal(state.contextTarget);
                }
                return;
            }

            // Delete: Trash
            if (e.key === 'Delete') {
                e.preventDefault();
                if (state.selectedItems.size > 0) {
                    promptTrashConfirmation(Array.from(state.selectedItems.values()));
                } else if (state.contextTarget) {
                    promptTrashConfirmation([state.contextTarget]);
                }
                return;
            }

            // Ctrl+A: Select all visible items
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') {
                e.preventDefault();
                selectAllVisible(true);
                return;
            }

            // Ctrl+C: Copy
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
                if (state.selectedItems.size > 0) {
                    e.preventDefault();
                    copySelectedToClipboard('copy');
                } else if (state.contextTarget) {
                    e.preventDefault();
                    copyItemToClipboard(state.contextTarget, 'copy');
                }
                return;
            }

            // Ctrl+X: Cut
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'x') {
                if (state.selectedItems.size > 0) {
                    e.preventDefault();
                    copySelectedToClipboard('cut');
                } else if (state.contextTarget) {
                    e.preventDefault();
                    copyItemToClipboard(state.contextTarget, 'cut');
                }
                return;
            }

            // Ctrl+V: Paste
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') {
                if (state.clipboard && state.clipboard.items && state.clipboard.items.length > 0) {
                    e.preventDefault();
                    executePaste();
                }
                return;
            }
        });

        // Details Drawer Listeners
