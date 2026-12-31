async function fetchWorkerStatus() {
        if (workerRequestInFlight) return;
        workerRequestInFlight = true;
        try {
            const res = await fetch('/api/v1/admin/transcodes/worker-status', {
                cache: 'no-store',
                credentials: 'include',
                headers: { 'X-CSRF-Token': csrfToken }
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            const dot = document.getElementById('worker-dot');
            const txt = document.getElementById('worker-text');
            if (dot && txt) {
                const status = (data.status || 'OFFLINE').toUpperCase();
                if (status === 'ONLINE') {
                    dot.className = 'status-dot is-online';
                    txt.textContent = window.AVi18n.tpl`معالج التحويل: متصل نشط (${data.worker_id || 'RQ Worker'})`;
                } else if (status === 'STALE') {
                    dot.className = 'status-dot is-warning';
                    txt.textContent = window.AVi18n.tpl`معالج التحويل: خامل (${data.last_seen_seconds_ago || 0} ثانية)`;
                } else {
                    dot.className = 'status-dot is-offline';
                    txt.textContent = window.AVi18n.t('معالج التحويل: غير متصل');
                }
            }
        } catch (_) {
            const dot = document.getElementById('worker-dot');
            const txt = document.getElementById('worker-text');
            if (dot) dot.className = 'status-dot is-offline';
            if (txt) txt.textContent = window.AVi18n.t('تعذر الاتصال بمعالج التحويل');
        } finally {
            workerRequestInFlight = false;
        }
    }

    /* ------------------------------------------------------------
       3. Queue Summary Statistics
       ------------------------------------------------------------ */
    async function fetchQueueStats() {
        try {
            const testParam = showTestJobs ? '&include_test=true' : '';
            const [activeRes, queuedRes, probingRes, failedRes, completedRes, cancelledRes] = await Promise.all([
                fetch(`/api/v1/admin/transcodes?status=PROCESSING&limit=1${testParam}`, { cache: 'no-store', credentials: 'include' }),
                fetch(`/api/v1/admin/transcodes?status=QUEUED&limit=1${testParam}`, { cache: 'no-store', credentials: 'include' }),
                fetch(`/api/v1/admin/transcodes?status=PROBING&limit=1${testParam}`, { cache: 'no-store', credentials: 'include' }),
                fetch(`/api/v1/admin/transcodes?status=FAILED&limit=1${testParam}`, { cache: 'no-store', credentials: 'include' }),
                fetch(`/api/v1/admin/transcodes?status=COMPLETED&limit=1${testParam}`, { cache: 'no-store', credentials: 'include' }),
                fetch(`/api/v1/admin/transcodes?status=CANCELLED&limit=1${testParam}`, { cache: 'no-store', credentials: 'include' })
            ]);

            let activeCount = 0;
            let queuedCount = 0;
            let failedCount = 0;
            let completedCount = 0;
            let cancelledCount = 0;

            if (activeRes.ok) {
                const d = await activeRes.json();
                activeCount = d.total || 0;
                const el = document.getElementById('stat-active');
                if (el) el.textContent = activeCount;
            }

            let qTotal = 0, pTotal = 0;
            if (queuedRes.ok) qTotal = (await queuedRes.json()).total || 0;
            if (probingRes.ok) pTotal = (await probingRes.json()).total || 0;
            queuedCount = qTotal + pTotal;
            const qEl = document.getElementById('stat-queued');
            if (qEl) qEl.textContent = queuedCount;

            if (failedRes.ok) {
                failedCount = (await failedRes.json()).total || 0;
                const el = document.getElementById('stat-failed');
                if (el) el.textContent = failedCount;
            }

            if (completedRes.ok) {
                completedCount = (await completedRes.json()).total || 0;
                const el = document.getElementById('stat-completed');
                if (el) el.textContent = completedCount;
            }

            if (cancelledRes.ok) {
                cancelledCount = (await cancelledRes.json()).total || 0;
            }

            // Update primary tab badges
            updateTabBadge('active', activeCount);
            updateTabBadge('waiting', queuedCount);
            updateTabBadge('completed', completedCount);
            updateTabBadge('failed', failedCount + cancelledCount);

            // Update topbar processing badge
            document.querySelectorAll('[data-processing-badge]').forEach(b => {
                b.textContent = activeCount;
                b.classList.toggle('hidden', activeCount === 0);
            });
        } catch (err) {
            console.warn('[Processing] Error fetching stats:', err);
        }
    }
