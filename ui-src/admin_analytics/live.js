async function refreshLive() {
        if (liveBusy || document.hidden || !byId('live-state')) return;
        liveBusy = true;
        try {
            const res = await analyticsFetch('/api/v1/admin/analytics/live', {cache:'no-store', signal:AbortSignal.timeout(8000)});
            if (!res.ok) throw new Error();
            const data = await res.json();
            text('live-sessions',formatNumber(data.sessions));
            text('live-visitors',formatNumber(data.visitors));
            text('live-rate',data.mbps == null ? '—' : data.mbps + ' Mbps');
            text('live-state',window.AVi18n.t('تحديث مباشر') + ' · ' + new Date(data.updated_at).toLocaleTimeString(locale));
            const container = byId('live-videos');
            container.replaceChildren();
            for (const video of data.videos) {
                const link = document.createElement('a');
                link.href = '/admin/videos/detail?v=' + encodeURIComponent(video.id);
                const title = document.createElement('bdi');
                title.textContent = video.title;
                const count = document.createElement('strong');
                count.textContent = formatNumber(video.sessions);
                link.append(title, count);
                container.append(link);
            }
            if (!data.videos.length) container.textContent = window.AVi18n.t('لا توجد جلسات نشطة');
        } catch (_) {
            for (const id of ['live-sessions','live-visitors','live-rate','live-videos']) text(id,'—');
            text('live-state',window.AVi18n.t('تعذر التحديث'));
        } finally { liveBusy = false; }
    }

    let insightsRequest = 0;
