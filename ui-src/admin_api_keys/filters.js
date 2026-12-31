if (statusSelect) {
        statusSelect.addEventListener('change', () => {
            statusFilter = statusSelect.value;
            currentPage = 1;
            fetchKeys();
        });
    }

    if (toggleTestKeys) {
        toggleTestKeys.addEventListener('change', () => {
            showTestKeys = toggleTestKeys.checked;
            currentPage = 1;
            fetchKeys();
        });
    }

    // --- Pagination Event Listeners ---
    if (btnPrev) {
        btnPrev.addEventListener('click', () => {
            if (currentPage > 1) {
                currentPage--;
                fetchKeys();
            }
        });
    }

    if (btnNext) {
        btnNext.addEventListener('click', () => {
            if (currentPage < totalPages) {
                currentPage++;
                fetchKeys();
            }
        });
    }

    const createModal = document.getElementById('createApiKeyModal');
    const createButton = document.getElementById('btnCreateApiKey');
    if (createButton && createModal) createButton.addEventListener('click', () => { createModal.classList.add('is-open'); createModal.setAttribute('aria-hidden','false'); document.getElementById('key-name')?.focus(); });
    document.querySelectorAll('[data-modal-close]').forEach(button => button.addEventListener('click', () => {
        const modal = document.getElementById(button.dataset.modalClose);
        if (!modal) return;
        modal.classList.remove('is-open'); modal.setAttribute('aria-hidden','true');
        if (modal.id === 'key-result') { const secret = document.getElementById('key-raw'); if (secret) secret.value = ''; modal.classList.add('hidden'); }
        if (modal.id === 'keys-delete-confirm') pendingDelete = null;
    }));
    document.querySelectorAll('.modal-overlay[role="dialog"]').forEach(modal => modal.addEventListener('click', e => { if (e.target === modal) { modal.classList.remove('is-open'); modal.setAttribute('aria-hidden','true'); if (modal.id === 'key-result') { const secret = document.getElementById('key-raw'); if (secret) secret.value = ''; modal.classList.add('hidden'); } } }));
    document.getElementById('key-result')?.classList.add('hidden');

    // --- Studio Preset Handler ---
    const btnPresetStudio = document.getElementById('btn-preset-studio');
    document.querySelectorAll('.key-scope').forEach(cb => cb.addEventListener('change', () => {
        if (!cb.checked) return;
        const privateScopes = ['backups:read', 'media-backup:read', 'catalog:link'];
        document.querySelectorAll('.key-scope').forEach(other => {
            if (other !== cb && (privateScopes.includes(cb.value) || privateScopes.includes(other.value))) other.checked = false;
        });
    }));
    if (btnPresetStudio) {
        btnPresetStudio.addEventListener('click', () => {
            const studioScopes = new Set(['packages:create', 'packages:write', 'packages:publish']);
            document.querySelectorAll('.key-scope').forEach(cb => {
                cb.checked = studioScopes.has(cb.value);
            });
        });
        if (btnPresetStudio.checked) btnPresetStudio.click();
    }

    // --- Create Key Handler ---
