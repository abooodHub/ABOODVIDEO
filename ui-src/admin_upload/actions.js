function handleItemAction(item, action) {
        switch (action) {
            case 'remove':
                queue = queue.filter(q => q.id !== item.id);
                renderQueue();
                if (queue.length === 0) queueSection.classList.add('hidden');
                break;
            case 'pause':
                item.isPaused = true;
                item.status = 'PAUSED';
                updateItemContent(item, item.domEl);
                updateQueueHeaderStats();
                if (item.uploadId) {
                    fetch(`/api/v1/uploads/${item.uploadId}/pause`, {
                        method: 'POST',
                        credentials: 'include',
                        headers: { 'X-CSRF-Token': getCsrfToken() }
                    }).catch(() => {});
                }
                break;
            case 'resume':
                item.isPaused = false;
                item.status = 'UPLOADING';
                updateItemContent(item, item.domEl);
                updateQueueHeaderStats();
                if (item.uploadId) {
                    fetch(`/api/v1/uploads/${item.uploadId}/resume`, {
                        method: 'POST',
                        credentials: 'include',
                        headers: { 'X-CSRF-Token': getCsrfToken() }
                    }).catch(() => {});
                }
                break;
            case 'cancel':
                itemPendingCancel = item;
                cancelItemFilename.textContent = item.filename;
                modalConfirmItem.classList.add('is-open');
                break;
            case 'retry':
                item.destination = item.destination || { ...currentFolder };
                item.status = 'QUEUED';
                item.errorMessage = null;
                item.isCancelled = false;
                item.isPaused = false;
                updateItemContent(item, item.domEl);
                updateQueueHeaderStats();
                if (!isBatchRunning) {
                    startBatch();
                } else {
                    scheduleNextUpload();
                }
                break;
        }
    }

    // Modal Item Cancel Confirmations
    btnCancelItemNo.addEventListener('click', () => {
        itemPendingCancel = null;
        modalConfirmItem.classList.remove('is-open');
    });

    btnCancelItemYes.addEventListener('click', () => {
        if (itemPendingCancel) {
            itemPendingCancel.isCancelled = true;
            itemPendingCancel.status = 'CANCELLED';
            if (itemPendingCancel.uploadId) {
                fetch(`/api/v1/uploads/${itemPendingCancel.uploadId}/cancel`, {
                    method: 'POST',
                    credentials: 'include',
                    headers: { 'X-CSRF-Token': getCsrfToken() }
                }).catch(() => {});
            }
            updateItemContent(itemPendingCancel, itemPendingCancel.domEl);
            updateQueueHeaderStats();
            updateBatchProgress();
        }
        itemPendingCancel = null;
        modalConfirmItem.classList.remove('is-open');
    });

    // --- Batch Execution & Scheduling ---
    btnStartBatch.addEventListener('click', () => {
        startBatch();
    });

    btnClearQueue.addEventListener('click', () => {
        // Clear items that are not actively uploading
        queue = queue.filter(q => q.status === 'UPLOADING' || q.status === 'FINALIZING');
        renderQueue();
        if (queue.length === 0) {
            queueSection.classList.add('hidden');
        }
    });

    btnCancelBatch.addEventListener('click', () => {
        modalConfirmBatch.classList.add('is-open');
    });

    btnCancelBatchNo.addEventListener('click', () => {
        modalConfirmBatch.classList.remove('is-open');
    });

    btnCancelBatchYes.addEventListener('click', () => {
        isBatchRunning = false;
        queue.forEach(item => {
            if (item.status === 'UPLOADING' || item.status === 'PAUSED') {
                item.isCancelled = true;
                item.status = 'CANCELLED';
                if (item.uploadId) {
                    fetch(`/api/v1/uploads/${item.uploadId}/cancel`, {
                        method: 'POST',
                        credentials: 'include',
                        headers: { 'X-CSRF-Token': getCsrfToken() }
                    }).catch(() => {});
                }
                updateItemContent(item, item.domEl);
            } else if (item.status === 'QUEUED') {
                item.status = 'CANCELLED';
                updateItemContent(item, item.domEl);
            }
        });
        activeUploadsCount = 0;
        updateQueueHeaderStats();
        updateBatchProgress();
        modalConfirmBatch.classList.remove('is-open');
    });
