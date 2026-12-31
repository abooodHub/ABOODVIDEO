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
