function renderQueue() {
        queueList.innerHTML = '';
        queue.forEach(item => {
            const el = createItemElement(item);
            item.domEl = el;
            queueList.appendChild(el);
        });

        updateQueueHeaderStats();
        updateBatchProgress();
    }

    function updateQueueHeaderStats() {
        if (btnChangeDest) btnChangeDest.disabled = isBatchRunning;
        processingControls.disabled = isBatchRunning;
        const totalFiles = queue.length;
        processingControls.classList.toggle('hidden', totalFiles === 0);
        const totalBytes = queue.reduce((sum, item) => sum + item.size, 0);

        queueCountBadge.textContent = `${totalFiles} ${totalFiles === 1 ? window.AVi18n.t('ملف') : (totalFiles <= 10 ? window.AVi18n.t('ملفات') : window.AVi18n.t('ملفاً'))}`;
        queueSizeBadge.textContent = formatBytes(totalBytes);

        const completedCount = queue.filter(q => q.status === 'COMPLETED').length;
        const activeCount = queue.filter(q => q.status === 'UPLOADING' || q.status === 'FINALIZING').length;
        const queuedCount = queue.filter(q => q.status === 'QUEUED' || q.status === 'READY').length;
        if (window.parent !== window) {
            window.parent.postMessage({ type: 'abv-upload-activity', active: activeCount }, window.location.origin);
        }

        summaryCompletedNum.textContent = completedCount;
        summaryActiveNum.textContent = activeCount;
        summaryQueuedNum.textContent = queuedCount;

        if (completedCount > 0 || activeCount > 0) {
            queueStatusSummary.classList.remove('hidden');
        } else {
            queueStatusSummary.classList.add('hidden');
        }

        // Show/hide Processing Queue button
        if (queue.some(item => item.transcodeQueued)) {
            linkProcessingQueue.classList.remove('hidden');
        } else {
            linkProcessingQueue.classList.add('hidden');
        }

        // Start / Cancel Batch button states
        if (isBatchRunning) {
            btnStartBatch.classList.add('hidden');
            btnCancelBatch.classList.remove('hidden');
            batchProgressCard.classList.remove('hidden');
        } else {
            btnStartBatch.classList.remove('hidden');
            btnCancelBatch.classList.add('hidden');
            if (activeCount === 0 && completedCount === 0) {
                batchProgressCard.classList.add('hidden');
            } else if (completedCount > 0) {
                batchProgressCard.classList.remove('hidden');
            }
        }

        const choice = currentProcessingChoice();
        btnStartBatch.disabled = destinationError || !choice || queuedCount === 0;
        btnStartBatchLabel.textContent = !uploadEncoderDefaults ? window.AVi18n.t('تحميل إعدادات الإنكودر…') : !choice ? window.AVi18n.t('اختر دقة إخراج') : window.AVi18n.tpl`بدء رفع وتحويل ${queuedCount} ملفات`;
    }

    function createItemElement(item) {
        const el = document.createElement('div');
        el.className = `upload-item item-status-${item.status.toLowerCase()}`;
        el.id = item.id;

        updateItemContent(item, el);
        return el;
    }

    function updateItemContent(item, el) {
        el.className = `upload-item item-status-${item.status.toLowerCase()}`;
        if (item.status === 'UPLOADING' || item.status === 'FINALIZING') el.classList.add('is-uploading');
        if (item.status === 'COMPLETED') el.classList.add('is-completed');
        if (item.status === 'FAILED') el.classList.add('is-failed');
        if (item.status === 'PAUSED') el.classList.add('is-paused');

        // Status badge label and class
        let badgeCls = 'badge-ready';
        let badgeText = window.AVi18n.t('جاهز للرفع');

        switch (item.status) {
            case 'QUEUED':
                badgeCls = 'badge-queued';
                badgeText = window.AVi18n.t('في الانتظار');
                break;
            case 'UPLOADING':
                badgeCls = 'badge-uploading';
                badgeText = window.AVi18n.t('جارٍ الرفع');
                break;
            case 'FINALIZING':
                badgeCls = 'badge-uploading';
                badgeText = window.AVi18n.t('التحقق الأمني...');
                break;
            case 'PAUSED':
                badgeCls = 'badge-paused';
                badgeText = window.AVi18n.t('متوقف');
                break;
            case 'COMPLETED':
                badgeCls = 'badge-completed';
                badgeText = window.AVi18n.t('مكتمل');
                break;
            case 'FAILED':
                badgeCls = 'badge-failed';
                badgeText = window.AVi18n.t('فشل');
                break;
            case 'CANCELLED':
                badgeCls = 'badge-cancelled';
                badgeText = window.AVi18n.t('ملغي');
                break;
        }

        // Action controls
        let actionsHtml = '';
        if (item.status === 'READY') {
            actionsHtml = window.AVi18n.tpl`<button type="button" class="item-btn-remove" data-action="remove" title="إزالة من القائمة" aria-label="إزالة">✕</button>`;
        } else if (item.status === 'UPLOADING') {
            actionsHtml = window.AVi18n.tpl`
                <button type="button" class="btn btn-secondary btn-sm" data-action="pause">إيقاف مؤقت</button>
                <button type="button" class="btn btn-danger btn-sm" data-action="cancel">إلغاء</button>
            `;
        } else if (item.status === 'PAUSED') {
            actionsHtml = window.AVi18n.tpl`
                <button type="button" class="btn btn-primary btn-sm" data-action="resume">استئناف</button>
                <button type="button" class="btn btn-danger btn-sm" data-action="cancel">إلغاء</button>
            `;
        } else if (item.status === 'FAILED') {
            actionsHtml = window.AVi18n.tpl`<button type="button" class="btn btn-secondary btn-sm" data-action="retry">إعادة المحاولة</button>`;
        }

        // Progress section (shown for UPLOADING, PAUSED, FINALIZING, COMPLETED, FAILED)
        let progressHtml = '';
        if (item.status !== 'READY' && item.status !== 'QUEUED') {
            const pct = item.progressPct.toFixed(1);
            let telemetryHtml = '';

            if (item.status === 'COMPLETED') {
                telemetryHtml = `
                    <div class="${item.processingWarning ? 'item-msg-error' : 'item-msg-success'}">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                        <span>${item.processingWarning ? window.AVi18n.t('اكتمل الرفع · تعذر تأكيد بدء التحويل') : window.AVi18n.t('اكتمل الرفع · أُضيف إلى طابور التحويل')}</span>
                    </div>
                `;
            } else if (item.status === 'FAILED') {
                telemetryHtml = window.AVi18n.tpl`
                    <div class="item-msg-error">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
                        <span>فشل الرفع: ${escapeHtml(item.errorMessage || window.AVi18n.t('حدث خطأ في الشبكة'))}</span>
                    </div>
                `;
            } else {
                telemetryHtml = `
                    <div class="item-telemetry-row">
                        <span class="item-pct-text dir-ltr">${pct}%</span>
                        <div class="item-metrics">
                            <span class="dir-ltr">${formatBytes(item.bytesUploaded)} / ${formatBytes(item.size)}</span>
                            <span class="dir-ltr">${formatSpeed(item.speedBytesPerSec)}</span>
                            <span>${formatEta(item.etaSeconds)}</span>
                        </div>
                    </div>
                `;
            }

            progressHtml = `
                <div class="item-progress-section">
                    <div class="item-progress-bar-shell">
                        <svg class="item-progress-svg" viewBox="0 0 100 6" preserveAspectRatio="none">
                            <rect class="progress-bg" x="0" y="0" width="100" height="6" rx="3"></rect>
                            <rect class="progress-fill" x="0" y="0" width="${pct}" height="6" rx="3"></rect>
                        </svg>
                    </div>
                    ${telemetryHtml}
                </div>
            `;
        }

        el.innerHTML = `
            <div class="item-main-row">
                <div class="item-file-info">
                    ${item.previewUrl ? `<video class="upload-source-preview" src="${escapeHtml(item.previewUrl)}" preload="metadata" controls playsinline aria-label="معاينة ${escapeHtml(item.filename)}"></video>` : ''}
                    <div class="item-icon" aria-hidden="true">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>
                    </div>
                    <div class="item-names-box">
                        <span class="item-filename" title="${escapeHtml(item.filename)}">${escapeHtml(item.filename)}</span>
                        <span class="item-filesize dir-ltr">${formatBytes(item.size)}</span>
                        ${(item.destination || currentFolder).seasonNumber ? window.AVi18n.tpl`<div class="season-item-fields"><label>الحلقة <input type="number" min="1" max="99999" data-season-field="episode" value="${item.episodeNumber || ''}" ${item.status !== 'READY' ? 'disabled' : ''} aria-label="رقم الحلقة"></label></div>` : ''}
                    </div>
                </div>
                <div class="item-trailing-box">
                    <span class="badge-status ${badgeCls}">${badgeText}</span>
                    <div class="item-actions">${actionsHtml}</div>
                </div>
            </div>
            ${progressHtml}
        `;

        // Bind control buttons
        el.querySelectorAll('[data-action]').forEach(btn => {
            const action = btn.dataset.action;
            btn.onclick = (e) => {
                e.stopPropagation();
                handleItemAction(item, action);
            };
        });
        el.querySelectorAll('[data-season-field]').forEach(input => {
            input.addEventListener('input', () => {
                if (input.dataset.seasonField === 'episode') item.episodeNumber = input.value ? Number(input.value) : null;
            });
        });
    }
