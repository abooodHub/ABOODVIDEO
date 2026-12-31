function updateBatchProgress() {
        // A reload would discard selected File objects and interrupt browser uploads.
        const languageLocked = queue.some(item => !['COMPLETED', 'CANCELLED'].includes(item.status));
        const documents = [document];
        try { if (window.parent !== window) documents.push(window.parent.document); } catch (_) {}
        documents.forEach(doc => doc.querySelectorAll('[data-language-select]').forEach(select => {
            select.disabled = languageLocked;
            select.title = languageLocked ? window.AVi18n.t('أكمل الرفع أو امسح القائمة قبل تغيير اللغة.') : '';
        }));
        const totalFiles = queue.length;
        if (totalFiles === 0) {
            batchProgressCard.classList.add('hidden');
            return;
        }

        const completedFiles = queue.filter(q => q.status === 'COMPLETED').length;
        const totalBytes = queue.reduce((sum, q) => sum + q.size, 0);
        const uploadedBytes = queue.reduce((sum, q) => sum + q.bytesUploaded, 0);

        batchDoneCount.textContent = completedFiles;
        batchTotalFiles.textContent = totalFiles;

        const overallPct = totalBytes > 0 ? ((uploadedBytes / totalBytes) * 100).toFixed(1) : 0;
        batchOverallPct.textContent = `${overallPct}%`;
        if (batchProgressBarFill) {
            batchProgressBarFill.setAttribute('width', Math.min(100, Math.max(0, overallPct)));
        }

        // Calculate aggregate speed and ETA across active items
        const activeItems = queue.filter(q => q.status === 'UPLOADING');
        const aggregateSpeed = activeItems.reduce((sum, q) => sum + (q.speedBytesPerSec || 0), 0);
        batchTelemetrySpeed.textContent = formatSpeed(aggregateSpeed);

        const remainingBytes = Math.max(0, totalBytes - uploadedBytes);
        const overallEta = aggregateSpeed > 0 ? (remainingBytes / aggregateSpeed) : 0;
        batchTelemetryEta.textContent = formatEta(overallEta);

        batchTelemetryBytes.textContent = `${formatBytes(uploadedBytes)} / ${formatBytes(totalBytes)}`;
    }

    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // --- Initialize ---
    loadUploadEncoder();
    initDestinationFromUrl().then(() => {
        const params = new URLSearchParams(window.__AVUploadParams?.toString() || window.location.search);
        const pick = params.get('pick');
        if (pick === 'file' || pick === 'multiple') {
            setTimeout(() => {
                if (btnPickFiles) btnPickFiles.click();
            }, 300);
        } else if (pick === 'folder') {
            setTimeout(() => {
                if (btnPickFolder) btnPickFolder.click();
            }, 300);
        }
    });
