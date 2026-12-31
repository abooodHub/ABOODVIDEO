function setFilterScope(filterValue, preserveScope = false) {
        scopeFind.value = '';
        state.contentFilter = filterValue;
        state.page = 1;
        closeAllDropdowns();

        // Update active class in filter dropdown menu
        if (elements.filterDropdownMenu) elements.filterDropdownMenu.querySelectorAll('.dropdown-item').forEach(btn => {
            btn.classList.toggle('is-active', btn.dataset.filter === filterValue);
        });

        // Update filter label
        const labels = {
            content: window.AVi18n.t('المحتوى'),
            uncategorized: window.AVi18n.t('غير مصنف'),
            test: window.AVi18n.t('بيانات الاختبار'),
            all: window.AVi18n.t('الكل'),
            trash: window.AVi18n.t('سلة المحذوفات'),
        };
        elements.currentFilterLabel.textContent = labels[filterValue] || window.AVi18n.t('المحتوى');

        // Load scope
        if (preserveScope) {
            loadScope(state.currentScopeId, state.currentScopeType);
        } else if (filterValue === 'trash') {
            loadScope('trash', 'trash');
        } else {
            loadScope('root', 'root');
        }
    }

    // =========================================================================
    // TOAST NOTIFICATIONS
    // =========================================================================

    function showToast(message, type = 'info', options = {}) {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;

        const msgSpan = document.createElement('span');
        msgSpan.textContent = message;
        toast.appendChild(msgSpan);

        if (options.actionText && typeof options.onAction === 'function') {
            const actionBtn = document.createElement('button');
            actionBtn.type = 'button';
            actionBtn.className = 'toast-btn';
            actionBtn.textContent = options.actionText;
            actionBtn.addEventListener('click', () => {
                options.onAction();
                toast.remove();
            });
            toast.appendChild(actionBtn);
        }

        elements.toastContainer.appendChild(toast);
        setTimeout(() => {
            toast.remove();
        }, 5000);
    }

    function closeAllDropdowns() {
        document.querySelectorAll('.dropdown-wrapper.is-open').forEach(d => d.classList.remove('is-open'));
        document.querySelectorAll('.crumb-item-wrap.is-open').forEach(c => c.classList.remove('is-open'));
        closeContextMenu();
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

    // =========================================================================
    // EVENT LISTENERS & INITIALIZATION
    // =========================================================================
