let requestedAt = null, playingAt = null, stalledAt = null;
        const device = /iPad|Tablet/i.test(navigator.userAgent) ? 'tablet' :
            /Mobi|Android|iPhone/i.test(navigator.userAgent) ? 'mobile' : 'desktop';
        function qualityEvent(kind, ms = 0) {
            if (!PLAYBACK_TOKEN.startsWith('s/')) return;
            fetch(getPlaybackEndpoint('qoe'), {method:'POST', keepalive:true,
                headers:{'Content-Type':'application/json'},
                body:JSON.stringify({kind, milliseconds:Math.min(3600000, Math.max(0, Math.round(ms))), device})
            }).catch(() => {});
        }
        function flushQuality() {
            if (playingAt !== null) {
                qualityEvent('playing', performance.now() - playingAt);
                playingAt = null;
            }
            if (stalledAt !== null) {
                qualityEvent('stall', performance.now() - stalledAt);
                stalledAt = null;
            }
        }
        video.addEventListener('play', () => { if (!started) requestedAt = performance.now(); });
        video.addEventListener('playing', () => {
            if (requestedAt !== null) {
                qualityEvent('startup', performance.now() - requestedAt);
                requestedAt = null;
            }
            if (stalledAt !== null) flushQuality();
            playingAt ??= performance.now();
        });
        video.addEventListener('waiting', () => {
            if (started && !video.seeking && !video.paused && stalledAt === null) {
                flushQuality();
                stalledAt = performance.now();
            }
        });
        for (const e of ['pause','seeking','ended']) video.addEventListener(e, flushQuality);
        video.addEventListener('error', () => qualityEvent('error'));
        window.addEventListener('pagehide', flushQuality);
        setInterval(() => {
            if (playingAt !== null) {
                qualityEvent('playing', performance.now() - playingAt);
                playingAt = performance.now();
            }
        }, 10000);
        function flushWatch(stop = false) {
            if (!started) return;
            const now = performance.now();
            const seconds = playingSince === null ? 0 : (now - playingSince) / 1000;
            playingSince = stop || playingSince === null ? null : now;
            if (seconds > 0 || fragmentBytes > 0) trackAnalytics('heartbeat', seconds);
        }
        video.addEventListener('playing', () => {
            playingSince ??= performance.now();
            if (!started) {
                started = true;
                trackAnalytics('start');
            }
        });
        for (const event of ['waiting','seeking','pause','ended']) {
            video.addEventListener(event, () => flushWatch(true));
        }
        video.addEventListener('seeked', () => {
            if (!video.paused && video.readyState >= 3) playingSince ??= performance.now();
        });
        window.addEventListener('pagehide', () => flushWatch(true));
        setInterval(() => { if (!video.paused || fragmentBytes) flushWatch(); }, 10000);
