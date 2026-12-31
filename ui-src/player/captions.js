function toggleCaptionSettingsForAss(isAssActive) {
        const captionScreen = document.querySelector('.caption-style-screen');
        if (!captionScreen) return;
        const inputs = captionScreen.querySelectorAll('select, input, button');
        inputs.forEach(el => {
            if (el.classList.contains('player-menu-back')) return;
            el.disabled = isAssActive;
        });
        let notice = captionScreen.querySelector('.caption-style-disabled-notice');
        if (isAssActive) {
            if (!notice) {
                notice = document.createElement('div');
                notice.className = 'caption-style-disabled-notice';
                notice.textContent = window.AVi18n.t('ترجمة ASS تحتفظ بتنسيقها، خطوطها ومؤثراتها الأصلية. إعدادات المظهر تطبق على ترجمات WebVTT فقط.');
                const backBtn = captionScreen.querySelector('.player-menu-back');
                if (backBtn && backBtn.nextSibling) {
                    captionScreen.insertBefore(notice, backBtn.nextSibling);
                } else {
                    captionScreen.prepend(notice);
                }
            }
        } else {
            if (notice) notice.remove();
        }
    }

    function populateSubtitlesMenu() {
        const video = document.getElementById('video-element');
        const menu = document.getElementById('subs-menu');
        if (!video || !menu) return;
        menu.replaceChildren();

        const subOff = document.createElement('button');
        subOff.type = 'button';
        subOff.className = 'menu-item active';
        subOff.id = 'sub-opt-off';
        subOff.textContent = window.AVi18n.t('إيقاف');
        subOff.addEventListener('click', () => selectSubtitle(-1));
        menu.appendChild(subOff);

        SUBTITLES_LIST.forEach((sub, idx) => {
            const isAss = (sub.format || '').toLowerCase() === 'ass' || (sub.format || '').toLowerCase() === 'ssa' || sub.renderer === 'libass';

            if (sub.is_playable && !isAss) {
                const track = document.createElement('track');
                track.kind = 'subtitles';
                track.label = sub.label || sub.name;
                track.srclang = sub.lang;
                track.src = getPlaybackEndpoint(`subtitles/${encodeURIComponent(sub.id)}.vtt`);
                track.addEventListener('load', () => applyCaptionPosition(video));
                video.appendChild(track);
                subtitleElements[idx] = track;
            }

            const item = document.createElement('button');
            item.type = 'button';
            item.className = 'menu-item';
            item.id = `sub-opt-${idx}`;

            let displayLabel = sub.name || sub.label || sub.lang || '';
            if (!sub.is_playable) displayLabel += window.AVi18n.t(' · أرشيف فقط');

            item.textContent = displayLabel;
            if (sub.is_playable) {
                item.addEventListener('click', () => selectSubtitle(idx));
            } else {
                item.disabled = true;
            }
            menu.appendChild(item);
        });

        let defaultIndex = SUBTITLES_LIST.findIndex(sub => sub.is_playable && sub.is_default);
        if (defaultIndex < 0) defaultIndex = SUBTITLES_LIST.findIndex(sub => sub.is_playable && String(sub.lang || '').toLowerCase().startsWith('ar'));
        selectSubtitle(defaultIndex);
    }

    function selectSubtitle(subIdx) {
        const video = document.getElementById('video-element');
        if (!video) return;
        selectedSubtitleIndex = subIdx;

        document.querySelectorAll('#subs-menu .menu-item').forEach(el => {
            const active = el.id === (subIdx === -1 ? 'sub-opt-off' : `sub-opt-${subIdx}`);
            el.classList.toggle('active', active);
            el.setAttribute('aria-checked', String(active));
            el.querySelector('.menu-check')?.remove();
            if (active) {
                const check = document.createElement('span');
                check.className = 'menu-check';
                check.textContent = '✓';
                el.appendChild(check);
            }
        });

        // HLS.js disables native tracks when its own subtitle selection changes.
        // Turn its renderer off before applying our independently served VTT
        // selection, otherwise a valid selected track ends up disabled.
        if (hls) {
            hls.subtitleDisplay = false;
            hls.subtitleTrack = -1;
        }

        if (subIdx === -1) {
            destroyAssSubtitle();
            for (let i = 0; i < video.textTracks.length; i++) {
                video.textTracks[i].mode = 'disabled';
            }
        } else {
            const sub = SUBTITLES_LIST[subIdx];
            const isAss = (sub?.format || '').toLowerCase() === 'ass' || (sub?.format || '').toLowerCase() === 'ssa' || sub?.renderer === 'libass';
            if (isAss) {
                activateAssSubtitle(video, sub);
            } else {
                destroyAssSubtitle();
                syncSubtitleModes(video);
            }
        }

        const summary = document.getElementById('subtitle-summary');
        if (summary) {
            if (subIdx === -1) {
                summary.textContent = window.AVi18n.t('إيقاف');
            } else {
                const s = SUBTITLES_LIST[subIdx];
                const isAss = (s?.format || '').toLowerCase() === 'ass' || (s?.format || '').toLowerCase() === 'ssa' || s?.renderer === 'libass';
                summary.textContent = s?.name || s?.label || window.AVi18n.t('تشغيل');
            }
        }
    }

    function syncSubtitleModes(video) {
        const selectedTrack = subtitleElements[selectedSubtitleIndex]?.track;
        for (let i = 0; i < video.textTracks.length; i++) {
            const track = video.textTracks[i];
            track.mode = track === selectedTrack ? 'showing' : 'disabled';
        }
        applyCaptionPosition(video);
    }

    function initCaptionPreferences(video, container) {
        const names = Object.keys(captionDefaults);
        try {
            const saved = JSON.parse(localStorage.getItem('aboodvideo-caption-prefs') || '{}');
            for (const name of names) {
                const input = document.getElementById(`caption-${name}`);
                if (input && [...(input.options || [])].some(option => option.value === String(saved[name]))) captionPrefs[name] = String(saved[name]);
                if (name === 'opacity' && ['0', '25', '50', '75', '100'].includes(String(saved[name]))) captionPrefs[name] = String(saved[name]);
            }
        } catch (_) { /* Invalid or unavailable local preference storage. */ }
        function apply() {
            for (const name of names) {
                const input = document.getElementById(`caption-${name}`);
                if (input) input.value = captionPrefs[name];
                for (const value of [captionDefaults[name], ...(name === 'size' ? ['small', 'large', 'xlarge'] : name === 'color' ? ['yellow', 'cyan'] : name === 'background' ? ['off', 'light', 'medium'] : name === 'opacity' ? ['0', '25', '50', '100'] : name === 'position' ? ['top', 'center'] : name === 'outline' ? ['on'] : [])]) {
                    container.classList.remove(`caption-${name}-${value}`);
                }
                container.classList.add(`caption-${name}-${captionPrefs[name]}`);
            }
            applyCaptionPosition(video);
            try { localStorage.setItem('aboodvideo-caption-prefs', JSON.stringify(captionPrefs)); } catch (_) { /* Playback remains available. */ }
        }
        for (const name of names) {
            const input = document.getElementById(`caption-${name}`);
            input?.addEventListener('input', () => { captionPrefs[name] = input.value; apply(); });
        }
        document.getElementById('caption-reset')?.addEventListener('click', () => { captionPrefs = { ...captionDefaults }; apply(); });
        document.getElementById('caption-match-embedded')?.addEventListener('click', () => { captionPrefs = { ...captionPrefs, size: 'large', color: 'white', background: 'off', opacity: '0', position: 'center', outline: 'on' }; apply(); });
        apply();
        video.textTracks.addEventListener?.('change', () => applyCaptionPosition(video));
    }

    function applyCaptionPosition(video) {
        const track = subtitleElements[selectedSubtitleIndex]?.track;
        if (!track?.cues) return;
        for (let i = 0; i < track.cues.length; i++) {
            const cue = track.cues[i];
            if (!('line' in cue)) continue;
            if (captionPrefs.position === 'center') {
                cue.snapToLines = false;
                cue.line = 68;
            } else {
                cue.snapToLines = true;
                cue.line = captionPrefs.position === 'top' ? 0 : 'auto';
            }
        }
    }
