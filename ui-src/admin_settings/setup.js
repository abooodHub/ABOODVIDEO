const legacyTarget = { '#storage': '/admin/storage', '#encoder': '/admin/processing/encoder', '#quality': '/admin/quality' }[window.location.hash];
    if (legacyTarget) { window.location.replace(legacyTarget); return; }
    const playbackTabs = [...document.querySelectorAll('[data-pb-tab]')];
    function selectPlaybackTab(button) {
        playbackTabs.forEach(tab => {
            const active = tab === button;
            tab.setAttribute('aria-selected', String(active));
            tab.tabIndex = active ? 0 : -1;
            document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
        });
    }
    playbackTabs.forEach((tab, index) => {
        tab.addEventListener('click', () => selectPlaybackTab(tab));
        tab.addEventListener('keydown', event => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
            event.preventDefault();
            const rtl = getComputedStyle(tab).direction === 'rtl';
            const step = (event.key === 'ArrowRight' ? 1 : -1) * (rtl ? -1 : 1);
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? playbackTabs.length - 1 : (index + step + playbackTabs.length) % playbackTabs.length;
            selectPlaybackTab(playbackTabs[next]); playbackTabs[next].focus();
        });
    });
    // --- CSRF Helper ---
    const csrf = () => document.cookie.split(';').map(part => part.trim().split('=')).find(([key]) => key === (document.body.dataset.csrfCookieName || 'aboodvideo_csrf'))?.[1] || '';

    // --- DOM Elements ---
    const tabPanes = document.querySelectorAll('.tab-pane');
    const feedbackEl = document.getElementById('settings-feedback');
    const stickySaveBar = document.getElementById('sticky-save-bar');
    const btnReset = document.getElementById('btn-reset-settings');
    const btnSave = document.getElementById('btn-save-settings');
    let settingsBaselineReady = false;

    // Embed & CDN Elements
    const embedOnlyModeCb = document.getElementById('embed-only-mode');
    const embedRedirectUrlInput = document.getElementById('embed-redirect-url');
    const allowedDomainsInput = document.getElementById('allowed-domains-input');
    const embedDefaultColorInput = document.getElementById('embed-default-color');
    const embedDefaultColorPicker = document.getElementById('embed-default-color-picker');
    const embedDefaultWatermarkInput = document.getElementById('embed-default-watermark');
    const embedDefaultSkipInput = document.getElementById('embed-default-skip');
    const embedDefaultOutroInput = document.getElementById('embed-default-outro');
    const embedBannerEnabledCb = document.getElementById('embed-banner-enabled');
    const embedBannerTitleInput = document.getElementById('embed-banner-title');
    const embedBannerLinkInput = document.getElementById('embed-banner-link');
    const embedBannerTextInput = document.getElementById('embed-banner-text');

    // The embed save bar tracks its own fields; encoder controls save separately.
    let initialEmbedState = {
        allowed_domains_raw: '',
        embed_only_mode: false,
        external_redirect_url: '',
        default_color: '#00d2be',
        default_watermark: 'ABOODVIDEO',
        default_skip_intro: 85,
        default_skip_outro: 0,
        pause_banner: {
            enabled: false,
            title: window.AVi18n.t('تابعنا على قنواتنا الرسمية'),
            text: window.AVi18n.t('انضم إلينا لمتابعة جميع الحلقات والإصدارات الجديدة بجودة 4K'),
            link: ''
        }
    };

    // --- Feedback Display Helper ---
