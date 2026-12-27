# ABOODVIDEO

[English](README.md) · **العربية**

<p align="center"><img src="docs/assets/hero.svg" alt="ABOODVIDEO — ترجمة احترافية بدون حرق" width="100%"></p>

<p align="center">
  <a href="https://github.com/abooodHub/ABOODVIDEO/releases"><img alt="Source 1.2.0" src="https://img.shields.io/badge/source-1.2.0-65dfc7?style=flat-square&labelColor=10212b"></a>
  <a href="https://github.com/abooodHub/ABOODVIDEO/actions/workflows/checks.yml"><img alt="Project checks" src="https://github.com/abooodHub/ABOODVIDEO/actions/workflows/checks.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-8aa8ba?style=flat-square&labelColor=10212b"></a>
  <img alt="Windows desktop and self-hosted platform" src="https://img.shields.io/badge/Windows_Studio_%2B_Self--hosted_Platform-10212b?style=flat-square">
</p>

<p align="center"><strong>ترجمة احترافية بدون حرقها داخل الفيديو.</strong><br>ستايل ASS/SSA ومواضع النص والخطوط المرفقة، مع إمكانية تبديل الترجمة أو إخفائها من المشغل.</p>

<p align="center"><a href="#واجهة-المنصة--screenshots">الصور / Screenshots</a> · <a href="#البداية-السريعة--quick-start">التثبيت / Install</a> · <a href="docs/INSTALLATION.md">دليل التشغيل / Operations</a> · <a href="https://github.com/abooodHub/ABOODVIDEO/releases">الإصدارات / Releases</a></p>

## الميزة الأهم: عرض الترجمة بدون حرق — Soft Subtitles

**تظهر الترجمة فوق الفيديو داخل المشغل، وتبقى منفصلة عن صورة الفيديو نفسها.** يدعم المشغل ستايل ASS/SSA ومواضع النص والخطوط المرفقة، إضافة إلى WebVTT، ويمكن للمشاهد تبديل مسار الترجمة أو إخفاؤها.

- **صورة الفيديو تبقى كما هي:** يعرض المشغل الترجمة دون دمجها في إطارات الفيديو.
- **الحفاظ على شكل الترجمة:** الستايل ومواضع النص والخطوط المرفقة ضمن حزمة ASS/SSA.
- **تحكم أثناء المشاهدة:** تبديل مسار الترجمة أو تشغيلها وإخفاؤها.
- **من Studio إلى المنصة:** تجهيز ملفات الترجمة والخطوط في برنامج Windows ورفعها مع الفيديو.

## اللغات واتجاه الواجهة

اختر العربية أو English من أعلى الواجهة. العربية بقائمة يمين واتجاه RTL، والإنجليزية بقائمة يسار واتجاه LTR، في المنصة وStudio. يُحفظ الاختيار، وتبقى أسماء الفيديوهات والملفات والترجمات الأصلية دون تغيير.

[دليل الترجمة للمطورين](docs/LOCALIZATION.md).

## ما الذي يقدّمه؟ / What is included?

| | المنصة / Platform | البرنامج / Windows Studio |
| --- | --- | --- |
| **الترجمة بدون حرق** | عرض ASS/SSA بالستايل والمواضع والخطوط، وWebVTT، مع تبديل الترجمة وإخفائها | تجهيز ملفات الترجمة والخطوط ورفعها مع الفيديو |
| تنظيم المحتوى | ملفات ومجلدات ومسلسلات ومواسم | اكتشاف حلقات المجلد ومراجعة الطابور |
| تجهيز الفيديو | تحويل على الخادم أو استقبال HLS/MP4 جاهز | اختيار CPU/GPU والمشفّر وإعداد التحويل |
| الرفع | بروتوكول قابل للاستئناف مع تحقق من الحزمة | طابور محفوظ وتحكم صريح ببدء العمل |
| المشاهدة | HLS وMP4 وتضمين مع تحقق من الصلاحيات | تجهيز الحزم ورفعها إلى خادمك |
| الإدارة | حسابات وصلاحيات وتخزين وتحليلات | إعداد اتصال خاص بك ومفتاح محمي بـWindows DPAPI |

المنصة مركز إدارة وتسليم فيديو، بدون صفحة رئيسية أو كتالوج عام. تتطلب الإدارة تسجيل الدخول، وتبقى روابط مشاهدة الفيديوهات خاضعة لسياسة الوصول.

تُراجع صلاحية مشاهدة الوسائط المحمية بالاعتماد على PostgreSQL عند كل طلب. يستخدم Redis للبيانات التي يمكن إعادة بنائها بأمان، ولا تُقبل قرارات تفويض قديمة بعد استعادتها.

تعرض المسارات العامة الفارغة مثل `/` و`/browse` و`/watch/` استجابة 404. استخدم رابط مشاهدة صالحًا أو صفحة الإدارة `/admin`.

<p align="center"><img src="docs/assets/workflow.gif" alt="Prepare → package → resumable upload → authorized playback" width="100%"></p>

## واجهة المنصة / Screenshots

لقطات من الواجهات الفعلية باستخدام بيانات توضيحية محلية، بلا دومينات أو حسابات أو وسائط مستخدمين. الأرقام والعناوين في الصور أمثلة فقط.

تعرض الصور أمثلة من الواجهة ببيانات تجريبية محلية.

### لوحة الإدارة / Platform dashboard

