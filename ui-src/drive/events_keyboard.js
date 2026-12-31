if (elements.ctxMenuPlay) {
            elements.ctxMenuPlay.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) window.location.href = `/watch/${state.contextTarget.id}`;
            });
        }
        if (elements.ctxMenuWatchPage) {
            elements.ctxMenuWatchPage.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) window.open(`/watch/${state.contextTarget.id}`, '_blank');
            });
        }
        if (elements.ctxMenuCopyWatchLink) {
            elements.ctxMenuCopyWatchLink.addEventListener('click', async () => {
                closeContextMenu();
                if (state.contextTarget) {
                    const url = `${window.location.origin}/watch/${state.contextTarget.id}`;
                    try {
                        await navigator.clipboard.writeText(url);
                        showToast(window.AVi18n.t('تم نسخ رابط المشاهدة بنجاح'), 'success');
                    } catch (e) {
                        showToast(url, 'info');
                    }
                }
            });
        }
        if (elements.ctxMenuRename) {
            elements.ctxMenuRename.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) openRenameModal(state.contextTarget);
            });
        }
        if (elements.ctxMenuMove) {
            elements.ctxMenuMove.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) openMoveDestinationPicker([state.contextTarget]);
            });
        }
        if (elements.ctxMenuShare) {
            elements.ctxMenuShare.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) openShareModal(state.contextTarget);
            });
        }
        if (elements.ctxMenuSubtitles) {
            elements.ctxMenuSubtitles.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) {
                    openVideoDetail(state.contextTarget, 'subtitles');
                }
            });
        }
        if (elements.ctxMenuPolicy) {
            elements.ctxMenuPolicy.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) {
                    openVideoDetail(state.contextTarget, 'overview');
                }
            });
        }
        if (elements.ctxMenuDetails) {
            elements.ctxMenuDetails.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) openVideoDetail(state.contextTarget);
            });
        }
        if (elements.ctxMenuTrash) {
            elements.ctxMenuTrash.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) promptTrashConfirmation([state.contextTarget]);
            });
        }
        if (elements.ctxMenuRestore) {
            elements.ctxMenuRestore.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) restoreItems([{ id: state.contextTarget.id, type: state.contextTarget.type }]);
            });
        }
        if (elements.ctxMenuPermanentDelete) {
            elements.ctxMenuPermanentDelete.addEventListener('click', () => {
                closeContextMenu();
                if (state.contextTarget) promptPermanentDelete([state.contextTarget]);
            });
        }

        if (elements.ctxMenuCopy) {
            elements.ctxMenuCopy.addEventListener('click', () => {
                closeAllContextMenus();
                if (state.contextTarget) copyItemToClipboard(state.contextTarget, 'copy');
            });
        }
        if (elements.ctxMenuCut) {
            elements.ctxMenuCut.addEventListener('click', () => {
                closeAllContextMenus();
                if (state.contextTarget) copyItemToClipboard(state.contextTarget, 'cut');
            });
        }

        // Multi-Selection Menu Listeners
        if (elements.ctxMenuMultiMove) {
            elements.ctxMenuMultiMove.addEventListener('click', () => {
                closeAllContextMenus();
                const items = Array.from(state.selectedItems.values());
                if (items.length) openMoveDestinationPicker(items);
            });
        }
        if (elements.ctxMenuMultiCopy) {
            elements.ctxMenuMultiCopy.addEventListener('click', () => {
                closeAllContextMenus();
                copySelectedToClipboard('copy');
            });
        }
        if (elements.ctxMenuMultiCut) {
            elements.ctxMenuMultiCut.addEventListener('click', () => {
                closeAllContextMenus();
                copySelectedToClipboard('cut');
            });
        }
        if (elements.ctxMenuMultiShare) {
            elements.ctxMenuMultiShare.addEventListener('click', () => {
                closeAllContextMenus();
                const items = Array.from(state.selectedItems.values());
                if (items.length) openShareModal(items[0]);
            });
        }
        if (elements.ctxMenuMultiTrash) {
            elements.ctxMenuMultiTrash.addEventListener('click', () => {
                closeAllContextMenus();
                const items = Array.from(state.selectedItems.values());
                if (items.length) promptTrashConfirmation(items);
            });
        }
        if (elements.ctxMenuMultiDeselect) {
            elements.ctxMenuMultiDeselect.addEventListener('click', () => {
                closeAllContextMenus();
                clearSelection();
            });
        }

        // Empty Area Context Menu Listeners
        if (elements.emptyCtxNewFolder) elements.emptyCtxNewFolder.addEventListener('click', openCreateFolderModal);
        if (elements.emptyCtxNewSeries) elements.emptyCtxNewSeries.addEventListener('click', openCreateSeriesModal);
        if (elements.emptyCtxNewSeason) elements.emptyCtxNewSeason.addEventListener('click', openCreateSeasonModal);


        if (elements.emptyCtxPaste) elements.emptyCtxPaste.addEventListener('click', executePaste);
        if (elements.emptyCtxRefresh) elements.emptyCtxRefresh.addEventListener('click', () => {
            closeAllContextMenus();
            loadScope(state.currentScopeId, state.currentScopeType, undefined, true);
            showToast(window.AVi18n.t('تم تحديث المحتوى بنجاح'), 'info');
        });

        // Sort items in context menu
