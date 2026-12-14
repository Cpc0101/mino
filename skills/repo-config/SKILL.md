---
name: repo-config
description: "Configure an already-bound Mino test-script repository: native Playwright/Appium layout (native/, package.json, package-lock.json), mino-runner check --json, config.yaml app identities/environments, and repo_apps_sync. Use for QA repository/app configuration, not product-code development; missing project/repository binding goes through onboarding, never an unrequested new remote repository."
---

# Test-script repository configuration

Follow [delivery/Git](../mino/references/delivery-and-git.md); check, selectively commit/push, verify remote SHA, and report real phase outcomes. For API/matrices/page assets/Allure/defects read [testing extensions](../mino/references/testing-extensions.md), using only deployed executor capabilities.

`project_list.repo_url` identifies the script Git repository. Under **CCG Fabric + `mino-runner`** (primary), formal `fabric_run` invokes `mino-runner` on the leased Fabric node, which checks out the exact 40-char Git SHA into a disposable detached worktree, caches `native/package-lock.json` dependencies via `npm ci --ignore-scripts`, runs selected Playwright/Appium specs, and uploads artifacts to centralized COS via Nexus. Nexus stores URL/branch/SHA/app metadata, not script files. Under legacy Scout (`case_run` / `debug_case`), Scout binds the local authoring workspace for debug or checks out a fixed revision for formal execution.

| Work | Owner |
|---|---|
| Managed local script worktree (`authoring_workspace.py`), `native/` specs/lockfile, `config.yaml`, commit, push | Local Git authoring workspace |
| `mino-runner check --json` (Node/npm/Playwright browsers/`appium`/`adb`/`xcrun`/`simulators` readiness) | Local CLI (primary) |
| `mino-scout check`, `mino-scout sync-repo-apps` (legacy Python repos; auto-invoked by `publish_repo.py` when `config.yaml` changes) | Local CLI (legacy) |
| `project_script_repo_set`, `repo_apps_get`, `repo_apps_sync` | MCP |
| New remote repository | Only an explicit user creation request |

Use app KEY in config; Nexus `project_id`/`app_id` do not belong there. Missing project/`repo_url` returns to `onboarding` before configuration.

## App additions/changes

Briefly explain identity collection → edit → check → push → sync. app_create alone is an empty shell, not completion. Do not create a remote just to have a config location. Resolve facts from existing data/request before asking:

- matching project and actual clone of its repo_url;
- one app key/platform per platform (Android+iOS means two apps);
- existing environment names;
- Android package, iOS bundle_id, Web URL per environment;
- login/OTP policies belong in Nexus resource_env_set, not Git.

Once facts are established: edit apps with legal keys/no Nexus IDs; create/preserve pages/KEY; run checks and fix actionable findings (info is not a defect); push; sync changed identities only; read repo_apps_get and confirm SHA before declaring configured. Optional app_create never replaces this loop.

## Native Playwright/Appium layout (`mino-runner`, Primary)

`mino-runner` defaults to `--project-subdir native`. Commit both `package.json` and `package-lock.json` so `mino-runner` hashes `package-lock.json` into its content-addressed dependency cache and installs deterministically via `npm ci --ignore-scripts --no-audit --no-fund`.

| Path | Contents |
|---|---|
| `native/package.json` | Declares `@playwright/test` and any mobile/helper dependencies (no secrets, no postinstall hooks required) |
| `native/package-lock.json` | Required lockfile hashed by `mino-runner` for isolated dependency caching |
| `native/playwright.config.ts` | Shared Playwright project settings (timeouts, screenshot/trace options); honors `BASE_URL` |
| `native/tests/<group>/<CASE_ID>.spec.ts` (or `native/<CASE_ID>.spec.ts`) | Exactly one unique `<CASE_ID>.spec.ts` per case ID; `mino-runner` resolves case IDs by filename and errors on missing or ambiguous matches |
| `native/helpers/` | Shared Playwright page objects, Appium W3C client wrappers consuming `APPIUM_SESSION_URL`, and pure helpers |
| `config.yaml` | Optional/shared app key, platform, package/`bundle_id`/URL per environment (no Nexus IDs or secrets) |

Verify host readiness before pushing or running:

```bash
mino-runner check --json
```

Check that `ready` is `true`, the target `platforms.<web|ios|android|desktop>` entry is `true`, Playwright browsers are installed for Web, `appium`/`adb`/`xcrun`/`simulators` are reported for mobile targets, and `desktop` reports host OS, GUI availability (`ready`), screenshot tool, and available drivers (`electron`, `mac2`, `windows`, `none`) for Desktop targets.

Runtime environment variables injected by `mino-runner` (do not hardcode these in Git):

- All platforms: `CI=1`, `MINO_RUN_ID`, `MINO_PLATFORM`, `BASE_URL`, `APP_BUNDLE_ID`, `DEVICE_SN`, `MINO_DEVICE_SN` (Fabric `<node_id>:` prefixes are stripped automatically while preserving `host:port` ADB TCP serials).
- Mobile (`ios` / `android`): `APPIUM_SESSION_URL`, `APPIUM_UDID`, plus `IOS_UDID` & `SIMULATOR_UDID` (iOS) or `ANDROID_SERIAL` (Android).
- Desktop (`platform="desktop"`, e.g. `local:desktop-1` with exclusive GUI lease & CCG live screen-cast): `--app-path` and `--desktop-driver` (`auto`/`electron`/`mac2`/`windows`/`none`) inject `MINO_PLATFORM=desktop`, `MINO_DESKTOP_OS`, `MINO_DESKTOP_DRIVER`, `MINO_DESKTOP_APP`, `MINO_APP_PATH`, `MINO_BUNDLE_ID`, and `APPIUM_SESSION_URL` when using `mac2`/`windows` (zero-overhead for Playwright `_electron` / `none`).

