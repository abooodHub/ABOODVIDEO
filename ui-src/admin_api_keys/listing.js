async function fetchKeys() {
        try {
            const params = new URLSearchParams({
                page: String(currentPage),
                limit: String(pageSize),
                include_test: String(showTestKeys)
            });
            if (searchTerm) params.set('q', searchTerm);
            if (statusFilter) params.set('status', statusFilter);

            const res = await fetch(`/api/v1/admin/keys?${params.toString()}`, {
                credentials: 'include',
                cache: 'no-store'
            });

            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            const keys = data.keys || [];
            const total = data.total || 0;
            totalPages = Math.max(1, data.total_pages || Math.ceil(total / pageSize) || 1);

            if (totalCountEl) totalCountEl.textContent = window.AVi18n.tpl`إجمالي المفاتيح: ${total}`;
            if (pageInfoEl) pageInfoEl.textContent = window.AVi18n.tpl`صفحة ${currentPage} من ${totalPages}`;
            if (btnPrev) btnPrev.disabled = currentPage <= 1;
            if (btnNext) btnNext.disabled = currentPage >= totalPages;

            if (!keys.length) {
                tbody.innerHTML = window.AVi18n.t('<tr><td colspan="8" class="table-empty-cell">لا توجد مفاتيح تطابق المعايير المحددة.</td></tr>');
                updateBulkToolbar();
                return;
            }

            tbody.replaceChildren(...keys.map(k => {
                const tr = document.createElement('tr');
                const isExpired = k.expires_at && new Date(k.expires_at) < new Date();
                const active = k.is_active && !isExpired;

                const statusBadge = active
                    ? el('span', window.AVi18n.t('نشط'), ['badge', 'badge-quality'])
                    : el('span', isExpired ? window.AVi18n.t('منتهي الصلاحية') : window.AVi18n.t('ملغى'), ['badge', 'badge-muted']);

                const actionsTd = el('td', '');
                if (k.is_active && !isExpired) {
                    const revokeBtn = el('button', window.AVi18n.t('إلغاء المفتاح'), ['btn', 'btn-sm', 'btn-danger']);
                    revokeBtn.type = 'button';
                    revokeBtn.addEventListener('click', () => {
                        pendingRevoke = k.id;
                        const modal = document.getElementById('keys-confirm');
                        if (modal) modal.classList.add('is-open');
                    });
                    actionsTd.appendChild(revokeBtn);
                } else if (!k.is_active) {
                    const deleteBtn = el('button', window.AVi18n.t('حذف'), ['btn', 'btn-sm', 'btn-danger']);
                    deleteBtn.type = 'button';
                    deleteBtn.addEventListener('click', () => {
                        pendingDelete = { id: k.id, name: k.name || window.AVi18n.t('بدون اسم'), prefix: k.prefix || '' };
                        document.getElementById('deleteKeyName').textContent = pendingDelete.name;
                        document.getElementById('deleteKeyPrefix').textContent = `${pendingDelete.prefix}…`;
                        document.getElementById('deleteKeyStatus').textContent = window.AVi18n.t('ملغى');
                        document.getElementById('deleteKeyQuestion').textContent = window.AVi18n.t('هل تريد حذف هذا المفتاح من لوحة الإدارة؟');
                        setModalOpen('keys-delete-confirm', true);
                    });
                    actionsTd.appendChild(deleteBtn);
                } else {
                    actionsTd.textContent = '—';
                }

                const prefixTd = el('td', '');
                prefixTd.appendChild(el('span', (k.prefix || '') + '…', ['key-prefix']));

                const statusTd = el('td', '');
                statusTd.appendChild(statusBadge);

                const selectTd = el('td', '');
                const selectBox = document.createElement('input');
                selectBox.type = 'checkbox';
                selectBox.className = 'key-select-checkbox';
                selectBox.setAttribute('aria-label', window.AVi18n.tpl`تحديد المفتاح ${k.name || ''}`);
                selectBox.disabled = Boolean(k.is_active);
                selectBox.checked = selectedKeys.has(k.id);
                selectBox.addEventListener('change', () => {
                    if (selectBox.checked && !k.is_active) selectedKeys.set(k.id, { id: k.id, name: k.name || window.AVi18n.t('بدون اسم'), prefix: k.prefix || '' });
                    else selectedKeys.delete(k.id);
                    updateBulkToolbar();
                });
                selectTd.appendChild(selectBox);
                tr.append(
                    selectTd,
                    el('td', k.name || window.AVi18n.t('بدون اسم')),
                    prefixTd,
                    el('td', (k.scopes || []).join(', ') || '—'),
                    statusTd,
                    el('td', fmtDate(k.created_at)),
                    el('td', k.last_used_at ? fmtDate(k.last_used_at) : window.AVi18n.t('لم يُستخدم')),
                    actionsTd
                );
                return tr;
            }));
            updateBulkToolbar();
        } catch (err) {
            console.warn('Failed to load API keys', err?.message || 'request failed');
            tbody.innerHTML = window.AVi18n.t('<tr><td colspan="8" class="table-empty-cell">تعذر تحميل قائمة المفاتيح.</td></tr>');
        }
    }

    // --- Toolbar Event Listeners ---
    if (searchInput) {
        searchInput.addEventListener('input', () => {
            clearTimeout(searchDebounceTimer);
            searchDebounceTimer = setTimeout(() => {
                searchTerm = searchInput.value.trim();
                currentPage = 1;
                fetchKeys();
            }, 300);
        });
    }
