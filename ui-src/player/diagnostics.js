function initDiagnostics() {
        const panel = document.getElementById('player-diagnostics-panel');
        const closeBtn = document.getElementById('btn-diag-close');
        if (!panel) return;

        if (closeBtn) {
            closeBtn.addEventListener('click', () => {
                panel.classList.add('hidden');
                diagnosticsVisible = false;
            });
        }

        // Toggle on 'D' keypress (unless in text inputs) or Ctrl+Shift+D
        window.addEventListener('keydown', (e) => {
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.isContentEditable) return;
            if ((e.key === 'd' || e.key === 'D') && !e.ctrlKey && !e.altKey && !e.metaKey) {
                toggleDiagnostics();
            } else if (e.ctrlKey && e.shiftKey && (e.key === 'D' || e.key === 'd')) {
                toggleDiagnostics();
            }
        });

        if (diagnosticsInterval) clearInterval(diagnosticsInterval);
        diagnosticsInterval = setInterval(updateDiagnostics, 1000);
    }

    function toggleDiagnostics() {
        const panel = document.getElementById('player-diagnostics-panel');
        if (!panel) return;
        diagnosticsVisible = !diagnosticsVisible;
        panel.classList.toggle('hidden', !diagnosticsVisible);
        if (diagnosticsVisible) updateDiagnostics();
    }

    function updateDiagnostics() {
        const panel = document.getElementById('player-diagnostics-panel');
        if (!panel || panel.classList.contains('hidden')) return;

        const video = document.getElementById('video-element');
        const modeEl = document.getElementById('diag-mode');
        const reqEl = document.getElementById('diag-req-quality');
        const playEl = document.getElementById('diag-play-quality');
        const estBwEl = document.getElementById('diag-est-bw');
        const variantBitrateEl = document.getElementById('diag-variant-bitrate');
        const bufferEl = document.getElementById('diag-buffer');
        const snEl = document.getElementById('diag-sn');
        const dtEl = document.getElementById('diag-download-time');
        const dropEl = document.getElementById('diag-dropped-frames');
        const stallsEl = document.getElementById('diag-stalls');
        const sessionEl = document.getElementById('diag-session');

        if (modeEl) {
            modeEl.textContent = selectedQualityIndex === -1 ? 'Auto (ABR)' : `Manual (${getQualityShortLabel(selectedQualityIndex)})`;
        }
        if (reqEl) {
            reqEl.textContent = selectedQualityIndex === -1 ? 'Auto' : getQualityShortLabel(selectedQualityIndex);
        }
        if (playEl) {
            const actualLvl = hls?.levels?.[actualQualityIndex];
            playEl.textContent = actualLvl ? `${actualLvl.height}p (${actualLvl.width}x${actualLvl.height})` : '-';
        }
        if (estBwEl) {
            const bw = (hls?.bandwidthEstimate > 0) ? hls.bandwidthEstimate : ewmaBandwidthBps;
            estBwEl.textContent = bw > 0 ? `${(bw / 1000000).toFixed(2)} Mbps` : '-';
        }
        if (variantBitrateEl) {
            const actualLvl = hls?.levels?.[actualQualityIndex];
            const br = actualLvl?.bitrate || actualLvl?.averageBitrate || lastFragStats.bitrateBps;
            variantBitrateEl.textContent = br > 0 ? `${(br / 1000000).toFixed(2)} Mbps` : '-';
        }
        if (bufferEl) {
            const fb = getForwardBuffer(video);
            bufferEl.textContent = `${fb.toFixed(2)}s`;
        }
        if (snEl) {
            snEl.textContent = (lastFragStats.sn !== undefined && lastFragStats.sn !== 0) ? String(lastFragStats.sn) : '-';
        }
        if (dtEl) {
            dtEl.textContent = lastFragStats.downloadTimeMs ? `${lastFragStats.downloadTimeMs} ms` : '-';
        }
        if (dropEl && video) {
            if (typeof video.getVideoPlaybackQuality === 'function') {
                const q = video.getVideoPlaybackQuality();
                dropEl.textContent = String(q.droppedVideoFrames || 0);
            }
        }
        if (stallsEl) {
            stallsEl.textContent = String(stallCount);
        }
        if (sessionEl) {
            sessionEl.textContent = PLAYBACK_TOKEN.startsWith('s/') ? 'Active (Session)' : 'Active (Token)';
        }
    }

    // Expose for debugging if needed
    window.selectSubtitle = selectSubtitle;
    window.selectQuality = selectQuality;
    window.setSpeed = setSpeed;
    window.toggleDiagnostics = toggleDiagnostics;
