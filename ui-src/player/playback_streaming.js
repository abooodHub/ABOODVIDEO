initSubtitleSize(container);
        populateSubtitlesMenu();
        video.textTracks.addEventListener?.('addtrack', () => syncSubtitleModes(video));

        if (window.Hls && Hls.isSupported()) {
            hls = new Hls({
                capLevelToPlayerSize: true,
                autoStartLoad: true,
                abrEwmaDefaultEstimate: initialBandwidthEstimate(navigator.connection),
                renderTextTracksNatively: false,
                maxBufferLength: (navigator.deviceMemory && navigator.deviceMemory <= 4) ? 20 : 30,
                maxMaxBufferLength: (navigator.deviceMemory && navigator.deviceMemory <= 4) ? 40 : 60,
                backBufferLength: (navigator.deviceMemory && navigator.deviceMemory <= 4) ? 10 : 30,
                maxBufferSize: (navigator.deviceMemory && navigator.deviceMemory <= 4) ? 32 * 1024 * 1024 : 60 * 1024 * 1024
            });
            window.hls = hls;
            hls.loadSource(masterUrl);
            hls.attachMedia(video);
            let policyRefreshTimer = 0;
            let policyRefreshBusy = false;
            let restoredManifestTime = null;
            let restoredManifestWasPlaying = false;
            let knownPolicySignature = JSON.stringify({
                available: playerConfig.playbackPolicy?.availableQualities || [],
                locked: playerConfig.playbackPolicy?.lockedQualities || [],
            });

            async function refreshEmbeddedEntitlement() {
                if (!playerConfig.embedParentOrigin || document.visibilityState === 'hidden' || policyRefreshBusy) return;
                policyRefreshBusy = true;
                try {
                    const policyUrl = masterUrl.replace(/master\.m3u8(?:\?.*)?$/, 'policy');
                    const response = await fetch(policyUrl, { credentials: 'same-origin', cache: 'no-store' });
                    if (!response.ok) return;
                    const next = await response.json();
                    const signature = JSON.stringify({ available: next.availableQualities || [], locked: next.lockedQualities || [] });
                    if (signature === knownPolicySignature) return;
                    const previousAvailable = JSON.stringify(playerConfig.playbackPolicy?.availableQualities || []);
                    playerConfig.playbackPolicy = next;
                    knownPolicySignature = signature;
                    if (previousAvailable !== JSON.stringify(next.availableQualities || [])) {
                        restoredManifestTime = Number.isFinite(video.currentTime) ? video.currentTime : 0;
                        restoredManifestWasPlaying = !video.paused;
                        hls.loadSource(masterUrl);
                    } else {
                        populateQualityMenu(hls.levels);
                    }
                } catch (_) {
                    // The next periodic read retries; media authorization remains server-side.
                } finally {
                    policyRefreshBusy = false;
                }
            }

            function restorePlaybackPositionAfterManifest() {
                if (restoredManifestTime === null) return;
                const position = restoredManifestTime;
                const resume = restoredManifestWasPlaying;
                let attempts = 0;
                let timer = null;
                let restored = false;
                const restore = () => {
                    if (restored) return;
                    attempts += 1;
                    if (video.readyState >= 1 && Number.isFinite(video.duration)
                        && video.duration > position) {
                        try {
                            video.currentTime = position;
                            if (resume) video.play().catch(() => {});
                            restored = true;
                        } catch (_) {
                            // Keep waiting for the replacement MediaSource to become seekable.
                        }
                        if (restored) {
                            if (timer !== null) window.clearInterval(timer);
                            video.removeEventListener('loadedmetadata', restore);
                            restoredManifestTime = null;
                            restoredManifestWasPlaying = false;
                            return;
                        }
                    }
                    if (attempts >= 100 && timer !== null) {
                        window.clearInterval(timer);
                        timer = null;
                    }
                };
                video.addEventListener('loadedmetadata', restore, { once: true });
                timer = window.setInterval(restore, 100);
                restore();
            }

            hls.on(Hls.Events.MANIFEST_PARSED, (event, data) => {
                populateQualityMenu(hls.levels);
                populateAudioMenu(hls.audioTracks || []);
                hls.subtitleDisplay = false;
                hls.subtitleTrack = -1;
                syncSubtitleModes(video);
                if (restoredManifestTime !== null) {
                    restorePlaybackPositionAfterManifest();
                }
            });

            if (Hls.Events.AUDIO_TRACKS_UPDATED) {
                hls.on(Hls.Events.AUDIO_TRACKS_UPDATED, () => populateAudioMenu(hls.audioTracks || []));
            }
            if (Hls.Events.AUDIO_TRACK_SWITCHED) {
                hls.on(Hls.Events.AUDIO_TRACK_SWITCHED, () => populateAudioMenu(hls.audioTracks || []));
            }

            if (playerConfig.embedParentOrigin) {
                policyRefreshTimer = window.setInterval(refreshEmbeddedEntitlement, 30000);
                document.addEventListener('visibilitychange', refreshEmbeddedEntitlement);
                window.addEventListener('beforeunload', () => {
                    window.clearInterval(policyRefreshTimer);
                    document.removeEventListener('visibilitychange', refreshEmbeddedEntitlement);
                }, { once: true });
            }

            hls.on(Hls.Events.LEVEL_SWITCHED, (event, data) => {
                actualQualityIndex = data.level;
                const badge = document.querySelector('.live-quality');
                if (badge) badge.textContent = getQualityShortLabel(data.level);
                if (!isQualitySwitching) {
                    updateQualityMenuSelection(data.level);
                }
            });

            if (Hls.Events && Hls.Events.FRAG_LOADED) {
                hls.on(Hls.Events.FRAG_LOADED, (event, data) => {
                    if (!data?.frag) return;
                    const stats = data.frag.stats || data.stats || {};
                    const bytes = data.payload?.byteLength || stats.loaded || stats.total || 0;
                    fragmentBytes += bytes;
                    const height = qualityTier(hls?.levels?.[data.frag.level] || {});
                    if (bytes > 0 && data.frag.type === 'main' && [360,480,720,1080,1440,2160].includes(height)) {
                        const label = height + 'p';
                        qualityBytes[label] = (qualityBytes[label] || 0) + bytes;
                    }
                    // A requested fragment can finish after the pause event has already flushed.
                    if (started && video.paused) {
                        clearTimeout(pausedFlush);
                        pausedFlush = setTimeout(() => { if (video.paused) flushWatch(true); }, 750);
                    }
                    const dtMs = (stats.loading?.end ?? stats.tload) -
                        (stats.loading?.start ?? stats.trequest ?? stats.tfirst);
                    if (!Number.isFinite(dtMs) || dtMs <= 0 || !bytes) return;
                    const dtSec = Math.max(dtMs / 1000, 0.05);
                    const throughputBps = (bytes * 8) / dtSec;

                    if (ewmaBandwidthBps === 0) {
                        ewmaBandwidthBps = throughputBps;
                    } else {
                        ewmaBandwidthBps = 0.7 * ewmaBandwidthBps + 0.3 * throughputBps;
                    }

                    const lvl = hls.levels?.[data.frag.level];
                    const variantBitrateBps = (lvl?.bitrate) || (lvl?.averageBitrate) || 0;

                    lastFragStats = {
                        bytes: bytes,
                        downloadTimeMs: Math.round(dtMs),
                        throughputBps: throughputBps,
                        sn: data.frag.sn,
                        bitrateBps: variantBitrateBps
                    };

                    evaluateQualityHealth();
                });
            }

            if (Hls.Events && Hls.Events.FRAG_CHANGED) {
                hls.on(Hls.Events.FRAG_CHANGED, (event, data) => {
                    if (!data || !data.frag) return;
                    actualQualityIndex = data.frag.level;
                    if (pendingQualityIndex !== null && data.frag.level === pendingQualityIndex) {
                        clearQualitySwitchTimer();
                        if (!video.paused && manualSwitchTimestamp) {
                            const height = qualityTier(hls.levels[data.frag.level] || {});
                            sendPlaybackMetric('switch', Date.now() - manualSwitchTimestamp, null,
                                [360,480,720,1080,1440,2160].includes(height) ? height + 'p' : null);
                        }
                        const targetShort = getQualityShortLabel(pendingQualityIndex);
                        pendingQualityIndex = null;
                        isQualitySwitching = false;
                        currentQoEState = QoEState.STABLE;
                        updateQualityMenuSelection(data.frag.level, `${targetShort} ✓`);
                        showQualityToast(`${targetShort} ✓`, false, 3000);
                    } else if (selectedQualityIndex === -1) {
                        updateQualityMenuSelection(data.frag.level);
                    }
                });
            }

            video.addEventListener('waiting', () => {
                handlePlaybackStall();
            });

            video.addEventListener('playing', () => {
                if (stallTimer) {
                    clearTimeout(stallTimer);
                    stallTimer = null;
                }
                stallStartTime = null;
            });

            let fatalRecoveryAttempts = { network: 0, media: 0 };
            const reportedHlsErrors = new Map();
            if (Hls.Events && Hls.Events.ERROR) {
                hls.on(Hls.Events.ERROR, (event, data) => {
                    if (!data) return;
                    const detail = String(data.details || '').toLowerCase();
                    const reason = detail.includes('timeout') ? 'timeout' :
                        detail.includes('manifest') ? 'manifest' :
                        detail.includes('frag') ? 'fragment' :
                        data.type === Hls.ErrorTypes?.NETWORK_ERROR ? 'network' :
                        data.type === Hls.ErrorTypes?.MEDIA_ERROR ? 'media' : 'other';
                    if (data.fatal || /^(manifest|fragment|timeout)$/.test(reason)) {
                        const now = Date.now();
                        if (now - (reportedHlsErrors.get(reason) || 0) >= 30000) {
                            reportedHlsErrors.set(reason, now);
                            const height = qualityTier(hls.levels?.[actualQualityIndex] || {});
                            sendPlaybackMetric('hls_error', 0, reason,
                                [360,480,720,1080,1440,2160].includes(height) ? height + 'p' : null);
                        }
                    }
                    if (data.details === 'bufferStalledError') {
                        handlePlaybackStall();
                    } else if (data.fatal) {
                        handleFatalHlsError(data);
                    }
                });
            }

            function handleFatalHlsError(data) {
                console.warn("HLS Fatal Error encountered:", data);
                const errorType = data.type;
                if (errorType === (Hls.ErrorTypes && Hls.ErrorTypes.NETWORK_ERROR)) {
                    fatalRecoveryAttempts.network++;
                    if (fatalRecoveryAttempts.network <= 2) {
                        console.warn(`HLS Network Error, attempting recovery ${fatalRecoveryAttempts.network}/2...`);
                        hls.startLoad();
                        return;
                    }
                } else if (errorType === (Hls.ErrorTypes && Hls.ErrorTypes.MEDIA_ERROR)) {
                    fatalRecoveryAttempts.media++;
                    if (fatalRecoveryAttempts.media <= 2) {
                        console.warn(`HLS Media Error, recovering media error ${fatalRecoveryAttempts.media}/2...`);
                        hls.recoverMediaError();
                        return;
                    }
                }
                showFatalPlaybackError(window.AVi18n.t("حدث خطأ أثناء تحميل البث أو انقطع الاتصال بالخادم."));
            }

            function showFatalPlaybackError(msg) {
                let errOverlay = document.getElementById('player-fatal-error');
                if (!errOverlay) {
                    errOverlay = document.createElement('div');
                    errOverlay.id = 'player-fatal-error';
                    errOverlay.className = 'player-fatal-error';
                    container.appendChild(errOverlay);
                }
                errOverlay.innerHTML = window.AVi18n.tpl`
                    <div class="player-error-content">
                        <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="#ef4444" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <circle cx="12" cy="12" r="10"></circle>
                            <line x1="12" y1="8" x2="12" y2="12"></line>
                            <line x1="12" y1="16" x2="12.01" y2="16"></line>
                        </svg>
                        <p class="player-error-message">${msg}</p>
                        <button type="button" class="player-retry-btn" id="btn-player-retry">
                            إعادة المحاولة
                        </button>
                    </div>
                `;
                errOverlay.classList.remove('hidden');
                const retryBtn = document.getElementById('btn-player-retry');
                if (retryBtn) {
                    retryBtn.addEventListener('click', () => {
                        errOverlay.classList.add('hidden');
                        fatalRecoveryAttempts = { network: 0, media: 0 };
                        if (hls && typeof hls.loadSource === 'function') {
                            try {
                                hls.destroy();
                            } catch (_) {}
                            initHLS();
                        } else {
                            window.location.reload();
                        }
                    });
                }
            }

            function handlePlaybackStall() {
                // In Auto mode: let ABR adapt silently, no warning
                if (selectedQualityIndex === -1) return;

                const now = Date.now();
                if (!stallStartTime) {
                    stallStartTime = now;
                }

                // If currently switching or within 8s grace period, postpone stall warning until grace period ends
                let checkDelay = 2500;
                if (isQualitySwitching || (now - manualSwitchTimestamp < SWITCH_GRACE_PERIOD_MS)) {
                    const remainingGrace = SWITCH_GRACE_PERIOD_MS - (now - manualSwitchTimestamp);
                    checkDelay = Math.max(2500, remainingGrace + 500);
                }

                if (!stallTimer) {
                    stallTimer = setTimeout(() => {
                        const forwardBuffer = getForwardBuffer(video);
                        const elapsedStall = (Date.now() - stallStartTime) / 1000;

                        if (elapsedStall >= 2.4 && forwardBuffer < 2.0 && selectedQualityIndex !== -1 && !video.paused) {
                            stallCount++;
                            currentQoEState = QoEState.STALLED;
                            // LEVEL 2 Warning with [العودة إلى تلقائي] action button
                            showQualityToast(
                                window.AVi18n.t('الاتصال غير كافٍ لهذه الجودة'),
                                'error',
                                8000,
                                () => selectQuality(-1),
                                window.AVi18n.t('العودة إلى تلقائي')
                            );
                        }
                        stallTimer = null;
                    }, checkDelay);
                }
            }

            // Periodic stall watchdog
            setInterval(() => {
                if (video && !video.paused && video.readyState < 3 && selectedQualityIndex !== -1) {
                    handlePlaybackStall();
                }
            }, 1000);

            function evaluateQualityHealth() {
                // In Auto mode: let ABR handle adaptation silently
                if (selectedQualityIndex === -1) {
                    consecutiveLowBwCount = 0;
                    return;
                }

                // Within 8-second grace period after manual switch: suppress warnings
                const now = Date.now();
                if (isQualitySwitching || (now - manualSwitchTimestamp < SWITCH_GRACE_PERIOD_MS)) {
                    return;
                }

                const lvl = hls?.levels?.[selectedQualityIndex];
                const variantBitrate = (lvl?.bitrate) || (lvl?.averageBitrate) || 0;
                const estBw = (hls?.bandwidthEstimate > 0) ? hls.bandwidthEstimate : ewmaBandwidthBps;

                if (variantBitrate > 0 && estBw > 0 && estBw < 1.20 * variantBitrate) {
                    consecutiveLowBwCount++;
                } else {
                    consecutiveLowBwCount = 0;
                    if (currentQoEState === QoEState.DEGRADED) {
                        currentQoEState = QoEState.STABLE;
                    }
                }

                // LEVEL 1: Bandwidth repeatedly low for >= 2 consecutive segments while playing
                if (consecutiveLowBwCount >= 2 && !video.paused && currentQoEState === QoEState.STABLE) {
                    currentQoEState = QoEState.DEGRADED;
                    showQualityToast(window.AVi18n.t('قد لا يكون الاتصال مستقراً لهذه الجودة'), 'warn', 5000);
                }
            }
        } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
            // Native Safari HLS
            isNativeHLS = true;
            video.src = masterUrl;
            populateQualityMenu([]);
        }

        // Controls Visibility
