async function loadFoldersHubData() {
        const grid = document.getElementById('folders-grid');
        const loading = document.getElementById('folders-loading');
        const feedback = document.getElementById('folders-feedback');
        const countInd = document.getElementById('foldersCountIndicator');
        if (!grid || !loading) return;

        loading.classList.remove('hidden');
        grid.classList.add('hidden');

        try {
            const res = await fetch('/api/v1/drive/scope?content_filter=content', { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error();
            const data = await res.json();
            allFoldersData = Array.isArray(data.folders) ? data.folders : [];
            loading.classList.add('hidden');

            if (countInd) countInd.textContent = window.AVi18n.tpl`${allFoldersData.length} مجلد`;
            renderFoldersCards(allFoldersData);
        } catch (_) {
            loading.classList.add('hidden');
            if (feedback) {
                feedback.textContent = window.AVi18n.t('تعذر تحميل المجلدات — أعد المحاولة.');
                feedback.classList.remove('hidden');
            }
        }
    }

    function renderFoldersCards(foldersList) {
        const grid = document.getElementById('folders-grid');
        if (!grid) return;

        if (!Array.isArray(foldersList) || !foldersList.length) {
            grid.innerHTML = window.AVi18n.tpl`
                <div class="empty-state" style="grid-column: 1 / -1; padding: 48px 24px; text-align: center;">
                    <div class="empty-state-title" style="font-size: 1.15rem; font-weight: 700; margin-bottom: 8px;">لا توجد مجلدات بعد</div>
                    <p class="empty-state-desc" style="color: var(--text-muted); margin-bottom: 16px;">يمكنك إنشاء مجلدات جديدة لتنظيم وتجميع حلقات ومسلسلات الأنمي بكل سهولة.</p>
                    <button type="button" class="btn btn-primary" id="btn-create-first-folder">+ إنشاء أول مجلد</button>
                </div>
            `;
            grid.classList.remove('hidden');
            document.getElementById('btn-create-first-folder')?.addEventListener('click', () => {
                document.getElementById('btn-create-folder')?.click();
            });
            return;
        }

        grid.replaceChildren(...foldersList.map(f => {
            const card = document.createElement('div');
            card.className = 'folder-card';
            card.setAttribute('role', 'button');
            card.tabIndex = 0;
            card.title = window.AVi18n.tpl`انقر لعرض محتويات مجلد ${f.name}`;

            const icon = document.createElement('div');
            icon.className = 'folder-card-icon';
            icon.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>';

            const info = document.createElement('div');
            info.className = 'folder-card-info';

            const name = document.createElement('div');
            name.className = 'folder-card-name';
            name.textContent = f.name;

            const count = document.createElement('div');
            count.className = 'folder-card-count';
            count.textContent = window.AVi18n.tpl`${f.items_count || 0} عنصر`;

            info.append(name, count);
            card.append(icon, info);

            card.addEventListener('click', () => {
                const catInput = document.getElementById('search-input');
                if (catInput) catInput.value = f.name;
                const tabVideosBtn = document.querySelector('.hub-tab-btn[data-hub-tab="videos"]');
                if (tabVideosBtn) tabVideosBtn.click();
                loadVideos();
            });

            return card;
        }));
        grid.classList.remove('hidden');
    }

    document.getElementById('btn-create-folder')?.addEventListener('click', async () => {
        const name = window.prompt(window.AVi18n.t('أدخل اسم المجلد الجديد:'));
        if (!name || !name.trim()) return;

        try {
            const res = await fetch('/api/v1/drive/folders', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-Token': getCsrfToken()
                },
                credentials: 'include',
                body: JSON.stringify({ name: name.trim() })
            });
            if (res.ok) {
                showLibraryMessage(window.AVi18n.tpl`تم إنشاء المجلد "${name.trim()}" بنجاح ✓`);
                loadFoldersHubData();
            } else {
                const err = await res.json().catch(() => ({}));
                alert(window.AVi18n.t(err.detail) || window.AVi18n.t('تعذر إنشاء المجلد'));
            }
        } catch (_) {
            alert(window.AVi18n.t('حدث خطأ أثناء إنشاء المجلد'));
        }
    });

    document.getElementById('folders-search-input')?.addEventListener('input', (e) => {
        const q = e.target.value.trim().toLowerCase();
        if (!q) {
            renderFoldersCards(allFoldersData);
            return;
        }
        renderFoldersCards(allFoldersData.filter(f => f.name.toLowerCase().includes(q)));
    });

    // --- Trash Hub Data ---
    let allTrashData = [];
