# ABOODVIDEO

**English** · [العربية](README.ar.md)

<p align="center"><img src="docs/assets/hero.svg" alt="ABOODVIDEO — Styled subtitles. No burn-in." width="100%"></p>

<p align="center">
  <a href="https://github.com/abooodHub/ABOODVIDEO/releases"><img alt="Source development" src="https://img.shields.io/badge/source-development-65dfc7?style=flat-square&labelColor=10212b"></a>
  <a href="https://github.com/abooodHub/ABOODVIDEO/actions/workflows/checks.yml"><img alt="Project checks" src="https://github.com/abooodHub/ABOODVIDEO/actions/workflows/checks.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-8aa8ba?style=flat-square&labelColor=10212b"></a>
  <img alt="Arabic and English" src="https://img.shields.io/badge/languages-Arabic_RTL_%2B_English_LTR-10212b?style=flat-square">
</p>

<p align="center"><strong>Styled subtitles without burning them into your video.</strong><br>ASS/SSA styling, positioning and attached fonts — rendered in the player, with subtitles you can switch or hide.</p>

<p align="center"><a href="#platform-screenshots">Screenshots</a> · <a href="#quick-start">Install</a> · <a href="docs/INSTALLATION.md">Operations</a> · <a href="https://github.com/abooodHub/ABOODVIDEO/releases">Releases</a></p>

## The headline feature: soft subtitles, without burn-in

**Show styled subtitles over the video while keeping them separate from its image.** The player renders ASS/SSA styling, positioning and attached fonts, with WebVTT support as well. Viewers can switch subtitle tracks or turn them off.

- **Preserve the video image:** subtitles are displayed by the player, not burned into the frames.
- **Keep the intended look:** ASS/SSA styles, placement and attached fonts travel with the subtitle package.
- **Give viewers control:** switch tracks or hide subtitles during playback.
- **Prepare in Studio, play on the Platform:** package subtitle files and fonts on Windows, then upload them with the video.

## What is included?

| | Platform | Windows Studio |
| --- | --- | --- |
| **Soft subtitles — no burn-in** | ASS/SSA styles, positioning, attached fonts and WebVTT; switch or hide tracks | Package subtitle files and fonts alongside the video |
| Organization | Files, folders, series and seasons | Discover episodes and review the queue |
| Video preparation | Server conversion or prepared HLS/MP4 imports | CPU/GPU encoder and conversion controls |
| Uploads | Resumable transfers and package validation | Persistent queue with explicit start controls |
| Playback | Authorized HLS, MP4 and embeds | Prepare and upload to your own server |
| Administration | Accounts, roles, storage and analytics | Connection settings and Windows DPAPI credentials |
| Languages | Arabic RTL and English LTR | Arabic RTL and English LTR |

Playback entitlements are checked against PostgreSQL for each protected media request. Redis is used only for data that can be safely rebuilt; a restored stale authorization decision is never accepted.

No public homepage or catalog. `/`, `/browse` and `/watch/` return empty HTTP 404 responses. Valid `/watch/<id>` and embed links retain their authorization, including PRIVATE protection. No deployment address or external partner is preconfigured.

## Arabic and English

Choose **العربية** or **English** in the language selector. Arabic keeps the sidebar on the right; English places it on the left. The preference persists between visits. Studio also saves it in its local settings. Menus, forms, status messages and player controls follow the selected language. Video titles, filenames, subtitle content and saved media are preserved.

The Windows installer supports English and Arabic. Native operating-system dialog chrome follows Windows; the application's picker captions and filters follow the selected application language.

<p align="center"><img src="docs/assets/workflow.gif" alt="Prepare, package, upload and play" width="100%"></p>

## Platform screenshots

Live captures of the ABOODVIDEO administration interface. Account details are outside the crop, and unlisted content names and thumbnails are obscured in the library image.

### Dashboard

![Live platform dashboard](docs/assets/live/dashboard.jpg)

### Content library

![Live content library with private content obscured](docs/assets/live/library.jpg)

<details>
<summary>Analytics, playback quality and settings</summary>

![Live analytics and viewing map](docs/assets/live/analytics.jpg)

![Live playback quality metrics](docs/assets/live/quality.jpg)

![Live platform settings](docs/assets/live/settings.jpg)

</details>

## Quick start

### Platform — local installation

Install Docker with Compose **2.24.4+** and Python **3.12**, then:

```sh
git clone https://github.com/abooodHub/ABOODVIDEO.git
cd ABOODVIDEO
python3 scripts/install_platform.py --ready-only --start
```

For a new local installation accepting prepared HLS/MP4. The installer creates private secrets and prompts for an owner account. Open `/admin` at the address it prints. Omit `--ready-only` to enable server conversion workers. For internet hosting, configure your own hostname and automatic HTTPS as described in [Installation](docs/INSTALLATION.md). Existing configuration is never overwritten.

### Studio — Windows

[Studio 1.2.0 · Windows x64 · ZIP / Setup / SHA256SUMS](https://github.com/abooodHub/ABOODVIDEO/releases/tag/v1.2.0)

Download the portable ZIP or setup package from [Releases](https://github.com/abooodHub/ABOODVIDEO/releases). Configure **your own server URL** and Studio API key in Settings. A new installation has no server address saved.

To run from source:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-studio.txt
.venv\Scripts\python.exe -m studio.main
```

Install FFmpeg/FFprobe and Microsoft WebView2 Runtime for source execution. See [development and builds](docs/DEVELOPMENT.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

## Playback and operations in 1.2.0

The player supports quality and subtitle selection, saved playback position, intro and optional outro skipping, and next-episode navigation. New server transcodes generate seek-preview sprites when FFmpeg succeeds. Existing videos need reprocessing to acquire previews. Player defaults are managed in the administration settings.

The processing queue supports priorities from 0 to 10 and displays source and published rendition sizes in job details. The dashboard shows recent active playback sessions, CPU and memory readings, and NVIDIA utilization when available to the API container. Country statistics require a trusted geographic header. Bandwidth figures based on player reporting are estimates.

Studio 1.2.0 can encode locally with a supported GPU and upload prepared packages. A remotely dispatched Studio GPU worker is not included in this release.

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
| [Languages and translation](docs/LOCALIZATION.md) | Arabic/English preferences, layout and translation contributions |
| [Development](docs/DEVELOPMENT.md) | Dependencies, isolated tests and reproducible builds |
| [Project map](PROJECT_MAP.md) | Platform, Studio and deployment source layout |
| [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) | Services, storage and API contracts |
| [Changelog](CHANGELOG.md) · [Current state](docs/CURRENT_STATE.md) | Release scope and validation limits |
| [Test catalog](docs/TEST_CATALOG.md) · [Script catalog](docs/SCRIPT_CATALOG.md) | Test groups and supported utilities |
| [GitHub publication](docs/GITHUB_PUBLICATION.md) | Clean source export, secret checks and PR workflow |
| [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) | Reporting issues and contributing changes |

## Release status

Platform and Studio 1.2.0 ship unsigned Windows binaries. Review the [deployment and recovery checklist](docs/OPERATIONS_V3.md) before exposing the site to the Internet.

Runtime databases, media, private settings, local backups and development history are excluded from this repository. The screenshot generator uses offline fixtures only; [regenerate the gallery](scripts/generate_documentation_visuals.py) without accessing a deployment.

## License

[MIT](LICENSE) © 2026 abood. Bundled third-party components retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
