window.ABVplayer = (() => {
    function getForwardBuffer(videoEl) {
        if (!videoEl || !videoEl.buffered || videoEl.buffered.length === 0) return 0;
        const cur = videoEl.currentTime;
        for (let i = 0; i < videoEl.buffered.length; i++) {
            const start = videoEl.buffered.start(i);
            const end = videoEl.buffered.end(i);
            if (cur >= start && cur <= end) {
                return Math.max(0, end - cur);
            }
        }
        return 0;
    }

    function qualityTier(level) {
        const height = level.height || 0;
        const tier = ({3840:2160, 2560:1440, 1920:1080, 1280:720, 854:480, 640:360})[level.width];
        return tier && height >= tier * 0.65 && height < tier ? tier : height;
    }

    return Object.freeze({getForwardBuffer, qualityTier});
})();
