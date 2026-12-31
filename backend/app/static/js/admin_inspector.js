window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/* Diagnostics for the video already authorized and loaded by the detail page. */
document.addEventListener('DOMContentLoaded', () => {
    'use strict';
    const root = document.getElementById('video-inspector');
    if (!root) return;
    const find = id => document.getElementById('vi-' + id);
    const btnRun = document.getElementById('vi-run');
    const probeNetworkCheck = document.getElementById('vi-network');
    const loadingEl = find('inspector-loading');
    const resultsContainer = find('inspector-results-container');
    const errorAlert = find('inspector-error-alert');
    let videoId = null, running = false, inspected = false, revision = 0;
    btnRun.addEventListener('click', runInspection);
    const active = () => !document.getElementById('tab-inspection').hidden;
    document.addEventListener('abv-detail-tab', event => {if (event.detail === 'inspection' && !inspected) runInspection();});
    document.addEventListener('abv-video-loaded', event => {
        videoId = String(event.detail.id); btnRun.disabled = false;
        if (active()) runInspection();
    });
    document.addEventListener('abv-video-subtitles-changed', () => {
        revision++; inspected = false; resultsContainer.classList.add('hidden');
        showError(window.AVi18n.t('تغيرت مسارات الترجمة. أعد الفحص لتحديث النتائج.'));
    });
    probeNetworkCheck.addEventListener('change', () => {revision++; inspected = false; resultsContainer.classList.add('hidden');});
    const viewportBtns = root.querySelectorAll('.viewport-btn');
    const previewContainer = find('preview-frame-container');
    viewportBtns.forEach(button => button.addEventListener('click', () => {
        viewportBtns.forEach(item => item.classList.remove('is-active')); button.classList.add('is-active');
        if (previewContainer) previewContainer.style.maxWidth = button.dataset.width;
    }));

    async function runInspection() {
        if (!videoId || running) return;
        running = true; const currentRevision = revision;
        showError(null);
        if (loadingEl) loadingEl.classList.remove('hidden');
        if (resultsContainer) resultsContainer.classList.add('hidden');
        if (btnRun) btnRun.disabled = true;

        try {
            const probeNetwork = probeNetworkCheck ? probeNetworkCheck.checked : true;
            const res = await fetch('/api/v1/admin/inspector/check', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-Token': getCsrfToken(),
                },
                credentials: 'include',
                body: JSON.stringify({
                    identifier: videoId,
                    probe_network: probeNetwork,
                }),
            });

            const data = await res.json();
            if (!res.ok) {
                throw new Error(window.AVi18n.t(data.detail) || data.error || window.AVi18n.t('حدث خطأ أثناء إجراء الفحص'));
            }

            if (currentRevision !== revision) {showError(window.AVi18n.t('تغيرت الترجمات أثناء الفحص. أعد الفحص لعرض النتيجة الحالية.')); return;}
            renderResults(data); inspected = true; btnRun.textContent = window.AVi18n.t('إعادة الفحص');
        } catch (err) {
            showError(window.AVi18n.t(err.message) || window.AVi18n.t('فشل الاتصال بخدمة الفحص.'));
        } finally {
            if (loadingEl) loadingEl.classList.add('hidden');
            running = false;
            if (btnRun) btnRun.disabled = false;
        }
    }

    function renderResults(data) {
        if (resultsContainer) resultsContainer.classList.remove('hidden');

        // Status banner
        const statusVal = find('stat-overall-status');
        if (statusVal) {
            const availablePassed = data.summary && data.summary.total > 0 && data.summary.passed === data.summary.total;
            statusVal.textContent = availablePassed ? window.AVi18n.t('نجحت الفحوص المتاحة') : data.status === 'READY' ? window.AVi18n.t('جاهز للبث') : (data.status === 'WARN' ? window.AVi18n.t('يحتاج مراجعة') : window.AVi18n.t('غير جاهز'));
            statusVal.className = 'summary-stat-value ' + (availablePassed || data.status === 'READY' ? 'status-pass' : (data.status === 'WARN' ? 'status-warn' : 'status-fail'));
        }

        const scoreVal = find('stat-score-pct');
        if (scoreVal && data.summary) {
            scoreVal.textContent = `${data.summary.passed} / ${data.summary.total}`;
        }

        const durationVal = find('stat-duration-ms');
        if (durationVal) {
            durationVal.textContent = `${data.duration_ms} ms`;
        }

        const inspectedAtVal = find('stat-inspected-at');
        if (inspectedAtVal && data.inspected_at) {
            const dt = new Date(data.inspected_at);
            inspectedAtVal.textContent = dt.toLocaleTimeString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-SA'), { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        }

        const attention = find('attention');
        if (attention) {
            attention.replaceChildren();
            const checks = data.checks || [];
            const issues = checks.filter(check => ['FAIL', 'WARN'].includes(check.status))
                .sort((a, b) => Number(b.status === 'FAIL') - Number(a.status === 'FAIL'));
            const heading = document.createElement('strong');
            heading.textContent = window.AVi18n.t(issues.length ? 'تحتاج إلى مراجعة' : 'لا توجد ملاحظات');
            attention.appendChild(heading);
            issues.forEach(check => {
                const row = document.createElement('div');
                row.className = 'inspection-issue ' + (check.status === 'WARN' ? 'is-warning' : 'is-failure');
                const guidance = {
                    subtitles_availability: ['راجع ملف الترجمة', 'افتح الترجمات وتحقق من توفر الملف.', 'subtitles'],
                    admin_framing_protection: ['حماية لوحة الإدارة', 'راجع إعدادات حماية الإطارات على الخادم.', ''],
                    watch_framing_protection: ['حماية صفحة المشاهدة', 'راجع سياسة التضمين في إعدادات الخادم.', ''],
                    hls_master_playlist: ['ملفات البث غير مكتملة', 'راجع ملفات الفيديو وسجل المعالجة.', 'processing'],
                    hls_segment_integrity: ['مقاطع البث تحتاج مراجعة', 'راجع سجل المعالجة قبل إعادة التحويل.', 'processing']
                }[check.id];
                const title = document.createElement('strong'); title.textContent = window.AVi18n.t(guidance ? guidance[0] : check.title);
                const message = document.createElement('span'); message.textContent = window.AVi18n.t(guidance ? guidance[1] : check.message);
                row.append(title, message);
                if (guidance && guidance[2]) {
                    const action = document.createElement('button'); action.type = 'button'; action.className = 'inspection-action';
                    action.textContent = window.AVi18n.t('فتح القسم');
                    action.addEventListener('click', () => document.getElementById('tab-btn-' + guidance[2])?.click());
                    row.appendChild(action);
                }
                attention.appendChild(row);
            });
            const skipped = checks.filter(check => check.status === 'SKIP').length;
            if (skipped) {
                const note = document.createElement('small');
                note.className = 'inspection-skipped';
                note.textContent = window.AVi18n.t('بعض الفحوص لم تُنفّذ. افتح معاينة المشغل لتجربة التشغيل والشاشات.') + ` (${skipped})`;
                attention.appendChild(note);
            }
        }

        // Video info
        if (data.video) {
            find('video-info-title').textContent = data.video.title || '—';
            find('video-info-meta').textContent = window.AVi18n.tpl`${data.video.resolution} · ${data.video.codec} · ${(Number(data.video.duration_seconds) || 0).toFixed(1)} ثانية`;
            const watchLink = find('video-info-watch');
            if (watchLink && data.video.watch_url) {
                watchLink.href = data.video.watch_url;
                watchLink.textContent = data.video.watch_url;
                watchLink.classList.remove('hidden');
            }
            const embedLink = find('video-info-embed');
            if (embedLink && data.video.embed_url) {
                embedLink.href = data.video.embed_url;
                embedLink.textContent = data.video.embed_url;
                embedLink.classList.remove('hidden');
            }
        }

        // Checks table
        const tbody = find('checks-tbody');
        if (tbody && data.checks) {
            tbody.innerHTML = '';
            data.checks.forEach(c => {
                const tr = document.createElement('tr');
                const pillClass = c.status === 'PASS' ? 'pill-pass' : c.status === 'SKIP' ? 'pill-skip' : (c.status === 'WARN' ? 'pill-warn' : 'pill-fail');
                const pillLabel = c.status === 'PASS' ? window.AVi18n.t('ناجح') : c.status === 'SKIP' ? window.AVi18n.t('لم يُفحص') : (c.status === 'WARN' ? window.AVi18n.t('تنبيه') : window.AVi18n.t('فشل'));
                const latencyText = c.latency_ms ? `<span class="latency-meter">${c.latency_ms} ms</span>` : '—';

                tr.innerHTML = `
                    <td><strong>${escapeHtml(c.title)}</strong></td>
                    <td><span class="status-pill ${pillClass}">${pillLabel}</span></td>
                    <td>${escapeHtml(window.AVi18n.t(c.status === 'SKIP' ? c.detail : c.message) || '')}</td>
                    <td><small class="text-muted">${escapeHtml(window.AVi18n.t(c.detail) || '')}</small></td>
                    <td>${latencyText}</td>
                `;
                tbody.appendChild(tr);
            });
        }

        // HLS Renditions Table
        const hlsTbody = find('renditions-tbody');
        if (hlsTbody && data.hls && data.hls.renditions) {
            hlsTbody.innerHTML = '';
            if (data.hls.renditions.length === 0) {
                hlsTbody.innerHTML = window.AVi18n.t('<tr><td colspan="5" class="text-muted text-center">لا توجد جودات مولّدة.</td></tr>');
            } else {
                data.hls.renditions.forEach(r => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td><strong>${escapeHtml(r.quality)}</strong></td>
                        <td>${escapeHtml(r.resolution)}</td>
                        <td>${r.bandwidth ? Math.round(r.bandwidth / 1000) + ' kbps' : '—'}</td>
                        <td><code>${escapeHtml(r.codec)}</code></td>
                        <td><span class="status-pill ${r.exists_on_disk ? 'pill-pass' : 'pill-fail'}">${r.exists_on_disk ? window.AVi18n.t('متوفر') : window.AVi18n.t('مفقود')}</span></td>
                    `;
                    hlsTbody.appendChild(tr);
                });
            }
        }

        // Subtitles Table
        const subsTbody = find('subtitles-tbody');
        if (subsTbody && data.subtitles) {
            subsTbody.innerHTML = '';
            if (data.subtitles.length === 0) {
                subsTbody.innerHTML = window.AVi18n.t('<tr><td colspan="5" class="text-muted text-center">لا توجد مسارات ترجمة.</td></tr>');
            } else {
                data.subtitles.forEach(s => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td><strong>${escapeHtml(s.label)}</strong> ${s.is_default ? window.AVi18n.t('<span class="badge badge-primary">افتراضي</span>') : ''}</td>
                        <td>${escapeHtml(s.language_name || s.language_code)}</td>
                        <td><code>${escapeHtml(s.format.toUpperCase())}</code></td>
                        <td>${s.file_size ? (s.file_size / 1024).toFixed(1) + ' KB' : '—'}</td>
                        <td><span class="status-pill ${s.exists_on_disk ? 'pill-pass' : 'pill-fail'}">${s.exists_on_disk ? window.AVi18n.t('جاهز') : window.AVi18n.t('غير متوفر')}</span></td>
                    `;
                    subsTbody.appendChild(tr);
                });
            }
        }

        // Load the simulator only when explicitly opened.
        const simulator = find('simulator');
        const previewIframe = find('inspector-preview-iframe');
        const shareId = data.video && data.video.share_id;
        if (simulator && previewIframe) {
            const url = shareId ? `/embed/${encodeURIComponent(shareId)}` : '';
            simulator.ontoggle = () => {
                if (simulator.open && url && previewIframe.getAttribute('src') !== url) previewIframe.src = url;
            };
            if (simulator.open) simulator.ontoggle();
        }
    }

    function showError(msg) {
        if (!errorAlert) return;
        if (msg) {
            errorAlert.textContent = msg;
            errorAlert.classList.remove('hidden');
        } else {
            errorAlert.textContent = '';
            errorAlert.classList.add('hidden');
        }
    }

    function getCsrfToken() {
        const match = document.cookie.match(new RegExp('(?:^|;\\s*)' + (document.body.dataset.csrfCookieName || 'aboodvideo_csrf').replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '=([^;]+)'));
        return match ? decodeURIComponent(match[1]) : '';
    }

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }
});
