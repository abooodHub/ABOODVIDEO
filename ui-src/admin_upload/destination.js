function destinationFromData(data, id, type) {
        const scope = data.current_scope;
        if (!scope || !['root', 'folder', 'series', 'season'].includes(scope.type) || (type !== 'root' && (scope.id !== id || scope.type !== type)) || (type !== 'root' && !scope.name)) {
            throw new Error(window.AVi18n.t('وجهة الرفع غير متاحة. اختر وجهة أخرى.'));
        }
        const breadcrumbs = data.breadcrumbs || [];
        const folder = [...breadcrumbs].reverse().find(crumb => crumb.type === 'folder');
        if (scope.type === 'season' && (!scope.series_id || !Number.isInteger(Number(scope.season_number)))) throw new Error(window.AVi18n.t('تعذر قراءة بيانات الموسم.'));
        return {
            id: scope.id, type: scope.type, name: scope.name,
            folderId: scope.type === 'folder' ? scope.id : (folder?.id || null),
            seriesId: scope.series_id || (scope.type === 'series' ? scope.id : null),
            seasonId: scope.type === 'season' ? scope.id : null,
            seriesName: scope.series_name || null,
            seasonNumber: scope.type === 'season' ? Number(scope.season_number) : null,
            breadcrumbs,
        };
    }

    async function fetchDestination(id, type) {
        const params = new URLSearchParams({ type });
        if (type !== 'root') params.set('id', id);
        const response = await fetch(`/api/v1/drive/scope?${params}`, { credentials: 'include', cache: 'no-store' });
        if (!response.ok) throw new Error(window.AVi18n.t('تعذر تحميل وجهة الرفع. اختر الوجهة مجددًا.'));
        const data = await response.json();
        return { data, destination: destinationFromData(data, id, type) };
    }

    function applyDestination(destination) {
        currentFolder = destination;
        destinationError = false;
        if (destinationPath) destinationPath.textContent = destination.breadcrumbs.map(crumb => crumb.name).join(' / ') || destination.name;
        if (seasonUploadHint) {
            seasonUploadHint.textContent = destination.seasonNumber
                ? window.AVi18n.t('سيُربط كل ملف بهذا الموسم تلقائيًا، مع استخراج رقم الحلقة من اسمه.')
                : '';
            seasonUploadHint.classList.toggle('hidden', !destination.seasonNumber);
        }
        renderQueue();
    }

    function selectDestination(id = 'root', type = 'root') {
        const request = ++destinationRequest;
        btnStartBatch.disabled = true;
        destinationError = true;
        destinationReady = (type === 'root' ? Promise.resolve(rootDestination()) : fetchDestination(id, type).then(result => result.destination))
            .then(destination => {
                if (request !== destinationRequest) return;
                if (destination.type === 'series') {
                    loadFolderTree(destination);
                    modalDest?.classList.add('is-open');
                    modalDest?.setAttribute('aria-hidden', 'false');
                    throw new Error(window.AVi18n.t('اختر موسمًا داخل المسلسل لرفع الحلقات.'));
                }
                applyDestination(destination);
            }).catch(error => {
                if (request !== destinationRequest) return;
                destinationError = true;
                if (destinationPath) destinationPath.textContent = window.AVi18n.t(error.message);
                seasonUploadHint?.classList.add('hidden');
            }).finally(() => {
                if (request === destinationRequest) btnStartBatch.disabled = destinationError;
            });
        return destinationReady;
    }

    window.setAdminUploadDestination = (id, type) => {
        if (queue.some(item => !['COMPLETED', 'CANCELLED'].includes(item.status))) return;
        selectDestination(id, type);
    };

    function initDestinationFromUrl() {
        const params = new URLSearchParams(window.__AVUploadParams?.toString() || window.location.search);
        const type = params.has('season_id') ? 'season' : params.has('series_id') ? 'series' : params.has('folder_id') ? 'folder' : params.get('scope_type') || 'root';
        const id = params.get('season_id') || params.get('series_id') || params.get('folder_id') || params.get('scope_id') || 'root';
        // Preserve links from the existing legacy series detail page.
        const legacySeason = Number(params.get('season'));
        if (type === 'root' && params.get('series')?.trim() && Number.isInteger(legacySeason) && legacySeason > 0 && legacySeason <= 9999) {
            const destination = rootDestination();
            destination.seriesName = params.get('series').trim();
            destination.seasonNumber = legacySeason;
            destination.breadcrumbs.push({ name: destination.seriesName }, { name: window.AVi18n.tpl`الموسم ${legacySeason}` });
            applyDestination(destination);
            return Promise.resolve();
        }
        return selectDestination(id, type);
    }

    function closeDestModal() {
        modalDest?.classList.remove('is-open');
        modalDest?.setAttribute('aria-hidden', 'true');
    }
    btnChangeDest?.addEventListener('click', () => {
        loadFolderTree(currentFolder);
        modalDest?.classList.add('is-open');
        modalDest?.setAttribute('aria-hidden', 'false');
    });
    btnCloseDestModal?.addEventListener('click', closeDestModal);
    btnCancelDestModal?.addEventListener('click', closeDestModal);
    btnConfirmDestModal?.addEventListener('click', () => {
        if (btnConfirmDestModal.disabled) return;
        selectDestination(selectedFolderInModal.id, selectedFolderInModal.type);
        closeDestModal();
    });

    async function loadFolderTree(target) {
        const request = ++pickerRequest;
        btnConfirmDestModal.disabled = true;
        folderTreeList.textContent = window.AVi18n.t('جارٍ تحميل الوجهات…');
        try {
            const { data, destination } = await fetchDestination(target.id, target.type);
            if (request !== pickerRequest) return;
            selectedFolderInModal = destination;
            const path = document.getElementById('destination-picker-path');
            path.replaceChildren();
            destination.breadcrumbs.forEach(crumb => {
                const button = document.createElement('button');
                button.type = 'button'; button.className = 'btn btn-secondary btn-sm';
                button.textContent = crumb.name;
                button.addEventListener('click', () => loadFolderTree({ id: crumb.id, type: crumb.type || 'root' }));
                path.appendChild(button);
            });
            folderTreeList.replaceChildren();
            const children = [...(data.folders || []).map(node => ({ ...node, type: 'folder' })), ...(data.series || []).map(node => ({ ...node, type: 'series' })), ...(data.seasons || []).map(node => ({ ...node, type: 'season' }))];
            for (const node of children) {
                const button = document.createElement('button');
                button.type = 'button'; button.className = 'folder-picker-item upload-destination-option';
                button.textContent = node.name || node.title;
                button.addEventListener('click', () => {
                    if (node.type === 'season') {
                        selectDestination(node.id, 'season');
                        closeDestModal();
                    } else loadFolderTree(node);
                });
                folderTreeList.appendChild(button);
            }
            if (!children.length) folderTreeList.textContent = destination.type === 'season' ? window.AVi18n.t('ستُرفع الملفات إلى هذا الموسم تلقائيًا.') : window.AVi18n.t('لا توجد وجهات فرعية.');
            if (destination.type === 'series') {
                btnConfirmDestModal.textContent = window.AVi18n.t('اختر موسمًا');
            } else {
                btnConfirmDestModal.textContent = destination.type === 'season' ? window.AVi18n.t('اختيار الموسم') : window.AVi18n.t('اختيار المجلد');
                btnConfirmDestModal.disabled = false;
            }
        } catch (error) {
            if (request === pickerRequest) folderTreeList.textContent = window.AVi18n.t(error.message);
        }
    }

    window.addEventListener('message', event => {
        if (window.parent === window || event.source !== window.parent || event.origin !== window.location.origin || event.data?.type !== 'abv-upload-destination') return;
        // Reopening the drawer must preserve files and their existing destination.
        if (queue.some(item => !['COMPLETED', 'CANCELLED'].includes(item.status))) return;
        const { id, scopeType: type } = event.data;
        if (['root', 'folder', 'series', 'season'].includes(type) && typeof id === 'string') selectDestination(id, type);
    });

    // --- File & Folder Picker Events ---
    btnPickFiles.addEventListener('click', () => fileInputFiles.click());
    btnPickFolder.addEventListener('click', () => fileInputFolder.click());
    btnAddMore.addEventListener('click', () => fileInputFiles.click());

    fileInputFiles.addEventListener('change', (e) => {
        if (e.target.files && e.target.files.length > 0) {
            addFilesToQueue(Array.from(e.target.files));
            fileInputFiles.value = '';
        }
    });

    fileInputFolder.addEventListener('change', (e) => {
        if (e.target.files && e.target.files.length > 0) {
            addFilesToQueue(Array.from(e.target.files));
            fileInputFolder.value = '';
        }
    });

    // --- Drag and Drop Handling (Files & Directories) ---
    dropzone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropzone.classList.add('dragover');
    });

    dropzone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        dropzone.classList.remove('dragover');
    });

    dropzone.addEventListener('drop', async (e) => {
        e.preventDefault();
        dropzone.classList.remove('dragover');

        const items = e.dataTransfer.items;
        if (items && items.length > 0 && typeof items[0].webkitGetAsEntry === 'function') {
            const files = [];
            const queueScan = [];
            for (let i = 0; i < items.length; i++) {
                const entry = items[i].webkitGetAsEntry();
                if (entry) queueScan.push(scanFileSystemEntry(entry));
            }
            const results = await Promise.all(queueScan);
            results.forEach(arr => files.push(...arr));
            if (files.length > 0) addFilesToQueue(files);
        } else if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            addFilesToQueue(Array.from(e.dataTransfer.files));
        }
    });
