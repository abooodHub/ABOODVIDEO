function initContentHub() {
        const tabBtns = document.querySelectorAll('.hub-tab-btn');
        const panes = {
            videos: document.getElementById('pane-videos'),
            series: document.getElementById('pane-series'),
            drive: document.getElementById('pane-drive'),
            trash: document.getElementById('pane-trash'),
        };

        function switchHubTab(tabName, updateHash = true) {
            if (!panes[tabName]) tabName = 'videos';

            tabBtns.forEach(btn => {
                const isMatch = btn.getAttribute('data-hub-tab') === tabName;
                btn.classList.toggle('is-active', isMatch);
                btn.setAttribute('aria-selected', isMatch ? 'true' : 'false');
            });

            Object.keys(panes).forEach(k => {
                if (panes[k]) panes[k].classList.toggle('hidden', k !== tabName);
            });

            if (updateHash) {
                history.replaceState(null, '', `#${tabName}`);
            }

            if (tabName === 'series') {
                loadSeriesHubData();
            } else if (tabName === 'drive') {
                loadFoldersHubData();
            } else if (tabName === 'trash') {
                loadTrashHubData();
            }
        }

        tabBtns.forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.preventDefault();
                const tabName = btn.getAttribute('data-hub-tab');
                switchHubTab(tabName);
            });
        });

        // Initialize from URL hash
        const initialHash = window.location.hash.replace('#', '');
        if (['videos', 'series', 'drive', 'trash'].includes(initialHash)) {
            switchHubTab(initialHash, false);
        }

        window.addEventListener('hashchange', () => {
            const hash = window.location.hash.replace('#', '');
            if (['videos', 'series', 'drive', 'trash'].includes(hash)) {
                switchHubTab(hash, false);
            }
        });

        // Prefetch counts in background
        fetch('/api/v1/admin/videos/series', { credentials: 'include' })
            .then(r => r.json())
            .then(data => {
                if (Array.isArray(data)) {
                    allSeriesData = data;
                    const b = document.getElementById('hubSeriesCount');
                    if (b) b.textContent = String(data.length);
                }
            }).catch(() => {});

        fetch('/api/v1/drive/scope?content_filter=trash', { credentials: 'include', cache: 'no-store' })
            .then(r => r.json())
            .then(data => {
                const trashItems = Array.isArray(data?.trash_items) ? data.trash_items : data?.items;
                const count = Array.isArray(trashItems) ? trashItems.length : 0;
                const b = document.getElementById('hubTrashCount');
                if (b && count > 0) {
                    b.textContent = String(count);
                    b.classList.remove('hidden');
                }
            }).catch(() => {});

        // Series search
        document.getElementById('series-search-input')?.addEventListener('input', (e) => {
            const q = e.target.value.trim().toLowerCase();
            if (!q) {
                renderSeriesCards(allSeriesData);
                return;
            }
            const filtered = allSeriesData.filter(s => s.name.toLowerCase().includes(q));
            renderSeriesCards(filtered);
        });
    }
