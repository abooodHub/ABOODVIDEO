document.getElementById('keys-delete-no')?.addEventListener('click', () => { pendingDelete = null; setModalOpen('keys-delete-confirm', false); });
    document.getElementById('keys-delete-yes')?.addEventListener('click', async () => {
        if (!pendingDelete) return;
        const item = pendingDelete;
        const button = document.getElementById('keys-delete-yes');
        button.disabled = true;
        try {
            const res = await fetch(`/api/v1/admin/keys/${encodeURIComponent(item.id)}`, {
                method: 'DELETE', credentials: 'include', headers: { 'X-CSRF-Token': getCsrf() }
            });
            if (!res.ok) {
                if (res.status === 409) message(window.AVi18n.t('يجب إلغاء المفتاح أولاً قبل حذفه.'), true);
                else message(window.AVi18n.t('تعذر حذف المفتاح'), true);
                return;
            }
            selectedKeys.delete(item.id);
            pendingDelete = null;
            setModalOpen('keys-delete-confirm', false);
            message(window.AVi18n.t('تم حذف مفتاح API'));
            await fetchKeys();
        } catch (_) { message(window.AVi18n.t('تعذر حذف المفتاح'), true); }
        finally { button.disabled = false; }
    });

    document.getElementById('keys-bulk-delete')?.addEventListener('click', () => {
        if (!selectedKeys.size) return;
        const n = selectedKeys.size;
        document.getElementById('bulkDeleteQuestion').textContent = window.AVi18n.tpl`حذف ${n} مفاتيح API الملغاة؟`;
        setModalOpen('keys-bulk-confirm', true);
    });
    document.getElementById('keys-bulk-no')?.addEventListener('click', () => setModalOpen('keys-bulk-confirm', false));
    document.getElementById('keys-bulk-yes')?.addEventListener('click', async () => {
        const ids = [...selectedKeys.keys()];
        if (!ids.length) return;
        const button = document.getElementById('keys-bulk-yes');
        button.disabled = true;
        try {
            const res = await fetch('/api/v1/admin/keys/bulk-delete', {
                method: 'POST', credentials: 'include',
                headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrf() },
                body: JSON.stringify({ key_ids: ids })
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                if (res.status === 409) message(window.AVi18n.t('يجب إلغاء المفاتيح النشطة أولاً قبل حذفها.'), true);
                else message(window.AVi18n.t('تعذر حذف المفتاح'), true);
                return;
            }
            ids.forEach(id => selectedKeys.delete(id));
            setModalOpen('keys-bulk-confirm', false);
            message(window.AVi18n.tpl`تم حذف ${data.deleted_count || ids.length} مفاتيح API`);
            await fetchKeys();
        } catch (_) { message(window.AVi18n.t('تعذر حذف المفتاح'), true); }
        finally { button.disabled = false; }
    });

    // Initial Load
    fetchKeys();
