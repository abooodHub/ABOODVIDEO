function updateTabBadge(tabName, count) {
        const badge = document.getElementById(`tab-badge-${tabName}`);
        if (badge) badge.textContent = count;
    }

    function updateJobsPagination() {
        const suffix = ['completed', 'failed'].includes(currentTab) ? 'history' : 'active';
        const pageCount = Math.max(1, Math.ceil(jobsTotal / jobsPageSize));
        const label = document.getElementById(`jobs-page-${suffix}`);
        const previous = document.getElementById(`jobs-previous-${suffix}`);
        const next = document.getElementById(`jobs-next-${suffix}`);
        if (label) label.textContent = window.AVi18n.tpl`صفحة ${jobsPage} من ${pageCount} · ${jobsTotal} مهمة`;
        if (previous) previous.disabled = jobsPage <= 1;
        if (next) next.disabled = jobsPage >= pageCount;
    }

    /* ------------------------------------------------------------
       4. Fetch & Filter Jobs
       ------------------------------------------------------------ */
    async function fetchJobs() {
        if (jobsRequestInFlight) return;
        jobsRequestInFlight = true;
        try {
            const testParam = showTestJobs ? '&include_test=true' : '';
            const apiTab = ['waiting'].includes(currentTab) ? 'queued' : ['completed', 'failed'].includes(currentTab) ? 'history' : 'active';
            const res = await fetch(`/api/v1/admin/transcodes?tab=${apiTab}&page=${jobsPage}&limit=${jobsPageSize}${testParam}`, {
                credentials: 'include',
                cache: 'no-store',
                headers: { 'X-CSRF-Token': csrfToken }
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            cachedJobs = Array.isArray(data.items) ? data.items : [];
            jobsTotal = Number(data.total) || 0;
            updateJobsPagination();
            renderCurrentTab();

            const polledAt = document.getElementById('jobs-last-updated');
            if (polledAt) polledAt.textContent = new Date().toLocaleTimeString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-EG'));
        } catch (err) {
            const tbody = getJobsBody();
            if (tbody) {
                tbody.innerHTML = window.AVi18n.t('<tr><td colspan="9" class="table-empty-cell text-danger">تعذر الاتصال بخدمة وظائف التحويل.</td></tr>');
            }
        } finally {
            jobsRequestInFlight = false;
        }
    }
