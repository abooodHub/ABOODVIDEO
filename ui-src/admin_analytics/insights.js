async function loadPlaybackInsights() {
        const target = document.getElementById('insight-quality-bytes');
        if (!target) return;
        const request = ++insightsRequest;
        const days = Math.min(30, Number(periodSelect?.value || 30));
        try {
            const response = await analyticsFetch('/api/v1/admin/analytics/playback-insights?days=' + days,
                {cache:'no-store', signal:AbortSignal.timeout(15000)});
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (request !== insightsRequest) return;
            const ms = value => value == null ? '—' : formatNumber(value) + ' ms';
            text('insight-start', ms(data.startup_ms));
            text('insight-switch', ms(data.switch_ms));
            text('insight-stall', data.stall_percent == null ? '—' : formatNumber(data.stall_percent) + '%');
            text('insight-errors', formatNumber(data.errors));
            target.replaceChildren();
            for (const [quality, bytes] of Object.entries(data.quality_bytes)) {
                const row = document.createElement('p');
                row.textContent = quality + ' · ' + size(bytes);
                target.append(row);
            }
            text('insight-status', window.AVi18n.t('عدد تبديلات الجودة') + ' · ' + formatNumber(data.switch_count) + ' · ' + days + ' d');
        } catch (_) {
            if (request === insightsRequest) text('insight-status', window.AVi18n.t('تعذر تحميل مؤشرات المشاهدة.'));
        }
    }
    periodSelect?.addEventListener('change', loadPlaybackInsights);
    refreshBtn?.addEventListener('click', loadPlaybackInsights);
    window.setInterval(() => { if (!document.hidden) loadPlaybackInsights(); }, 60000);
    loadPlaybackInsights();

    let seriesPage = 1;
    let seriesRequest = 0;
    const seriesRanking = document.getElementById('series-ranking');
    const seriesPrev = document.getElementById('series-prev');
    const seriesNext = document.getElementById('series-next');
