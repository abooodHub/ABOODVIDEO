function filterJobs(tab, jobs) {
        let result = jobs;

        if (tab === 'active') result = result.filter(j => ['PROCESSING', 'VERIFYING'].includes(j.status));
        else if (tab === 'waiting') result = result.filter(j => ['QUEUED', 'PROBING'].includes(j.status));
        else if (tab === 'ready') result = [];
        else if (tab === 'completed') result = result.filter(j => j.status === 'COMPLETED');
        else if (tab === 'failed') result = result.filter(j => ['FAILED', 'CANCELLED'].includes(j.status));

        if (statusFilter) {
            result = result.filter(j => j.status === statusFilter);
        }

        if (searchFilter) {
            result = result.filter(j => (j.video_title || '').toLowerCase().includes(searchFilter));
        }

        return result;
    }

    function getJobsBody() {
        return document.getElementById(['completed', 'failed'].includes(currentTab) ? 'jobs-tbody-history' : 'jobs-tbody-active') || document.getElementById('jobs-tbody');
    }

    function renderCurrentTab() {
        const tbody = getJobsBody();
        if (!tbody) return;

        const filtered = filterJobs(currentTab, cachedJobs);
        renderStudioForTab();
        if (!filtered.length) {
            tbody.innerHTML = window.AVi18n.tpl`
                <tr>
                    <td colspan="9" class="table-empty-cell">
                        <div class="state-empty state-empty-padded">
                            <div class="empty-title">لا توجد وظائف معالجة في هذا التبويب (${esc(currentTab)})</div>
                            <div class="empty-desc">طابور المهام محدث وخالٍ من العمليات المعلقة حالياً.</div>
                        </div>
                    </td>
                </tr>`;
            return;
        }

        tbody.innerHTML = filtered.map(job => renderJobRow(job)).join('');
        attachPosters(tbody);
    }

    /* ------------------------------------------------------------
       5. Render Individual Job Row (Table V3)
       ------------------------------------------------------------ */