## Legacy Scout Python layout (Compatibility)

| Path | Contents |
|---|---|
| `config.yaml` | App key/platform/package/bundle_id/URL/envs only |
| `pages/APP_KEY/page_key.yaml` | State anchors, controls, per-channel locators; no actions |
| `tests/requirement_id/case_id.py` | One business case, `run(case)`, top-level `CASE_SOURCE`; no platform suffix |
| `tests/requirement_id/case_id.yaml` | Legacy source compatibility only; do not create for new conversions |
| `flows/name.py` | Reusable device mechanisms accepting app; no case-ID dispatch or business verdicts |
| `scripts/name.py` | Pure data/calculation helpers, no devices |
| `pretest.py`/`posttest.py` | Optional project setup/cleanup |

Reuse native Playwright/Appium helpers (or legacy Scout/Nexus capability → existing pages → flows → new flow → pure scripts). Login actions may be reusable helpers/flows; accounts still come from Nexus. New source snapshots use `CASE_SOURCE`/execution records per `analyze-test-case`, not duplicate YAML.

## config.yaml

Root top-level apps. Keys begin with an English letter and use letters/digits/underscore; they must be valid Python identifiers matching case.config.KEY and pages/KEY. Each app requires platform, never project_id/app_id. Stable existing keys must not change accidentally.

```yaml
apps:
  baidu_android:
    platform: android
    envs:
      test: {package: com.example.baidu.test}
      prod: {package: com.example.baidu}
  baidu_web:
    platform: web
    envs:
      test: {url: https://test.example.com}
      prod: {url: https://example.com}
  baidu_ios:
    platform: ios
    bundle_id: com.example.baidu
```

Examples are schema examples, never substitutes for actual identities. Use envs when identity varies and existing project environment names. Android uses package; iOS/mac bundle_id; Web URL opened by launch(); Windows package EXE path/AUMID. Platform must match target devices, one per app. Runtime environment is Nexus-selected case.env; usually no script environment branches.

Missing native text may use explicit kind: ocr_text from current Scout OCR with verified text/region/relative target. See [assertions/OCR/models](../write-test-cases/references/assertions-and-models.md). Keep OCR in platform locator cells, not config model/service fields; no automatic OCR/VLM fallback after native locator failure.

## Nexus authentication policies

Do not store accounts/passwords/tokens/login mode/OTP/Gmail/auto-account sequences in Git. resource_env_get/set owns login_policies[].secrets.<env>.login.kind, OTP fixed/Gmail/hitl/auto, gmail_inbox.address, phone_seq/gmail_alias. Automatic account creation is allowed only by actual configured login.mode=auto, not a blanket fallback. Scripts use nexus.account and scout.otp. otp.code is old-repository compatibility only; do not add it to new projects/apps.

Values come from user/source/existing configuration; ask about unresolved identity, never guess. config.yaml is the authoritative app identity source; Workbench displays read-only identities from sync.

## Synchronize changes after push

Nexus does not read private script repositories. When `config.yaml` is published via `publish_repo.py` (`--sync-repo-apps auto`, default), it automatically invokes local `mino-scout sync-repo-apps --repo <workspace> --revision <SHA> --branch <branch> [--project-id <project_id>]` right after verifying the remote SHA:

1. Scout reads only the committed `git show <SHA>:config.yaml`, strips non-identity fields (`fixtures`, etc.), rejects secret keys, and calls Nexus `PUT /runtime/node/repo-apps` using the registered node credential.
2. Check `publish-receipt.json` (`published=true` and `repo_apps_sync.synced=true`, returning synced `apps` with Nexus `app_id` bindings).
3. If `config.yaml` was pushed outside `publish_repo.py`, run `mino-scout sync-repo-apps --repo <workspace> --revision <SHA> --project-id <project_id>`. Keep MCP `repo_apps_sync` only as a manual fallback when no registered local Scout is available, and confirm via `repo_apps_get` if needed.

Push first. Nexus aligns keys or creates apps. On invalid key/platform/fields/OTP, repair, repush, resync. Script-only changes do not sync identities; initial config does.

## Pages and API targets

pages/APP_KEY/page_key.yaml uses existing page_key/states[].anchors/controls[].id/label/locator_spec schema. Channels: uiautomator (Android), xcuitest (iOS), playwright (Web), ax (mac), uia (Windows). Selectors use kind and value/name from observed resource_id/text/content_desc, not invented source labels. No nodes means no speculative cell. on_page requires an entire anchor group observed on that screen. Multi-channel controls use locator_spec cells, not platform branches.

Pure APIs use platform: api and nonsecret URL, synced by MCP. Project environments bind kind=api/platform=api/base_url channels; old server-operations channels are not API executors. Scout must advertise api.testing and a connected API channel; no Chromium/Appium/adb/desktop permissions. Credentials live in the account's Scout testing integration; scripts reference profiles whose base_url matches the frozen environment.
