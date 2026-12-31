function handleDragStart(e, item) {
        let dragList = [item];
        if (state.selectedItems.has(selectionKey(item))) {
            dragList = Array.from(state.selectedItems.values());
        }
        e.dataTransfer.setData('application/json', JSON.stringify(dragList));
        e.dataTransfer.effectAllowed = 'move';
    }

    function handleDragOver(e) {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        const row = e.currentTarget;
        row.classList.add('drag-over');
    }

    function handleDragLeave(e) {
        const row = e.currentTarget;
        row.classList.remove('drag-over');
    }

    async function handleDrop(e, targetItem) {
        e.preventDefault();
        const row = e.currentTarget;
        row.classList.remove('drag-over');

        try {
            const rawData = e.dataTransfer.getData('application/json');
            if (!rawData) return;
            const items = JSON.parse(rawData);
            await moveItems(items, targetItem.id, targetItem.type);
        } catch (err) {
            console.error('Drop error:', err);
        }
    }

    async function moveItems(items, targetId, targetType) {
        const movePayload = {
            items: items.map(x => ({ id: x.id, type: x.type })),
            target_id: targetId === 'root' ? null : targetId,
            target_type: targetType || 'folder',
        };

        try {
            const res = await apiRequest('/api/v1/drive/move', {
                method: 'POST',
                body: movePayload,
            });

            state.undoAction = {
                previousStates: res.previous_states,
                targetId: targetId,
            };

            showToast(window.AVi18n.tpl`تم نقل ${res.moved_count} عنصر بنجاح`, 'success', {
                actionText: window.AVi18n.t('تراجع'),
                onAction: executeUndoMove,
            });

            clearSelection();
            loadScope(state.currentScopeId, state.currentScopeType);
        } catch (err) {
            console.error('Move error:', err);
        }
    }

    async function executeUndoMove() {
        if (!state.undoAction || !state.undoAction.previousStates) return;
        const prevStates = state.undoAction.previousStates;
        state.undoAction = null;

        for (const item of prevStates) {
            try {
                await apiRequest('/api/v1/drive/move', {
                    method: 'POST',
                    body: {
                        items: [{ id: item.id, type: item.type }],
                        target_id: item.previous_parent_id,
                        target_type: item.previous_target_type || 'folder',
                    },
                });
            } catch (e) {
                console.error('Undo item failure:', e);
            }
        }

        showToast(window.AVi18n.t('تم التراجع عن النقل بنجاح'), 'success');
        loadScope(state.currentScopeId, state.currentScopeType);
    }

    // =========================================================================
    // DETAILS DRAWER
    // =========================================================================
