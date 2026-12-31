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
