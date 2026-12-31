async function viewDiag(jobId) {
        try {
            const res = await fetch(`/api/v1/admin/transcodes/${jobId}`, {
                headers: { 'X-CSRF-Token': csrfToken }
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            currentDiagData = data;

            // Populate metadata
            const setText = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
            setText('diag-job-id-header', data.id);
            setText('diag-job-id', data.id);
            setText('diag-error-code', data.error_code || window.AVi18n.t('NONE (سليم)'));
            const attemptEl = document.getElementById('diag-attempt');
            if (attemptEl) attemptEl.innerHTML = `<span class="dir-ltr font-mono text-number">${data.attempt || 1} / ${data.max_attempts || 3}</span>`;
            setText('diag-worker', data.worker_id || 'RQ Worker');
            setText('diag-started-at', data.started_at ? new Date(data.started_at).toLocaleString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-EG')) : '—');
            setText('diag-completed-at', data.completed_at ? new Date(data.completed_at).toLocaleString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-EG')) : '—');
            const formatSize = bytes => bytes > 0
                ? new Intl.NumberFormat(document.documentElement.lang === 'en' ? 'en' : 'ar', {
                    style: 'unit', unit: 'gigabyte', maximumFractionDigits: 2
                }).format(bytes / 1e9) : '—';
            setText('diag-source-size', formatSize(data.video_source_size));
            setText('diag-output-size', formatSize(data.output_size_bytes));

            // Populate Checkpoint Recovery Card
            const recoveryBox = document.getElementById('diag-recovery-box');
            if (recoveryBox) {
                const recRenditions = data.recoverable_renditions || [];
                const regenRenditions = data.regenerate_renditions || [];
                if (recRenditions.length > 0 || regenRenditions.length > 0) {
                    const totalRenditions = recRenditions.length + regenRenditions.length;
                    setText('recovery-summary-text', window.AVi18n.tpl`${recRenditions.length} من ${totalRenditions} جودات محفوظة ومكتملة`);
                    const listEl = document.getElementById('recovery-renditions-list');
                    if (listEl) {
                        listEl.innerHTML = recRenditions.map(r => `<span class="recovery-rendition-pill">✓ ${esc(r)}</span>`).join('');
                    }
                    setText('recovery-target-rendition', regenRenditions.length ? regenRenditions.join(', ') : window.AVi18n.t('جميع الجودات مكتملة'));
                    recoveryBox.classList.remove('hidden');
                } else {
                    recoveryBox.classList.add('hidden');
                }
            }

            // Populate Human-readable Diagnosis Banner
            const summaryBox = document.getElementById('diag-summary-box');
            const summaryTitle = document.getElementById('diag-summary-title');
            const summaryDesc = document.getElementById('diag-summary-desc');
            if (summaryBox && summaryTitle && summaryDesc) {
                summaryBox.className = 'diag-summary-box';
                if (data.status === 'FAILED') {
                    summaryBox.classList.add('is-danger');
                    summaryTitle.textContent = window.AVi18n.tpl`فشل التحويل (${data.error_code || 'TRANSCODE_ERROR'})`;
                    if (data.error_code === 'TRANSCODE_ABANDONED') {
                        summaryDesc.textContent = window.AVi18n.t('توقف المعالج نتيجة إعادة تشغيل الخادم أو انقطاع الحاوية قبل إتمام كافة الجودات. الجودات السابقة محفوظة في نقطة الاسترداد ويمكن استئناف المعالجة دون إعادة إنشائها.');
                    } else if (data.error_code === 'CHECKPOINT_MISMATCH') {
                        summaryDesc.textContent = window.AVi18n.t('فشل التحقق من تطابق وسلامة ملفات الجودات المخزنة في نقطة الاسترداد.');
                    } else {
                        summaryDesc.textContent = window.AVi18n.t(data.error_message) || window.AVi18n.t('حدث خطأ أثناء معالجة ملف الفيديو، يمكنك مراجعة السجل التقني أدناه.');
                    }
                } else if (data.status === 'PROCESSING' || data.status === 'PROBING') {
                    summaryBox.classList.add('is-info');
                    summaryTitle.textContent = window.AVi18n.tpl`قيد المعالجة النشطة (${data.current_rendition || window.AVi18n.t('الترميز')})`;
                    summaryDesc.textContent = window.AVi18n.tpl`المعالج يعمل بسرعة ${data.ffmpeg_speed || 1}x بمعدل ${data.ffmpeg_fps || 0} إطار/ثانية.`;
                } else if (data.status === 'COMPLETED') {
                    summaryBox.classList.add('is-success');
                    summaryTitle.textContent = window.AVi18n.t('اكتملت جميع مراحل التحويل بنجاح');
                    summaryDesc.textContent = window.AVi18n.t('الفيديو متاح للمشاهدة بتقنية HLS التكيفية بجميع الجودات المستهدفة.');
                } else {
                    summaryBox.classList.add('is-info');
                    summaryTitle.textContent = window.AVi18n.tpl`حالة الوظيفة: ${data.status}`;
                    summaryDesc.textContent = window.AVi18n.t('الوظيفة مدرجة في طابور انتظار المعالجة وستبدأ فور توفر موارد العامل.');
                }
            }

            // Raw Monospace Block inside Collapsed Details
            const logDetails = document.getElementById('diag-log-details');
            if (logDetails) logDetails.open = false;

            const pre = document.getElementById('diag-content');
            if (pre) {
                pre.textContent = JSON.stringify(data, null, 2);
            }

            // Retry Button Visibility
            const retryBtn = document.getElementById('btn-diag-retry');
            if (retryBtn) {
                if (['FAILED', 'CANCELLED'].includes(data.status) && (data.attempt < data.max_attempts)) {
                    retryBtn.classList.remove('hidden');
                    retryBtn.onclick = () => retryJob(data.id, data.regenerate_renditions);
                } else {
                    retryBtn.classList.add('hidden');
                }
            }

            const modal = document.getElementById('diag-modal');
            if (modal && !modal.open) modal.showModal();
        } catch (_) {
            showFeedback(window.AVi18n.t('تعذر جلب تفاصيل التشخيص الفني.'), true);
        }
    }

    function closeModal() {
        const modal = document.getElementById('diag-modal');
        if (modal && modal.open) modal.close();
    }

    function attachPosters(root) {
        root.querySelectorAll('[data-poster]').forEach(slot => {
            const id = slot.getAttribute('data-poster');
            if (!id) return;
            const img = new Image();
            img.alt = '';
            img.onload = () => { slot.innerHTML = ''; slot.appendChild(img); };
            img.onerror = () => {};
            img.src = `/api/v1/admin/videos/${id}/poster`;
        });
    }

    /* ------------------------------------------------------------
       9. Event Listeners & Tab Handlers
       ------------------------------------------------------------ */
    document.addEventListener('DOMContentLoaded', () => {
        // Tab switching
        document.querySelectorAll('.tab-btn[data-tab]').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.tab-btn').forEach(b => {
                    b.classList.remove('is-active');
                    b.setAttribute('aria-selected', 'false');
                });
                btn.classList.add('is-active');
                btn.setAttribute('aria-selected', 'true');
                currentTab = btn.getAttribute('data-tab') || 'active';
                jobsPage = 1;
                document.querySelectorAll('.tab-panel').forEach(panel => {
                    const isCurrent = panel.id === btn.getAttribute('aria-controls');
                    panel.classList.toggle('hidden', !isCurrent);
                });
                btn.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
                fetchJobs();
                fetchLocalStudioProcessing();
            });
        });

        [['previous', 'active', -1], ['next', 'active', 1], ['previous', 'history', -1], ['next', 'history', 1]].forEach(([direction, group, delta]) => {
            document.getElementById(`jobs-${direction}-${group}`)?.addEventListener('click', () => {
                jobsPage = Math.max(1, jobsPage + delta);
                fetchJobs();
            });
        });

        // Refresh button
        const refreshBtn = document.getElementById('btn-refresh-jobs');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => {
                fetchJobs();
                fetchQueueStats();
                fetchWorkerStatus();
            });
        }

        // Status Filter dropdown
        const statusSelect = document.getElementById('filter-job-status');
        if (statusSelect) {
            statusSelect.addEventListener('change', (e) => {
                statusFilter = e.target.value;
                renderCurrentTab();
            });
        }

        // Title search input
        const titleInput = document.getElementById('filter-job-title');
        if (titleInput) {
            titleInput.addEventListener('input', (e) => {
                searchFilter = e.target.value.trim().toLowerCase();
                renderCurrentTab();
            });
        }

        // Test jobs toggle
        const testToggle = document.getElementById('toggle-test-jobs');
        if (testToggle) {
            testToggle.checked = showTestJobs;
            testToggle.addEventListener('change', (e) => {
                showTestJobs = e.target.checked;
                fetchJobs();
                fetchQueueStats();
            });
        }

        // Close diag modal
        const closeDiagBtn = document.getElementById('btn-close-diag');
        const closeDiagFooter = document.getElementById('btn-diag-close');
        if (closeDiagBtn) closeDiagBtn.addEventListener('click', closeModal);
        if (closeDiagFooter) closeDiagFooter.addEventListener('click', closeModal);

        // Copy buttons
        const copyJobIdBtn = document.getElementById('btn-copy-job-id');
        if (copyJobIdBtn) {
            copyJobIdBtn.addEventListener('click', () => {
                if (currentDiagData && currentDiagData.id) {
                    navigator.clipboard.writeText(currentDiagData.id).then(() => {
                        showFeedback(window.AVi18n.t('تم نسخ معرّف الوظيفة.'));
                    });
                }
            });
        }

        const copyDiagLogBtn = document.getElementById('btn-copy-diag-log');
        if (copyDiagLogBtn) {
            copyDiagLogBtn.addEventListener('click', () => {
                const pre = document.getElementById('diag-content');
                if (pre) {
                    navigator.clipboard.writeText(pre.textContent).then(() => {
                        showFeedback(window.AVi18n.t('تم نسخ سجل التشخيص بالكامل.'));
                    });
                }
            });
        }

        // Event delegation for actions
        document.addEventListener('click', (e) => {
            const target = e.target.closest('[data-action]');
            if (!target) return;
            const action = target.getAttribute('data-action');
            const id = target.getAttribute('data-id');
            if (action === 'view-diag' || action === 'view-log') {
                viewDiag(id);
            } else if (action === 'cancel-job') {
                cancelJob(id);
            } else if (action === 'priority-job') {
                changePriority(id, target.getAttribute('data-priority'));
            } else if (action === 'retry-job') {
                const regen = (target.getAttribute('data-regenerate') || '').split(',').filter(Boolean);
                retryJob(id, regen);
            }
        });

        // Initial fetch
        fetchWorkerStatus();
        fetchJobs();
        fetchQueueStats();
        fetchLocalStudioProcessing();

        // Intervals
        fetchSystem();
        window.setInterval(fetchWorkerStatus, 5000);
        window.setInterval(fetchJobs, 3000);
        window.setInterval(fetchQueueStats, 10000);
        window.setInterval(fetchLocalStudioProcessing, 3000);
    });

    // Global exports for legacy test compatibility
    window.viewDiag = viewDiag;
    window.cancelJob = cancelJob;
    window.retryJob = retryJob;
    window.closeModal = closeModal;
