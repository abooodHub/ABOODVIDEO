async function promptTrashConfirmation(items) {
        if (!items.length || state.trashBusy) return;
        state.pendingDeleteItems = items;
        renderSelectionPreview('deleteSelectionPreview', items.length > 1 ? items : []);
        elements.deleteModalWarningBox.classList.add('is-hidden');
        elements.deleteModalWarningList.innerHTML = '';

        if (items.length === 1) {
            const item = items[0];
            elements.deleteModalTitle.textContent = window.AVi18n.t('نقل إلى سلة المحذوفات');
            elements.deleteModalDesc.textContent = window.AVi18n.tpl`هل أنت متأكد من رغبتك في نقل ${item.name} إلى سلة المحذوفات؟`;

            // If folder or series, check for descendants
            if (['folder', 'series'].includes(item.type)) {
                try {
                    const res = await apiRequest(`/api/v1/drive/descendant-summary/${item.type}/${item.id}`);
                    const summary = res.summary;
                    if (summary && (summary.series_count > 0 || summary.seasons_count > 0 || summary.videos_count > 0)) {
                        elements.deleteModalWarningBox.classList.remove('is-hidden');
                        if (summary.series_count > 0) {
                            const li = document.createElement('li');
                            li.textContent = window.AVi18n.tpl`• ${summary.series_count} مسلسلات`;
                            elements.deleteModalWarningList.appendChild(li);
                        }
                        if (summary.seasons_count > 0) {
                            const li = document.createElement('li');
                            li.textContent = window.AVi18n.tpl`• ${summary.seasons_count} مواسم`;
                            elements.deleteModalWarningList.appendChild(li);
                        }
                        if (summary.videos_count > 0) {
                            const li = document.createElement('li');
                            li.textContent = window.AVi18n.tpl`• ${summary.videos_count} فيديوهات وحلقات`;
                            elements.deleteModalWarningList.appendChild(li);
                        }
                        if (summary.folders_count > 0) {
                            const li = document.createElement('li');
                            li.textContent = window.AVi18n.tpl`• ${summary.folders_count} مجلدات فرعية`;
                            elements.deleteModalWarningList.appendChild(li);
                        }
                    }
                } catch (e) {
                    console.error('Failed to get descendant summary', e);
                }
            }
        } else {
            elements.deleteModalTitle.textContent = window.AVi18n.t('نقل العناصر المحددة إلى سلة المحذوفات');
            elements.deleteModalDesc.textContent = window.AVi18n.tpl`نقل ${items.length} عنصراً إلى سلة المحذوفات؟`;
        }

        elements.deleteModal.classList.add('is-open');
    }

    async function executeTrashPending() {
        if (!state.pendingDeleteItems.length || state.trashBusy) return;
        const requested = state.pendingDeleteItems.slice();
        const payloadItems = requested.map(it => ({ id: it.id, type: it.type }));
        state.trashBusy = true;
        elements.btnConfirmDelete.disabled = true;
        let posted = false;

        try {
            const res = await apiRequest('/api/v1/drive/trash', {
                method: 'POST',
                body: { items: payloadItems },
                silentError: true,
            });
            if (res.success !== true || !Number.isInteger(res.count) || res.count < 1) {
                throw new Error('Invalid Trash response');
            }
            posted = true;
            // The API count includes descendants. Re-read the authoritative visible roots
            // before claiming that the selected rows were actually removed.
            const data = await apiRequest(scopeUrl());
            if (!Array.isArray(data.items)) throw new Error('Invalid refreshed library response');
            const stillVisible = new Set(data.items.map(selectionKey));
            const failed = requested.filter(item => stillVisible.has(selectionKey(item)));
            state.selectedItems = new Map(failed.map(item => [selectionKey(item), item]));
            state.currentData = data;
            elements.deleteModal.classList.remove('is-open');
            state.pendingDeleteItems = [];
            renderExplorer(data);
            await loadTreeData();
            const moved = requested.length - failed.length;
            if (failed.length) {
                console.error('Trash did not remove all selected roots', { requested: payloadItems, failed: failed.map(item => ({ id: item.id, type: item.type })), response: res });
                showToast(window.AVi18n.tpl`تم نقل ${moved} عنصراً إلى السلة، وتعذر نقل ${failed.length} عناصر.`, 'error');
            } else {
                showToast(window.AVi18n.tpl`تم نقل ${moved} عنصراً إلى سلة المحذوفات`, 'success');
            }
        } catch (err) {
            console.error('Trash error:', err);
            if (posted) {
                elements.deleteModal.classList.remove('is-open');
                state.pendingDeleteItems = [];
                showToast(window.AVi18n.t('تم نقل العناصر إلى السلة، لكن تعذر تحديث عرض المكتبة. حدّث الصفحة.'), 'warning');
            } else {
                showToast(window.AVi18n.t('تعذر نقل العناصر إلى السلة. حدّث المكتبة قبل إعادة المحاولة.'), 'error');
            }
        } finally {
            state.trashBusy = false;
            elements.btnConfirmDelete.disabled = false;
        }
    }

    async function collectAllCurrentTrashItems() {
        // Read every server page before any mutation or delete confirmation.
        // Preserve current search/filter scope; refuse a changing page set.
        const url = new URL(scopeUrl(), window.location.origin);
        url.searchParams.set('page', '1');
        url.searchParams.set('limit', '100');
        const first = await apiRequest(url.pathname + url.search);
        const total = first.total_items ?? first.items.length;
        const items = new Map();
        const addPage = data => {
            if ((data.total_items ?? data.items.length) !== total) throw new Error(window.AVi18n.t('تغيّرت السلة أثناء القراءة؛ حدّث الصفحة وأعد المحاولة.'));
            for (const item of data.items) items.set(`${item.type}:${item.id}`, item);
        };
        addPage(first);
        for (let page = 2; page <= (first.pages || 1); page += 1) {
            url.searchParams.set('page', String(page));
            addPage(await apiRequest(url.pathname + url.search));
        }
        if (items.size !== total) throw new Error(window.AVi18n.t('تغيّرت السلة أثناء القراءة؛ حدّث الصفحة وأعد المحاولة.'));
        return Array.from(items.values());
    }

    async function restoreItems(items) {
        try {
            const res = await apiRequest('/api/v1/drive/restore', {
                method: 'POST',
                body: { items },
            });
            showToast(window.AVi18n.tpl`تمت استعادة ${res.count} عنصر إلى مكانه الأصلي بنجاح`, 'success');
            clearSelection();
            loadScope(state.currentScopeId, state.currentScopeType);
        } catch (err) {
            console.error('Restore error:', err);
        }
    }

    function promptPermanentDelete(items) {
        if (!items.length) return;
        state.pendingPermanentDeleteItems = items;
        document.getElementById('purge-feedback')?.remove();
        elements.permanentDeleteModalDesc.textContent = window.AVi18n.tpl`حذف ${items.length} عنصراً نهائياً؟ ستُحذف ملفات الفيديو والجودات المحلية ولا يمكن استعادتها. يمنع الحذف عند وجود مهام نشطة أو نسخ تخزين خارجية.`;
        elements.permanentDeleteConfirmation.value = '';
        elements.btnConfirmPermanentDelete.disabled = true;
        elements.permanentDeleteModal.classList.add('is-open');
    }

    async function executePermanentDeletePending() {
        if (!state.pendingPermanentDeleteItems.length || elements.permanentDeleteConfirmation.value.trim() !== (window.AVi18n.deleteWord || 'حذف')) return;
        const payloadItems = state.pendingPermanentDeleteItems.map(it => ({ id: it.id, type: it.type }));
        elements.btnConfirmPermanentDelete.disabled = true;

        try {
            const res = await apiRequest('/api/v1/drive/trash/delete-permanent', {
                silentError: true,
                method: 'POST',
                body: { items: payloadItems },
            });
            if (res.success !== true || !Number.isInteger(res.count) || res.count < 1) {
                throw new Error(window.AVi18n.t('لم يؤكد الخادم حذف أي عنصر'));
            }
            elements.permanentDeleteModal.classList.remove('is-open');
            state.pendingPermanentDeleteItems = [];
            showToast(window.AVi18n.tpl`تم الحذف النهائي لـ ${res.count} عنصر بنجاح`, 'success');
            clearSelection();
            await loadScope('trash', 'trash');
        } catch (err) {
            console.error('Permanent delete error:', err);
            document.getElementById('purge-feedback')?.remove();
            const feedback = document.createElement('p');
            feedback.id = 'purge-feedback';
            feedback.setAttribute('role', 'alert');
            feedback.className = 'modal-desc';
            feedback.textContent = /active transcode jobs/i.test(err.message)
                ? (document.documentElement.lang === 'en'
                    ? 'A conversion is queued or running. Wait for it to finish or cancel it in Processing, then retry.'
                    : 'توجد مهمة تحويل في الانتظار أو قيد التنفيذ. انتظر اكتمالها أو ألغها من مركز المعالجة، ثم أعد المحاولة.')
                : window.AVi18n.t(err.message) || window.AVi18n.t('تعذر الحذف النهائي؛ بقيت العناصر في السلة.');
            elements.permanentDeleteModalDesc.after(feedback);
        } finally {
            elements.btnConfirmPermanentDelete.disabled = elements.permanentDeleteConfirmation.value.trim() !== (window.AVi18n.deleteWord || 'حذف');
        }
    }

    // =========================================================================
    // DRAG AND DROP / MOVE
    // =========================================================================
