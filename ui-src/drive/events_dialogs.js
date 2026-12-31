if (elements.tabBtnDrawerInfo) elements.tabBtnDrawerInfo.addEventListener('click', () => switchDrawerTab('info'));
        if (elements.tabBtnDrawerPlayback) elements.tabBtnDrawerPlayback.addEventListener('click', () => switchDrawerTab('playback'));
        if (elements.tabBtnDrawerSubs) elements.tabBtnDrawerSubs.addEventListener('click', () => switchDrawerTab('subs'));
        if (elements.tabBtnDrawerShare) elements.tabBtnDrawerShare.addEventListener('click', () => switchDrawerTab('share'));
        if (elements.tabBtnDrawerDownload) elements.tabBtnDrawerDownload.addEventListener('click', () => switchDrawerTab('download'));

        if (elements.btnDrawerCreateShare) {
            elements.btnDrawerCreateShare.addEventListener('click', () => {
                if (state.contextTarget) openShareModal(state.contextTarget);
            });
        }
        if (elements.btnDrawerCopyShareUrl) {
            elements.btnDrawerCopyShareUrl.addEventListener('click', async () => {
                if (elements.drawerShareUrlInput && elements.drawerShareUrlInput.value) {
                    try {
                        await navigator.clipboard.writeText(elements.drawerShareUrlInput.value);
                        showToast(window.AVi18n.t('تم نسخ رابط المشاركة بنجاح'), 'success');
                    } catch (e) {
                        showToast(elements.drawerShareUrlInput.value, 'info');
                    }
                }
            });
        }

        if (elements.drawerPolicySelect) {
            elements.drawerPolicySelect.addEventListener('change', async (e) => {
                if (!state.contextTarget) return;
                const policy = e.target.value;
                try {
                    await apiRequest('/api/v1/drive/download-policy', {
                        method: 'PATCH',
                        body: {
                            id: state.contextTarget.id,
                            type: state.contextTarget.type,
                            policy: policy,
                        },
                    });
                    state.contextTarget.allow_download_policy = policy;
                    const eff = (policy === 'DENY') ? window.AVi18n.t('معطل') : window.AVi18n.t('مسموح');
                    if (elements.drawerEffectiveBadge) elements.drawerEffectiveBadge.textContent = eff;
                    if (elements.drawerDownloadPolicyText) {
                        elements.drawerDownloadPolicyText.textContent = policy === 'ALLOW' ? window.AVi18n.t('سماح بالتنزيل دائماً') : policy === 'DENY' ? window.AVi18n.t('تعطيل التنزيل') : window.AVi18n.t('موروثة من الأصل');
                    }
                    showToast(window.AVi18n.t('تم تحديث سياسة التنزيل بنجاح'), 'success');
                    loadScope(state.currentScopeId, state.currentScopeType);
                } catch (err) {
                    console.error(err);
                }
            });
        }

        // Modal Cancel / Close Buttons
        if (elements.btnCancelCreateFolder) elements.btnCancelCreateFolder.addEventListener('click', () => elements.folderModal.classList.remove('is-open'));
        if (elements.btnCloseFolderModalX) elements.btnCloseFolderModalX.addEventListener('click', () => elements.folderModal.classList.remove('is-open'));
        if (elements.btnConfirmCreateFolder) elements.btnConfirmCreateFolder.addEventListener('click', handleConfirmCreateFolder);

        if (elements.btnCancelCreateSeries) elements.btnCancelCreateSeries.addEventListener('click', () => elements.seriesModal.classList.remove('is-open'));
        if (elements.btnCloseSeriesModalX) elements.btnCloseSeriesModalX.addEventListener('click', () => elements.seriesModal.classList.remove('is-open'));
        if (elements.btnConfirmCreateSeries) elements.btnConfirmCreateSeries.addEventListener('click', handleConfirmCreateSeries);

        if (elements.btnCancelCreateSeason) elements.btnCancelCreateSeason.addEventListener('click', () => elements.seasonModal.classList.remove('is-open'));
        if (elements.btnCloseSeasonModalX) elements.btnCloseSeasonModalX.addEventListener('click', () => elements.seasonModal.classList.remove('is-open'));
        if (elements.btnConfirmCreateSeason) elements.btnConfirmCreateSeason.addEventListener('click', handleConfirmCreateSeason);

        if (elements.btnCancelRename) elements.btnCancelRename.addEventListener('click', () => elements.renameModal.classList.remove('is-open'));
        if (elements.btnCloseRenameModalX) elements.btnCloseRenameModalX.addEventListener('click', () => elements.renameModal.classList.remove('is-open'));
        if (elements.btnConfirmRename) elements.btnConfirmRename.addEventListener('click', handleConfirmRename);

        if (elements.btnCancelShare) elements.btnCancelShare.addEventListener('click', () => elements.shareModal.classList.remove('is-open'));
        if (elements.btnCloseShareModalX) elements.btnCloseShareModalX.addEventListener('click', () => elements.shareModal.classList.remove('is-open'));
        if (elements.btnGenerateShare) elements.btnGenerateShare.addEventListener('click', handleGenerateShare);
        if (elements.sharePasswordToggle) elements.sharePasswordToggle.addEventListener('change', updateSharePasswordInput);
        if (elements.btnRevokeShare) elements.btnRevokeShare.addEventListener('click', handleRevokeShare);
        if (elements.btnCopyShareUrl) elements.btnCopyShareUrl.addEventListener('click', () => {
            navigator.clipboard.writeText(elements.shareUrlDisplay.value);
            showToast(window.AVi18n.t('تم نسخ رابط المشاركة إلى الحافظة'), 'success');
        });

        if (elements.btnCancelMove) elements.btnCancelMove.addEventListener('click', () => elements.moveModal.classList.remove('is-open'));
        if (elements.btnCloseMoveModalX) elements.btnCloseMoveModalX.addEventListener('click', () => elements.moveModal.classList.remove('is-open'));
        if (elements.btnConfirmMove) elements.btnConfirmMove.addEventListener('click', handleConfirmMovePicker);

        if (elements.btnCancelDelete) elements.btnCancelDelete.addEventListener('click', () => elements.deleteModal.classList.remove('is-open'));
        if (elements.btnCloseDeleteModalX) elements.btnCloseDeleteModalX.addEventListener('click', () => elements.deleteModal.classList.remove('is-open'));
        if (elements.btnConfirmDelete) elements.btnConfirmDelete.addEventListener('click', executeTrashPending);

        if (elements.btnCancelPermanentDelete) elements.btnCancelPermanentDelete.addEventListener('click', () => elements.permanentDeleteModal.classList.remove('is-open'));
        if (elements.btnClosePermDeleteModalX) elements.btnClosePermDeleteModalX.addEventListener('click', () => elements.permanentDeleteModal.classList.remove('is-open'));
        if (elements.permanentDeleteConfirmation) elements.permanentDeleteConfirmation.addEventListener('input', () => {
            elements.btnConfirmPermanentDelete.disabled = elements.permanentDeleteConfirmation.value.trim() !== (window.AVi18n.deleteWord || 'حذف');
        });
        if (elements.btnConfirmPermanentDelete) elements.btnConfirmPermanentDelete.addEventListener('click', executePermanentDeletePending);

        // Mobile Toggle
        if (elements.mobileToggle) elements.mobileToggle.addEventListener('click', () => {
            document.body.classList.toggle('sidebar-open');
        });
        const sidebarBackdrop = document.querySelector('.sidebar-backdrop');
        if (sidebarBackdrop) sidebarBackdrop.addEventListener('click', () => {
            document.body.classList.remove('sidebar-open');
        });
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') document.body.classList.remove('sidebar-open');
        });
