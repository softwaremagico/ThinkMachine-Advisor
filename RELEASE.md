# Releases and Versioning (Think Machine Advisor)

Releases for Android are built with Gradle and published on **GitHub Releases** and **Google Play**.
GitHub releases carry signed Android binaries (`app-release.aab`, `app-release.apk` and R8 `mapping.txt`),
tagged as `vX.Y.Z` from `versionName` in `app/build.gradle`. Google Play distribution uses the same signed
`app-release.aab` uploaded manually (or via Play Console) in `Production` / testing tracks.

## Branches

- `develop`: integration branch where pull requests are merged and where release notes are drafted
  (`.github/release-drafter.yml` uses `commitish: develop`).
- `master`: default branch on GitHub. It can be kept up to date by merging `develop` into `master`.
- Releases are triggered manually (`workflow_dispatch`) on the branch/ref that contains the desired
  `versionName` and `versionCode` (normally `develop` or `master`).

## Labels and release notes (Release Drafter)

Workflow: `.github/workflows/release-drafter.yml` (**Create Release Draft**), configuration in
`.github/release-drafter.yml`.

- Runs on pushes to `develop` and `master`, on pull requests (`opened`, `reopened`, `synchronize`,
  `labeled`, `unlabeled`) and manually (`workflow_dispatch`).
- Every pull request must have at least one release category label: `breaking change`, `feature`,
  `enhancement`, `bug`, `style`, `refactor`, `test`, `chore`, `docs`, `documentation`, `ci` or `dependencies`.
  The autolabeler also applies labels automatically from conventional-commit PR titles (`feat:`, `fix:`,
  `docs:`, `chore:`, `ci:`, `test:`, `refactor:`, `style:`, `bump:`/`deps:`, `!:` for breaking changes).
- Version resolution (`version-resolver`) uses labels `major`, `minor` or `patch` (`patch` by default).
  Note that **Create Release** always publishes the exact `versionName` from `app/build.gradle` as
  `v<versionName>` so the Git tag matches the version inside the APK/AAB.

## 1. Bump the version (`versionName` and `versionCode`)

Google Play requires `versionCode` to increase strictly on every upload. `versionName` is the visible
semantic version `X.Y.Z`.

### Automatic (recommended)

Run the **Bump Version** workflow (`.github/workflows/bump-version.yml`) from GitHub Actions:

1. Open **Actions → Bump Version → Run workflow**.
2. Choose `patch` (default), `minor`, `major`, or an explicit `X.Y.Z` version, and the base branch (`develop`).
3. The workflow updates `app/build.gradle` (`versionCode + 1` automatically), pushes a
   `chore/bump-version-X.Y.Z` branch and opens a labeled PR against `develop`.
4. Review and merge the PR. (PRs opened by `GITHUB_TOKEN` may need to be closed/reopened or updated with a
   push so `pull_request` checks start.)

### Manually / locally

```bash
python3 scripts/bump_version.py patch      # 3.3.0 -> 3.3.1, versionCode + 1
python3 scripts/bump_version.py minor      # 3.3.0 -> 3.4.0
python3 scripts/bump_version.py major      # 3.3.0 -> 4.0.0
python3 scripts/bump_version.py 3.5.0 --version-code 61
```

Or edit `versionCode` and `versionName` directly in `app/build.gradle` (`defaultConfig`).

## 2. Publish a GitHub release (`Create Release`)

Workflow: `.github/workflows/release.yml` (**Create Release**).

1. Make sure the target branch (normally `develop`) has the new `versionName` and `versionCode` merged and
   `git status` is clean.
