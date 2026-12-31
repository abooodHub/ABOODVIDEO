function initMenus(video, container, controls, showControls) {
        const panel = document.getElementById('player-menu-panel');
        const settingsBtn = document.getElementById('btn-settings');
        const ccBtn = document.getElementById('btn-subs');
        if (!panel) return;
        [['quality-menu', 'quality-options'], ['audio-menu', 'audio-options'], ['speed-menu', 'speed-options'], ['subs-menu', 'subtitle-options']].forEach(([menuId, targetId]) => {
            const menu = document.getElementById(menuId);
            const target = document.getElementById(targetId);
            if (menu && target) target.appendChild(menu);
        });
        function open(screen) {
            clearTimeout(controlsTimeout);
            panel.scrollTop = 0;
            panel.classList.add('is-open');
            panel.setAttribute('aria-hidden', 'false');
            settingsBtn?.setAttribute('aria-expanded', 'true');
            panel.querySelectorAll('.player-menu-screen').forEach(el => el.classList.toggle('is-active', el.dataset.screen === screen));
            controls?.classList.remove('hidden');
        }
        function close() {
            if (!panel.classList.contains('is-open')) return;
            panel.classList.remove('is-open');
            showControls();
            panel.setAttribute('aria-hidden', 'true');
            settingsBtn?.setAttribute('aria-expanded', 'false');
        }
        controls.querySelectorAll('[data-seek]').forEach(button => button.addEventListener('click', event => {
            event.stopPropagation();
            if (Number.isFinite(video.duration)) video.currentTime = Math.min(video.duration,
                Math.max(0, video.currentTime + Number(button.dataset.seek)));
        }));
        controls.querySelectorAll('[data-panel]').forEach(button => button.addEventListener('click', event => {
            event.stopPropagation();
            if (panel.classList.contains('is-open') && panel.querySelector('.is-active')?.dataset.screen === button.dataset.panel) close();
            else { open(button.dataset.panel); panel.scrollTop = 0; }
        }));
        settingsBtn?.addEventListener('click', e => {
            e.stopPropagation();
            if (panel.classList.contains('is-open')) close(); else open('root');
        });
        ccBtn?.addEventListener('click', e => {
            e.stopPropagation();
            if (panel.classList.contains('is-open') && panel.querySelector('[data-screen="subtitles"]')?.classList.contains('is-active')) close();
            else open('subtitles');
        });
        panel.querySelectorAll('[data-open-screen]').forEach(button => button.addEventListener('click', () => open(button.dataset.openScreen)));
        document.addEventListener('click', e => {
            if (!panel.contains(e.target) && !settingsBtn?.contains(e.target) && !ccBtn?.contains(e.target)) close();
        });
        document.addEventListener('keydown', e => { if (e.key === 'Escape' && panel.classList.contains('is-open')) { e.preventDefault(); close(); settingsBtn?.focus(); } });
        container.addEventListener('click', e => { if (e.target === video) close(); });
    }
