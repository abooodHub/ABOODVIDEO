function formatTime(seconds) {
        if (!seconds || isNaN(seconds)) return "00:00";
        const m = Math.floor(seconds / 60);
        const s = Math.floor(seconds % 60);
        return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
    }

    function trackAnalytics(eventType, dur = 0.0) {
        if (!PLAYBACK_TOKEN) return;
        const video = document.getElementById('video-element');

        // 1. Detect active quality label
        let qualityLabel = 'Auto';
        if (typeof hls !== 'undefined' && hls) {
            if (hls.currentLevel >= 0) {
                qualityLabel = getQualityShortLabel(hls.currentLevel);
            } else if (typeof actualQualityIndex !== 'undefined' && actualQualityIndex >= 0) {
                qualityLabel = getQualityShortLabel(actualQualityIndex);
            }
        }

        // 2. Detect device type
        const ua = navigator.userAgent || '';
        let deviceType = 'desktop';
        if (/iPad|Tablet|Android(?!.*Mobile)/i.test(ua)) {
            deviceType = 'tablet';
        } else if (/Mobi|Android|iPhone|iPod/i.test(ua)) {
            deviceType = 'mobile';
        }

        // 3. Detect referrer / embedding domain
        let referrer = '';
        try {
            referrer = document.referrer || (window.parent !== window ? (document.location.ancestorOrigins ? document.location.ancestorOrigins[0] : '') : '') || '';
        } catch (e) {
            referrer = '';
        }

        if (PLAYBACK_TOKEN.startsWith('s/') && Object.keys(qualityBytes).length) {
            const report = qualityBytes;
            qualityBytes = {};
            fetch(getPlaybackEndpoint('insights'), {method:'POST', keepalive:true,
                headers:{'Content-Type':'application/json'}, body:JSON.stringify({qualities:report})
            }).catch(() => {});
        }
        // Count HLS payload bytes once. Native playback does not expose fragment sizes.
        const received = fragmentBytes;
        fragmentBytes = 0;
        fetch(getPlaybackEndpoint('event'), {
            keepalive: true,
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                event: eventType,
                position: video ? video.currentTime : 0.0,
                duration: dur,
                bytes_received: received,
                quality: qualityLabel,
                device_type: deviceType,
                referrer: referrer
            })
        }).catch(() => {});
    }

    // ─── Advanced Diagnostics (Stats for Nerds / QoE Panel) ───────────────────
