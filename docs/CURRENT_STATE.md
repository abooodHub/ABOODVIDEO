# Current source state

Platform and Studio 1.2.0 use the V3 interface. See [operations](OPERATIONS_V3.md) for public deployment requirements.

| Component | Version / state |
| --- | --- |
| ABOODVIDEO Platform | `1.2.0` |
| ABOODVIDEO Studio | `1.2.0` (`1.2.0.0` Windows file version) |
| Database schema head | `0021_wordpress_membership_sync` |
| WordPress bridge | Optional; disabled until a matching HTTPS origin and signing configuration are supplied |
| Public deployment defaults | No deployment address or partner origin preconfigured |

## Included behavior

- PostgreSQL is authoritative for subscriptions and playback entitlements. Redis holds only data that can be rebuilt safely; an old restored authorization decision is not accepted.
- Protected HLS, embeds, sessions and quality access are checked server-side. Browser-provided plan claims do not grant access.
- The WordPress membership sync and private-media bridge are optional integrations. The platform repository does not include the private WordPress site, its database or its media.
- Studio prepares, packages and uploads video separately from server-side workers. The source and original-quality paths remain preserved by the processing rules.
- Player and administration strings support Arabic RTL and English LTR; ASS/SSA styling and fonts, SRT/WebVTT, audio tracks and playback controls are part of the current source.

## Validation evidence and limits

Run the isolated suite and browser checks for each release. Windows binaries are unsigned. An upgrade and removal test on a fresh Windows VM is still required.

## Source and local data boundaries

Publishable source includes the supported directories, tests, documentation, and configuration examples. Local `artifacts/` and `releases/` contain test media, browser profiles, Docker images, release archives and deployment evidence; they are excluded from Git and Docker build contexts. Never commit `.env`, private configuration, databases, logs, backups, media, browser profiles, image archives or deployment evidence.

The production deployment report and rollback guide stay local. Keep release bundles and backups outside the source repository and restrict access to them. Use [GitHub publication](GITHUB_PUBLICATION.md) to validate a clean source export and PR.
