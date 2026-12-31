async function flushRemoteProgress() {
            if (!pendingProgress || progressSending || progressRetry || !navigator.onLine) return;
            progressSending = true;
            const item = pendingProgress;
            try {
                if (resumeConnectionFailed) {
                    const check = await fetch(getPlaybackEndpoint('progress'), {cache:'no-store', signal:AbortSignal.timeout(4000)});
                    if (!check.ok || !(await check.json()).enabled) return;
                    remoteResume = true; resumeConnectionFailed = false;
                }
                const response = await fetch(getPlaybackEndpoint('progress'), {method:'PUT', keepalive:true,
                    headers:{'Content-Type':'application/json'}, body:JSON.stringify(item), signal:AbortSignal.timeout(8000)});
                if (response.status === 401 || response.status === 403) {
                    pendingProgress = null; remoteResume = false; resumeConnectionFailed = false;
                    return;
                }
                if (!response.ok) throw new Error('Progress not saved');
                progressFailures = 0;
                if (pendingProgress === item) pendingProgress = null;
            } catch (_) {
                progressFailures = Math.min(progressFailures + 1, 5);
                // Retain the latest position and retry with a bounded delay.
            } finally {
                progressSending = false;
                if (pendingProgress && !progressRetry) progressRetry = setTimeout(() => {
                    progressRetry = null; flushRemoteProgress();
                }, Math.min(120000, 15000 * Math.pow(2, progressFailures)));
            }
        }
        function queueRemoteProgress(cur, dur) {
            pendingProgress = {position:Math.min(cur,dur), duration:dur, sequence:++progressSequence};
            flushRemoteProgress();
        }
        window.addEventListener('online', () => {
            if (progressRetry) clearTimeout(progressRetry);
            progressRetry = null; progressFailures = 0; flushRemoteProgress();
        });
        function savePlaybackPosition(force = false) {
            if (!SHARE_ID || !Number.isFinite(video.duration) || video.duration <= 0
                || Date.now() < resumeOfferUntil || remoteResume === null) return;
            const cur = video.currentTime, dur = video.duration;
            if (remoteResume && PLAYBACK_TOKEN.startsWith('s/')) {
                if (cur <= 5 || (!force && Date.now() - lastRemoteSave < 9000)) return;
                lastRemoteSave = Date.now();
                queueRemoteProgress(cur, dur);
                return;
            }
            if (resumeConnectionFailed && PLAYBACK_TOKEN.startsWith('s/') && cur > 5) {
                queueRemoteProgress(cur, dur);
            }
            try {
                if (cur > 5 && cur < dur - 15) {
                    localStorage.setItem(RESUME_STORAGE_KEY, JSON.stringify({time:Math.floor(cur), duration:Math.floor(dur), savedAt:Date.now()}));
                } else if (cur >= dur - 15) localStorage.removeItem(RESUME_STORAGE_KEY);
            } catch (_) {}
        }
        async function checkResumePosition() {
            if (resumeChecked || !SHARE_ID || !Number.isFinite(video.duration)) return;
            resumeChecked = true;
            let savedTime = null, savedDuration = null;
            if (PLAYBACK_TOKEN.startsWith('s/')) {
                try {
                    const response = await fetch(getPlaybackEndpoint('progress'), {cache:'no-store', signal:AbortSignal.timeout(4000)});
                    if (!response.ok) throw new Error();
                    const data = await response.json();
                    remoteResume = data.enabled === true;
                    if (remoteResume && data.progress) {
                        savedTime = data.progress.position; savedDuration = data.progress.duration;
                    }
                } catch (_) { remoteResume = false; resumeConnectionFailed = true; }
            } else remoteResume = false;
            if (Number.isFinite(playerConfig.startTime) && playerConfig.startTime > 0) return;
            if (!remoteResume) {
                try {
                    const data = JSON.parse(localStorage.getItem(RESUME_STORAGE_KEY) || 'null');
                    if (data && Date.now() - data.savedAt >= 0 && Date.now() - data.savedAt <= RESUME_MAX_AGE) {
                        savedTime = data.time; savedDuration = data.duration;
                    }
                } catch (_) {}
            }
            if (!Number.isFinite(savedTime) || savedTime <= 5 || savedTime >= video.duration - 15
                || !Number.isFinite(savedDuration) || Math.abs(savedDuration - video.duration) > Math.max(5, video.duration * .02)) return;
            const m = Math.floor(savedTime / 60), sec = String(Math.floor(savedTime % 60)).padStart(2, '0');
            resumeOfferUntil = Date.now() + 6500;
            showQualityToast(window.AVi18n.t('استئناف المشاهدة من') + ' ' + m + ':' + sec,
                'info', 6000, () => { resumeOfferUntil = 0; video.currentTime = savedTime; },
                window.AVi18n.t('استئناف'));
        }

        // ─── Pause Promo Banner Logic ─────────────────────────────────────────
        const pauseBannerCard = document.getElementById('pause-banner-card');
        const btnBannerClose = document.getElementById('btn-banner-close');
        let pauseBannerDismissed = false;

        if (btnBannerClose && pauseBannerCard) {
            btnBannerClose.addEventListener('click', (e) => {
                e.stopPropagation();
                pauseBannerDismissed = true;
                pauseBannerCard.classList.add('hidden');
            });
        }

        // ─── Autoplay & Custom Start Time ─────────────────────────────────────
        if (playerConfig && playerConfig.autoPlay) {
            video.play().catch(() => {
                video.muted = true;
                video.play().catch(() => {});
            });
        }

        if (playerConfig && Number.isFinite(playerConfig.startTime) && playerConfig.startTime > 0) {
            video.addEventListener('loadedmetadata', () => {
                if (playerConfig.startTime > 0 && playerConfig.startTime < (video.duration || Infinity)) {
                    video.currentTime = playerConfig.startTime;
                }
            }, { once: true });
        }

        // ─── Dynamic Anti-Piracy Watermark Shifting ───────────────────────────
        const watermarkEl = document.getElementById('player-watermark');
        if (watermarkEl) {
            const wmCorners = [
                { top: '24px', left: '24px', right: 'auto', bottom: 'auto' },
                { top: '24px', right: '24px', left: 'auto', bottom: 'auto' },
                { bottom: '85px', right: '24px', left: 'auto', top: 'auto' },
                { bottom: '85px', left: '24px', right: 'auto', top: 'auto' },
            ];
            let wmIndex = 0;
            setInterval(() => {
                wmIndex = (wmIndex + 1) % wmCorners.length;
                Object.assign(watermarkEl.style, wmCorners[wmIndex]);
            }, 40000);
        }

        const skipOutroBtn = document.getElementById('btn-skip-outro');
        const outroSeconds = Number.isFinite(playerConfig.skipOutroSeconds) ? playerConfig.skipOutroSeconds : 0;
        if (skipOutroBtn) skipOutroBtn.addEventListener('click', event => {
            event.stopPropagation();
            if (playerConfig.nextEpisodeUrl) triggerNextEpisode();
            else if (Number.isFinite(video.duration)) video.currentTime = Math.max(0, video.duration - 0.1);
            skipOutroBtn.classList.add('hidden');
        });

        // ─── Next Episode Auto-Play Logic ─────────────────────────────────────
        const nextCard = document.getElementById('next-episode-card');
        const nextCountdown = document.getElementById('next-countdown-text');
        const nextPlayBtn = document.getElementById('btn-next-play-now');
        const nextCancelBtn = document.getElementById('btn-next-cancel');
        let nextCancelled = false;
        let nextTriggered = false;
