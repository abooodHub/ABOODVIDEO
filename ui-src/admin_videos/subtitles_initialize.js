initFromUrl();
    loadFoldersTree();

    document.addEventListener('click', async (event) => {
        const menuEl = event.target.closest('#actions-menu');
        if (!menuEl && !event.target.closest('[data-action="open-menu"]')) closeActionsMenu();

        const button = event.target.closest('[data-action]');
        if (!button) return;
        const id = button.dataset.id;
        const video = currentVideos.find(item => String(item.id) === id);
        const action = button.dataset.action;

        if (action === 'open-menu' && video) {
            openActionsMenu(video, button);
            return;
        }
        closeActionsMenu();
        if (action === 'open-subtitles') openSubtitlesModal(id, video ? video.title : '');
        if (action === 'transcode') triggerTranscode(id);
        if (action === 'edit-video') openEditModal(id);
        if (action === 'delete-video') deleteVideo(id);
        if (action === 'details-video' && video) openDetailsModal(video);
        if (action === 'open-embed' && video) openEmbedModal(video);
        if (action === 'processing-video') window.location.href = '/admin/processing';
        if (action === 'copy-video-link' && video) {
            const link = video.share_id && !video.share_revoked ? `${window.location.origin}/watch/${video.share_id}` : `${window.location.origin}/admin/videos/${video.id}/watch`;
            try { await navigator.clipboard.writeText(link); showLibraryMessage(window.AVi18n.t('تم نسخ رابط المشاهدة.')); }
            catch (_) { showLibraryMessage(window.AVi18n.t('تعذر نسخ الرابط من المتصفح.'), true); }
        }
        if (action === 'set-default-subtitle') setDefaultSubtitle(id);
        if (action === 'rename-subtitle') renameSubtitle(id);
        if (action === 'delete-subtitle') deleteSubtitle(id);
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') closeActionsMenu();
    });

    document.addEventListener('change', event => {
        if (!event.target.matches('.video-select')) return;
        if (event.target.checked) selectedVideoIds.add(event.target.dataset.id);
        else selectedVideoIds.delete(event.target.dataset.id);
        updateBulkBar();
    });

    document.getElementById('select-page-videos').addEventListener('change', event => {
        const header = document.getElementById('select-all-videos');
        header.checked = event.target.checked;
        header.dispatchEvent(new Event('change'));
    });
    document.getElementById('select-all-videos').addEventListener('change', event => {
        currentVideos.forEach(video => event.target.checked ? selectedVideoIds.add(video.id) : selectedVideoIds.delete(video.id));
        updateBulkBar();
    });

    document.getElementById('bulk-apply').addEventListener('click', applyBulkAction);
    document.getElementById('bulk-action').addEventListener('change', event => {
        const action = event.target.value;
        document.getElementById('bulk-value').classList.toggle('hidden', !['category', 'series'].includes(action));
        document.getElementById('bulk-season').classList.toggle('hidden', action !== 'series');
        document.getElementById('bulk-visibility').classList.toggle('hidden', action !== 'visibility');
    });

    document.getElementById('close-details').addEventListener('click', () => document.getElementById('details-modal').classList.remove('is-open'));

    for (const [id, view] of [['view-table', 'table'], ['view-cards', 'cards']]) {
        document.getElementById(id).addEventListener('click', () => {
            libraryView = view;
            localStorage.setItem('aboodvideo-library-view', view);
            renderTable(currentVideos);
        });
    }

    document.getElementById('prev-page').addEventListener('click', () => { if (libraryPage > 1) { libraryPage--; loadVideos(); } });
    document.getElementById('next-page').addEventListener('click', () => { if (libraryPage * PAGE_SIZE < libraryTotal) { libraryPage++; loadVideos(); } });

    const cancelEditButton = document.getElementById('btn-cancel-edit');
    const closeSubtitlesButton = document.getElementById('btn-close-subtitles');
    if (cancelEditButton) cancelEditButton.addEventListener('click', closeEditModal);
    document.getElementById('btn-cancel-delete').addEventListener('click', closeDeleteModal);
    document.getElementById('btn-confirm-delete').addEventListener('click', confirmDeleteVideo);
    if (closeSubtitlesButton) closeSubtitlesButton.addEventListener('click', closeSubtitlesModal);

    const foldersBtn = document.getElementById('btn-toggle-folders');
    if (foldersBtn) {
        foldersBtn.addEventListener('click', () => {
            const open = document.body.classList.toggle('folders-open');
            foldersBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
    }
    const closeFolders = document.getElementById('btn-close-folders');
    if (closeFolders) {
        closeFolders.addEventListener('click', () => {
            document.body.classList.remove('folders-open');
            const btn = document.getElementById('btn-toggle-folders');
            if (btn) btn.setAttribute('aria-expanded', 'false');
        });
    }
    const treeSearch = document.getElementById('tree-search');
    if (treeSearch) {
        treeSearch.addEventListener('input', () => {
            const q = treeSearch.value.trim();
            document.querySelectorAll('#folders-tree .tree-item').forEach(item => {
                item.style.display = !q || item.textContent.includes(q) ? '' : 'none';
            });
        });
    }

    const searchInput = document.getElementById('search-input');
    if (searchInput) {
        let searchTimer;
        searchInput.addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { libraryPage = 1; loadVideos(); }, 250); });
    }
    // Quick Status Pills & Advanced Drawer Logic
    const quickPills = document.querySelectorAll('.quick-pill');
    const statusSelect = document.getElementById('status-filter');
    const advancedDrawer = document.getElementById('advanced-filters-drawer');
    const advancedToggle = document.getElementById('btn-toggle-advanced');
    const activeBadge = document.getElementById('activeFiltersBadge');
    const clearFiltersBtn = document.getElementById('btn-clear-filters');
