async function copyText(value) {
        if (navigator.clipboard?.writeText) return navigator.clipboard.writeText(value);
        const previous = document.activeElement;
        const field = document.createElement('textarea');
        field.value = value;
        field.className = 'detail-copy-source';
        field.readOnly = true;
        document.body.appendChild(field);
        try {
            field.select();
            if (!document.execCommand('copy')) throw new Error('Clipboard unavailable');
        } finally {
            field.remove();
            previous?.focus({preventScroll: true});
        }
    }

    const dtPair = (grid, label, value) => {
        const tile = el('div', '', ['spec-tile']);
        tile.append(el('span', label, ['spec-tile-label']), el('span', value, ['spec-tile-val']));
        tile.lastElementChild.dir = 'auto';
        grid.appendChild(tile);
    };

    function showError(message) {
        document.getElementById('video-loading').classList.add('hidden');
        feedback.textContent = message;
        feedback.classList.remove('hidden');
        feedback.classList.add('is-error');
    }

    const tabNames = ['overview','media','inspection','subtitles','storage','processing','sharing','analytics'];
    function activateTab(name, updateUrl = true) {
        if (!tabNames.includes(name)) name = 'overview';
        document.querySelectorAll('.detail-tab').forEach(tab => {
            const active = tab.id === 'tab-btn-' + name;
            tab.classList.toggle('is-active', active);
            tab.setAttribute('aria-selected', String(active));
            tab.tabIndex = active ? 0 : -1;
        });
        document.querySelectorAll('.tab-panel').forEach(panel => {
            const active = panel.id === 'tab-' + name;
            panel.classList.toggle('hidden', !active);
            panel.hidden = !active;
        });
        document.dispatchEvent(new CustomEvent('abv-detail-tab', {detail: name}));
        if (updateUrl) {const url = new URL(location.href); url.hash = name; history.replaceState(null,'',url);}
    }
    function selectFromUrl() {
        const requested = location.hash.slice(1) || params.get('tab') || 'overview';
        activateTab(requested, false);
    }
    document.querySelectorAll('.detail-tab').forEach(tab => {
        tab.addEventListener('click', () => activateTab(tab.id.replace('tab-btn-', '')));
        tab.addEventListener('keydown', event => {
            if (!['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) return;
            event.preventDefault();
            const index = tabNames.indexOf(tab.id.replace('tab-btn-',''));
            const forward = document.documentElement.dir === 'rtl' ? 'ArrowLeft' : 'ArrowRight';
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabNames.length - 1 : (index + (event.key === forward ? 1 : -1) + tabNames.length) % tabNames.length;
            activateTab(tabNames[next]); document.getElementById('tab-btn-'+tabNames[next]).focus();
        });
    });
    window.addEventListener('hashchange', selectFromUrl);
    window.addEventListener('popstate', selectFromUrl);
    selectFromUrl();
