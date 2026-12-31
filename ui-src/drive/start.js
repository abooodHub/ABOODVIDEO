function init() {
        if (new URLSearchParams(window.location.search).get('embed') === '1') {
            document.documentElement.classList.add('is-embedded');
            document.body.classList.add('is-embedded');
        }
        initEventListeners();
        let savedView;
        try { savedView = localStorage.getItem(libraryViewKey); } catch { /* Use the grid. */ }
        setViewMode(savedView === 'list' ? 'list' : 'grid', false);
        document.getElementById('btnDrawerCopyEmbedUrl')?.addEventListener('click', () => copyEmbed('url'));
        document.getElementById('btnDrawerCopyEmbedCode')?.addEventListener('click', () => copyEmbed('code'));
        const query = new URLSearchParams(window.location.search);
        const requestedFilter = query.get('filter');
        state.searchQuery = (query.get('q') || '').trim();
        if (elements.searchInput) elements.searchInput.value = state.searchQuery;
        const supportedFilters = new Set(['content', 'uncategorized', 'test', 'all', 'trash']);
        setFilterScope(supportedFilters.has(requestedFilter) ? requestedFilter : 'content');
    }

    window.__abood_drive_state = state;
    document.addEventListener('abv-quality-selection-changed', () => {
        loadScope(state.currentScopeId, state.currentScopeType);
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
