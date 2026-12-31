window.ABVadmin_analytics = (() => {
    function size(bytes) {
        const units = ['B','KB','MB','GB','TB','PB'];
        let i = 0;
        while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
        return Number(bytes.toFixed(2)) + ' ' + units[i];
    }


    const pending = new Map();
    async function analyticsFetch(url, options) {
        if (!pending.has(url)) {
            const request = fetch(url, options).then(async response => {
                const data = response.ok ? await response.json() : null;
                return {ok:response.ok, json:async () => data};
            }).finally(() => pending.delete(url));
            pending.set(url, request);
        }
        return pending.get(url);
    }
    return Object.freeze({size, analyticsFetch});
})();
