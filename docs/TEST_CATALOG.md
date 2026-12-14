# Test catalog

`pytest.ini` discovers tests under `tests/`. Use `python scripts/run_tests.py` with disposable PostgreSQL and Redis services as described in [DEVELOPMENT.md](DEVELOPMENT.md). The runner guards service targets and isolates Studio data and generated storage. The CI workflow runs the unit/integration suite and a selected Chromium regression group.

| Category | Representative files / command | Notes |
| --- | --- | --- |
| Unit tests | `test_config.py`, `test_playback_inspector.py`, `test_transcoder_storage_efficiency.py`, `test_studio_core.py` | Fast checks of individual services, encoders, authorization and state transitions |
| Integration tests | `test_ready_import.py`, `test_upload_resumable.py`, `test_real_platform_integration.py`, `test_external_membership_sync.py`, `test_f16_migration_upgrade.py` | Database/API/media flows; real-platform cases require isolated owned staging |
| Security tests | `test_secure_playback_and_subtitles.py`, `test_playback_subscription_security.py`, `test_admin_security_browser_regression.py`, `test_nginx_real_ip_configuration.py`, `test_share_security_improvements.py` | JWT, HLS, subscription changes, embed, proxy and private-media controls |
| Browser tests | `test_player_ass_browser.py`, `test_player_v2_browser.py`, `test_localization_browser.py`, `test_viewer_website_browser.py`, `.github/workflows/checks.yml` | Require Chromium; selected browser tests are explicitly enabled in CI or by `ABOODVIDEO_RUN_BROWSER_TEST=1` |
| Performance / stability | `scripts/benchmark_hls_policy.py`, `test_full_length_stability.py`, `test_studio_packaged_release.py` | Opt-in load, long-media and packaged-app suites; use disposable media and staging only |
| Release tests | `test_studio_release.py`, `test_release_schema_gate.py`, `test_github_readiness.py`, `scripts/check_release_schema_compatibility.py` | Package metadata, schema compatibility, publication and secret checks |

Related coverage includes administration, hidden public routes, season batches, Studio import, archive upload, data integrity, processing recovery, localization, health/readiness, migration and rollback. Test filenames with historical phase identifiers remain stable to preserve existing invocation paths.

The full automated suite on a clean RC4 source export completed with **724 passed, 74 skipped, 15 warnings, and 2 subtests passed** after migrating an isolated database through 0021. A separate Chromium CI group completed with **11 passed, 1 warning**. The 74 skips are not counted as passes; they include opt-in browser checks, special-host acceptance, unavailable original long media/fonts, and packaged Studio/Docker scenarios. The warnings are third-party deprecations from OpenTelemetry, Starlette/httpx and websockets/uvicorn. Repeat both groups after source changes that can affect them.
