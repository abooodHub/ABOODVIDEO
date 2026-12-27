# Release notes

## 1.2.0 — V3 interface

- Refresh the library, media details, player and Studio with the AV visual identity.
- Surface Studio hardware metrics independently from server metrics.
- Report HLS payload bytes, scoped viewer activity and playback trends.
- Fix widescreen quality labels, seeking, paused playback accounting and package size summaries.
- Keep database revision 0021. See [operations](docs/OPERATIONS_V3.md) for backup and release gates.

## 1.1.9 — 2026-12-18

- Add seek-preview sprites for new server transcodes, optional outro skipping and next-episode navigation.
- Add queue priority controls, output-size diagnostics, live viewer counts and resource monitoring.
- Studio version 1.1.2. Remote Studio GPU dispatch remains outside this release.


## 1.1.8-final3-rc4 — 2026-12-14

Source release for the deployed RC4 platform. This tag covers the source and configuration required by the platform release; it does not package production settings, images, databases, user media, or WordPress installation files.

- PostgreSQL-backed subscriptions and playback entitlements, with Redis restricted to safely rebuildable data.
- Protected HLS and embed playback with short-lived playback JWTs, subscription and session checks, and fail-closed behavior when trusted authorization data is unavailable.
- WordPress membership synchronization and private-media bridge components remain optional and disabled until an operator supplies the matching HTTPS origin and signing configuration.
- Subscription administration, migration chain through 0021, deployment/rollback compatibility documentation, and security regression coverage.
- 720p H.264 CRF 20 with VBV limits and H.265/NVENC equivalents in Platform and Studio; original media and source quality remain preserved.
- Arabic/English player and administration localization, ASS/SSA subtitle styling and font support, and SRT/WebVTT playback.

Validation scope and known limitations are recorded in [Current state](docs/CURRENT_STATE.md). This source release does not claim that an unsigned Windows installer has passed a clean machine install/upgrade/uninstall cycle.

## 1.1.0 — 2026-10-19

- Arabic/English selection in Platform administration, login, player controls and Windows Studio.
- Saved language preference; Arabic RTL sidebar on the right and English LTR sidebar on the left, including responsive layouts.
- Shared UI message catalog, localized forms, system messages, accessibility labels and native picker captions.
- User titles, filenames, subtitle content, authentication and private-media access remain unchanged.
- Bilingual Windows installer, English README, Arabic README and screenshots in both languages.
- Localization validation and browser coverage. No database migration or media changes.
- Restored missing share-list search, sorting and pagination controls required by its existing script.

## 1.0.0 — 2026-10-19

First unified source release of ABOODVIDEO Platform and ABOODVIDEO Studio.

- Platform administration, upload, encoder settings, media library and protected HLS/MP4 playback.
- Windows Studio episode import, persistent queue, explicit processing controls, subtitles/fonts, packaging and resumable upload.
- Empty 404 responses for the public homepage and closed catalog routes.
- Separate server-conversion and prepared-media deployment modes.
- Isolated test runner, CI, dependency pins, credential checks and third-party license notices.
- Consistent 1.0.0 product metadata and 1.0.0.0 Windows executable metadata.
- Current documentation and brand sources retained; obsolete phase documents, prototypes and one-off scripts archived outside published source.

Internal package schemas, API paths, migration identifiers, installer application identity and existing user data are preserved. See [development and build instructions](docs/DEVELOPMENT.md) to produce artifacts from this source.
