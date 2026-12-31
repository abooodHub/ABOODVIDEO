(() => {
    const form = document.getElementById('monitor-form');
    if (!form) return;
    const base = '/api/v1/admin/monitoring';
    const state = document.getElementById('monitor-state');
    const cookie = name => document.cookie.split('; ').find(x => x.startsWith(name + '='))?.slice(name.length + 1) || '';
    const csrf = () => decodeURIComponent(cookie(document.body.dataset.csrfCookieName || 'aboodvideo_csrf'));
    async function request(path, method = 'GET', body) {
        const res = await fetch(base + path, {method, cache:'no-store',
            headers:{'Content-Type':'application/json', 'X-CSRF-Token':csrf()},
            body:body === undefined ? undefined : JSON.stringify(body)});
        if (!res.ok) throw new Error(String(res.status));
        return res.json();
    }
    async function refresh() {
        try {
            const r = await request('/report');
            document.getElementById('monitor-start').textContent = (r.day.startup_ms / 1000 || 0).toFixed(2) + ' s';
            document.getElementById('monitor-stall').textContent = (r.day.stall_percent || 0) + '%';
            document.getElementById('monitor-errors').textContent = r.day.error_count || 0;
            document.getElementById('monitor-issues').textContent = r.status
                ? (r.status.issues.join(' • ') || 'لا توجد تنبيهات حالية') + ' · ' + r.status.checked_at
                : 'بانتظار أول فحص';
            const rank = document.getElementById('monitor-rank');
            rank.replaceChildren();
            for (const [title, rows, videos] of [['أخطاء الفيديو', r.rankings.video_errors, true], ['التقطيع حسب الدولة والجهاز', r.rankings.stall_regions_ms, false]]) {
                const group = document.createElement('div');
                const heading = document.createElement('h4');
                heading.textContent = title;
                group.append(heading);
                if (!rows.length) group.append('لا توجد حالات مسجلة');
                rows.forEach(([name, count]) => {
                    const row = document.createElement(videos ? 'a' : 'p');
                    if (videos) row.href = '/admin/videos/detail?v=' + encodeURIComponent(name);
                    row.textContent = videos ? name.slice(0,8) + ' · ' + count + ' خطأ' : name + ' · ' + (count/1000).toFixed(1) + ' ث';
                    group.append(row);
                });
                rank.append(group);
            }
            state.textContent = 'تم التحديث';
        } catch (_) { state.textContent = 'تعذر تحميل المراقبة'; }
    }
    async function config() {
        const c = await request('/config');
        for (const n of ['disk_percent','stall_percent','min_samples','telegram_chat']) form.elements[n].value = c[n];
        form.elements.enabled.checked = c.enabled;
        form.elements.telegram_token.placeholder = c.telegram_configured ? 'محفوظ' : 'رمز البوت';
        form.elements.discord_url.placeholder = c.discord_configured ? 'محفوظ' : 'رابط Webhook';
    }
    form.addEventListener('submit', async e => {
        e.preventDefault();
        const f = form.elements;
        const data = {enabled:f.enabled.checked, disk_percent:+f.disk_percent.value,
            stall_percent:+f.stall_percent.value, min_samples:+f.min_samples.value,
            telegram_chat:f.telegram_chat.value};
        for (const n of ['telegram_token','discord_url']) if (f[n].value) data[n] = f[n].value;
        try {
            await request('/config','PUT',data);
            f.telegram_token.value = f.discord_url.value = '';
            await config(); state.textContent = 'تم الحفظ';
        } catch (err) { state.textContent = 'تعذر الحفظ (' + err.message + ')'; }
    });
    document.getElementById('monitor-test').addEventListener('click', async () => {
        try { await request('/test','POST'); state.textContent = 'تم إرسال الاختبار'; }
        catch (_) { state.textContent = 'تعذر الإرسال، تحقق من الإعدادات المحفوظة'; }
    });
    config().catch(() => { state.textContent = 'تعذر تحميل الإعدادات'; });
    refresh();
    setInterval(refresh, 60000);
})();