2. Open **Actions → Create Release → Run workflow**, selecting that branch.
3. The workflow runs three sequential stages:
   - **`build`**:
     - Reads `versionName` (`X.Y.Z`) and `versionCode` from `app/build.gradle`.
     - Fails early if tag `vX.Y.Z` or GitHub release `vX.Y.Z` already exists.
     - Decodes `ANDROID_KEYSTORE_BASE64` to a temporary keystore outside the repository.
     - Builds signed `bundleRelease` and `assembleRelease` (`app-release.aab` and `app-release.apk`).
     - Verifies ZIP integrity, APK v2+ signature block, `apksigner` certificate and JAR signing certificate
       of the AAB, and checks the certificate SHA-256 against variable `ANDROID_SIGNING_CERT_SHA256`.
   - **`release`**:
     - Publishes the GitHub release using `release-drafter/release-drafter@v7` (`publish: true`), with release
       notes generated from merged PR labels and pointing to the exact commit SHA that was built.
     - Uploads `app-release.aab`, `app-release.apk` and `mapping.txt` with `svenstaro/upload-release-action@v2`.
   - **`verify`**:
     - Downloads the assets back from GitHub Releases and re-verifies them with `scripts/verify_release.py`.
     - This step runs inside `Create Release` because releases published with `GITHUB_TOKEN` do **not**
       trigger `release: published` events in other workflows.

After the GitHub release succeeds, download `app-release.aab` and upload it to **Google Play Console** for
the desired track (Play App Signing / your upload key). Keep the `mapping.txt` attached to the GitHub
release (and upload it to Play Console if you did not upload the bundle directly with deobfuscation info).

## 3. Verify a published release (`Verify Release Publication`)

Workflow: `.github/workflows/verify-release.yml`, script `scripts/verify_release.py`.

- Runs on `release: published` events (for releases published from the GitHub UI or `gh release create`)
  and manually via **Actions → Verify Release Publication**.
- Manual inputs:
  - `version`: tag to check, e.g. `v3.3.0` (for older releases that only shipped an AAB such as `v3.2.3`,
    also pass `assets` = `app-release.aab`).
  - `timeout_seconds` (default `900`) and `interval_seconds` (default `20`).
  - `assets` (default `app-release.aab,app-release.apk,mapping.txt`).
- Checks: release exists and is not a draft; each asset is uploaded, non-empty and matches its reported
  size; `.aab`/`.apk` are valid ZIP archives with required entries; AABs have a JAR signature and APKs have
  an APK Signing Block verified by `apksigner`; signer certificate SHA-256 matches `ANDROID_SIGNING_CERT_SHA256`.

Run it locally:

```bash
# Remote release (GITHUB_TOKEN / GH_TOKEN optional for public repos)
python3 scripts/verify_release.py v3.2.3 --assets app-release.aab --timeout 0

# Local build outputs before uploading
export ANDROID_HOME=/path/to/Android/Sdk
python3 scripts/verify_release.py --local-dir app/build/outputs \
  --expected-cert-sha256 <certificate-sha256-hex>
```

## Other workflows

| Workflow | File | Purpose |
| --- | --- | --- |
| **Android CI** | `.github/workflows/android-ci.yml` | Runs on PRs and pushes to `develop`/`master` (`app/**`, Gradle files, CI scripts): JDK 25, Android SDK platform `android-37.0` + build-tools `36.0.0`, `testDebugUnitTest`, `assembleDebug`, `bundleRelease` + `assembleRelease` (signed when keystore secrets are available, unsigned otherwise). Uploads APK/AAB as workflow artifacts. |
| **Auto Assign** | `.github/workflows/auto-assign.yml` | Assigns `softwaremagico` to newly opened issues and pull requests (adapted unchanged from Kendo). |
| **SonarCloud** | `.github/workflows/sonar.yml` | Builds debug classes, runs unit tests and scans with `SonarSource/sonarqube-scan-action@v8.5.1` against SonarCloud project `softwaremagico_ThinkMachine-Advisor`. Skips cleanly (notice only) while `SONAR_TOKEN` is not set. |
| **Dependabot** | `.github/dependabot.yml` | Weekly Gradle dependency and GitHub Actions updates targeting `develop`, labeled `dependencies`/`bump`/`ci` and with `chore(deps):` / `ci(deps):` prefixes so Release Drafter autolabels them. |

