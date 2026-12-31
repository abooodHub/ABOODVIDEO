function showControls() {
            if (!controls) return;
            controls.classList.remove('hidden');
            clearTimeout(controlsTimeout);
            if (!video.paused && !document.getElementById('player-menu-panel')?.classList.contains('is-open')) {
                controlsTimeout = setTimeout(() => {
                    if (container.querySelector('.player-menu-panel.is-open') || timeline?.hasAttribute('data-scrubbing')) return;
                    controls.classList.add('hidden');
                }, 3000);
            }
        }

        container.addEventListener('mousemove', showControls);
        container.addEventListener('touchstart', showControls, { passive: true });

        const theater = document.getElementById('btn-theater');
        theater?.addEventListener('click', () => {
            const expanded = document.body.classList.toggle('cinema-mode');
            theater.setAttribute('aria-pressed', String(expanded));
            showControls();
            requestAnimationFrame(paintTimeline);
        });
        container.addEventListener('focusin', showControls);
        // Play / Pause Toggle
        function togglePlay() {
            if (video.paused) {
                video.play();
            } else {
                video.pause();
            }
        }

        if (bigPlayBtn) bigPlayBtn.addEventListener('click', togglePlay);
        if (playBtn) playBtn.addEventListener('click', togglePlay);
        video.addEventListener('click', togglePlay);

        video.addEventListener('play', () => {
            playBtn?.setAttribute('aria-label', window.AVi18n.t('إيقاف مؤقت'));
            if (iconPlay) { iconPlay.classList.add('hidden'); iconPlay.style.display = 'none'; }
            if (iconPause) { iconPause.classList.remove('hidden'); iconPause.style.display = ''; }
            if (bigPlayBtn) { bigPlayBtn.classList.add('hidden'); bigPlayBtn.style.display = 'none'; }
            if (playBtn) playBtn.setAttribute('title', window.AVi18n.t('إيقاف مؤقت (Space/K)'));
            showControls();

        });

        video.addEventListener('pause', () => {
            playBtn?.setAttribute('aria-label', window.AVi18n.t('تشغيل'));
            if (iconPlay) { iconPlay.classList.remove('hidden'); iconPlay.style.display = ''; }
            if (iconPause) { iconPause.classList.add('hidden'); iconPause.style.display = 'none'; }
            if (bigPlayBtn) { bigPlayBtn.classList.remove('hidden'); bigPlayBtn.style.display = ''; }
            if (playBtn) playBtn.setAttribute('title', window.AVi18n.t('تشغيل (Space/K)'));
            showControls();
        });

        video.addEventListener('waiting', () => { if (spinner) spinner.classList.add('is-visible'); });
        video.addEventListener('stalled', () => { if (spinner) spinner.classList.add('is-visible'); });
        video.addEventListener('playing', () => { if (spinner) spinner.classList.remove('is-visible'); });
        video.addEventListener('canplay', () => { if (spinner) spinner.classList.remove('is-visible'); });

        // Timeline & Time update
        function paintTimeline() {
            if (!timeline || !progressBar || !bufferedBar) return;
            const width = timeline.clientWidth;
            if (!width) return;
            const height = timeline.clientHeight;
            const scale = window.devicePixelRatio || 1;
            for (const canvas of [bufferedBar, progressBar]) {
                const pixelWidth = Math.round(width * scale);
                const pixelHeight = Math.round(height * scale);
                if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
                    canvas.width = pixelWidth;
                    canvas.height = pixelHeight;
                }
            }
            const buffered = bufferedBar.getContext('2d');
            const played = progressBar.getContext('2d');
            buffered.clearRect(0, 0, bufferedBar.width, bufferedBar.height);
            played.clearRect(0, 0, progressBar.width, progressBar.height);
            const duration = video.duration;
            if (!Number.isFinite(duration) || duration <= 0) return;
            buffered.fillStyle = '#a9c5de';
            for (let i = 0; i < video.buffered.length; i++) {
                const start = Math.max(0, Math.min(duration, video.buffered.start(i)));
                const end = Math.max(start, Math.min(duration, video.buffered.end(i)));
                buffered.fillRect(start / duration * bufferedBar.width, 0, (end - start) / duration * bufferedBar.width, bufferedBar.height);
            }
            played.fillStyle = playerConfig.primaryColor || '#41e7c1';
            played.fillRect(0, 0, Math.max(0, Math.min(1, video.currentTime / duration)) * progressBar.width, progressBar.height);
            if (timeDisplay) timeDisplay.textContent = formatTime(video.currentTime) + ' / ' + formatTime(duration);
            timeline.style.setProperty('--played', Math.min(100, video.currentTime / duration * 100) + '%');
            timeline.setAttribute('aria-valuenow', String(Math.round(video.currentTime / duration * 100)));
            timeline.setAttribute('aria-valuetext', formatTime(video.currentTime) + ' / ' + formatTime(duration));
        }
        ['timeupdate', 'progress', 'seeking', 'seeked', 'durationchange', 'loadedmetadata'].forEach(name => video.addEventListener(name, paintTimeline));
        window.addEventListener('resize', paintTimeline);
        if (timeline && window.ResizeObserver) new ResizeObserver(paintTimeline).observe(timeline);
        paintTimeline();

        // Playback Resume Position
        const RESUME_STORAGE_KEY = "aboodvideo_resume_" + SHARE_ID;
        const RESUME_MAX_AGE = 30 * 24 * 60 * 60 * 1000;
        let resumeChecked = false, resumeOfferUntil = 0, lastSaveTime = 0;
        let remoteResume = null, progressSequence = 0, lastRemoteSave = 0;
        let resumeConnectionFailed = false, pendingProgress = null, progressSending = false, progressRetry = null;
        let progressFailures = 0;
