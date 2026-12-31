function sortItems(items, key, asc) {
        return items.sort((a, b) => {
            // Folders and series always come first if not in trash
            if (state.contentFilter !== 'trash') {
                const isContainerA = ['folder', 'series', 'season'].includes(a.type);
                const isContainerB = ['folder', 'series', 'season'].includes(b.type);
                if (isContainerA && !isContainerB) return -1;
                if (!isContainerA && isContainerB) return 1;
            }

            let valA = a[key] ?? '';
            let valB = b[key] ?? '';

            if (key === 'size') {
                valA = a.size_bytes || 0;
                valB = b.size_bytes || 0;
            }

            if (typeof valA === 'string') {
                return asc ? valA.localeCompare(valB, 'ar') : valB.localeCompare(valA, 'ar');
            }
            return asc ? (valA > valB ? 1 : -1) : (valA < valB ? 1 : -1);
        });
    }

    // =========================================================================
    // SELECTION & MULTI-ACTION BAR
    // =========================================================================

    function toggleSelectItem(item, rowEl) {
        const key = selectionKey(item);
        if (state.selectedItems.has(key)) {
            state.selectedItems.delete(key);
            if (rowEl) {
                rowEl.classList.remove('is-selected');
                rowEl.querySelector('.drive-checkbox').checked = false;
            }
        } else {
            state.selectedItems.set(key, item);
            if (rowEl) {
                rowEl.classList.add('is-selected');
                rowEl.querySelector('.drive-checkbox').checked = true;
            }
        }
        updateMultiActionBar();
    }

    function selectSingleRow(item, rowEl) {
        state.selectedItems.clear();
        document.querySelectorAll('.drive-row.is-selected').forEach(r => {
            r.classList.remove('is-selected');
            const cb = r.querySelector('.drive-checkbox');
            if (cb) cb.checked = false;
        });
        const key = selectionKey(item);
        state.selectedItems.set(key, item);
        if (rowEl) {
            rowEl.classList.add('is-selected');
            const cb = rowEl.querySelector('.drive-checkbox');
            if (cb) cb.checked = true;
        }
        updateMultiActionBar();
    }

    function clearSelection() {
        state.selectedItems.clear();
        document.querySelectorAll('.drive-row.is-selected').forEach(r => r.classList.remove('is-selected'));
        document.querySelectorAll('.drive-row .drive-checkbox:checked').forEach(c => c.checked = false);
        updateMultiActionBar();
    }

    function syncSelectAllCheckboxes() {
        const total = state.visibleItems.length;
        const selected = state.visibleItems.filter(item => state.selectedItems.has(selectionKey(item))).length;
        for (const checkbox of [elements.selectAllCheckbox, elements.mobileSelectAllCheckbox]) {
            checkbox.checked = total > 0 && selected === total;
            checkbox.indeterminate = selected > 0 && selected < total;
            checkbox.disabled = total === 0;
        }
    }

    function selectAllVisible(checked) {
        for (const item of state.visibleItems) {
            if (checked) state.selectedItems.set(selectionKey(item), item);
            else state.selectedItems.delete(selectionKey(item));
        }
        elements.tableBody.querySelectorAll('.drive-row').forEach(row => {
            row.classList.toggle('is-selected', checked);
            row.querySelector('.drive-checkbox').checked = checked;
        });
        updateMultiActionBar();
    }

    function updateMultiActionBar() {
        const count = state.selectedItems.size;
        const isTrash = (state.contentFilter === 'trash');
        syncSelectAllCheckboxes();

        if (count > 0) {
            elements.selectedCountText.textContent = window.AVi18n.tpl`${count} عنصر محدد`;
            elements.multiActionBar.classList.add('is-visible');

            if (isTrash) {
                elements.btnMultiMove.classList.add('is-hidden');
                elements.btnMultiShare.classList.add('is-hidden');
                elements.btnMultiTrash.classList.add('is-hidden');
                document.getElementById('btnBulkQuality')?.classList.add('is-hidden');
                elements.btnMultiRestore.classList.remove('is-hidden');
                elements.btnMultiPermanentDelete.classList.remove('is-hidden');
            } else {
                elements.btnMultiMove.classList.remove('is-hidden');
                elements.btnMultiShare.classList.remove('is-hidden');
                elements.btnMultiTrash.classList.remove('is-hidden');
                document.getElementById('btnBulkQuality')?.classList.remove('is-hidden');
                elements.btnMultiRestore.classList.add('is-hidden');
                elements.btnMultiPermanentDelete.classList.add('is-hidden');
            }
        } else {
            elements.multiActionBar.classList.remove('is-visible');
        }
    }

    // =========================================================================
    // CONTEXT MENUS & CLIPBOARD (EMPTY-AREA, ITEM, MULTI-SELECT)
    // =========================================================================
