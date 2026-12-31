'use strict';

  /* ── State ──────────────────────────────────────────────────── */
  let allShares    = [];   // current bounded API page
  let activeTab    = 'all';
  let currentPage  = 1;
  let pageSize     = 20;
  let pageCount    = 0;
  let shareTotal   = 0;
  let searchTerm   = '';
  let sortBy       = 'created_at';
  let sortDirection = 'desc';
  let searchTimer  = null;
  let deleteRecord = false;
  let pendingId    = null; // share ID queued for revoke
  let modalReturnFocus = null;

  /* ── DOM Refs ───────────────────────────────────────────────── */
  const tableBody      = document.getElementById('sharesTableBody');
  const emptyRow       = document.getElementById('sharesEmptyRow');
  const statActive     = document.getElementById('stat-shares-active');
  const statExpired    = document.getElementById('stat-shares-expired');
  const statRevoked    = document.getElementById('stat-shares-revoked');
  const tabsBar        = document.getElementById('sharesTabs');
  const revokeModal    = document.getElementById('revokeModal');
  const revokeConfirm  = document.getElementById('revokeConfirmBtn');
  const revokeCancel   = document.getElementById('revokeCancelBtn');
  const revokeClose    = document.getElementById('revokeModalClose');
  const searchInput    = document.getElementById('sharesSearch');
  const sortSelect     = document.getElementById('sharesSort');
  const pageSizeSelect = document.getElementById('sharesPageSize');
  const pageStatus     = document.getElementById('sharesPageStatus');
  const prevButton     = document.getElementById('sharesPrev');
  const nextButton     = document.getElementById('sharesNext');
  const editor = document.getElementById('shareEditor');
  const editorForm = document.getElementById('shareEditorForm');
  const el = id => document.getElementById('shareEditor' + id);
  let editingShare = null;
  let editorTrigger = null;

  /* ── Helpers ────────────────────────────────────────────────── */

  /**
   * Show a toast notification.
   * Falls back gracefully if the global showToast is unavailable.
   */
