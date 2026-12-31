async function startBatch() {
        await destinationReady;
        if (destinationError || isBatchRunning) return;
        await loadUploadEncoder();
        const processing = currentProcessingChoice();
        if (!processing || isBatchRunning) { updateProcessingChoice(); return; }
        const readyItems = queue.filter(item => item.status === 'READY');
        const episodeKeys = new Set();
        for (const item of readyItems) {
            const target = item.uploadId && item.destination ? item.destination : currentFolder;
            if (!target.seasonNumber) continue;
            const episode = Number(item.episodeNumber);
            if (!Number.isInteger(episode) || episode < 1 || episode > 99999) {
                alert(window.AVi18n.tpl`تعذر تحديد رقم الحلقة من اسم الملف. أدخل رقمه:\n${item.filename}`);
                item.domEl?.querySelector('[data-season-field="episode"]')?.focus();
                return;
            }
            const key = `${target.seasonId || target.seriesName}:${target.seasonNumber}:${episode}`;
            if (episodeKeys.has(key)) {
                alert(window.AVi18n.t('يوجد رقم حلقة مكرر في القائمة. صحح الأرقام قبل بدء الرفع.'));
                return;
            }
            episodeKeys.add(key);
        }
        // Mark all READY items as QUEUED
        queue.forEach(item => {
            if (item.status === 'READY') {
                if (!item.uploadId) item.destination = { ...currentFolder };
                if (!item.processing) item.processing = { options: { ...processing.options, enabled_qualities: [...processing.options.enabled_qualities] } };
                item.status = 'QUEUED';
                updateItemContent(item, item.domEl);
            }
        });

        isBatchRunning = true;
        updateQueueHeaderStats();
        scheduleNextUpload();
    }

    function scheduleNextUpload() {
        if (!isBatchRunning) return;
        if (!transferPolicyLoaded) return;

        while (activeUploadsCount < concurrencyLimit) {
            const nextItem = queue.find(q => q.status === 'QUEUED');
            if (!nextItem) break;

            activeUploadsCount++;
            nextItem.status = 'UPLOADING';
            updateItemContent(nextItem, nextItem.domEl);
            updateQueueHeaderStats();

            processItemUpload(nextItem).finally(() => {
                activeUploadsCount = Math.max(0, activeUploadsCount - 1);
                scheduleNextUpload();
                updateQueueHeaderStats();
                updateBatchProgress();
            });
        }

        // Check if entire batch completed
        const pendingItems = queue.filter(q => q.status === 'QUEUED' || q.status === 'UPLOADING' || q.status === 'FINALIZING');
        if (pendingItems.length === 0 && activeUploadsCount === 0) {
            isBatchRunning = false;
            updateQueueHeaderStats();
        }
    }

    // --- Individual Resumable Upload Engine ---
