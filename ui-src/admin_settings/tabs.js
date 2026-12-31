function showFeedback(message, type = 'success') {
        if (!feedbackEl) return;
        feedbackEl.className = `alert alert-${type}`;
        feedbackEl.textContent = message;
        feedbackEl.classList.remove('hidden');
        setTimeout(() => {
            feedbackEl.classList.add('hidden');
        }, 5000);
    }

    // --- Tab Switching Logic ---
    function switchTab(tabKey) {
        if (stickySaveBar) stickySaveBar.hidden = false;
        document.querySelectorAll('.settings-tab-btn').forEach(btn => {
            const isActive = btn.dataset.tab === tabKey;
            btn.classList.toggle('is-active', isActive);
            btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
            btn.tabIndex = isActive ? 0 : -1;
        });

        tabPanes.forEach(pane => {
            const isActive = pane.id === `tab-${tabKey}`;
            pane.classList.toggle('is-active', isActive);
            pane.setAttribute('aria-hidden', isActive ? 'false' : 'true');
        });

        if (window.location.hash !== `#${tabKey}`) {
            history.replaceState(null, '', `#${tabKey}`);
        }
    }

    document.querySelectorAll('.settings-tab-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            if (window.location.pathname.startsWith('/admin/settings')) {
                e.preventDefault();
                const tabKey = btn.dataset.tab;
                if (tabKey) switchTab(tabKey);
            }
        });
    });
    const settingsTabs = [...document.querySelectorAll('.settings-tab-btn')];
    settingsTabs.forEach((btn, index) => btn.addEventListener('keydown', event => {
        if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? settingsTabs.length - 1 :
            (index + ((event.key === 'ArrowDown' || event.key === (document.documentElement.dir === 'rtl' ? 'ArrowLeft' : 'ArrowRight')) ? 1 : -1) + settingsTabs.length) % settingsTabs.length;
        settingsTabs[next].click();
        settingsTabs[next].focus();
    }));
    document.querySelectorAll('[data-settings-jump]').forEach(button => button.addEventListener('click', () => {
        const tab = settingsTabs.find(item => item.dataset.tab === button.dataset.settingsJump);
        if (tab) {
            tab.click();
            const picker = document.querySelector('.settings-layout .v3-mobile-section-picker');
            (tab.offsetWidth ? tab : picker)?.focus();
        }
    }));
    const settingsSearch = document.getElementById('management-settings-search');
    settingsSearch?.addEventListener('input', () => {
        const query = settingsSearch.value.trim().toLocaleLowerCase();
        let visible = 0;
        document.querySelectorAll('[data-management-card]').forEach(card => {
            const matches = card.textContent.toLocaleLowerCase().includes(query) || card.dataset.settingsJump?.includes(query) ||
                [...card.querySelectorAll('[data-settings-jump]')].some(button => button.dataset.settingsJump.includes(query));
            card.hidden = !matches;
            if (matches) visible++;
        });
        document.getElementById('management-settings-empty').hidden = visible > 0;
    });

    // Check initial hash
    const currentHash = (window.location.hash || '').replace('#', '') || 'overview';
    if (document.getElementById(`tab-${currentHash}`)) {
        switchTab(currentHash);
    }

    window.addEventListener('hashchange', () => {
        const hash = (window.location.hash || '').replace('#', '') || 'overview';
        if (document.getElementById(`tab-${hash}`)) switchTab(hash);
    });

    // --- Color Picker Sync ---
    if (embedDefaultColorPicker && embedDefaultColorInput) {
        embedDefaultColorPicker.addEventListener('input', () => {
            embedDefaultColorInput.value = embedDefaultColorPicker.value;
            checkDirty();
        });
        embedDefaultColorInput.addEventListener('input', () => {
            let val = embedDefaultColorInput.value.trim();
            if (!val.startsWith('#')) val = '#' + val;
            if (/^#[0-9a-fA-F]{6}$/.test(val)) {
                embedDefaultColorPicker.value = val;
            }
            checkDirty();
        });
    }

    // Attach dirty checks to embed elements
    [
        embedOnlyModeCb,
        embedRedirectUrlInput,
        allowedDomainsInput,
        embedDefaultColorInput,
        embedDefaultWatermarkInput,
        embedDefaultSkipInput,
        embedDefaultOutroInput,
        embedBannerEnabledCb,
        embedBannerTitleInput,
        embedBannerLinkInput,
        embedBannerTextInput,
    ].forEach(el => {
        if (el) {
            el.addEventListener('input', checkDirty);
            el.addEventListener('change', checkDirty);
        }
    });

    // --- Dirty State Detection ---
