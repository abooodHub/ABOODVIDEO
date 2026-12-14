# ABOODVIDEO

[English](README.md) · **العربية**

<p align="center"><img src="docs/assets/hero.svg" alt="ABOODVIDEO — ترجمة احترافية بدون حرق" width="100%"></p>

<p align="center">
  <a href="https://github.com/abooodHub/ABOODVIDEO/releases"><img alt="Release 1.1.8 final3 RC4" src="https://img.shields.io/badge/release-1.1.8--final3--rc4-65dfc7?style=flat-square&labelColor=10212b"></a>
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

No public homepage or catalog. Empty HTTP 404 responses for `/`, `/browse` and `/watch/`; valid `/watch/<id>` and embed links retain their playback authorization, including PRIVATE protection. No deployment address or external partner is preconfigured.

<p align="center"><img src="docs/assets/workflow.gif" alt="Prepare → package → resumable upload → authorized playback" width="100%"></p>

## واجهة المنصة / Screenshots

لقطات من الواجهات الفعلية باستخدام بيانات توضيحية محلية، بلا دومينات أو حسابات أو وسائط مستخدمين. الأرقام والعناوين في الصور أمثلة فقط.

Actual interfaces rendered with offline synthetic data. Images are demonstrations, not production measurements.

### لوحة الإدارة / Platform dashboard

![Platform dashboard with library and service status](docs/assets/platform-dashboard.png)

<details>
<summary><strong>الرفع وإعدادات الإنكودر / Upload and encoder settings</strong></summary>

![Upload interface showing encoder controls after selecting a file](docs/assets/platform-upload.png)

</details>

### برنامج Windows / Studio

![ABOODVIDEO Studio content preparation interface](docs/assets/studio.png)

## البداية السريعة / Quick start

### Platform — local installation

Install Docker with Compose **2.24.4+** and Python **3.12**, then clone this repository:

```sh
git clone https://github.com/abooodHub/ABOODVIDEO.git
cd ABOODVIDEO
python3 scripts/install_platform.py --ready-only --start
```

هذا المثال لتثبيت محلي جديد دون دومين، ويستقبل فيديوهات HLS/MP4 الجاهزة. ينشئ المثبّت أسرارًا خاصة ويطلب إنشاء حساب المالك. افتح `/admin` على العنوان الذي يعرضه المثبّت.

For a new local installation accepting prepared HLS/MP4. The installer creates private secrets and prompts for an owner account. Omit `--ready-only` to enable server conversion workers. For internet hosting, configure your own hostname and automatic HTTPS as described in [Installation](docs/INSTALLATION.md). Existing configuration is never overwritten.

### Studio — Windows

**Studio 1.1.1 - Windows x64**

- [Portable ZIP](https://github.com/abooodHub/ABOODVIDEO/releases/download/v1.1.8-final3-rc4/ABOODVIDEO-Studio-1.1.1-windows-x64-portable.zip)
- [Setup.exe](https://github.com/abooodHub/ABOODVIDEO/releases/download/v1.1.8-final3-rc4/ABOODVIDEO-Studio-Setup-v1.1.1.exe)
- [SHA256SUMS.txt](https://github.com/abooodHub/ABOODVIDEO/releases/download/v1.1.8-final3-rc4/SHA256SUMS.txt)

For Portable, extract the whole ZIP and run `ABOODVIDEO Studio.exe`. Setup installs for the current Windows user. Close Studio before upgrading. Settings, processing history, queue records and upload-resume data live in `%LOCALAPPDATA%\ABOODVIDEO Studio`; uninstalling Setup leaves this user data in place. Compare the downloaded ZIP or Setup hash with `SHA256SUMS.txt` using `Get-FileHash -Algorithm SHA256` before running it. Setup includes Microsoft's signed WebView2 Evergreen bootstrapper for the runtime prerequisite. Configure **your own server URL** and Studio API key in Settings; no production server address is preconfigured. The Studio executable and Setup are unsigned.

To run from source:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.venv\Scripts\python.exe -m studio.main
```

Install FFmpeg/FFprobe and the Microsoft WebView2 Runtime for source execution. See [development and builds](docs/DEVELOPMENT.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

## Architecture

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

## Documentation

| Guide | Contents |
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

## Release status

Platform source is **1.1.8-final3-rc4**; Studio remains **1.1.1** (Windows file version `1.1.1.0`) and was built from clean source commit `376e75a08f2c7ee51f4af5ce7879c16984e77ec7`. The published x64 Portable and Setup packages were launched and tested through fresh install, in-place Setup upgrade and uninstall with a disposable profile and synthetic media. Settings, processing/queue records, upload-session fields and the encrypted test credential survived upgrade and uninstall; no production server was contacted. The existing WebView2 Runtime was present during this test, so the missing-runtime path was not exercised. The application executable and Setup are **unsigned**. See [Current state](docs/CURRENT_STATE.md) for validation scope.

Runtime databases, media, private settings, local backups and development history are excluded from this repository. The screenshot generator uses offline fixtures only; [regenerate the gallery](scripts/generate_documentation_visuals.py) without accessing a deployment.

## License

[MIT](LICENSE) © 2026 abood. Bundled third-party components retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
