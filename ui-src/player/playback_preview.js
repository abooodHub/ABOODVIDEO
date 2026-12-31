function paintPreview() {
            if (!previewEl || !previewLayout || !previewImage || hoverTime === null || !timeline) return;
            const { interval, count, columns, rows } = previewLayout;
            const frame = Math.max(0, Math.min(count - 1, Math.floor(hoverTime.time / interval)));
            const x = frame % columns, y = Math.floor(frame / columns);
            previewEl.style.backgroundImage = `url("${getPlaybackEndpoint('preview.webp')}")`;
            previewEl.style.backgroundSize = `${columns * 100}% ${rows * 100}%`;
            previewEl.style.backgroundPosition = `${columns > 1 ? x * 100 / (columns - 1) : 0}% ${rows > 1 ? y * 100 / (rows - 1) : 0}%`;
            previewEl.hidden = false;
            const width = previewEl.offsetWidth || 160;
            previewEl.style.left = `${Math.max(0, Math.min(timeline.clientWidth - width, hoverTime.x - width / 2))}px`;
        }
        function requestPreview() {
            if (previewRequested || !previewEl) return;
            previewRequested = true;
            fetch(getPlaybackEndpoint('preview.json'), { credentials: 'same-origin' })
                .then(response => response.ok ? response.json() : null)
                .then(layout => {
                    if (!layout || !Number.isFinite(layout.interval) || layout.interval < 1
                        || !Number.isInteger(layout.count) || layout.count < 1 || layout.count > 64
                        || layout.columns !== 8 || layout.rows !== 8) return;
                    previewLayout = layout;
                    const image = new Image();
                    image.onload = () => { previewImage = image; paintPreview(); };
                    image.src = getPlaybackEndpoint('preview.webp');
                }).catch(() => {});
        }
        if (timeline) {
            // Preview continuously while dragging, but request HLS fragments only on release.
            let dragId = null;
            timeline.addEventListener('pointerdown', e => {
                if (!e.isPrimary || e.button !== 0 || !Number.isFinite(video.duration)) return;
                dragId = e.pointerId;
                timeline.setPointerCapture(dragId);
                timeline.setAttribute('data-scrubbing', '');
                showControls();
                previewPosition(e);
            });
            timeline.addEventListener('pointerup', e => {
                if (e.pointerId !== dragId) return;
                const rect = timeline.getBoundingClientRect();
                if (rect.width && Number.isFinite(video.duration)) {
                    video.currentTime = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)) * video.duration;
                }
            });
            timeline.addEventListener('lostpointercapture', e => {
                if (dragId !== e.pointerId) return;
                dragId = null;
                timeline.removeAttribute('data-scrubbing');
                hidePreview();
                showControls();
            });
            timeline.addEventListener('keydown', (e) => {
                if (!Number.isFinite(video.duration)) return;
                if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
                    e.preventDefault();
                    video.currentTime = Math.max(0, Math.min(video.duration, video.currentTime + (e.key === 'ArrowRight' ? 5 : -5)));
                }
            });

            function previewPosition(e) {
                const rect = timeline.getBoundingClientRect();
                const pos = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                if (Number.isFinite(video.duration) && timeTooltip && tooltipCanvas) {
                    const targetTime = pos * video.duration;
                    hoverTime = { time: targetTime, x: pos * rect.width };
                    requestPreview();
                    paintPreview();
                    const label = formatTime(targetTime);
                    timeTooltip.textContent = label;
                    const scale = window.devicePixelRatio || 1;
                    const width = Math.round(rect.width * scale);
                    if (tooltipCanvas.width !== width || tooltipCanvas.height !== 34 * scale) {
                        tooltipCanvas.width = width;
                        tooltipCanvas.height = 34 * scale;
                    }
                    const ctx = tooltipCanvas.getContext('2d');
                    ctx.clearRect(0, 0, tooltipCanvas.width, tooltipCanvas.height);
                    ctx.font = `${12 * scale}px sans-serif`;
                    const boxWidth = ctx.measureText(label).width + 18 * scale;
                    const center = Math.max(boxWidth / 2, Math.min(width - boxWidth / 2, pos * width));
                    ctx.fillStyle = '#101b2c';
                    ctx.fillRect(center - boxWidth / 2, 0, boxWidth, 26 * scale);
                    ctx.fillStyle = '#fff';
                    ctx.textAlign = 'center';
                    ctx.fillText(label, center, 18 * scale);
                    tooltipCanvas.classList.add('is-visible');
                }
            }
            function hidePreview() {
                hoverTime = null;
                if (previewEl) previewEl.hidden = true;
                if (tooltipCanvas) tooltipCanvas.classList.remove('is-visible');
            }
            timeline.addEventListener('pointermove', previewPosition);
            timeline.addEventListener('pointerleave', () => { if (dragId === null) hidePreview(); });
        }

        // Volume & Mute
        if (volSlider) {
            volSlider.addEventListener('input', (e) => {
                video.volume = e.target.value;
                video.muted = (video.volume === 0);
                updateVolIcons();
            });
        }

        if (muteBtn) {
            muteBtn.addEventListener('click', () => {
                video.muted = !video.muted;
                updateVolIcons();
            });
        }
