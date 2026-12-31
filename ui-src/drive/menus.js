function closeAllContextMenus() {
        let wasOpen = false;
        if (elements.emptyContextMenu && elements.emptyContextMenu.classList.contains('is-open')) {
            elements.emptyContextMenu.classList.remove('is-open');
            wasOpen = true;
        }
        if (elements.unifiedContextMenu && elements.unifiedContextMenu.classList.contains('is-open')) {
            elements.unifiedContextMenu.classList.remove('is-open');
            wasOpen = true;
        }
        document.querySelectorAll('.menu-item-has-submenu.flip-submenu').forEach(el => el.classList.remove('flip-submenu'));
        return wasOpen;
    }

    function closeContextMenu() {
        return closeAllContextMenus();
    }

    function closeActiveModal() {
        const openModal = document.querySelector('.modal-overlay.is-open');
        if (openModal) {
            openModal.classList.remove('is-open');
            return true;
        }
        return false;
    }

    function positionMenuWithinContent(menuEl, clientX, clientY, alignRight = false) {
        const content = menuEl.closest('.drive-content');
        if (!content) return;
        const bounds = content.getBoundingClientRect();
        menuEl.classList.add('is-open');
        const menuWidth = menuEl.offsetWidth || 230;
        const menuHeight = menuEl.offsetHeight || 260;
        const inset = 8;
        const maxLeft = Math.max(inset, bounds.width - menuWidth - inset);
        const maxTop = Math.max(inset, bounds.height - menuHeight - inset);
        let posX = clientX - bounds.left - (alignRight ? menuWidth : 0);
        let posY = clientY - bounds.top;

        posX = Math.min(Math.max(inset, posX), maxLeft);
        posY = Math.min(Math.max(inset, posY), maxTop);

        menuEl.style.top = `${posY}px`;
        menuEl.style.left = `${posX}px`;
        menuEl.style.right = 'auto';
    }

    function positionMenuAtCoordinates(menuEl, clientX, clientY) {
        positionMenuWithinContent(menuEl, clientX, clientY);
    }

    function updateEmptyContextMenuRules() {
        const isTrash = (state.contentFilter === 'trash');
        const scopeType = state.currentScopeType || 'root';

        // 1. New Submenu Rules
        if (isTrash) {
            if (elements.emptyCtxNew) elements.emptyCtxNew.classList.add('is-disabled');
        } else {
            if (elements.emptyCtxNew) elements.emptyCtxNew.classList.remove('is-disabled');

            if (scopeType === 'root' || scopeType === 'folder') {
                if (elements.emptyCtxNewFolder) elements.emptyCtxNewFolder.classList.remove('is-hidden');
                if (elements.emptyCtxNewSeries) elements.emptyCtxNewSeries.classList.add('is-hidden');
                if (elements.emptyCtxNewSeason) elements.emptyCtxNewSeason.classList.add('is-hidden');
                if (elements.emptyCtxNewDisabled) elements.emptyCtxNewDisabled.classList.add('is-hidden');
            } else if (scopeType === 'series') {
                if (elements.emptyCtxNewFolder) elements.emptyCtxNewFolder.classList.add('is-hidden');
                if (elements.emptyCtxNewSeries) elements.emptyCtxNewSeries.classList.add('is-hidden');
                if (elements.emptyCtxNewSeason) elements.emptyCtxNewSeason.classList.remove('is-hidden');
                if (elements.emptyCtxNewDisabled) elements.emptyCtxNewDisabled.classList.add('is-hidden');
            } else if (scopeType === 'season') {
                if (elements.emptyCtxNewFolder) elements.emptyCtxNewFolder.classList.add('is-hidden');
                if (elements.emptyCtxNewSeries) elements.emptyCtxNewSeries.classList.add('is-hidden');
                if (elements.emptyCtxNewSeason) elements.emptyCtxNewSeason.classList.add('is-hidden');
                if (elements.emptyCtxNewDisabled) elements.emptyCtxNewDisabled.classList.remove('is-hidden');
            }
        }

        // 2. Paste Button Rule
        if (elements.emptyCtxPaste) {
            const hasClipboard = Boolean(state.clipboard && state.clipboard.items && state.clipboard.items.length > 0);
            if (hasClipboard && !isTrash) {
                elements.emptyCtxPaste.classList.remove('is-disabled');
                elements.emptyCtxPaste.removeAttribute('aria-disabled');
            } else {
                elements.emptyCtxPaste.classList.add('is-disabled');
                elements.emptyCtxPaste.setAttribute('aria-disabled', 'true');
            }
        }

        // 3. Sort Submenu Checks
        const sortKeys = ['name', 'date', 'size', 'type'];
        const sortElements = {
            name: elements.sortByName,
            date: elements.sortByDate,
            size: elements.sortBySize,
            type: elements.sortByType,
        };
        sortKeys.forEach(k => {
            const el = sortElements[k];
            if (!el) return;
            const isMatch = (state.sortKey === k);
            el.classList.toggle('is-checked', isMatch);
            el.setAttribute('aria-checked', isMatch ? 'true' : 'false');
            const check = el.querySelector('.menu-check');
            if (check) check.textContent = isMatch ? '✓' : '';
        });

        if (elements.sortDirAsc) {
            elements.sortDirAsc.classList.toggle('is-checked', state.sortAsc);
            elements.sortDirAsc.setAttribute('aria-checked', state.sortAsc ? 'true' : 'false');
            const check = elements.sortDirAsc.querySelector('.menu-check');
            if (check) check.textContent = state.sortAsc ? '✓' : '';
        }
        if (elements.sortDirDesc) {
            elements.sortDirDesc.classList.toggle('is-checked', !state.sortAsc);
            elements.sortDirDesc.setAttribute('aria-checked', !state.sortAsc ? 'true' : 'false');
            const check = elements.sortDirDesc.querySelector('.menu-check');
            if (check) check.textContent = !state.sortAsc ? '✓' : '';
        }

        // 4. View Submenu Checks
        const isGrid = (state.viewMode === 'grid');
        if (elements.viewModeList) {
            elements.viewModeList.classList.toggle('is-checked', !isGrid);
            elements.viewModeList.setAttribute('aria-checked', !isGrid ? 'true' : 'false');
            const check = elements.viewModeList.querySelector('.menu-check');
            if (check) check.textContent = !isGrid ? '✓' : '';
        }
        if (elements.viewModeGrid) {
            elements.viewModeGrid.classList.toggle('is-checked', isGrid);
            elements.viewModeGrid.setAttribute('aria-checked', isGrid ? 'true' : 'false');
            const check = elements.viewModeGrid.querySelector('.menu-check');
            if (check) check.textContent = isGrid ? '✓' : '';
        }
    }

    function openEmptyAreaContextMenu(e) {
        closeAllContextMenus();
        updateEmptyContextMenuRules();
        positionMenuAtCoordinates(elements.emptyContextMenu, e.clientX, e.clientY);
    }

    function openUnifiedContextMenu(e, rawItem, triggerEl) {
        closeAllContextMenus();
        const item = normalizeItem(rawItem);
        state.contextTarget = item;
        const isTrash = (state.contentFilter === 'trash');
        const isMulti = (state.selectedItems.size > 1);

        // Configure buttons
        if (isMulti) {
            // Hide single-item buttons
            if (elements.ctxMenuOpen) elements.ctxMenuOpen.classList.add('is-hidden');
            if (elements.ctxMenuPlay) elements.ctxMenuPlay.classList.add('is-hidden');
            if (elements.ctxMenuWatchPage) elements.ctxMenuWatchPage.classList.add('is-hidden');
            if (elements.ctxMenuCopyWatchLink) elements.ctxMenuCopyWatchLink.classList.add('is-hidden');
            if (elements.ctxMenuDividerMedia) elements.ctxMenuDividerMedia.classList.add('is-hidden');
            if (elements.ctxMenuRename) elements.ctxMenuRename.classList.add('is-hidden');
            if (elements.ctxMenuMove) elements.ctxMenuMove.classList.add('is-hidden');
            if (elements.ctxMenuCopy) elements.ctxMenuCopy.classList.add('is-hidden');
            if (elements.ctxMenuCut) elements.ctxMenuCut.classList.add('is-hidden');
            if (elements.ctxMenuShare) elements.ctxMenuShare.classList.add('is-hidden');
            if (elements.ctxMenuSubtitles) elements.ctxMenuSubtitles.classList.add('is-hidden');
            if (elements.ctxMenuDetails) elements.ctxMenuDetails.classList.add('is-hidden');
            if (elements.ctxMenuTrash) elements.ctxMenuTrash.classList.add('is-hidden');

            if (isTrash) {
                if (elements.ctxMenuMultiMove) elements.ctxMenuMultiMove.classList.add('is-hidden');
                if (elements.ctxMenuMultiCopy) elements.ctxMenuMultiCopy.classList.add('is-hidden');
                if (elements.ctxMenuMultiCut) elements.ctxMenuMultiCut.classList.add('is-hidden');
                if (elements.ctxMenuMultiShare) elements.ctxMenuMultiShare.classList.add('is-hidden');
                if (elements.ctxMenuMultiTrash) elements.ctxMenuMultiTrash.classList.add('is-hidden');
                if (elements.ctxMenuRestore) elements.ctxMenuRestore.classList.remove('is-hidden');
                if (elements.ctxMenuPermanentDelete) elements.ctxMenuPermanentDelete.classList.remove('is-hidden');
            } else {
                if (elements.ctxMenuMultiMove) elements.ctxMenuMultiMove.classList.remove('is-hidden');
                if (elements.ctxMenuMultiCopy) elements.ctxMenuMultiCopy.classList.add('is-hidden');
                if (elements.ctxMenuMultiCut) elements.ctxMenuMultiCut.classList.remove('is-hidden');
                if (elements.ctxMenuMultiShare) elements.ctxMenuMultiShare.classList.remove('is-hidden');
                if (elements.ctxMenuMultiTrash) elements.ctxMenuMultiTrash.classList.remove('is-hidden');
                if (elements.ctxMenuRestore) elements.ctxMenuRestore.classList.add('is-hidden');
                if (elements.ctxMenuPermanentDelete) elements.ctxMenuPermanentDelete.classList.add('is-hidden');
            }
            if (elements.ctxMenuMultiDeselect) elements.ctxMenuMultiDeselect.classList.remove('is-hidden');
            if (elements.ctxMenuDividerTrash) elements.ctxMenuDividerTrash.classList.remove('is-hidden');
        } else {
            // Hide multi-item buttons
            if (elements.ctxMenuMultiMove) elements.ctxMenuMultiMove.classList.add('is-hidden');
            if (elements.ctxMenuMultiCopy) elements.ctxMenuMultiCopy.classList.add('is-hidden');
            if (elements.ctxMenuMultiCut) elements.ctxMenuMultiCut.classList.add('is-hidden');
            if (elements.ctxMenuMultiShare) elements.ctxMenuMultiShare.classList.add('is-hidden');
            if (elements.ctxMenuMultiTrash) elements.ctxMenuMultiTrash.classList.add('is-hidden');
            if (elements.ctxMenuMultiDeselect) elements.ctxMenuMultiDeselect.classList.add('is-hidden');

            if (isTrash) {
                if (elements.ctxMenuOpen) elements.ctxMenuOpen.classList.add('is-hidden');
                if (elements.ctxMenuPlay) elements.ctxMenuPlay.classList.add('is-hidden');
                if (elements.ctxMenuWatchPage) elements.ctxMenuWatchPage.classList.add('is-hidden');
                if (elements.ctxMenuCopyWatchLink) elements.ctxMenuCopyWatchLink.classList.add('is-hidden');
                if (elements.ctxMenuDividerMedia) elements.ctxMenuDividerMedia.classList.add('is-hidden');
                if (elements.ctxMenuRename) elements.ctxMenuRename.classList.add('is-hidden');
                if (elements.ctxMenuMove) elements.ctxMenuMove.classList.add('is-hidden');
                if (elements.ctxMenuCopy) elements.ctxMenuCopy.classList.add('is-hidden');
                if (elements.ctxMenuCut) elements.ctxMenuCut.classList.add('is-hidden');
                if (elements.ctxMenuShare) elements.ctxMenuShare.classList.add('is-hidden');
                if (elements.ctxMenuSubtitles) elements.ctxMenuSubtitles.classList.add('is-hidden');
                if (elements.ctxMenuDetails) elements.ctxMenuDetails.classList.add('is-hidden');
                if (elements.ctxMenuTrash) elements.ctxMenuTrash.classList.add('is-hidden');
                if (elements.ctxMenuRestore) elements.ctxMenuRestore.classList.remove('is-hidden');
                if (elements.ctxMenuPermanentDelete) elements.ctxMenuPermanentDelete.classList.remove('is-hidden');
                if (elements.ctxMenuDividerTrash) elements.ctxMenuDividerTrash.classList.remove('is-hidden');
            } else {
                if (elements.ctxMenuRestore) elements.ctxMenuRestore.classList.add('is-hidden');
                if (elements.ctxMenuPermanentDelete) elements.ctxMenuPermanentDelete.classList.add('is-hidden');
                if (elements.ctxMenuDetails) elements.ctxMenuDetails.classList.toggle('is-hidden', item.type !== 'video');
                if (elements.ctxMenuRename) elements.ctxMenuRename.classList.remove('is-hidden');
                if (elements.ctxMenuTrash) elements.ctxMenuTrash.classList.remove('is-hidden');
                if (elements.ctxMenuDividerTrash) elements.ctxMenuDividerTrash.classList.remove('is-hidden');

                if (item.type === 'video') {
                    if (elements.ctxMenuOpen) elements.ctxMenuOpen.classList.add('is-hidden');
                    if (elements.ctxMenuPlay) elements.ctxMenuPlay.classList.remove('is-hidden');
                    if (elements.ctxMenuWatchPage) elements.ctxMenuWatchPage.classList.remove('is-hidden');
                    if (elements.ctxMenuCopyWatchLink) elements.ctxMenuCopyWatchLink.classList.remove('is-hidden');
                    if (elements.ctxMenuDividerMedia) elements.ctxMenuDividerMedia.classList.remove('is-hidden');
                    if (elements.ctxMenuMove) elements.ctxMenuMove.classList.remove('is-hidden');
                    if (elements.ctxMenuCopy) elements.ctxMenuCopy.classList.add('is-hidden');
                    if (elements.ctxMenuCut) elements.ctxMenuCut.classList.remove('is-hidden');
                    if (elements.ctxMenuShare) elements.ctxMenuShare.classList.remove('is-hidden');
                    if (elements.ctxMenuSubtitles) elements.ctxMenuSubtitles.classList.remove('is-hidden');
                } else if (item.type === 'folder') {
                    if (elements.ctxMenuOpen) elements.ctxMenuOpen.classList.remove('is-hidden');
                    if (elements.ctxMenuPlay) elements.ctxMenuPlay.classList.add('is-hidden');
                    if (elements.ctxMenuWatchPage) elements.ctxMenuWatchPage.classList.add('is-hidden');
                    if (elements.ctxMenuCopyWatchLink) elements.ctxMenuCopyWatchLink.classList.add('is-hidden');
                    if (elements.ctxMenuDividerMedia) elements.ctxMenuDividerMedia.classList.remove('is-hidden');
                    if (elements.ctxMenuMove) elements.ctxMenuMove.classList.remove('is-hidden');
                    if (elements.ctxMenuCopy) elements.ctxMenuCopy.classList.add('is-hidden');
                    if (elements.ctxMenuCut) elements.ctxMenuCut.classList.remove('is-hidden');
                    if (elements.ctxMenuShare) elements.ctxMenuShare.classList.remove('is-hidden');
                    if (elements.ctxMenuSubtitles) elements.ctxMenuSubtitles.classList.add('is-hidden');
                } else if (item.type === 'series') {
                    if (elements.ctxMenuOpen) elements.ctxMenuOpen.classList.remove('is-hidden');
                    if (elements.ctxMenuPlay) elements.ctxMenuPlay.classList.add('is-hidden');
                    if (elements.ctxMenuWatchPage) elements.ctxMenuWatchPage.classList.add('is-hidden');
                    if (elements.ctxMenuCopyWatchLink) elements.ctxMenuCopyWatchLink.classList.add('is-hidden');
                    if (elements.ctxMenuDividerMedia) elements.ctxMenuDividerMedia.classList.remove('is-hidden');
                    if (elements.ctxMenuMove) elements.ctxMenuMove.classList.remove('is-hidden');
                    if (elements.ctxMenuCopy) elements.ctxMenuCopy.classList.add('is-hidden');
                    if (elements.ctxMenuCut) elements.ctxMenuCut.classList.add('is-hidden');
                    if (elements.ctxMenuShare) elements.ctxMenuShare.classList.add('is-hidden');
                    if (elements.ctxMenuSubtitles) elements.ctxMenuSubtitles.classList.add('is-hidden');
                } else if (item.type === 'season') {
                    if (elements.ctxMenuOpen) elements.ctxMenuOpen.classList.remove('is-hidden');
                    if (elements.ctxMenuPlay) elements.ctxMenuPlay.classList.add('is-hidden');
                    if (elements.ctxMenuWatchPage) elements.ctxMenuWatchPage.classList.add('is-hidden');
                    if (elements.ctxMenuCopyWatchLink) elements.ctxMenuCopyWatchLink.classList.add('is-hidden');
                    if (elements.ctxMenuDividerMedia) elements.ctxMenuDividerMedia.classList.remove('is-hidden');
                    if (elements.ctxMenuMove) elements.ctxMenuMove.classList.add('is-hidden');
                    if (elements.ctxMenuCopy) elements.ctxMenuCopy.classList.add('is-hidden');
                    if (elements.ctxMenuCut) elements.ctxMenuCut.classList.add('is-hidden');
                    if (elements.ctxMenuShare) elements.ctxMenuShare.classList.add('is-hidden');
                    if (elements.ctxMenuSubtitles) elements.ctxMenuSubtitles.classList.add('is-hidden');
                }
            }
        }

        // Positioning
        if (triggerEl) {
            const rect = triggerEl.getBoundingClientRect();
            elements.unifiedContextMenu.classList.add('is-open');
            let top = rect.bottom + 4;
            const menuHeight = elements.unifiedContextMenu.offsetHeight || 220;
            const contentRect = elements.unifiedContextMenu.closest('.drive-content')?.getBoundingClientRect();
            if (contentRect && top + menuHeight > contentRect.bottom - 8) {
                top = rect.top - menuHeight - 4;
            }
            positionMenuWithinContent(elements.unifiedContextMenu, rect.right, top, true);
        } else if (e) {
            positionMenuAtCoordinates(elements.unifiedContextMenu, e.clientX, e.clientY);
        }
    }

    function openContextMenu(e, rawItem, triggerEl) {
        openUnifiedContextMenu(e, rawItem, triggerEl);
    }

    // CLIPBOARD ACTIONS
