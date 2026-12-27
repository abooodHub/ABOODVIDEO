# تشغيل الإصدار 1.2.0 واستعادته

## قبل النشر

1. خصّص نطاقًا للخادم واضبط سجلات DNS ومنافذ 80 و443. لتثبيت جديد اتبع [دليل التثبيت](INSTALLATION.md) واستخدم أمر التثبيت أدناه بعد استبدال النطاق. على خادم قائم احتفظ بملف البيئة ووحدات التخزين وراجع إعدادات الترقية أولًا.
2. غيّر كلمات مرور SSH والإدارة التجريبية، واستخدم حسابًا منفصلًا لكل مشرف. احتفظ بنسخة مشفرة من إعدادات البيئة خارج Git ودوّر مفاتيح الوصول المكشوفة وفق [دليل التدوير](CREDENTIAL_ROTATION.md).
3. راجع القيم `SECURITY_MODE=public` و`FORCE_HTTPS=true` و`SESSION_COOKIE_SECURE=true` وعنوان HTTPS وأسماء المضيفين المسموحة. اسمح بالوصول المباشر إلى قاعدة البيانات وRedis فقط من شبكة الخدمات.
4. راجع شهادة النطاق، وجرب تسجيل الدخول ومشاهدة محتوى خاص ورفض طلب غير مصرح به. لا تبدأ نقل المكتبة قبل نجاح تجربة الاستعادة.

## النسخ والاستعادة

- قبل التحديث أوقف عمليات الكتابة مؤقتًا. استخدم اسم حاوية PostgreSQL ومسار نسخ خاصًا. يحتفظ السكربت بملفات قاعدة البيانات وقوالب الإعدادات التي ينشئها لمدة 14 يومًا. احفظ الوسائط وملف البيئة الفعلي بشكل منفصل.
- التقط نسخة متسقة من وحدة التخزين أثناء توقف الكتابة. احفظ النسخ خارج الخادم بصلاحيات محدودة وتحقق من SHA-256. لا ترفع النسخ إلى GitHub.
- اختبر تفريغ قاعدة البيانات في حاوية معزولة ثم استخرج الوسائط في وحدة فارغة. طابق أعداد الفيديوهات والجودات والترجمات، واختبر تشغيل فيديو قبل تحويل حركة الزوار. للتراجع أعد تشغيل صور الإصدار السابق مع النسخة المطابقة من البيانات في بيئة منفصلة. احتفظ بالنسخة الحالية حتى نجاح الفحص.

# Operations and recovery

For a new public host, point DNS at the host and allow inbound HTTP and HTTPS. Replace the example hostname. Keep the current environment and volume identities during upgrades. Review [installation](INSTALLATION.md) and [credential rotation](CREDENTIAL_ROTATION.md) before switching traffic.

```sh
python3 scripts/install_platform.py --domain media.example.org --start
```

Use public mode with secure cookies, forced HTTPS, an HTTPS base URL and explicit allowed hosts. Rotate test credentials. Restrict database and Redis access to the service network. Check certificate validity, private playback and denied anonymous requests.

Pause writes for a consistent snapshot. Set the actual container, database and database user. Use a dedicated backup directory. Schedule the backup daily and monitor its exit status. Retention applies to generated database and configuration archives after 14 days.

```sh
PG_CONTAINER=aboodvideo_postgres BACKUP_DIR=/srv/av-backups bash scripts/backup_db.sh
python3 scripts/test_restore_isolated.py --dump-file /srv/av-backups/REPLACE_WITH_DUMP.dump
```

The restore check uses an ephemeral PostgreSQL 16 container without network access. Use only trusted dumps. Separately snapshot media and protect the real environment file with encryption. Keep independent off-host copies. Verify checksums and restore media into a fresh volume. Compare counts, sample HLS variants and subtitles, and verify login before cutover. For rollback use previous images with matching snapshots in a separate environment. Preserve the live volumes until validation passes.

## قياس المشاهدات والاتصال

يعرض المركز جلسات أرسلت تحديثًا خلال 45 ثانية. عدد الزوار تقدير حسب الشبكة. يعتمد معدل النقل على تقارير مقاطع HLS خلال ست فترات مكتملة مدة كل منها خمس ثوانٍ. لا تستخدمه للفوترة. تأكد من وصول تقارير Studio عبر HTTPS ومن ظهور المشفّر الفعلي عند التحويل.

Active sessions use a 45-second window. Visitor counts are approximate. HLS payload reports cover six closed five-second buckets and exclude protocol overhead and unreported native playback. Use network accounting for billing. Confirm Studio reports arrive over HTTPS and check the active encoder during a conversion.
