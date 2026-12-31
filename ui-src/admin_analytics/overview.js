async function loadAnalytics() {
        const days = periodSelect ? periodSelect.value : 30;
        const current = ++requestId;
        try {
            const res = await analyticsFetch(`/api/v1/admin/analytics/overview?days=${days}&ranking=${ranking?.value || 'views'}`, {
                cache:'no-store', signal:AbortSignal.timeout(15000)
            });
            if (!res.ok) throw new Error();
            const data = await res.json();
            if (current !== requestId) return;
            renderKPIs({...data.kpis, top_quality:data.popular_quality});
            renderQualityDistribution(data.quality_distribution);
            renderReferrers(data.referrer_domains);
            renderVideosTable(data.top_videos);
            history = data.timeline || [];
            trend();
            text('avg-time',data.kpis.avg_duration_formatted || '—');
            const names = {desktop:window.AVi18n.t('حاسوب'),mobile:window.AVi18n.t('جوال'),tablet:window.AVi18n.t('جهاز لوحي')};
            distribution('device-bars',Object.entries(data.device_distribution || {}).map(([k,v]) => [Object.hasOwn(names,k) ? names[k] : k,v.count]));
            await loadGeoAnalytics(days, current);
        } catch (_) {
            if (current === requestId) showToast(window.AVi18n.t('تعذر التحديث'));
        }
    }

    function csrfToken() {
        const match = document.cookie.match(new RegExp('(?:^|;\\s*)' + (document.body.dataset.csrfCookieName || 'aboodvideo_csrf').replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '=([^;]+)'));
        return match ? decodeURIComponent(match[1]) : '';
    }
