let config = {};
    const configEl = document.getElementById('player-config');
    if (configEl) {
        try {
            config = JSON.parse(configEl.textContent || '{}');
        } catch (e) {
            console.error('Failed to parse player config:', e);
        }
    }

    const playerConfig = config;
    const PLAYBACK_TOKEN = config.playbackToken || "";
    const SHARE_ID = config.shareId || "";
    const SUBTITLES_LIST = config.subtitles || [];
    const IS_PASSWORD_REQUIRED = !!config.isPasswordRequired;

    // Password form handler
    const pwForm = document.getElementById('password-form');
    if (pwForm) {
        pwForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            const pw = document.getElementById('pw-input').value;
            const btn = document.getElementById('pw-btn');
            const errBox = document.getElementById('pw-error');

            btn.disabled = true;
            btn.innerText = window.AVi18n.t("جاري التحقق...");
            errBox.classList.add("hidden");

            try {
                const res = await fetch(`/api/v1/watch/${SHARE_ID}/verify-password`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ password: pw })
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    window.location.reload();
                } else {
                    errBox.innerText = window.AVi18n.t(data.detail) || window.AVi18n.t("رمز المرور غير صحيح");
                    errBox.classList.remove("hidden");
                }
            } catch (err) {
                errBox.innerText = window.AVi18n.t("تعذر الاتصال بالخادم، يرجى المحاولة لاحقاً");
                errBox.classList.remove("hidden");
            } finally {
                btn.disabled = false;
                btn.innerText = window.AVi18n.t("دخول للمشاهدة");
            }
        });
    }

    let hls = null;
    let fragmentBytes = 0;
    let qualityBytes = {};
    function sendPlaybackMetric(kind, ms, reason = null, quality = null) {
        if (!PLAYBACK_TOKEN.startsWith('s/')) return;
        fetch(getPlaybackEndpoint('qoe'), {method:'POST', keepalive:true,
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({kind, milliseconds:Math.min(3600000, Math.max(0, Math.round(ms))), device:'other', reason, quality})
        }).catch(() => {});
    }
    let isNativeHLS = false;
    let controlsTimeout = null;
    let jassubInstance = null;
    let assWindowCleanup = null;
    let refreshAssSize = null;
    let subtitleSize = 100;
    let assActivationGeneration = 0;
    const sessionFontCache = new Map();
    const subtitleElements = [];
    let selectedSubtitleIndex = -1;
    let selectedQualityIndex = -1;
    let actualQualityIndex = -1;
    let pendingQualityIndex = null;
    let isQualitySwitching = false;
    let qualitySwitchTimer = null;
    let qualityToastTimeout = null;

    // Smart QoE Engine State
    const QoEState = {
        IDLE: 'IDLE',
        SWITCHING: 'SWITCHING',
        STABLE: 'STABLE',
        DEGRADED: 'DEGRADED',
        STALLED: 'STALLED'
    };
    let currentQoEState = QoEState.IDLE;
    let manualSwitchTimestamp = 0;
    const SWITCH_GRACE_PERIOD_MS = 8000;
    let ewmaBandwidthBps = 0;
    let lastFragStats = {
        bytes: 0,
        downloadTimeMs: 0,
        throughputBps: 0,
        sn: 0,
        bitrateBps: 0
    };
    let consecutiveLowBwCount = 0;
    let stallCount = 0;
    let stallTimer = null;
    let stallStartTime = null;
    let diagnosticsInterval = null;
    let diagnosticsVisible = false;

    function getPlaybackEndpoint(relPath) {
        const cleanRel = relPath.startsWith('/') ? relPath.slice(1) : relPath;
        if (PLAYBACK_TOKEN.startsWith('s/')) {
            return `/api/v1/playback/${PLAYBACK_TOKEN}/${cleanRel}`;
        }
        return `/api/v1/playback/${encodeURIComponent(PLAYBACK_TOKEN)}/${cleanRel}`;
    }

    function showQualityToast(text, type = 'info', duration = 3000, actionCallback = null, actionText = null) {
        let toast = document.getElementById('quality-toast');
        if (!toast) {
            const container = document.getElementById('player-container');
            if (!container) return;
            toast = document.createElement('div');
            toast.id = 'quality-toast';
            toast.className = 'quality-toast';
            toast.setAttribute('role', 'status');
            toast.setAttribute('aria-live', 'polite');
            container.appendChild(toast);
        }
        clearTimeout(qualityToastTimeout);
        toast.innerHTML = '';

        const spanText = document.createElement('span');
        spanText.textContent = text;
        toast.appendChild(spanText);

        if (actionCallback && actionText) {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'toast-action-btn';
            btn.textContent = actionText;
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                clearTimeout(qualityToastTimeout);
                toast.classList.add('hidden');
                actionCallback();
            });
            toast.appendChild(btn);
        }

        toast.className = 'quality-toast';
        if (type === 'warn' || type === true) {
            toast.classList.add('warn');
        } else if (type === 'error') {
            toast.classList.add('error');
        }

        toast.classList.remove('hidden');
        toast.style.opacity = '1';
        toast.style.transform = 'translateY(0)';
        qualityToastTimeout = setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(-6px)';
            setTimeout(() => { toast.classList.add('hidden'); }, 300);
        }, duration);
    }

    // Scope films are often cropped vertically. Keep the exact raster in the menu.
    function getQualityShortLabel(lvlIdx) {
        if (lvlIdx === -1 || lvlIdx === null || lvlIdx === undefined) return 'Auto';
        const lvl = hls?.levels?.[lvlIdx];
        if (!lvl) return window.AVi18n.t('يدوي');
        if (qualityTier(lvl) === 2160) return '4K';
        if (lvl.height) return qualityTier(lvl) + "p";
        return `${Math.round(lvl.bitrate / 1000)}k`;
    }
    const captionDefaults = { size: 'medium', color: 'white', background: 'dark', opacity: '75', position: 'bottom', outline: 'off' };
    let captionPrefs = { ...captionDefaults };

    if (!IS_PASSWORD_REQUIRED && PLAYBACK_TOKEN) {
        initPlayer();
    }
