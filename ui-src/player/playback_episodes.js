function triggerNextEpisode() {
            if (nextTriggered || nextCancelled) return;
            const nextUrl = playerConfig.nextEpisodeUrl;
            if (nextUrl) {
                const url = new URL(nextUrl, window.location.origin);
                if (url.origin === window.location.origin && url.pathname.includes('/watch/')) {
                    nextTriggered = true;
                    window.location.assign(url.href);
                    return;
                }
            }
            nextTriggered = true;
            try {
                if (playerConfig.embedParentOrigin && window.parent !== window) {
                    window.parent.postMessage({ type: 'ABOODVIDEO_NEXT_EPISODE' }, playerConfig.embedParentOrigin);
                }
            } catch (_) {}
            if (nextCard) nextCard.classList.add('hidden');
        }

        if (nextPlayBtn) nextPlayBtn.addEventListener('click', (e) => { e.stopPropagation(); triggerNextEpisode(); });
        if (nextCancelBtn) nextCancelBtn.addEventListener('click', (e) => { e.stopPropagation(); nextCancelled = true; if (nextCard) nextCard.classList.add('hidden'); });

        let lastWpProgressAt = 0;
        function sendWpProgress() {
            const target = playerConfig.embedParentOrigin;
            if (!target || window.parent === window || !Number.isFinite(video.duration) || video.duration <= 0) return;
            window.parent.postMessage({
                type: 'ABOODVIDEO_PROGRESS', position: video.currentTime, duration: video.duration,
            }, target);
        }
        window.addEventListener('message', event => {
            if (!playerConfig.embedParentOrigin || event.source !== window.parent
                || event.origin !== playerConfig.embedParentOrigin || !event.data
                || event.data.type !== 'ABOODVIDEO_RESUME_AT') return;
            const position = Number(event.data.position);
            if (Number.isFinite(position) && position >= 0 && (!Number.isFinite(video.duration) || position < video.duration)) {
                video.currentTime = position;
            }
        });
        video.addEventListener('loadedmetadata', () => {
            if (playerConfig.embedParentOrigin && window.parent !== window) {
                window.parent.postMessage({ type: 'ABOODVIDEO_PLAYER_READY', duration: Number(video.duration) || 0 }, playerConfig.embedParentOrigin);
            }
        }, { once: true });

        video.addEventListener('timeupdate', () => {
            const now = Date.now();
            if (now - lastSaveTime > 4000) {
                lastSaveTime = now;
                savePlaybackPosition();
            }
            if (now - lastWpProgressAt >= 15000) {
                lastWpProgressAt = now;
                sendWpProgress();
            }
            if (skipOutroBtn) {
                const remaining = video.duration - video.currentTime;
                const show = outroSeconds > 0 && Number.isFinite(video.duration)
                    && video.duration > outroSeconds + 10 && remaining > 0 && remaining <= outroSeconds;
                skipOutroBtn.classList.toggle('hidden', !show);
            }
            if (nextCard && !nextCancelled && !nextTriggered && Number.isFinite(video.duration) && video.duration > 30) {
                const remaining = video.duration - video.currentTime;
                if (remaining <= 15 && remaining > 0.5) {
                    nextCard.classList.remove('hidden');
                    if (nextCountdown) nextCountdown.textContent = window.AVi18n.tpl`تبدأ خلال ${Math.ceil(remaining)} ثوانٍ`;
                } else if (remaining <= 0.5) {
                    triggerNextEpisode();
                } else {
                    nextCard.classList.add('hidden');
                }
            }
        });

        video.addEventListener('ended', () => {
            if (nextCard && !nextCancelled) triggerNextEpisode();
        });

        video.addEventListener('pause', () => {
            savePlaybackPosition(true);
            sendWpProgress();
            if (playerConfig && playerConfig.hasPauseBanner && !pauseBannerDismissed && pauseBannerCard) {
                if (video.currentTime > 5 && video.currentTime < (video.duration || Infinity) - 15) {
                    pauseBannerCard.classList.remove('hidden');
                }
            }
        });

        video.addEventListener('play', () => {
            checkResumePosition();
            if (pauseBannerCard) {
                pauseBannerCard.classList.add('hidden');
            }
        });

        video.addEventListener('loadedmetadata', checkResumePosition);
        window.addEventListener('pagehide', () => savePlaybackPosition(true));
        window.addEventListener('beforeunload', () => savePlaybackPosition(true));

        let previewLayout = null;
        let previewImage = null;
        let previewRequested = false;
        let hoverTime = null;