## Required GitHub secrets and variables

Repository: `Settings → Secrets and variables → Actions`.

| Name | Type | Status | Description |
| --- | --- | --- | --- |
| `ANDROID_KEYSTORE_BASE64` | Secret | Configured | Base64-encoded upload/release keystore (`base64 -w 0 AndroidKeyStore.jks`). |
| `ANDROID_KEYSTORE_PASSWORD` | Secret | Configured | Keystore store password. |
| `ANDROID_KEY_ALIAS` | Secret | Configured | Key alias inside the keystore. |
| `ANDROID_KEY_PASSWORD` | Secret | Configured | Private key password. |
| `ANDROID_SIGNING_CERT_SHA256` | Variable | Configured | Expected SHA-256 fingerprint of the signing certificate (64 hex chars, no colons). Used by CI and release verification. |
| `SONAR_TOKEN` | Secret | **Not configured** (optional) | SonarCloud token for `sonar.yml`. If SonarCloud **Automatic Analysis** is enabled for this project, disable it in SonarCloud → Administration → Analysis Method before using CI-based analysis (SonarCloud rejects mixing both methods on the same project key). |

To rotate the keystore secrets without committing anything to the repository:

```bash
base64 -w 0 AndroidKeyStore.jks | gh secret set ANDROID_KEYSTORE_BASE64 -R softwaremagico/ThinkMachine-Advisor
gh secret set ANDROID_KEYSTORE_PASSWORD -R softwaremagico/ThinkMachine-Advisor
gh secret set ANDROID_KEY_ALIAS -R softwaremagico/ThinkMachine-Advisor
gh secret set ANDROID_KEY_PASSWORD -R softwaremagico/ThinkMachine-Advisor
```

## Signing for local builds

`app/build.gradle` configures signing for `release`, `beta` and `alpha` only when both `storeFile` and
`keyAlias` resolve. This allows unsigned release builds on CI without secrets and supports local signing via:

1. **Environment variables** (same names used by CI):
   - `ANDROID_KEYSTORE_FILE` (absolute path to `.jks`; `KEYSTORE_FILE` also accepted)
   - `ANDROID_KEYSTORE_PASSWORD` (`STORE_PASSWORD` also accepted)
   - `ANDROID_KEY_ALIAS` (`KEY_ALIAS` also accepted)
   - `ANDROID_KEY_PASSWORD` (`KEY_PASSWORD` also accepted)
2. **`keystore.config`** in `Documentos/Android Keys/keystore.config` (relative to the project parent or
   under `$HOME/Documentos/Android Keys/keystore.config`), containing:
   ```properties
   storeFile=/path/to/AndroidKeyStore.jks
   storePassword=...
   keyAlias=...
   keyPassword=...
   ```
3. **Standard AGP injected properties**:
   ```bash
   ./gradlew :app:bundleRelease :app:assembleRelease \
     -Pandroid.injected.signing.store.file=/path/to/AndroidKeyStore.jks \
     -Pandroid.injected.signing.store.password=... \
     -Pandroid.injected.signing.key.alias=... \
     -Pandroid.injected.signing.key.password=...
   ```

## Workflows from KendoTournamentManager intentionally not ported

- `docker-hub.yml` and `compose-security.yml`: Docker image builds and Compose scanning — not applicable to an Android app.
- `maven-central-publish.yml` and `github-package.yml`: Maven Central / GitHub Packages artifact publishing —
  Advisor publishes Android `.aab`/`.apk` binaries to GitHub Releases and Google Play.
- `e2e.yml`: Selenium/WebDriver browser E2E — not applicable. Unit tests run in `Android CI` (`testDebugUnitTest`).
- `sonar-backend.yml` (Maven): replaced by `sonar.yml` adapted to Gradle and Android source/class paths.
