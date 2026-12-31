function initialBandwidthEstimate(connection) {
        if (!connection) return 500000;
        if (connection.saveData || ['slow-2g', '2g'].includes(connection.effectiveType)) return 400000;
        const downlink = Number(connection.downlink);
        // Network Information is an approximate Mbps hint, never a guarantee.
        return Number.isFinite(downlink) && downlink > 0
            ? Math.max(400000, Math.min(8000000, downlink * 800000)) : 500000;
    }

    function populateQualityMenu(levels) {
        const menu = document.getElementById('quality-menu');
        if (!menu) return;
        menu.replaceChildren();
        const autoOpt = document.createElement('button');
        autoOpt.type = 'button';
        autoOpt.className = 'menu-item';
        autoOpt.id = 'qual-opt-auto';
        autoOpt.addEventListener('click', () => selectQuality(-1));
        menu.appendChild(autoOpt);

        const seenHeights = new Set();
        const available = levels.map((lvl, idx) => ({ lvl, idx }))
            .sort((a, b) => (b.lvl.height || 0) - (a.lvl.height || 0) || (b.lvl.bitrate || 0) - (a.lvl.bitrate || 0))
            .filter(({ lvl }) => {
                const key = lvl.height || `bitrate-${lvl.bitrate}`;
                if (seenHeights.has(key)) return false;
                seenHeights.add(key);
                return true;
            });
        available.forEach(({ lvl, idx }) => {
            const tier = qualityTier(lvl);
            const item = document.createElement('button');
            item.type = 'button';
            item.className = 'menu-item quality-choice';
            item.id = `qual-opt-${idx}`;
            const label = document.createElement('span');
            label.className = 'quality-resolution';
            label.textContent = tier ? tier + 'p' : getQualityShortLabel(idx);
            item.append(label);
            const badgeText = tier >= 2160 ? '4K' : tier >= 1080 ? 'HD' : '';
            if (badgeText) {
                const badge = document.createElement('span');
                badge.className = 'quality-tier';
                badge.textContent = badgeText;
                item.append(badge);
            }
            item.addEventListener('click', () => selectQuality(idx));
            menu.appendChild(item);
        });
        const availableRanks = new Set(available.map(({lvl}) => qualityTier(lvl)));
        const locked = [...new Set((playerConfig.playbackPolicy?.lockedQualities || []).map(value => String(value))) ]
            .map(value => ({value, height: Number.parseInt(value, 10)}))
            .filter(item => item.height > 0 && !availableRanks.has(item.height))
            .sort((a, b) => b.height - a.height);
        locked.forEach(({value, height}) => {
            const item = document.createElement('button');
            item.type = 'button';
            item.className = 'menu-item is-locked';
            item.setAttribute('aria-label', `${value} — VIP`);
            item.textContent = `${height >= 2160 ? '4K · ' : ''}${value} — مقفلة 🔒`;
            item.addEventListener('click', () => showQualityToast(
                window.AVi18n.t('هذه الجودة متاحة لمشتركي VIP.'), 'warn', 3500,
            ));
            menu.appendChild(item);
        });
        // Keep automatic selection first, then order all resolutions highest to lowest.
        const choices = Array.from(menu.children).filter(item => item !== autoOpt);
        const rank = item => Number(item.dataset.qualityHeight || 0);
        available.forEach(({lvl, idx}) => {
            const item = document.getElementById(`qual-opt-${idx}`);
            if (item) item.dataset.qualityHeight = String(qualityTier(lvl) || lvl.height || 0);
        });
        locked.forEach(({height}, index) => {
            const item = choices[available.length + index];
            if (item) item.dataset.qualityHeight = String(height);
        });
        choices.sort((a, b) => rank(b) - rank(a)).forEach(item => menu.appendChild(item));
        updateQualityMenuSelection(actualQualityIndex);
    }

    function populateAudioMenu(tracks) {
        const menu = document.getElementById('audio-menu');
        const row = document.getElementById('audio-menu-row');
        const summary = document.getElementById('audio-summary');
        if (!menu || !row) return;
        const availableTracks = Array.isArray(tracks) ? tracks : [];
        row.classList.toggle('hidden', availableTracks.length < 2);
        menu.replaceChildren();
        if (availableTracks.length < 2) return;
        const selectedTrack = Number(window.hls?.audioTrack ?? -1);
        const fallbackTrack = availableTracks.findIndex(track => track.default === true);
        const active = selectedTrack >= 0 && selectedTrack < availableTracks.length
            ? selectedTrack : Math.max(fallbackTrack, 0);
        const labelFor = track => track.name || track.lang || track.language || `مسار ${(track.id || 0) + 1}`;
        availableTracks.forEach((track, index) => {
            const option = document.createElement('button');
            option.type = 'button';
            option.className = `menu-item${index === active ? ' active' : ''}`;
            option.textContent = labelFor(track);
            option.setAttribute('aria-pressed', String(index === active));
            option.addEventListener('click', () => {
                if (!window.hls || index >= window.hls.audioTracks.length) return;
                window.hls.audioTrack = index;
                menu.querySelectorAll('.menu-item').forEach((item, itemIndex) => {
                    item.classList.toggle('active', itemIndex === index);
                    item.setAttribute('aria-pressed', String(itemIndex === index));
                });
                if (summary) summary.textContent = labelFor(window.hls.audioTracks[index]);
            });
            menu.appendChild(option);
        });
        if (summary && availableTracks[active]) summary.textContent = labelFor(availableTracks[active]);
    }

    function clearQualitySwitchTimer() {
        if (qualitySwitchTimer !== null) clearTimeout(qualitySwitchTimer);
        qualitySwitchTimer = null;
    }

    function watchQualitySwitch(level, immediate = false) {
        clearQualitySwitchTimer();
        qualitySwitchTimer = setTimeout(() => {
            if (!isQualitySwitching || pendingQualityIndex !== level || !hls) return;
            if (videoElementPaused()) {
                document.getElementById('video-element')?.addEventListener('playing', () => {
                    if (isQualitySwitching && pendingQualityIndex === level) watchQualitySwitch(level, immediate);
                }, {once:true});
                return;
            }
            if (!immediate) {
                // Retry once with an immediate switch if the buffered-boundary switch stalled.
                hls.currentLevel = level;
                if (isQualitySwitching && pendingQualityIndex === level) watchQualitySwitch(level, true);
            } else {
                sendPlaybackMetric('switch_failed', Date.now() - manualSwitchTimestamp, 'timeout',
                    [360,480,720,1080,1440,2160].includes(qualityTier(hls.levels[level] || {}))
                        ? qualityTier(hls.levels[level]) + 'p' : null);
                pendingQualityIndex = null; isQualitySwitching = false; selectedQualityIndex = -1;
                hls.loadLevel = -1;
                updateQualityMenuSelection(actualQualityIndex);
                showQualityToast(window.AVi18n.t('تعذر تبديل الجودة. عاد التشغيل إلى التلقائي.'), 'warn', 4000);
            }
        }, immediate ? 8000 : qualitySwitchWait(level));
    }

    function qualitySwitchWait(level) {
        const target = hls.levels?.[level];
        const duration = target?.details?.targetduration || 3;
        const video = document.getElementById('video-element');
        let bufferedAhead = 0;
        if (video) {
            for (let i = 0; i < video.buffered.length; i++) {
                if (video.buffered.start(i) <= video.currentTime && video.buffered.end(i) > video.currentTime) {
                    bufferedAhead = video.buffered.end(i) - video.currentTime;
                    break;
                }
            }
        }
        const bitrate = Number(target?.bitrate || 0);
        const bandwidth = Number(hls.bandwidthEstimate || 0);
        // Retry sooner only when the buffer and estimated bandwidth can sustain the target.
        if (bitrate > 0 && bandwidth >= bitrate * 1.5 && bufferedAhead >= 3) {
            return Math.min(4000, Math.max(2000, duration * 800));
        }
        return Math.min(6000, Math.max(3000, duration * 1200));
    }

    function videoElementPaused() {
        return document.getElementById('video-element')?.paused !== false;
    }

    function selectQuality(lvlIdx) {
        if (!hls) return;
        if (lvlIdx !== -1 && (!Number.isInteger(lvlIdx) || !hls.levels[lvlIdx])) return;
        if (selectedQualityIndex === lvlIdx && !isQualitySwitching) return;
        const video = document.getElementById('video-element');
        clearQualitySwitchTimer();

        if (lvlIdx === -1) {
            // Auto Mode: Keep ABR active
            selectedQualityIndex = -1;
            pendingQualityIndex = null;
            isQualitySwitching = false;
            manualSwitchTimestamp = 0;
            currentQoEState = QoEState.IDLE;
            consecutiveLowBwCount = 0;
            if (stallTimer) {
                clearTimeout(stallTimer);
                stallTimer = null;
            }
            stallStartTime = null;
            hls.loadLevel = -1; // Enable ABR without flushing the buffered video.
            updateQualityMenuSelection(actualQualityIndex);
            showQualityToast(window.AVi18n.t('تلقائي (Auto)'), false, 2500);
            return;
        }

        // Manual Mode: Disable automatic level selection, lock requested level
        selectedQualityIndex = lvlIdx;
        pendingQualityIndex = lvlIdx;
        isQualitySwitching = true;
        manualSwitchTimestamp = Date.now();
        currentQoEState = QoEState.SWITCHING;
        consecutiveLowBwCount = 0;
        if (stallTimer) {
            clearTimeout(stallTimer);
            stallTimer = null;
        }
        stallStartTime = null;
        const targetLabel = getQualityShortLabel(lvlIdx);

        // Immediate UI feedback: "جاري التبديل إلى 4K..."
        updateQualityMenuSelection(actualQualityIndex, window.AVi18n.tpl`جاري التبديل إلى ${targetLabel}...`);
        showQualityToast(window.AVi18n.tpl`جاري التبديل إلى ${targetLabel}...`, false, 4000);

        // Keep the currently playing fragment and switch at the next buffered boundary.
        // nextLevel preserves playback while replacing future buffered fragments.
        if (video?.paused) hls.currentLevel = lvlIdx;
        else hls.nextLevel = lvlIdx;
        if (actualQualityIndex === lvlIdx) {
            pendingQualityIndex = null; isQualitySwitching = false;
            updateQualityMenuSelection(actualQualityIndex);
        } else if (video?.paused) {
            video.addEventListener('playing', () => {
                if (isQualitySwitching && pendingQualityIndex === lvlIdx) watchQualitySwitch(lvlIdx);
            }, {once:true});
        } else watchQualitySwitch(lvlIdx);
    }

    function updateQualityMenuSelection(currentIdx, overrideSummary = null) {
        const auto = document.getElementById('qual-opt-auto');
        const actual = hls?.levels?.[currentIdx];
        const actualLabel = actual ? getQualityShortLabel(currentIdx) : '';
        if (auto) auto.textContent = window.AVi18n.t('تلقائي') +
            (selectedQualityIndex === -1 && actualLabel ? ' (' + actualLabel + ')' : '');
        document.querySelectorAll('#quality-menu .menu-item').forEach(el => {
            const active = el.id === (selectedQualityIndex === -1 ? 'qual-opt-auto' : `qual-opt-${selectedQualityIndex}`);
            el.classList.toggle('active', active);
            el.setAttribute('role', 'menuitemradio');
            el.setAttribute('aria-checked', String(active));
            const mark = el.querySelector('.menu-check');
            if (mark) mark.remove();
            if (active) {
                const check = document.createElement('span');
                check.className = 'menu-check';
                check.textContent = '✓';
                el.appendChild(check);
            }
        });
        const summary = document.getElementById('quality-summary');
        if (summary) {
            if (overrideSummary) {
                summary.textContent = overrideSummary;
            } else if (selectedQualityIndex === -1) {
                summary.textContent = window.AVi18n.t('تلقائي') + (actualLabel ? ` · ${actualLabel}` : '');
            } else if (isQualitySwitching && pendingQualityIndex !== null) {
                summary.textContent = window.AVi18n.tpl`جاري التبديل إلى ${getQualityShortLabel(pendingQualityIndex)}...`;
            } else {
                summary.textContent = getQualityShortLabel(selectedQualityIndex);
            }
        }
    }
