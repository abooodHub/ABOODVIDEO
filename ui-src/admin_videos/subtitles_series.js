async function loadSeriesHubData() {
        const grid = document.getElementById('series-grid');
        const loading = document.getElementById('series-loading');
        const feedback = document.getElementById('series-feedback');
        const countBadge = document.getElementById('hubSeriesCount');
        const countInd = document.getElementById('seriesCountIndicator');
        if (!grid || !loading) return;

        loading.classList.remove('hidden');
        grid.classList.add('hidden');

        try {
            const res = await fetch('/api/v1/admin/videos/series', { credentials: 'include', cache: 'no-store' });
            if (!res.ok) throw new Error();
            allSeriesData = await res.json();
            loading.classList.add('hidden');

            const totalSeries = Array.isArray(allSeriesData) ? allSeriesData.length : 0;
            if (countBadge) countBadge.textContent = String(totalSeries);
            if (countInd) countInd.textContent = window.AVi18n.tpl`${totalSeries} مسلسل`;

            renderSeriesCards(allSeriesData);
        } catch (_) {
            loading.classList.add('hidden');
            if (feedback) {
                feedback.textContent = window.AVi18n.t('تعذر تحميل المسلسلات — أعد المحاولة.');
                feedback.classList.remove('hidden');
            }
        }
    }

    function renderSeriesCards(seriesList) {
        const grid = document.getElementById('series-grid');
        if (!grid) return;

        if (!Array.isArray(seriesList) || !seriesList.length) {
            grid.innerHTML = window.AVi18n.tpl`
                <div class="empty-state" style="grid-column: 1 / -1; padding: 48px 24px; text-align: center;">
                    <div class="empty-state-title" style="font-size: 1.15rem; font-weight: 700; margin-bottom: 8px;">لا توجد مسلسلات مسجلة بعد</div>
                    <p class="empty-state-desc" style="color: var(--text-muted); margin-bottom: 16px;">ستظهر المسلسلات هنا بعد ربط الفيديوهات بها. لإضافة محتوى جديد، استخدم قسم الرفع والاستيراد.</p>
                </div>
            `;
            grid.classList.remove('hidden');
            return;
        }

        grid.replaceChildren(...seriesList.map(s => {
            const card = document.createElement('a');
            card.className = 'series-card';
            card.href = '/admin/series/detail?s=' + encodeURIComponent(s.name);

            const head = document.createElement('div');
            head.className = 'series-card-header';

            const poster = document.createElement('div');
            poster.className = 'series-poster';
            poster.textContent = (s.name || '').trim().charAt(0) || '📺';

            const title = document.createElement('h2');
            title.textContent = s.name;

            head.append(poster, title);

            const stats = document.createElement('div');
            stats.className = 'series-stats';

            const stSeasons = document.createElement('div');
            stSeasons.className = 'series-stat';
            stSeasons.innerHTML = window.AVi18n.tpl`<b>${s.seasons}</b><span>موسم</span>`;

            const stEpisodes = document.createElement('div');
            stEpisodes.className = 'series-stat';
            stEpisodes.innerHTML = window.AVi18n.tpl`<b>${s.episodes}</b><span>حلقة</span>`;

            const stSize = document.createElement('div');
            stSize.className = 'series-stat';
            stSize.innerHTML = window.AVi18n.tpl`<b>${formatBytes(s.total_size_bytes)}</b><span>الحجم</span>`;

            stats.append(stSeasons, stEpisodes, stSize);

            const foot = document.createElement('div');
            foot.className = 'series-foot';

            const badgeReady = document.createElement('span');
            badgeReady.className = 'badge badge-quality';
            badgeReady.textContent = window.AVi18n.tpl`${s.ready_count} جاهز`;
            foot.appendChild(badgeReady);

            if (s.processing_count) {
                const badgeProc = document.createElement('span');
                badgeProc.className = 'badge status-processing';
                badgeProc.textContent = window.AVi18n.tpl`${s.processing_count} قيد المعالجة`;
                foot.appendChild(badgeProc);
            }

            card.append(head, stats, foot);
            return card;
        }));
        grid.classList.remove('hidden');
    }

    // --- Folders & Drive Hub Data ---
    let allFoldersData = [];
