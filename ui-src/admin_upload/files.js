async function scanFileSystemEntry(entry) {
        if (entry.isFile) {
            return new Promise(resolve => {
                entry.file(file => resolve([file]), () => resolve([]));
            });
        }
        if (entry.isDirectory) {
            const reader = entry.createReader();
            const entries = await new Promise(resolve => {
                reader.readEntries(res => resolve(res), () => resolve([]));
            });
            const subFiles = [];
            for (let subEntry of entries) {
                const scanned = await scanFileSystemEntry(subEntry);
                subFiles.push(...scanned);
            }
            return subFiles;
        }
        return [];
    }

    // --- Queue Management ---
    function addFilesToQueue(incomingFiles) {
        // Filter video files
        const validVideos = incomingFiles.filter(isVideoFile);

        if (validVideos.length === 0) {
            alert(window.AVi18n.t('لم يتم العثور على ملفات فيديو مدعومة (MKV, MP4, MOV, TS, WEBM).'));
            return;
        }

        // Natural sort by filename so episodes are queued in proper sequence
        validVideos.sort((a, b) => naturalCompare(a.name, b.name));

        // Deduplicate against existing items in queue
        const existingKeys = new Set(queue.map(q => `${q.filename}__${q.size}`));
        let addedCount = 0;

        validVideos.forEach(file => {
            const key = `${file.name}__${file.size}`;
            if (existingKeys.has(key)) return;
            existingKeys.add(key);

            const item = {
                id: 'item_' + Date.now() + '_' + Math.random().toString(36).substr(2, 6),
                file: file,
                filename: file.name,
                size: file.size,
                previewUrl: /^(video\/(mp4|webm|ogg))$/i.test(file.type || '') ? URL.createObjectURL(file) : '',
                status: 'READY', // READY, QUEUED, UPLOADING, PAUSED, FINALIZING, COMPLETED, FAILED, CANCELLED
                uploadId: null,
                videoId: null,
                episodeNumber: detectEpisodeNumber(file.name),
                titleOverride: '',
                processingWarning: '',
                progressPct: 0,
                bytesUploaded: 0,
                speedBytesPerSec: 0,
                etaSeconds: 0,
                errorMessage: null,
                totalChunks: Math.ceil(file.size / CHUNK_SIZE),
                currentChunk: 0,
                isPaused: false,
                isCancelled: false,
                startTime: 0,
                lastTime: 0,
                lastBytes: 0,
                domEl: null
            };

            queue.push(item);
            addedCount++;
        });

        if (addedCount > 0) {
            renderQueue();
            queueSection.classList.remove('hidden');
            loadUploadEncoder();
        }
    }
