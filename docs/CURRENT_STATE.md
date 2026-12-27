# Current source state

Updated 2026-12-18. This document describes the local 1.1.9 source tree; it does not assert that a new GitHub commit or GitHub Release has been published.

| Component | Version / state |
| --- | --- |
| ABOODVIDEO Platform | `1.1.9` |
| ABOODVIDEO Studio | `1.1.2` (`1.1.2.0` Windows file version) |
| Database schema head | `0021_wordpress_membership_sync` |
| WordPress bridge | Optional; disabled until a matching HTTPS origin and signing configuration are supplied |
| Public deployment defaults | No deployment address or partner origin preconfigured |

## Included behavior

- PostgreSQL is authoritative for subscriptions and playback entitlements. Redis holds only data that can be rebuilt safely; an old restored authorization decision is not accepted.
- Protected HLS, embeds, sessions and quality access are checked server-side. Browser-provided plan claims do not grant access.
- The WordPress membership sync and private-media bridge are optional integrations. The platform repository does not include the private WordPress site, its database, or its 851 existing episodes.
- Studio prepares, packages and uploads video separately from server-side workers. The source and original-quality paths remain preserved by the processing rules.
- Player and administration strings support Arabic RTL and English LTR; ASS/SSA styling and fonts, SRT/WebVTT, audio tracks and playback controls are part of the current source.

## Validation evidence and limits

The 1.1.9 working tree completed the isolated PostgreSQL/Redis suite with **744 passed, 75 skipped, 13 warnings**. The portable Studio 1.1.2 build passed payload and version validation and started successfully with a disposable profile. Its ZIP checksum and source manifest were verified. The deployed LAN site passed readiness, authenticated dashboard/settings/processing requests, and Chromium page checks for the dashboard and an admin video preview. GPU telemetry was unavailable in the deployed API container. The new portable was not signed or tested with a clean Windows installer.


The full automated suite on a clean RC4 source export completed with **726 passed, 74 skipped, 15 warnings, and 2 subtests passed**. The separate Chromium subset used by CI completed with **11 passed, 1 warning**. The 74 skips include opt-in browser tests, special-host acceptance, unavailable original fonts/long media, and packaged Studio/Docker scenarios; skips are not counted as passes. The warnings are third-party deprecations from OpenTelemetry, Starlette/httpx and websockets/uvicorn. The default suite migrated an isolated database through 0021; neither run is a fresh Windows installer test. Base, Public and LAN Docker Compose configurations passed syntax validation with temporary test-only settings.

The Windows executable is unsigned. A fresh Windows installation/upgrade/uninstall cycle for 1.1.2 remains unverified. The browser suite is run separately from the default suite. Its 11 acceptance cases passed after updating offline synthetic fixtures and adding missing English strings for subscription history and active playback sessions. The WordPress production site is not part of this repository and its live configuration is not included.

## Source and local data boundaries

Publishable source includes the supported directories, tests, documentation, and configuration examples. Local `artifacts/` and `releases/` contain test media, browser profiles, Docker images, release archives and deployment evidence; they are excluded from Git and Docker build contexts. Never commit `.env`, private configuration, databases, logs, backups, media, browser profiles, image archives or deployment evidence.

The production deployment report and rollback guide stay local. Keep release bundles and backups outside the source repository and restrict access to them. Use [GitHub publication](GITHUB_PUBLICATION.md) to validate a clean source export and PR.
