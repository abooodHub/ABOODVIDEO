function renderKPIs(kpis) {
        if (!kpis) return;
        document.getElementById('kpi-views').textContent = formatNumber(kpis.views);
        document.getElementById('kpi-visitors').textContent = formatNumber(kpis.unique_visitors);
        document.getElementById('kpi-bandwidth').textContent = kpis.bandwidth_formatted || '0 B';
        document.getElementById('kpi-top-quality').textContent = kpis.top_quality || '—';
    }

    function renderQualityDistribution(qualities) {
        const container = document.getElementById('quality-bars-container');
        if (!container) return;
        if (!qualities || qualities.length === 0) {
            container.innerHTML = window.AVi18n.t('<div class="text-muted py-3 text-center">لا توجد بيانات جودات مسجلة بعد.</div>');
            return;
        }

        container.innerHTML = '';
        qualities.forEach(item => {
            const q = item.quality || 'Auto';
            const pct = item.percentage || 0;
            const cnt = item.count || 0;

            const row = document.createElement('div');
            row.className = 'quality-bar-row';
            row.innerHTML = `
                <div class="quality-bar-info">
                    <span class="quality-bar-label dir-ltr">${escapeHTML(q)}</span>
                    <span class="quality-bar-metrics">${escapeHTML(pct)}% (${formatNumber(cnt)})</span>
                </div>
                <progress class="quality-meter" max="100" value="${Number(pct)}" aria-label="${escapeHTML(q)}"></progress>
            `;
            container.appendChild(row);
        });
    }

    function renderReferrers(referrers) {
        const container = document.getElementById('referrers-container');
        if (!container) return;
        if (!referrers || referrers.length === 0) {
            container.innerHTML = window.AVi18n.tpl`
                <div class="text-muted py-3 text-center">
                    المشغل متاح للتضمين في المواقع المصرّح بها ضمن إعدادات المنصة.
                </div>
            `;
            return;
        }

        container.innerHTML = '';
        referrers.forEach(item => {
            const el = document.createElement('div');
            el.className = 'referrer-item';
            el.innerHTML = window.AVi18n.tpl`
                <span class="referrer-domain dir-ltr">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
                    ${escapeHTML(item.domain)}
                </span>
                <div class="referrer-stats">
                    <span class="badge-views">${formatNumber(item.views)}</span>
                    <span class="text-muted dir-ltr">${escapeHTML(item.percentage)}%</span>
                </div>
            `;
            container.appendChild(el);
        });
    }

    function renderVideosTable(videos) {
        const tbody = document.getElementById('analytics-videos-tbody');
        if (!tbody) return;
        if (!videos || videos.length === 0) {
            tbody.innerHTML = window.AVi18n.t('<tr><td colspan="6" class="text-center py-4 text-muted">لا توجد فيديوهات مسجلة بعد.</td></tr>');
            return;
        }

        tbody.innerHTML = '';
        videos.forEach(v => {
            const tr = document.createElement('tr');
            const epLabel = String(v.title || '').trim() || (v.episode_number ? window.AVi18n.tpl`الحلقة ${v.episode_number}` : window.AVi18n.t('فيديو بدون اسم'));
            const contextLabel = [v.series_name && v.series_name !== 'عام' ? v.series_name : '', v.episode_number ? window.AVi18n.tpl`الحلقة ${v.episode_number}` : ''].filter(Boolean).join(' · ') || v.series_name || '—';
            tr.innerHTML = `
                <td><a class="report-title" href="/admin/videos/detail?v=${encodeURIComponent(v.id)}"><bdi>${escapeHTML(epLabel)}</bdi></a></td>
                <td><span class="text-muted">${escapeHTML(contextLabel)}</span></td>
                <td><span class="dir-ltr font-bold">${formatNumber(v.views)}</span></td>
                <td><span class="dir-ltr text-muted">${formatNumber(v.visitors)}</span></td>
                <td><span class="badge-views dir-ltr">${escapeHTML(v.top_quality || "—")}</span></td>
                <td><span class="dir-ltr">${escapeHTML(v.bandwidth_formatted)}</span></td>
            `;
            tbody.appendChild(tr);
        });

    }

    if (periodSelect) {
        periodSelect.addEventListener('change', loadAnalytics);
    }
    if (refreshBtn) {
        refreshBtn.addEventListener('click', loadAnalytics);
    }

    metric?.addEventListener('change',trend);
    ranking?.addEventListener('change',loadAnalytics);
    refreshBtn?.addEventListener('click',refreshLive);
    document.addEventListener('visibilitychange',refreshLive);
    window.setInterval(refreshLive,5000);
    window.setInterval(() => { if (!document.hidden) loadAnalytics(); },60000);
    refreshLive();
    loadAnalytics();
