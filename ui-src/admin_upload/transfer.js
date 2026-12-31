async function processItemUpload(item) {
        await transferPolicyReady;
        item.startTime = Date.now();
        item.lastTime = item.startTime;
        item.lastBytes = item.bytesUploaded;

        try {
            // Step 1: Initiate session if not exists
            let receivedChunksSet = new Set();
            if (!item.uploadId) {
                const initRes = await fetch('/api/v1/uploads/initiate', {
                    method: 'POST',
                    credentials: 'include',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRF-Token': getCsrfToken()
                    },
                    body: JSON.stringify({
                        title: item.titleOverride?.trim() || cleanTitle(item.filename),
                        filename: item.filename,
                        file_size_bytes: item.size,
                        chunk_size_bytes: CHUNK_SIZE,
                        folder_id: (item.destination || currentFolder).folderId,
                        series_id: (item.destination || currentFolder).seriesId,
                        season_id: (item.destination || currentFolder).seasonId,
                        series_name: (item.destination || currentFolder).seriesName,
                        season_number: (item.destination || currentFolder).seasonNumber,
                        episode_number: (item.destination || currentFolder).seasonNumber ? Number(item.episodeNumber) : null,
                        visibility: 'PRIVATE'
                    })
                });

                if (!initRes.ok) {
                    const errData = await initRes.json().catch(() => ({}));
                    throw new Error(window.AVi18n.t(errData.detail) || errData.error?.message || window.AVi18n.tpl`فشل بدء الجلسة (HTTP ${initRes.status})`);
                }

                const initData = await initRes.json();
                item.uploadId = initData.upload_id;
                item.videoId = initData.video_id;
                item.totalChunks = initData.total_chunks || Math.ceil(item.size / CHUNK_SIZE);
            } else {
                // Query status to discover already received chunks
                const statusRes = await fetch(`/api/v1/uploads/${item.uploadId}/status`, {
                    credentials: 'include'
                });
                if (statusRes.ok) {
                    const statusData = await statusRes.json();
                    receivedChunksSet = new Set(statusData.received_chunks || []);
                    item.bytesUploaded = statusData.bytes_received || 0;
                }
            }

            // Step 2: Upload Chunks Loop
            for (let i = 0; i < item.totalChunks; i++) {
                if (item.isCancelled) return;

                // Handle pause loop
                while (item.isPaused) {
                    await new Promise(r => setTimeout(r, 400));
                    if (item.isCancelled) return;
                }

                // If already uploaded, advance
                if (receivedChunksSet.has(i)) continue;

                item.currentChunk = i;
                const start = i * CHUNK_SIZE;
                const end = Math.min(start + CHUNK_SIZE, item.size);
                const chunkBlob = item.file.slice(start, end);

                // Chunk upload with up to 3 automatic retries
                let chunkUploaded = false;
                let chunkError = null;

                const chunkStarted = performance.now();
                for (let attempt = 1; attempt <= 3; attempt++) {
                    if (item.isCancelled) return;

                    const formData = new FormData();
                    formData.append('chunk_index', i);
                    formData.append('chunk_file', chunkBlob, `part.${i}`);

                    try {
                        const chunkRes = await window.abvUploadChunk(`/api/v1/uploads/${item.uploadId}/chunk`, formData, getCsrfToken(), item.file.name);

                        if (chunkRes.ok) {
                            chunkUploaded = true;
                            break;
                        } else {
                            const errBody = await chunkRes.json().catch(() => ({}));
                            chunkError = new Error(window.AVi18n.t(errBody.detail) || window.AVi18n.tpl`خطأ جزء ${i + 1} (HTTP ${chunkRes.status})`);
                        }
                    } catch (netErr) {
                        chunkError = netErr;
                    }

                    if (attempt < 3 && !item.isCancelled) {
                        await new Promise(r => setTimeout(r, attempt * 1000));
                    }
                }

                if (chunkUploaded && uploadLimitKbps > 0) {
                    const targetMs = ((end - start) * 8 / (uploadLimitKbps * 1000)) * 1000;
                    const until = chunkStarted + targetMs;
                    while (performance.now() < until && !item.isCancelled) {
                        await new Promise(r => setTimeout(r, Math.min(500, Math.max(1, until - performance.now()))));
                    }
                }
                if (!chunkUploaded) {
                    throw chunkError || new Error(window.AVi18n.tpl`تعذر رفع الجزء ${i + 1} بعد 3 محاولات`);
                }

                // Chunk successful, update telemetry
                item.bytesUploaded += (end - start);
                let rawPct = (item.bytesUploaded / item.size) * 100;
                if (i + 1 < item.totalChunks && rawPct >= 100) rawPct = 99.9;
                item.progressPct = Number(rawPct.toFixed(1));

                const now = Date.now();
                const timeDiff = (now - item.lastTime) / 1000;
                if (timeDiff >= 0.5) {
                    const bytesDiff = item.bytesUploaded - item.lastBytes;
                    item.speedBytesPerSec = bytesDiff / timeDiff;
                    const remBytes = Math.max(0, item.size - item.bytesUploaded);
                    item.etaSeconds = item.speedBytesPerSec > 0 ? (remBytes / item.speedBytesPerSec) : 0;
                    item.lastTime = now;
                    item.lastBytes = item.bytesUploaded;
                }

                updateItemContent(item, item.domEl);
                updateBatchProgress();
            }

            // Step 3: Finalize & Validation
            if (item.isCancelled) return;
            item.status = 'FINALIZING';
            updateItemContent(item, item.domEl);

            const finRes = await fetch(`/api/v1/uploads/${item.uploadId}/finalize`, {
                method: 'POST',
                credentials: 'include',
                headers: { 'X-CSRF-Token': getCsrfToken() }
            });

            if (!finRes.ok) {
                const finErr = await finRes.json().catch(() => ({}));
                throw new Error(window.AVi18n.t(finErr.detail) || finErr.error?.message || window.AVi18n.tpl`فشل التحقق الأمني من الفيديو (HTTP ${finRes.status})`);
            }

            const finData = await finRes.json();
            item.videoId = finData.video_id;

            // Every uploaded video is queued using the settings reviewed before Start.
            try {
                const transcodeResponse = await fetch(`/api/v1/admin/videos/${item.videoId}/transcode`, {
                    method: 'POST', credentials: 'include',
                    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCsrfToken() },
                    body: JSON.stringify(item.processing.options)
                });
                if (!transcodeResponse.ok) item.processingWarning = `HTTP ${transcodeResponse.status}`;
                else item.transcodeQueued = true;
            } catch (_) { item.processingWarning = window.AVi18n.t('تعذر الاتصال بالخادم'); }

            // Completed!
            item.status = 'COMPLETED';
            item.progressPct = 100;
            item.bytesUploaded = item.size;
            updateItemContent(item, item.domEl);

        } catch (err) {
            if (item.isCancelled) {
                item.status = 'CANCELLED';
            } else {
                item.status = 'FAILED';
                item.errorMessage = window.AVi18n.t(err.message) || window.AVi18n.t('حدث خطأ أثناء الرفع');
            }
            updateItemContent(item, item.domEl);
        }
    }

    // --- Batch Telemetry & Progress Display ---
