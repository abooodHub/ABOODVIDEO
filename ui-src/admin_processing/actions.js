async function changePriority(jobId, current) {
        const value = window.prompt(window.AVi18n.t('أدخل أولوية المهمة من 0 إلى 10'), current);
        if (value === null) return;
        if (!/^\d+$/.test(value.trim()) || Number(value) > 10) {
            showFeedback(window.AVi18n.t('الأولوية يجب أن تكون بين 0 و10'), true);
            return;
        }
        try {
            const res = await fetch(`/api/v1/admin/transcodes/${jobId}/priority?priority=${Number(value)}`, {
                method: 'PATCH', headers: { 'X-CSRF-Token': csrfToken }
            });
            if (!res.ok) throw new Error();
            showFeedback(window.AVi18n.t('تم تحديث أولوية المهمة'));
            fetchJobs();
            fetchQueueStats();
        } catch (_) {
            showFeedback(window.AVi18n.t('تعذر تحديث أولوية المهمة'), true);
        }
    }

    async function cancelJob(jobId) {
        if (!await confirmAction(window.AVi18n.t('هل أنت متأكد من إلغاء وظيفة التحويل هذه فورياً؟'), true)) return;
        try {
            const res = await fetch(`/api/v1/admin/transcodes/${jobId}/cancel`, {
                method: 'POST',
                headers: { 'X-CSRF-Token': csrfToken }
            });
            if (res.ok) {
                showFeedback(window.AVi18n.t('تم إلغاء وظيفة المعالجة بنجاح.'));
                fetchJobs();
                fetchQueueStats();
            } else {
                const err = await res.json().catch(() => ({}));
                showFeedback(window.AVi18n.t('تعذر إلغاء الوظيفة: ') + (window.AVi18n.t(err.detail) || window.AVi18n.t('خطأ غير معروف')), true);
            }
        } catch (_) {
            showFeedback(window.AVi18n.t('تعذر الاتصال بالخادم أثناء الإلغاء.'), true);
        }
    }

    async function retryJob(jobId, regenerateList) {
        let message = window.AVi18n.t('إنشاء محاولة تحويل جديدة لهذه الوظيفة؟');
        if (regenerateList && regenerateList.length) {
            message += window.AVi18n.t('\nسيتم توليد الجودات التالية فقط: ') + regenerateList.join('، ');
        }
        if (!await confirmAction(message, false)) return;

        try {
            const res = await fetch(`/api/v1/admin/transcodes/${jobId}/retry`, {
                method: 'POST',
                headers: { 'X-CSRF-Token': csrfToken }
            });
            if (res.ok) {
                showFeedback(window.AVi18n.t('تمت إعادة إدراج الوظيفة في طابور المعالجة بنجاح.'));
                closeModal();
                fetchJobs();
                fetchQueueStats();
            } else {
                const err = await res.json().catch(() => ({}));
                showFeedback(window.AVi18n.t('تعذر إعادة تشغيل الوظيفة: ') + (window.AVi18n.t(err.detail) || window.AVi18n.t('خطأ غير معروف')), true);
            }
        } catch (_) {
            showFeedback(window.AVi18n.t('تعذر الاتصال بالخادم أثناء إعادة المحاولة.'), true);
        }
    }

    /* ------------------------------------------------------------
       8. Technical Diagnostics Modal (Structured View)
       ------------------------------------------------------------ */
