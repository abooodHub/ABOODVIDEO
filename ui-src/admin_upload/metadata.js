function formatBytes(bytes) {
        if (!bytes || bytes <= 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        const val = (bytes / Math.pow(k, i)).toFixed(i >= 3 ? 1 : 0);
        return `${val} ${sizes[i]}`;
    }

    function formatSpeed(bytesPerSec) {
        if (!bytesPerSec || bytesPerSec <= 0) return '0 MB/s';
        if (bytesPerSec >= 1024 * 1024) {
            return `${(bytesPerSec / (1024 * 1024)).toFixed(1)} MB/s`;
        }
        return `${(bytesPerSec / 1024).toFixed(0)} KB/s`;
    }

    function formatEta(seconds) {
        if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return '--:--';
        const s = Math.round(seconds);
        if (s < 60) return window.AVi18n.tpl`متبقي ${s} ثانية`;
        const m = Math.floor(s / 60);
        const remS = s % 60;
        if (m < 60) return window.AVi18n.tpl`متبقي ${m}د ${remS}ث`;
        const h = Math.floor(m / 60);
        return window.AVi18n.tpl`متبقي ${h}س ${m % 60}د`;
    }

    /* @include filenames.mjs */
// --- Supported Video Extensions ---
    const SUPPORTED_EXTS = new Set(['mkv', 'mp4', 'mov', 'ts', 'webm', 'm4v', 'avi', 'flv']);

    function isVideoFile(file) {
        if (file.type && file.type.startsWith('video/')) return true;
        const ext = file.name.split('.').pop().toLowerCase();
        return SUPPORTED_EXTS.has(ext);
    }

    // --- DOM Elements ---
    const dropzoneSection = document.getElementById('dropzone-section');
    const btnPickFiles = document.getElementById('btn-pick-files');
    const btnPickFolder = document.getElementById('btn-pick-folder');
    const fileInputFiles = document.getElementById('file-input-files');
    const fileInputFolder = document.getElementById('file-input-folder');
    const seasonUploadHint = document.getElementById('season-upload-hint');

    const destinationCard = document.getElementById('destination-card');
    const destinationPath = document.getElementById('destination-path');
    const btnChangeDest = document.getElementById('btn-change-destination');

    const queueSection = document.getElementById('queue-section');
    const queueList = document.getElementById('queue-list');
    const queueCountBadge = document.getElementById('queue-count-badge');
    const queueSizeBadge = document.getElementById('queue-size-badge');
    const queueStatusSummary = document.getElementById('queue-status-summary');
    const summaryCompletedNum = document.getElementById('summary-completed-num');
    const summaryActiveNum = document.getElementById('summary-active-num');
    const summaryQueuedNum = document.getElementById('summary-queued-num');

    const btnAddMore = document.getElementById('btn-add-more');
    const btnClearQueue = document.getElementById('btn-clear-queue');
    const btnStartBatch = document.getElementById('btn-start-batch');
    const btnStartBatchLabel = document.getElementById('btn-start-batch-label');
    const btnCancelBatch = document.getElementById('btn-cancel-batch');
    const linkProcessingQueue = document.getElementById('link-processing-queue');

    const batchProgressCard = document.getElementById('batch-progress-card');
    const batchDoneCount = document.getElementById('batch-done-count');
    const batchTotalFiles = document.getElementById('batch-total-files');
    const batchOverallPct = document.getElementById('batch-overall-pct');
    const batchProgressBarFill = document.getElementById('batch-progress-bar-fill');
    const batchTelemetrySpeed = document.getElementById('batch-telemetry-speed');
    const batchTelemetryEta = document.getElementById('batch-telemetry-eta');
    const batchTelemetryBytes = document.getElementById('batch-telemetry-bytes');

    // Modals
    const modalDest = document.getElementById('modal-destination');
    const btnCloseDestModal = document.getElementById('btn-close-dest-modal');
    const btnCancelDestModal = document.getElementById('btn-cancel-dest-modal');
    const btnConfirmDestModal = document.getElementById('btn-confirm-dest-modal');
    const folderTreeList = document.getElementById('folder-tree-list');

    const modalConfirmItem = document.getElementById('modal-confirm-item');
    const cancelItemFilename = document.getElementById('cancel-item-filename');
    const btnCancelItemNo = document.getElementById('btn-cancel-item-no');
    const btnCancelItemYes = document.getElementById('btn-cancel-item-yes');

    const modalConfirmBatch = document.getElementById('modal-confirm-batch');
    const btnCancelBatchNo = document.getElementById('btn-cancel-batch-no');
    const btnCancelBatchYes = document.getElementById('btn-cancel-batch-yes');

    // --- State Variables ---
    let concurrencyLimit = 2; // Runtime setting from owner/admin transfer policy
    let uploadLimitKbps = 0;  // Per-file pacing for the official browser uploader
    let transferPolicyLoaded = false;
    const CHUNK_SIZE = 5242880;  // 5 MiB standard chunk

    const transferPolicyReady = fetch('/api/v1/admin/transfer-settings', { credentials: 'include', cache: 'no-store' })
        .then(response => response.ok ? response.json() : null)
        .then(policy => {
            if (!policy) return;
            concurrencyLimit = Math.max(1, Math.min(8, Number(policy.concurrent_uploads) || 2));
            uploadLimitKbps = Math.max(0, Number(policy.upload_kbps) || 0);
        }).catch(() => {}).then(() => {
            transferPolicyLoaded = true;
            if (isBatchRunning) scheduleNextUpload();
        });

    // The selected destination supplies series/season metadata; no duplicate form.
    const rootDestination = () => ({ id: 'root', type: 'root', name: window.AVi18n.t('مكتبتي'), folderId: null, seriesId: null, seasonId: null, seriesName: null, seasonNumber: null, breadcrumbs: [{ id: 'root', type: 'root', name: window.AVi18n.t('مكتبتي') }] });
    let currentFolder = rootDestination();
    let selectedFolderInModal = rootDestination();
    let destinationReady = Promise.resolve();
    let destinationError = false;
    let destinationRequest = 0;
    let pickerRequest = 0;
    let queue = [];
    let activeUploadsCount = 0;
    let isBatchRunning = false;
    let itemPendingCancel = null;

    let uploadEncoderDefaults = null;
    let uploadEncoderLoad = null;
    const processingControls = document.getElementById('upload-processing-controls');
    const encoderProfile = document.getElementById('upload-encoder-profile');
    const encoderRetry = document.getElementById('upload-encoder-retry');
    const outputOptions = document.getElementById('upload-output-options');
    const processingFeedback = document.getElementById('upload-processing-feedback');
    const uploadProfiles = { fast: { preset: 'veryfast', video_bitrate_percent: 100 }, balanced: { preset: 'medium', video_bitrate_percent: 100 }, compact: { preset: 'slow', video_bitrate_percent: 75 } };
