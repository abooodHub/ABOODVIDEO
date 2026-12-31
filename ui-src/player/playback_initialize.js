let playingSince = null;
        let started = false;
        let pausedFlush;
        const video = document.getElementById('video-element');
        const container = document.getElementById('player-container');
        const controls = document.getElementById('player-controls');
        const bigPlayBtn = document.getElementById('big-play-btn');
        const spinner = document.getElementById('buffering-spinner');
        const playBtn = document.getElementById('btn-play');
        const iconPlay = document.getElementById('icon-play');
        const iconPause = document.getElementById('icon-pause');
        const muteBtn = document.getElementById('btn-mute');
        const volHigh = document.getElementById('icon-vol-high');
        const volMute = document.getElementById('icon-vol-mute');
        const volSlider = document.getElementById('volume-slider');
        const timeline = document.getElementById('timeline');
        const progressBar = document.getElementById('progress-bar');
        const bufferedBar = document.getElementById('buffered-bar');
        const timeDisplay = document.getElementById('time-display');
        const timeTooltip = document.getElementById('time-tooltip');
        const tooltipCanvas = document.getElementById('timeline-tooltip-canvas');
        const previewEl = document.getElementById('timeline-preview');
        const fsBtn = document.getElementById('btn-fullscreen');
        const pipBtn = document.getElementById('btn-pip');

        if (!video || !container) return;
        // Direct-import MP4 uses browser-native controls and the same
        // session-authorized playback endpoint (including HTTP Range).
        if (playerConfig.directMediaUrl) {
            container.classList.add('direct-mp4-mode');
            video.controls = true;
            video.src = playerConfig.directMediaUrl;
            video.preload = 'metadata';
            bigPlayBtn?.remove();
            controls?.remove();
            video.load();
            return;
        }

        initAssViewport(video);

        // Strictly disable browser native video controls to prevent duplicate toolbars
        video.controls = false;
        video.removeAttribute('controls');

        // Explicitly set initial states of toggle SVGs to guarantee exactly ONE icon is visible
        if (iconPlay) { iconPlay.classList.remove('hidden'); iconPlay.style.display = ''; }
        if (iconPause) { iconPause.classList.add('hidden'); iconPause.style.display = 'none'; }
        if (volHigh) { volHigh.classList.remove('hidden'); volHigh.style.display = ''; }
        if (volMute) { volMute.classList.add('hidden'); volMute.style.display = 'none'; }
        const iconFsEnter = document.getElementById('icon-fs-enter');
        const iconFsExit = document.getElementById('icon-fs-exit');
        if (iconFsEnter) { iconFsEnter.classList.remove('hidden'); iconFsEnter.style.display = ''; }
        if (iconFsExit) { iconFsExit.classList.add('hidden'); iconFsExit.style.display = 'none'; }

        const masterUrl = getPlaybackEndpoint('master.m3u8');
        initMenus(video, container, controls, showControls);
        initCaptionPreferences(video, container);
