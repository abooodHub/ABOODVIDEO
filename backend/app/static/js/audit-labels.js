// Display labels for recorded audit actions. Keep the original code in the details.
window.ABVAuditLabels = (() => {
  const actions = {
    LOGIN_SUCCESS: ['تم تسجيل الدخول', 'الحسابات'],
    LOGIN_FAILED: ['فشلت محاولة تسجيل الدخول', 'الحسابات'],
    LOGOUT: ['تم تسجيل الخروج', 'الحسابات'],
    ADMIN_NEW_DEVICE_LOGIN: ['دخول الإدارة من جهاز جديد', 'الحسابات'],
    ADMIN_2FA_FAILED: ['فشل التحقق الثنائي للإدارة', 'الحسابات'],
    VIDEO_METADATA_UPDATED: ['تم تعديل بيانات فيديو', 'المحتوى'],
    VIDEOS_BULK_METADATA_UPDATED: ['تم تعديل بيانات مجموعة فيديوهات', 'المحتوى'],
    VIDEO_DELETED: ['تم حذف فيديو', 'المحتوى'],
    VIDEO_DIRECT_IMPORTED: ['تم استيراد فيديو', 'المحتوى'],
    VIDEO_READY_FILE_STORED: ['تم حفظ ملف فيديو جاهز', 'المحتوى'],
    VIDEO_QUALITIES_REMOVED: ['تم حذف جودات فيديو', 'المحتوى'],
    VIDEO_QUALITY_RESTORED: ['تمت استعادة جودة فيديو', 'المحتوى'],
    VIDEO_QUALITY_RESTORE_UNDONE: ['تم التراجع عن استعادة الجودة', 'المحتوى'],
    DRIVE_TRASHED: ['تم نقل عنصر إلى سلة المحذوفات', 'المحتوى'],
    SERIES_CREATED_FROM_FOLDER: ['تم إنشاء مسلسل من مجلد', 'المحتوى'],
    EPISODES_NUMBERED: ['تم ترقيم الحلقات', 'المحتوى'],
    EPISODES_NUMBERING_UNDONE: ['تم التراجع عن ترقيم الحلقات', 'المحتوى'],
    'api_key.create': ['تم إنشاء مفتاح API', 'مفاتيح الربط'],
    'api_key.revoke': ['تم إلغاء مفتاح API', 'مفاتيح الربط'],
    'api_key.delete': ['تم حذف مفتاح API', 'مفاتيح الربط'],
    'video.subtitle_uploaded': ['تم رفع ترجمة فيديو', 'المحتوى'],
    'video.subtitle_deleted': ['تم حذف ترجمة فيديو', 'المحتوى'],
    'transcode.cancelled': ['تم إلغاء مهمة معالجة', 'المعالجة'],
    'transcode.retried': ['تمت إعادة محاولة المعالجة', 'المعالجة'],
    'transcode.priority_changed': ['تم تغيير أولوية المعالجة', 'المعالجة'],
    'transcode.auto_recovery': ['تمت استعادة مهمة معالجة تلقائيًا', 'المعالجة'],
    'subscription.plan.created': ['تم إنشاء باقة اشتراك', 'الاشتراكات'],
    'subscription.plan.updated': ['تم تعديل باقة اشتراك', 'الاشتراكات'],
    'subscription.assigned': ['تم تعيين اشتراك', 'الاشتراكات'],
    'subscription.extended': ['تم تمديد اشتراك', 'الاشتراكات'],
    'subscription.cancelled': ['تم إلغاء اشتراك', 'الاشتراكات'],
    'subscription.external_sync': ['تمت مزامنة اشتراك خارجي', 'الاشتراكات'],
    'playback.session.ended': ['تم إنهاء جلسة مشاهدة', 'الحماية'],
    USER_DISABLED: ['تم تعطيل حساب', 'الحسابات'],
    USER_ENABLED: ['تم تفعيل حساب', 'الحسابات'],
    USER_ROLE_UPDATED: ['تم تعديل صلاحية حساب', 'الحسابات'],
    VIEWER_PROTECTION_UPDATED: ['تم تعديل حماية المشاهدين', 'الحماية']
  };
  const targets = {
    user:'مستخدم', user_sessions:'جلسة حساب', video:'فيديو', videos:'فيديوهات',
    folder:'مجلد', series:'مسلسل', season:'موسم', api_key:'مفتاح API',
    transcode_job:'مهمة معالجة', series_batch:'حلقات', subscription_plan:'باقة',
    user_subscription:'اشتراك', playback_session:'جلسة مشاهدة'
  };
  function describe(action) {
    if (actions[action]) return actions[action];
    const text = String(action || '').toLowerCase();
    const group = text.includes('subscription') ? 'الاشتراكات' :
      text.includes('storage') || text.includes('backup') || text.includes('replica') ? 'التخزين' :
      text.includes('transcode') || text.includes('upload') || text.includes('package') ? 'المعالجة' :
      text.includes('video') || text.includes('series') || text.includes('quality') || text.includes('drive') ? 'المحتوى' :
      text.includes('user') || text.includes('login') ? 'الحسابات' : 'إدارة النظام';
    return ['عملية إدارية', group];
  }
  function result(event) {
    if (event.result === 'failure' || event.action === 'LOGIN_FAILED' || event.action === 'ADMIN_2FA_FAILED') return ['فشل', 'failure'];
    if (event.result === 'success' || event.action === 'LOGIN_SUCCESS') return ['نجاح', 'success'];
    return ['غير مسجلة', 'unknown'];
  }
  return {describe, result, target: value => targets[value] || value || 'غير محدد'};
})();
