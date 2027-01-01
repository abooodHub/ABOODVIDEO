// Generated from Platform/ui-src/admin_analytics by tools/build_ui.cjs
const {size, analyticsFetch} = window.ABVadmin_analytics;
window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/**
 * Admin Analytics Dashboard Client Logic
 * Handles telemetry fetching, KPI updating, quality distribution, and one-click embed copying.
 */
document.addEventListener('DOMContentLoaded', () => {
    function escapeHTML(value) {
        return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
    const periodSelect = document.getElementById('analytics-period-select');
    const refreshBtn = document.getElementById('btn-refresh-analytics');
    let geoMap = null;

    function formatNumber(num) {
        return new Intl.NumberFormat(document.documentElement.lang === 'en' ? 'en-US' : 'ar-EG').format(num || 0);
    }

    function showToast(msg) {
        const toast = document.getElementById('analytics-toast');
        if (!toast) return;
        toast.textContent = msg;
        toast.classList.remove('hidden');
        setTimeout(() => {
            toast.classList.add('hidden');
        }, 3000);
    }

    const byId = id => document.getElementById(id);
    const text = (id, value) => { if (byId(id)) byId(id).textContent = value; };
    const ranking = byId('video-ranking');
    const metric = byId('trend-key');
    const locale = document.documentElement.lang === 'en' ? 'en' : 'ar';
    let history = [];
    let requestId = 0;
    let liveBusy = false;

function trend() {
        if (!metric || !history.length) return;
        const key = metric.value;
        const max = Math.max(1, ...history.map(x => x[key]));
        const date = value => new Date(value).toLocaleString(locale, {
            day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'
        });
        const bars = byId('trend-bars');
        bars.replaceChildren();
        history.forEach((point, index) => {
            const bar = document.createElement('button');
            bar.type = 'button';
            const label = date(point.start) + ' · ' + (key === 'bytes' ? size(point.bytes) : formatNumber(point.views));
            bar.title = label;
            bar.setAttribute('aria-label', label);
            const column = document.createElement('span');
            column.style.height = (point[key] / max * 100) + '%';
            bar.append(column);
            const inspect = () => {
                bars.querySelector('.picked')?.classList.remove('picked');
                bar.classList.add('picked');
                text('trend-readout', label);
            };
            for (const event of ['mouseenter','focus','click']) bar.addEventListener(event, inspect);
            bars.append(bar);
            if (index === history.length - 1) inspect();
        });
        text('trend-start', date(history[0].start));
        text('trend-end', date(Date.now()));
    }

    function distribution(id, entries) {
        const root = byId(id);
        if (!root) return;
        root.replaceChildren();
        const total = entries.reduce((sum, [,n]) => sum + n, 0);
        if (!total) { if (id !== 'country-bars') root.textContent = '—'; return; }
        for (const [name,n] of entries) {
            const row = document.createElement('div');
            row.className = 'audience-row';
            const label = document.createElement('bdi');
            label.textContent = name;
            const bar = document.createElement('progress');
            bar.max = total;
            bar.value = n;
            bar.setAttribute('aria-label', name);
            const count = document.createElement('bdi');
            count.textContent = formatNumber(n) + ' · ' + Math.round(n * 100 / total) + '%';
            row.append(label,bar,count);
            root.append(row);
        }
    }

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

function renderGeoMap(countries) {
        const host = document.getElementById('geo-world-map');
        const empty = document.getElementById('geo-map-empty');
        const entries = Object.entries(countries || {}).filter(([code, count]) => /^[A-Z]{2}$/.test(code) && Number(count) > 0);
        const badge = document.getElementById('geo-map-count');
        if (badge) badge.textContent = window.AVi18n.tpl`${formatNumber(entries.length)} دولة`;
        if (empty) empty.classList.toggle('hidden', entries.length > 0);
        const regions = new Intl.DisplayNames([locale], {type:'region'});
        distribution('country-bars',entries.map(([code,n]) => [regions.of(code) || code,n]));
        if (host) host.parentElement.hidden = false;
        if (!host || !window.jsVectorMap) return;

        const values = Object.fromEntries(entries);
        if (!geoMap) {
            geoMap = new jsVectorMap({
                selector: '#geo-world-map',
                map: 'world',
                zoomButtons: true,
                zoomOnScroll: false,
                regionStyle: {
                    initial: { fill: '#253247', stroke: '#0b1220', strokeWidth: 0.5 },
                    hover: { fill: '#62d9c7' }
                },
                series: { regions: [{
                    values,
                    scale: ['#244c59', '#37c6b1', '#8ae8d7'],
                    normalizeFunction: 'polynomial'
                }] }
            });
        } else {
            geoMap.destroy();
            geoMap = null;
            renderGeoMap(countries);
        }
    }

    async function loadGeoAnalytics(days, current) {
        try {
            const geoResponse = await analyticsFetch(`/api/v1/admin/analytics/geography?days=${days}`, { headers: { 'Accept': 'application/json' } });
            if (!geoResponse.ok) throw new Error();
            const data = await geoResponse.json();
            if (current === requestId) renderGeoMap(data.countries);
        } catch (error) {
            if (current !== requestId) return;
            renderGeoMap({});
            const status = document.getElementById('geo-map-empty');
            if (status) status.textContent = window.AVi18n.t('تعذر تحميل إعدادات الموقع الجغرافي.');
        }
    }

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


});
