function updateSharePasswordInput() {
        if (elements.sharePasswordInput && elements.sharePasswordToggle) {
            elements.sharePasswordInput.disabled = !elements.sharePasswordToggle.checked;
            elements.sharePasswordInput.placeholder = shareHasPassword
                ? window.AVi18n.t('اتركها فارغة للإبقاء على كلمة المرور الحالية') : window.AVi18n.t('أدخل كلمة مرور للمشاركة');
        }
    }

    async function openShareModal(item) {
        closeContextMenu();
        state.contextTarget = item;
        elements.shareTargetTitle.textContent = item.name;
        elements.shareTargetTypeBadge.textContent = item.type_label || item.type;
        elements.shareAllowDownloadToggle.checked = false;
        shareHasPassword = false;
        if (elements.sharePasswordToggle) elements.sharePasswordToggle.checked = false;
        if (elements.sharePasswordInput) elements.sharePasswordInput.value = '';
        elements.shareLinkResultBox.classList.add('is-hidden');

        try {
            const existing = await apiRequest(`/api/v1/drive/shares/target/${item.type}/${item.id}`);
            if (existing && existing.exists) {
                elements.shareUrlDisplay.value = `${window.location.origin}${existing.share_url}`;
                elements.shareAllowDownloadToggle.checked = existing.allow_download;
                shareHasPassword = Boolean(existing.password_required);
                if (elements.sharePasswordToggle) elements.sharePasswordToggle.checked = shareHasPassword;
                elements.shareLinkResultBox.classList.remove('is-hidden');
                elements.btnOpenSharePreview.href = existing.share_url;
            }
        } catch (e) {
            console.error('Error fetching share info:', e);
        }

        updateSharePasswordInput();
        elements.shareModal.classList.add('is-open');
    }

    async function handleGenerateShare() {
        if (!state.contextTarget) return;
        const allowDownload = elements.shareAllowDownloadToggle.checked;
        const payload = {
            target_type: state.contextTarget.type,
            target_id: state.contextTarget.id,
            allow_download: allowDownload,
        };
        if (elements.sharePasswordToggle?.checked) {
            const password = elements.sharePasswordInput?.value || '';
            if (password) payload.password = password;
            else if (!shareHasPassword) {
                showToast(window.AVi18n.t('أدخل كلمة مرور للمشاركة'), 'error');
                elements.sharePasswordInput?.focus();
                return;
            }
        } else {
            payload.password = null;
        }

        try {
            const res = await apiRequest('/api/v1/drive/shares', {
                method: 'POST',
                body: payload,
            });
            elements.shareUrlDisplay.value = `${window.location.origin}${res.share_url}`;
            elements.shareLinkResultBox.classList.remove('is-hidden');
            elements.btnOpenSharePreview.href = res.share_url;
            shareHasPassword = Boolean(res.password_required);
            if (elements.sharePasswordInput) elements.sharePasswordInput.value = '';
            updateSharePasswordInput();
            showToast(window.AVi18n.t('تم إنشاء الرابط بنجاح'), 'success');
        } catch (err) {
            console.error(err);
        }
    }

    async function handleRevokeShare() {
        const url = elements.shareUrlDisplay.value;
        const token = url.split('/').pop();
        if (!token) return;

        try {
            await apiRequest(`/api/v1/drive/shares/${token}`, { method: 'DELETE' });
            elements.shareLinkResultBox.classList.add('is-hidden');
            elements.shareUrlDisplay.value = '';
            showToast(window.AVi18n.t('تم تعطيل الرابط بنجاح'), 'success');
        } catch (err) {
            console.error(err);
        }
    }

    function openMoveDestinationPicker(items) {
        state.pendingDeleteItems = items;
        elements.moveDestinationSelect.innerHTML = '';

        const rootOpt = document.createElement('option');
        rootOpt.value = 'root';
        rootOpt.textContent = window.AVi18n.t('مكتبة المحتوى (المستوى الرئيسي)');
        rootOpt.dataset.path = rootOpt.textContent;
        elements.moveDestinationSelect.appendChild(rootOpt);

        if (state.treeData && state.treeData.tree) {
            const populateOptions = (nodes, indent = '', parents = []) => {
                nodes.forEach(node => {
                    const opt = document.createElement('option');
                    opt.value = node.id;
                    opt.dataset.type = node.type;
                    const prefix = node.type === 'series' ? '' : node.type === 'season' ? '' : '';
                    opt.textContent = `${indent}${prefix}${node.name}`;
                    opt.dataset.path = [...parents, node.name].join(' / ');
                    elements.moveDestinationSelect.appendChild(opt);
                    if (node.children && node.children.length > 0) {
                        populateOptions(node.children, indent + '    ', [...parents, node.name]);
                    }
                });
            };
            populateOptions(state.treeData.tree);
        }

        renderSelectionPreview('moveSelectionPreview', items);
        const updatePreview = () => {
            const option = elements.moveDestinationSelect.selectedOptions[0];
            const preview = document.getElementById('moveDestinationPreview');
            if (preview && option) preview.textContent = window.AVi18n.tpl`الوجهة: ${option.dataset.path || option.textContent.trim()}`;
        };
        elements.moveDestinationSelect.onchange = updatePreview;
        updatePreview();
        elements.moveModal.classList.add('is-open');
    }

    async function handleConfirmMovePicker() {
        const selectedOpt = elements.moveDestinationSelect.selectedOptions[0];
        if (!selectedOpt) return;
        const targetId = selectedOpt.value;
        const targetType = selectedOpt.dataset.type || 'folder';
        elements.moveModal.classList.remove('is-open');

        const items = state.pendingDeleteItems;
        await moveItems(items, targetId, targetType);
    }

    // =========================================================================
    // AUTHORITATIVE SCOPE / FILTER CHANGER
    // =========================================================================
