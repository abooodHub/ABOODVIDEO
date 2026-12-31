const updateBulkToolbar = () => {
        const toolbar = document.getElementById('keys-bulk-toolbar');
        const count = document.getElementById('keys-selected-count');
        const button = document.getElementById('keys-bulk-delete');
        const selectedCount = selectedKeys.size;
        if (toolbar) toolbar.hidden = selectedCount === 0;
        if (count) count.textContent = window.AVi18n.tpl`${selectedCount} مفتاح محدد`;
        if (button) button.disabled = selectedCount === 0;
    };

    const setModalOpen = (id, open) => {
        const modal = document.getElementById(id);
        if (!modal) return;
        modal.classList.toggle('is-open', open);
        modal.setAttribute('aria-hidden', String(!open));
    };