![Platform dashboard with library and service status](docs/assets/platform-dashboard.png)

<details>
<summary><strong>الرفع وإعدادات الإنكودر / Upload and encoder settings</strong></summary>

![Upload interface showing encoder controls after selecting a file](docs/assets/platform-upload.png)

</details>

### برنامج Windows / Studio

![ABOODVIDEO Studio content preparation interface](docs/assets/studio.png)

## البداية السريعة / Quick start

### تثبيت المنصة محليًا

ثبّت Docker مع Compose بإصدار 2.24.4 أو أحدث وPython 3.12، ثم شغّل الأوامر التالية.

```sh
git clone https://github.com/abooodHub/ABOODVIDEO.git
cd ABOODVIDEO
python3 scripts/install_platform.py --ready-only --start
```

هذا المثال لتثبيت محلي جديد دون دومين، ويستقبل فيديوهات HLS/MP4 الجاهزة. ينشئ المثبّت أسرارًا خاصة ويطلب إنشاء حساب المالك. افتح `/admin` على العنوان الذي يعرضه المثبّت.

يجهز هذا الأمر خادمًا جديدًا لاستقبال HLS وMP4 الجاهزة ويطلب إنشاء حساب مالك. احذف الخيار `--ready-only` لتشغيل التحويل على الخادم. راجع [دليل التثبيت](docs/INSTALLATION.md) لتفعيل HTTPS على نطاقك.

### برنامج Studio على Windows

[Studio 1.2.0 · Windows x64 · ZIP / Setup / SHA256SUMS](https://github.com/abooodHub/ABOODVIDEO/releases/tag/v1.2.0)

نزّل الحزمة المحمولة أو المثبّت، ثم أدخل عنوان خادمك ومفتاح Studio من الإعدادات. احتفظ بالمفتاح في جهازك ولا تشاركه.

للتشغيل من المصدر استخدم الأوامر التالية.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.venv\Scripts\python.exe -m studio.main
```

ثبّت FFmpeg وFFprobe وMicrosoft WebView2 Runtime. راجع [دليل بناء البرنامج](docs/DEVELOPMENT.md).

## المشغل والعمليات في 1.2.0

يدعم المشغل اختيار الجودة والترجمة واستكمال المشاهدة وتخطي المقدمة والنهاية الاختياري والانتقال للحلقة التالية. تنشئ عمليات التحويل الجديدة معاينات شريط الوقت عند نجاح FFmpeg. تحتاج الفيديوهات القديمة إلى إعادة معالجة للحصول على المعاينات. تُضبط الإعدادات الافتراضية من لوحة الإدارة.

يدعم طابور التحويل أولويات من 0 إلى 10 ويعرض حجم المصدر والمخرجات المنشورة في تفاصيل المهمة. تعرض اللوحة جلسات المشاهدة الحديثة واستهلاك المعالج والذاكرة وبطاقة NVIDIA عند إتاحتها لحاوية الواجهة. تحتاج إحصائيات الدول إلى ترويسة جغرافية موثوقة. بيانات الباندويث المبلّغ عنها من المشغل تقديرية.

يدعم Studio 1.2.0 الترميز المحلي بكرت متوافق ورفع الحزم الجاهزة. لم يُضمّن عامل GPU بعيد يوزع عليه الخادم المهام في هذا الإصدار.

## بنية المنصة

```mermaid
flowchart LR
    Files[Your video files] --> Studio[Windows Studio]
    Studio --> Package[Validated HLS / MP4 package]
    Package --> Upload[Resumable upload]
    Upload --> API[FastAPI platform]
    Source[Source upload] --> API
    API --> Workers[Optional conversion workers]
    API <--> PG[(PostgreSQL)]
    API <--> Redis[(Redis)]
    Workers --> Storage[Private storage]
    API --> Storage
    Storage --> Player[Authorized player / embed]
```

## التوثيق

| الدليل | المحتوى |
| --- | --- |
| [Installation](docs/INSTALLATION.md) | New server, HTTPS, owner account, upgrades and Windows prerequisites |
| [Deployment modes](docs/DEPLOYMENT_MODES.md) | Server conversion versus prepared-media imports |
| [Development](docs/DEVELOPMENT.md) | Dependencies, isolated tests and reproducible builds |
| [Project map](PROJECT_MAP.md) | Platform, Studio and deployment source layout |
| [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) | Services, storage and API contracts |
| [Changelog](CHANGELOG.md) · [Current state](docs/CURRENT_STATE.md) | Release scope and validation limits |
| [Test catalog](docs/TEST_CATALOG.md) · [Script catalog](docs/SCRIPT_CATALOG.md) | Test groups and supported utilities |
| [GitHub publication](docs/GITHUB_PUBLICATION.md) | Clean source export, secret checks and PR workflow |
| [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) | Reporting issues and contributing changes |

## حالة الإصدار

الإصدار 1.2.0 للموقع وStudio. ملفات Windows غير موقّعة. راجع [خطوات النشر والاستعادة](docs/OPERATIONS_V3.md) قبل فتح الموقع للإنترنت.

احفظ قواعد البيانات والوسائط والإعدادات والنسخ الاحتياطية خارج المستودع. يستخدم [مولد صور التوثيق](scripts/generate_documentation_visuals.py) بيانات تجريبية محلية.

## الترخيص

[MIT](LICENSE) © 2026 abood. Bundled third-party components retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
