const byId = (id) => document.getElementById(id);
  const fileInput = byId('ready-package-file');
  if (!fileInput) return;
  const folderInput = byId('ready-folder-file');
  const startButton = byId('ready-package-start');
  const pauseButton = byId('ready-package-pause');
  const cancelButton = byId('ready-package-cancel');
  const statusNode = byId('ready-package-status');
  const progressNode = byId('ready-package-progress');
  const nameNode = byId('ready-package-name');
  const queueNode = byId('ready-upload-queue');
  const resultNode = byId('ready-package-result');
  const folderStatus = byId('ready-folder-status');
  const CHUNK = 8 * 1024 * 1024;
  const MAX_FILES = 2000;
  const MAX_BYTES = 2 * 1024 * 1024 * 1024;
  let queue = [];
  let active = false;
  let paused = false;
  let stopRequested = false;
  let request = null;
  let currentItem = null;
  let queueCursor = 0;

  const csrf = () => document.cookie.split(';').map(x => x.trim()).find(x => x.startsWith((document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '='))?.split('=').slice(1).join('=') || '';
  const setStatus = value => { statusNode.textContent = value; };
  const api = async (url, {method='GET', body, headers={}}={}) => {
    const response = await fetch(url, {method, body, credentials:'same-origin', headers:{'X-CSRF-Token':csrf(), ...headers}});
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) { const error=new Error(window.AVi18n.t(payload.detail) || `HTTP ${response.status}`);error.status=response.status;throw error; }
    return payload;
  };
  const safeKey = file => `abv-ready-import:${file.name}:${file.size}:${file.lastModified}`;
  const escaped = value => String(value).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const formatBytes = bytes => `${(bytes / 1024 / 1024).toFixed(1)} MB`;
