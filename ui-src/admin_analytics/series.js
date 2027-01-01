async function loadSeriesAnalytics() {
        const body = document.getElementById('analytics-series-body');
        if (!body) return;
        const request = ++seriesRequest;
        if (seriesPrev) seriesPrev.disabled = true;
        if (seriesNext) seriesNext.disabled = true;
        try {
            const days = periodSelect?.value || 30;
            const ranking = seriesRanking?.value || 'views';
            const term = document.getElementById('series-analytics-search')?.value.trim() || '';
            const qualityFilter = document.getElementById('series-analytics-quality')?.value || '';
            const res = await analyticsFetch('/api/v1/admin/analytics/series?days=' + days +
                '&page=' + seriesPage + '&ranking=' + ranking + '&q=' + encodeURIComponent(term)
                + (qualityFilter ? '&quality=' + encodeURIComponent(qualityFilter) : ''),
                {cache:'no-store', signal:AbortSignal.timeout(15000)});
            if (!res.ok) throw new Error();
            const data = await res.json();
            if (request !== seriesRequest) return;
            body.replaceChildren();
            for (const item of data.items) {
                const tr = document.createElement('tr');
                const qualities = item.qualities.map(q => q.quality + ' · ' + formatNumber(q.count) + ' · ' + q.traffic_formatted).join(' / ') || '—';
                for (const value of [item.name, formatNumber(item.views), formatNumber(item.visitors),
                                     item.traffic_formatted, item.stored_rendition_formatted, qualities]) {
                    const td = document.createElement('td');
                    td.textContent = value;
                    tr.append(td);
                }
                if (item.name) {
                    const link = document.createElement('a');
                    link.href = '/admin/series/detail?s=' + encodeURIComponent(item.name);
                    link.textContent = item.name;
                    tr.firstElementChild.replaceChildren(link);
                }
                const expand = document.createElement('button');
                expand.type = 'button'; expand.className = 'btn btn-secondary'; expand.textContent = 'الحلقات';
                expand.setAttribute('aria-expanded', 'false');
                tr.firstElementChild.append(' ', expand);
                let detailRow = null, detailPage = 1;
                async function loadEpisodes() {
                    if (!detailRow) {
                        detailRow = document.createElement('tr');
                        const cell = document.createElement('td'); cell.colSpan = 6; detailRow.append(cell); tr.after(detailRow);
                    }
                    const cell = detailRow.firstElementChild; cell.textContent = 'جارٍ تحميل الحلقات…';
                    try {
                        const res = await analyticsFetch('/api/v1/admin/analytics/series/episodes?days=' + days +
                            '&key=' + encodeURIComponent(item.key) + '&page=' + detailPage
                            + (qualityFilter ? '&quality=' + encodeURIComponent(qualityFilter) : ''),
                            {cache:'no-store', signal:AbortSignal.timeout(15000)});
                        if (!res.ok) throw new Error();
                        const result = await res.json(); cell.replaceChildren();
                        for (const ep of result.items) {
                            const line = document.createElement('p'), link = document.createElement('a');
                            link.href = '/admin/videos/detail?v=' + encodeURIComponent(ep.id); link.textContent = ep.title;
                            const quality = ep.qualities.map(q => q.quality + ' · ' + formatNumber(q.sessions) +
                                ' جلسة · ' + (q.traffic_bytes / 1048576).toFixed(1) + ' MiB').join(' / ');
                            line.append(link, document.createTextNode(' · ' + formatNumber(ep.views) + ' مشاهدة · ' +
                                ep.traffic_formatted + ' · ' + quality)); cell.append(line);
                        }
                        for (const [label, step, disabled] of [['السابق', -1, detailPage<=1],
                            ['التالي', 1, detailPage*result.limit>=result.total]]) {
                            const button = document.createElement('button'); button.type='button'; button.className='btn btn-secondary';
                            button.textContent=label; button.disabled=disabled;
                            button.addEventListener('click',()=>{detailPage+=step; loadEpisodes();}); cell.append(button, ' ');
                        }
                    } catch (_) { cell.textContent='تعذر تحميل إحصائيات الحلقات.'; }
                }
                expand.addEventListener('click',()=>{
                    if (detailRow) { detailRow.remove(); detailRow=null; expand.setAttribute('aria-expanded','false'); }
                    else { detailPage=1; expand.setAttribute('aria-expanded','true'); loadEpisodes(); }
                });
                body.append(tr);
            }
            if (!data.items.length) {
                const tr = document.createElement('tr'), td = document.createElement('td');
                td.colSpan = 6; td.textContent = window.AVi18n.t('لا توجد بيانات للفترة المحددة.');
                tr.append(td); body.append(tr);
            }
            const pages = Math.max(1, Math.ceil(data.total / data.limit));
            text('series-page', seriesPage + ' / ' + pages);
            if (seriesPrev) seriesPrev.disabled = seriesPage <= 1;
            if (seriesNext) seriesNext.disabled = seriesPage >= pages;
        } catch (_) {
            if (request === seriesRequest) {
                body.replaceChildren();
                const tr = document.createElement('tr'), td = document.createElement('td');
                td.colSpan = 6; td.textContent = window.AVi18n.t('تعذر تحميل إحصائيات المسلسلات.');
                tr.append(td); body.append(tr);
            }
        }
    }
    seriesPrev?.addEventListener('click', () => { if (seriesPage > 1) { seriesPage--; loadSeriesAnalytics(); } });
    seriesNext?.addEventListener('click', () => { seriesPage++; loadSeriesAnalytics(); });
    seriesRanking?.addEventListener('change', () => { seriesPage = 1; loadSeriesAnalytics(); });
    const seriesSearch = document.getElementById('series-analytics-search');
    const seriesQuality = document.getElementById('series-analytics-quality');
    let seriesSearchTimer;
    seriesSearch?.addEventListener('input', () => {
        clearTimeout(seriesSearchTimer); ++seriesRequest;
        seriesSearchTimer = setTimeout(() => { seriesPage = 1; loadSeriesAnalytics(); }, 300);
    });
    seriesQuality?.addEventListener('change', () => { seriesPage = 1; loadSeriesAnalytics(); });
    periodSelect?.addEventListener('change', () => { seriesPage = 1; loadSeriesAnalytics(); });
    refreshBtn?.addEventListener('click', loadSeriesAnalytics);
    window.setInterval(() => { if (!document.hidden) loadSeriesAnalytics(); }, 60000);
    loadSeriesAnalytics();
