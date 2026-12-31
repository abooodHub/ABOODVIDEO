function openCreateFolderModal() {
        closeAllDropdowns();
        closeAllContextMenus();
        if (elements.folderModalLocation) elements.folderModalLocation.textContent = getCurrentPathString();
        elements.folderModalInput.value = '';
        elements.folderModal.classList.add('is-open');
        setTimeout(() => elements.folderModalInput.focus(), 50);
    }

    async function handleConfirmCreateFolder() {
        const name = elements.folderModalInput.value.trim();
        if (!name) return;
        elements.folderModal.classList.remove('is-open');

        let parentId = null;
        if (state.currentScopeType === 'folder' && state.currentScopeId !== 'root') {
            parentId = state.currentScopeId;
        }

        try {
            await apiRequest('/api/v1/drive/folders', {
                method: 'POST',
                body: { name, parent_id: parentId },
            });
            showToast(window.AVi18n.t('تم إنشاء المجلد بنجاح'), 'success');
            loadScope(state.currentScopeId, state.currentScopeType);
        } catch (err) {
            console.error(err);
        }
    }

    function openCreateSeriesModal() {
        closeAllDropdowns();
        closeAllContextMenus();
        if (elements.seriesModalLocation) elements.seriesModalLocation.textContent = getCurrentPathString();
        elements.seriesModalTitle.value = '';
        elements.seriesModalYear.value = '';
        elements.seriesModalDesc.value = '';
        elements.seriesModal.classList.add('is-open');
        setTimeout(() => elements.seriesModalTitle.focus(), 50);
    }

    async function handleConfirmCreateSeries() {
        const title = elements.seriesModalTitle.value.trim();
        if (!title) return;
        const year = elements.seriesModalYear.value ? parseInt(elements.seriesModalYear.value, 10) : null;
        const description = elements.seriesModalDesc.value.trim() || null;
        elements.seriesModal.classList.remove('is-open');

        let parentFolderId = null;
        if (state.currentScopeType === 'folder' && state.currentScopeId !== 'root') {
            parentFolderId = state.currentScopeId;
        }

        try {
            await apiRequest('/api/v1/drive/series', {
                method: 'POST',
                body: { title, parent_folder_id: parentFolderId, year, description },
            });
            showToast(window.AVi18n.t('تم إنشاء المسلسل بنجاح'), 'success');
            loadScope(state.currentScopeId, state.currentScopeType);
        } catch (err) {
            console.error(err);
        }
    }

    function openCreateSeasonModal() {
        closeAllDropdowns();
        closeAllContextMenus();
        if (elements.seasonModalLocation) elements.seasonModalLocation.textContent = getCurrentPathString();
        elements.seasonModalNumber.value = '1';
        elements.seasonModalName.value = '';
        elements.seasonModal.classList.add('is-open');
        setTimeout(() => elements.seasonModalNumber.focus(), 50);
    }

    async function handleConfirmCreateSeason() {
        if (state.currentScopeType !== 'series') return;
        const seasonNumber = parseInt(elements.seasonModalNumber.value, 10);
        const displayName = elements.seasonModalName.value.trim() || null;
        elements.seasonModal.classList.remove('is-open');

        try {
            await apiRequest('/api/v1/drive/seasons', {
                method: 'POST',
                body: {
                    series_id: state.currentScopeId,
                    season_number: seasonNumber,
                    display_name: displayName,
                },
            });
            showToast(window.AVi18n.t('تمت إضافة الموسم بنجاح'), 'success');
            loadScope(state.currentScopeId, state.currentScopeType);
        } catch (err) {
            console.error(err);
        }
    }

    function openRenameModal(item) {
        closeAllContextMenus();
        state.contextTarget = item;
        if (elements.renameModalLocation) elements.renameModalLocation.textContent = getCurrentPathString();
        elements.renameModalInput.value = item.name;
        elements.renameModal.classList.add('is-open');
        setTimeout(() => {
            elements.renameModalInput.focus();
            elements.renameModalInput.select();
        }, 50);
    }

    async function handleConfirmRename() {
        if (!state.contextTarget) return;
        const newName = elements.renameModalInput.value.trim();
        if (!newName || newName === state.contextTarget.name) {
            elements.renameModal.classList.remove('is-open');
            return;
        }
        elements.renameModal.classList.remove('is-open');

        try {
            await apiRequest('/api/v1/drive/rename', {
                method: 'PATCH',
                body: {
                    id: state.contextTarget.id,
                    type: state.contextTarget.type,
                    name: newName,
                },
            });
            showToast(window.AVi18n.t('تمت إعادة التسمية بنجاح'), 'success');
            loadScope(state.currentScopeId, state.currentScopeType);
        } catch (err) {
            console.error(err);
        }
    }

    let shareHasPassword = false;
