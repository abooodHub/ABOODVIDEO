(() => {
    'use strict';
    const state = document.getElementById('abv-wp-bootstrap');
    if (!state || window.parent === window) return;
    const origin = state.dataset.parentOrigin || '';
    const video = state.dataset.video || '';
    const episode = Number(state.dataset.episode);
    if (!/^https?:\/\//.test(origin) || !/^[0-9a-f-]{36}$/i.test(video)
        || !Number.isSafeInteger(episode) || episode < 1) return;

    let consumed = false;
    window.addEventListener('message', event => {
        const data = event.data;
        if (consumed || event.source !== window.parent || event.origin !== origin
            || !data || data.type !== 'ABOODVIDEO_WP_PLAYER_TICKET'
            || data.video !== video || Number(data.episode) !== episode
            || typeof data.assertion !== 'string' || data.assertion.length < 16
            || data.assertion.length > 4096) return;
        consumed = true;
        const form = document.createElement('form');
        form.method = 'POST';
        form.action = `${window.location.origin}/embed/wp-session`;
        form.hidden = true;
        const input = document.createElement('input');
        input.type = 'hidden';
        input.name = 'assertion';
        input.value = data.assertion;
        form.appendChild(input);
        document.body.appendChild(form);
        form.submit();
    });

    window.parent.postMessage({
        type: 'ABOODVIDEO_WP_BOOTSTRAP_READY', video, episode,
    }, origin);
})();
