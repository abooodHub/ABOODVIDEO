function populateSpeedMenu() {
        const menu = document.getElementById('speed-menu');
        if (!menu) return;
        menu.replaceChildren();
        [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2].forEach(speed => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'menu-item';
            button.dataset.speed = String(speed);
            button.textContent = speed === 1 ? window.AVi18n.t('طبيعي · 1x') : `${speed}x`;
            button.addEventListener('click', () => setSpeed(speed));
            menu.appendChild(button);
        });
        setSpeed(1);
    }

    function setSpeed(speed) {
        const video = document.getElementById('video-element');
        if (!video) return;
        video.playbackRate = speed;
        document.querySelectorAll('#speed-menu .menu-item').forEach(el => {
            const active = Number(el.dataset.speed) === speed;
            el.classList.toggle('active', active);
            el.setAttribute('aria-checked', String(active));
            el.querySelector('.menu-check')?.remove();
            if (active) { const check = document.createElement('span'); check.className = 'menu-check'; check.textContent = '✓'; el.appendChild(check); }
        });
        const summary = document.getElementById('speed-summary');
        if (summary) summary.textContent = speed === 1 ? window.AVi18n.t('طبيعي') : `${speed}x`;
    }
