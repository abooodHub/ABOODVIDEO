function updateVolIcons() {
            if (!volHigh || !volMute) return;
            const isMuted = (video.muted || video.volume === 0);
            if (isMuted) {
                volHigh.classList.add('hidden');
                volHigh.style.display = 'none';
                volMute.classList.remove('hidden');
                volMute.style.display = '';
                if (muteBtn) muteBtn.setAttribute('title', window.AVi18n.t('إلغاء كتم الصوت (M)'));
            } else {
                volHigh.classList.remove('hidden');
                volHigh.style.display = '';
                volMute.classList.add('hidden');
                volMute.style.display = 'none';
                if (muteBtn) muteBtn.setAttribute('title', window.AVi18n.t('كتم الصوت (M)'));
            }
        }

        // Fullscreen
        if (fsBtn) {
            fsBtn.addEventListener('click', async () => {
                try {
                    if (!document.fullscreenElement) {
                        if (container.requestFullscreen) await container.requestFullscreen();
                        else if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();
                    } else if (document.exitFullscreen) await document.exitFullscreen();
                } catch (_) { /* Browser may disallow fullscreen; playback is unaffected. */ }
            });
            document.addEventListener('fullscreenchange', () => {
                const isFs = !!document.fullscreenElement;
                const iconFsEnter = document.getElementById('icon-fs-enter');
                const iconFsExit = document.getElementById('icon-fs-exit');
                if (iconFsEnter) {
                    iconFsEnter.classList.toggle('hidden', isFs);
                    iconFsEnter.style.display = isFs ? 'none' : '';
                }
                if (iconFsExit) {
                    iconFsExit.classList.toggle('hidden', !isFs);
                    iconFsExit.style.display = isFs ? '' : 'none';
                }
                if (fsBtn) fsBtn.setAttribute('title', isFs ? window.AVi18n.t('الخروج من ملء الشاشة (F)') : window.AVi18n.t('ملء الشاشة (F)'));
            });
        }

        // PiP
        if (pipBtn) {
            if (document.pictureInPictureEnabled) {
                pipBtn.addEventListener('click', async () => {
                    if (document.pictureInPictureElement) {
                        await document.exitPictureInPicture();
                    } else {
                        await video.requestPictureInPicture();
                    }
                });
            } else {
                pipBtn.classList.add('hidden');
            }
        }

        // Keyboard Shortcuts
        window.addEventListener('keydown', (e) => {
            if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || e.target.isContentEditable) return;
            if (e.key === 'Escape' && !document.fullscreenElement && document.body.classList.contains('cinema-mode')) theater?.click();
            if (['input','textarea','select'].includes(document.activeElement.tagName.toLowerCase())) return;
            if (e.key?.toLowerCase() === 't' && theater && !e.repeat && !document.fullscreenElement) theater.click();
            if (document.activeElement.tagName === 'BUTTON' && (e.key === ' ' || e.target.closest('#player-menu-panel'))) return;
            if (e.key === ' ' || e.key === 'k' || e.key === 'K') { e.preventDefault(); togglePlay(); }
            if (e.key === 'f' || e.key === 'F') { if (fsBtn) { e.preventDefault(); fsBtn.click(); } }
            if (e.key === 'm' || e.key === 'M') { if (muteBtn) { e.preventDefault(); muteBtn.click(); } }
            if (e.key === 'ArrowRight' && Number.isFinite(video.duration)) { e.preventDefault(); video.currentTime = Math.min(video.duration, video.currentTime + 5); }
            if (e.key === 'ArrowLeft') { e.preventDefault(); video.currentTime = Math.max(0, video.currentTime - 5); }
            if (e.key === 'ArrowUp') {
                e.preventDefault();
                video.volume = Math.min(1, video.volume + 0.1);
                if (volSlider) volSlider.value = video.volume;
                updateVolIcons();
            }
            if (e.key === 'ArrowDown') {
                e.preventDefault();
                video.volume = Math.max(0, video.volume - 0.1);
                if (volSlider) volSlider.value = video.volume;
                updateVolIcons();
            }
        });

        populateSpeedMenu();

        // Advanced Diagnostics Panel (QoE telemetry)
        initDiagnostics();

        // Track actual playing time, excluding seeks, pauses and rebuffering.
