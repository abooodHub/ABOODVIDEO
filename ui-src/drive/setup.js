'use strict';

    // State
    const state = {
        currentScopeId: 'root',
        currentScopeType: 'root',
        contentFilter: 'content', // 'content' (default), 'uncategorized', 'test', 'all', 'trash'
        sortKey: 'name',
        sortAsc: true,
        searchQuery: '',
        currentData: null,
        visibleItems: [],
        page: 1,
        pageSize: 100,
        treeData: null,
        selectedItems: new Map(), // type:id -> visible item
        contextTarget: null,
        undoAction: null,
        pendingDeleteItems: [],
        pendingPermanentDeleteItems: [],
        trashBusy: false,
        clipboard: null, // { action: 'cut'|'copy', items: [] }
        viewMode: 'list', // 'list' | 'grid'
    };

    // DOM Elements
    const elements = {
        breadcrumbContainer: document.getElementById('breadcrumbContainer'),
        tableBody: document.getElementById('driveTableBody'),
        tableHeaderRow: document.getElementById('tableHeaderRow'),
        selectAllCheckbox: document.getElementById('selectAllCheckbox'),
        mobileSelectAllCheckbox: document.getElementById('mobileSelectAllCheckbox'),
        multiActionBar: document.getElementById('multiActionBar'),
        selectedCountText: document.getElementById('selectedCountText'),
        btnMultiMove: document.getElementById('btnMultiMove'),
        btnMultiShare: document.getElementById('btnMultiShare'),
        btnMultiTrash: document.getElementById('btnMultiTrash'),
        btnMultiRestore: document.getElementById('btnMultiRestore'),
        btnMultiPermanentDelete: document.getElementById('btnMultiPermanentDelete'),
        btnCancelSelection: document.getElementById('btnCancelSelection'),

        unifiedContextMenu: document.getElementById('unifiedContextMenu'),
        ctxMenuOpen: document.getElementById('ctxMenuOpen'),
        ctxMenuPlay: document.getElementById('ctxMenuPlay'),
        ctxMenuWatchPage: document.getElementById('ctxMenuWatchPage'),
        ctxMenuCopyWatchLink: document.getElementById('ctxMenuCopyWatchLink'),
        ctxMenuShare: document.getElementById('ctxMenuShare'),
        ctxMenuSubtitles: document.getElementById('ctxMenuSubtitles'),
        ctxMenuRename: document.getElementById('ctxMenuRename'),
        ctxMenuMove: document.getElementById('ctxMenuMove'),
        ctxMenuCopy: document.getElementById('ctxMenuCopy'),
        ctxMenuCut: document.getElementById('ctxMenuCut'),
        ctxMenuPolicy: document.getElementById('ctxMenuPolicy'),
        ctxMenuDetails: document.getElementById('ctxMenuDetails'),
        ctxMenuRestore: document.getElementById('ctxMenuRestore'),
        ctxMenuPermanentDelete: document.getElementById('ctxMenuPermanentDelete'),
        ctxMenuTrash: document.getElementById('ctxMenuTrash'),
        ctxMenuDividerMedia: document.getElementById('ctxMenuDividerMedia'),
        ctxMenuDividerTrash: document.getElementById('ctxMenuDividerTrash'),
        ctxMenuDivider: document.getElementById('ctxMenuDivider'),
        ctxMenuMultiMove: document.getElementById('ctxMenuMultiMove'),
        ctxMenuMultiCopy: document.getElementById('ctxMenuMultiCopy'),
        ctxMenuMultiCut: document.getElementById('ctxMenuMultiCut'),
        ctxMenuMultiShare: document.getElementById('ctxMenuMultiShare'),
        ctxMenuMultiTrash: document.getElementById('ctxMenuMultiTrash'),
        ctxMenuMultiDeselect: document.getElementById('ctxMenuMultiDeselect'),

        // Empty Area Context Menu
        emptyContextMenu: document.getElementById('emptyContextMenu'),
        emptyCtxNew: document.getElementById('emptyCtxNew'),
        emptyCtxNewSubmenu: document.getElementById('emptyCtxNewSubmenu'),
        emptyCtxNewFolder: document.getElementById('emptyCtxNewFolder'),
        emptyCtxNewSeries: document.getElementById('emptyCtxNewSeries'),
        emptyCtxNewSeason: document.getElementById('emptyCtxNewSeason'),
        emptyCtxNewDisabled: document.getElementById('emptyCtxNewDisabled'),


        emptyCtxPaste: document.getElementById('emptyCtxPaste'),
        emptyCtxRefresh: document.getElementById('emptyCtxRefresh'),

        emptyCtxSort: document.getElementById('emptyCtxSort'),
        emptyCtxSortSubmenu: document.getElementById('emptyCtxSortSubmenu'),
        sortByName: document.getElementById('sortByName'),
        sortByDate: document.getElementById('sortByDate'),
        sortBySize: document.getElementById('sortBySize'),
        sortByType: document.getElementById('sortByType'),
        sortDirAsc: document.getElementById('sortDirAsc'),
        sortDirDesc: document.getElementById('sortDirDesc'),

        emptyCtxView: document.getElementById('emptyCtxView'),
        emptyCtxViewSubmenu: document.getElementById('emptyCtxViewSubmenu'),
        viewModeList: document.getElementById('viewModeList'),
        viewModeGrid: document.getElementById('viewModeGrid'),

        // View Mode & Container
        tableContainer: document.querySelector('.table-container'),
        pagination: document.getElementById('drivePagination'),
        pageInfo: document.getElementById('drivePageInfo'),
        prevPage: document.getElementById('drivePrevPage'),
        nextPage: document.getElementById('driveNextPage'),
        btnViewList: document.getElementById('btnViewList'),
        btnViewGrid: document.getElementById('btnViewGrid'),

        // Modal location elements
        folderModalLocation: document.getElementById('folderModalLocation'),
        seriesModalLocation: document.getElementById('seriesModalLocation'),
        seasonModalLocation: document.getElementById('seasonModalLocation'),
        renameModalLocation: document.getElementById('renameModalLocation'),

        itemCountBadge: document.getElementById('itemCountBadge'),
        trashBanner: document.getElementById('trashBanner'),
        btnRestoreAllTrash: document.getElementById('btnRestoreAllTrash'),
        btnEmptyTrash: document.getElementById('btnEmptyTrash'),
        searchInput: document.getElementById('driveSearchInput'),

        // Unified New Dropdown
        newDropdownWrap: document.getElementById('newDropdownWrap'),
        btnNewDropdown: document.getElementById('btnNewDropdown'),
        newDropdownMenu: document.getElementById('newDropdownMenu'),
        menuItemNewFolder: document.getElementById('menuItemNewFolder'),
        menuItemNewSeries: document.getElementById('menuItemNewSeries'),
        menuItemNewSeason: document.getElementById('menuItemNewSeason'),
        btnQuickTrash: document.getElementById('btnQuickTrash'),
        trashCountBadge: document.getElementById('trashCountBadge'),

        // Content Filter Dropdown
        filterDropdownWrap: document.getElementById('filterDropdownWrap'),
        btnFilterDropdown: document.getElementById('btnFilterDropdown'),
        filterDropdownMenu: document.getElementById('filterDropdownMenu'),
        currentFilterLabel: document.getElementById('currentFilterLabel'),

        // Sort Dropdown
        sortDropdownWrap: document.getElementById('sortDropdownWrap'),
        btnSortDropdown: document.getElementById('btnSortDropdown'),
        sortDropdownMenu: document.getElementById('sortDropdownMenu'),
        currentSortLabel: document.getElementById('currentSortLabel'),

        // Navigation Sidebar Links
        navLibraryLink: document.getElementById('navLibraryLink'),
        navTrashLink: document.getElementById('navTrashLink'),
        navTrashCountBadge: document.getElementById('navTrashCountBadge'),
        trashCountBadge: document.getElementById('trashCountBadge'),

        // Details Drawer
        detailsDrawer: document.getElementById('detailsDrawer'),
        btnCloseDrawer: document.getElementById('btnCloseDrawer'),
        drawerTypeBadge: document.getElementById('drawerTypeBadge'),
        drawerTitle: document.getElementById('drawerTitle'),
        drawerFilename: document.getElementById('drawerFilename'),
        drawerPosterWrap: document.getElementById('drawerPosterWrap'),
        drawerPosterImg: null,
        drawerPosterPlaceholder: document.getElementById('drawerPosterPlaceholder'),
        drawerBadgeStatus: document.getElementById('drawerBadgeStatus'),
        drawerBadgeQuality: document.getElementById('drawerBadgeQuality'),
        drawerBadgeDuration: document.getElementById('drawerBadgeDuration'),
        btnDrawerPlay: document.getElementById('btnDrawerPlay'),
        btnDrawerOpenNewTab: document.getElementById('btnDrawerOpenNewTab'),
        btnDrawerCopyLink: document.getElementById('btnDrawerCopyLink'),
        btnDrawerShare: document.getElementById('btnDrawerShare'),

        tabBtnDrawerInfo: document.getElementById('tabBtnDrawerInfo'),
        tabBtnDrawerPlayback: document.getElementById('tabBtnDrawerPlayback'),
        tabBtnDrawerSubs: document.getElementById('tabBtnDrawerSubs'),
        tabBtnDrawerShare: document.getElementById('tabBtnDrawerShare'),
        tabBtnDrawerDownload: document.getElementById('tabBtnDrawerDownload'),
        drawerSubsCountBadge: document.getElementById('drawerSubsCountBadge'),

        drawerPaneInfo: document.getElementById('drawerPaneInfo'),
        drawerPanePlayback: document.getElementById('drawerPanePlayback'),
        drawerPaneSubs: document.getElementById('drawerPaneSubs'),
        drawerPaneShare: document.getElementById('drawerPaneShare'),
        drawerPaneDownload: document.getElementById('drawerPaneDownload'),

        drawerWatchLinkBox: document.getElementById('drawerWatchLinkBox'),
        drawerWatchUrlInput: document.getElementById('drawerWatchUrlInput'),
        btnDrawerCopyWatchUrl: document.getElementById('btnDrawerCopyWatchUrl'),

        drawerInfoTitle: document.getElementById('drawerInfoTitle'),
        drawerQuality: document.getElementById('drawerQuality'),
        drawerDuration: document.getElementById('drawerDuration'),
        drawerSize: document.getElementById('drawerSize'),
        drawerStatusText: document.getElementById('drawerStatusText'),
        drawerCreatedAt: document.getElementById('drawerCreatedAt'),
        drawerDownloadPolicyText: document.getElementById('drawerDownloadPolicyText'),

        drawerAdvId: document.getElementById('drawerAdvId'),
        drawerAdvShareId: document.getElementById('drawerAdvShareId'),
        drawerAdvFilename: document.getElementById('drawerAdvFilename'),
        drawerSubtitles: document.getElementById('drawerSubtitles'),

        drawerSubsList: document.getElementById('drawerSubsList'),

        drawerNoShareBox: document.getElementById('drawerNoShareBox'),
        btnDrawerCreateShare: document.getElementById('btnDrawerCreateShare'),
        drawerActiveShareBox: document.getElementById('drawerActiveShareBox'),
        drawerShareStatus: document.getElementById('drawerShareStatus'),
        drawerShareExpiry: document.getElementById('drawerShareExpiry'),
        drawerShareAllowDl: document.getElementById('drawerShareAllowDl'),
        drawerShareUrlInput: document.getElementById('drawerShareUrlInput'),
        btnDrawerCopyShareUrl: document.getElementById('btnDrawerCopyShareUrl'),
        btnDrawerRevokeShare: document.getElementById('btnDrawerRevokeShare'),

        drawerPolicySelect: document.getElementById('drawerPolicySelect'),
        drawerEffectiveBadge: document.getElementById('drawerEffectiveBadge'),
        btnDrawerDirectDownload: document.getElementById('btnDrawerDirectDownload'),

        // Modals
        folderModal: document.getElementById('folderModal'),
        folderModalInput: document.getElementById('folderModalInput'),
        btnConfirmCreateFolder: document.getElementById('btnConfirmCreateFolder'),
        btnCancelCreateFolder: document.getElementById('btnCancelCreateFolder'),
        btnCloseFolderModalX: document.getElementById('btnCloseFolderModalX'),

        seriesModal: document.getElementById('seriesModal'),
        seriesModalTitle: document.getElementById('seriesModalTitle'),
        seriesModalYear: document.getElementById('seriesModalYear'),
        seriesModalDesc: document.getElementById('seriesModalDesc'),
        btnConfirmCreateSeries: document.getElementById('btnConfirmCreateSeries'),
        btnCancelCreateSeries: document.getElementById('btnCancelCreateSeries'),
        btnCloseSeriesModalX: document.getElementById('btnCloseSeriesModalX'),

        seasonModal: document.getElementById('seasonModal'),
        seasonModalNumber: document.getElementById('seasonModalNumber'),
        seasonModalName: document.getElementById('seasonModalName'),
        btnConfirmCreateSeason: document.getElementById('btnConfirmCreateSeason'),
        btnCancelCreateSeason: document.getElementById('btnCancelCreateSeason'),
        btnCloseSeasonModalX: document.getElementById('btnCloseSeasonModalX'),

        renameModal: document.getElementById('renameModal'),
        renameModalInput: document.getElementById('renameModalInput'),
        btnConfirmRename: document.getElementById('btnConfirmRename'),
        btnCancelRename: document.getElementById('btnCancelRename'),
        btnCloseRenameModalX: document.getElementById('btnCloseRenameModalX'),

        shareModal: document.getElementById('shareModal'),
        shareTargetTypeBadge: document.getElementById('shareTargetTypeBadge'),
        shareTargetTitle: document.getElementById('shareTargetTitle'),
        shareAllowDownloadToggle: document.getElementById('shareAllowDownloadToggle'),
        sharePasswordToggle: document.getElementById('sharePasswordToggle'),
        sharePasswordInput: document.getElementById('sharePasswordInput'),
        shareLinkResultBox: document.getElementById('shareLinkResultBox'),
        shareUrlDisplay: document.getElementById('shareUrlDisplay'),
        btnCopyShareUrl: document.getElementById('btnCopyShareUrl'),
        btnOpenSharePreview: document.getElementById('btnOpenSharePreview'),
        btnRevokeShare: document.getElementById('btnRevokeShare'),
        btnGenerateShare: document.getElementById('btnGenerateShare'),
        btnCancelShare: document.getElementById('btnCancelShare'),
        btnCloseShareModalX: document.getElementById('btnCloseShareModalX'),

        moveModal: document.getElementById('moveModal'),
        moveDestinationSelect: document.getElementById('moveDestinationSelect'),
        btnConfirmMove: document.getElementById('btnConfirmMove'),
        btnCancelMove: document.getElementById('btnCancelMove'),
        btnCloseMoveModalX: document.getElementById('btnCloseMoveModalX'),


        // Deletion Modals
        deleteModal: document.getElementById('deleteModal'),
        deleteModalTitle: document.getElementById('deleteModalTitle'),
        deleteModalDesc: document.getElementById('deleteModalDesc'),
        deleteModalWarningBox: document.getElementById('deleteModalWarningBox'),
        deleteModalWarningList: document.getElementById('deleteModalWarningList'),
        btnConfirmDelete: document.getElementById('btnConfirmDelete'),
        btnCancelDelete: document.getElementById('btnCancelDelete'),
        btnCloseDeleteModalX: document.getElementById('btnCloseDeleteModalX'),

        permanentDeleteModal: document.getElementById('permanentDeleteModal'),
        permanentDeleteModalDesc: document.getElementById('permanentDeleteModalDesc'),
        permanentDeleteConfirmation: document.getElementById('permanentDeleteConfirmation'),
        btnConfirmPermanentDelete: document.getElementById('btnConfirmPermanentDelete'),
        btnCancelPermanentDelete: document.getElementById('btnCancelPermanentDelete'),
        btnClosePermDeleteModalX: document.getElementById('btnClosePermDeleteModalX'),

        mobileToggle: document.getElementById('mobileToggle'),
        sidebar: document.getElementById('adminSidebar'),
        toastContainer: document.getElementById('toastContainer'),
    };

    // =========================================================================
    // API UTILITIES
    // =========================================================================
