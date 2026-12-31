#!/usr/bin/env python3
"""Verify that a GitHub release of ThinkMachine Advisor is complete and consumable.

Checks that the release exists (and is published), that all expected Android assets are
uploaded and non-empty, that the APK/AAB archives are valid and signed, and optionally
that their signing certificate matches a known SHA-256 fingerprint.

Examples:
    python3 scripts/verify_release.py v3.3.0 --timeout 0
    python3 scripts/verify_release.py --local-dir app/build/outputs --assets app-release.aab,app-release.apk
"""

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_ASSETS = "app-release.aab,app-release.apk,mapping.txt"
APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
HEX_64 = re.compile(r"^[0-9a-f]{64}$")


def normalize_fingerprint(value):
    return re.sub(r"[^0-9a-fA-F]", "", value or "").lower()


def http_get(url, token=None, accept="application/vnd.github+json"):
    headers = {
        "Accept": accept,
        "User-Agent": "thinkmachine-advisor-verify-release",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(request, timeout=120)


def find_apksigner():
    if os.environ.get("APKSIGNER"):
        candidate = os.environ["APKSIGNER"]
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sdk:
        versioned = sorted(
            glob.glob(os.path.join(sdk, "build-tools", "*", "apksigner")),
            key=lambda p: [int(x) if x.isdigit() else 0 for x in Path(p).parent.name.split(".")],
            reverse=True,
        )
        for candidate in versioned:
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate

    found = shutil.which("apksigner")
    if found and os.path.isfile(found) and os.access(found, os.X_OK):
        return found
    return None


def has_apk_signature_block(apk_path):
    """Checks for the APK Signing Block immediately before the ZIP central directory."""
    with open(apk_path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        if size < 22:
            return False
        tail_size = min(size, 65557)
        handle.seek(size - tail_size)
        tail = handle.read()
        eocd = tail.rfind(b"PK\x05\x06")
        while eocd != -1:
            comment_len = struct.unpack_from("<H", tail, eocd + 20)[0]
            if eocd + 22 + comment_len == tail_size:
                cd_offset = struct.unpack_from("<I", tail, eocd + 16)[0]
                break
            eocd = tail.rfind(b"PK\x05\x06", 0, eocd)
        else:
            return False

        if cd_offset < 24:
            return False
        handle.seek(cd_offset - 24)
        footer = handle.read(24)
        return footer[8:24] == APK_SIG_BLOCK_MAGIC


def apk_signer_fingerprints(apk_path):
    """Returns (fingerprints, used_apksigner). Always checks for a v2/v3 signature block."""
    if not has_apk_signature_block(apk_path):
        raise ValueError(f"{apk_path.name} does not contain an Android APK signature block (unsigned APK)")

    apksigner = find_apksigner()
    if apksigner is None:
        return [], False

    env = dict(os.environ)
    env["LC_ALL"] = "C"
    java_tool_options = env.get("JAVA_TOOL_OPTIONS", "").strip()
    env["JAVA_TOOL_OPTIONS"] = (java_tool_options + " -Duser.language=en -Duser.country=US").strip()

    result = subprocess.run(
        [apksigner, "verify", "--print-certs", str(apk_path)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    fingerprints = re.findall(
        r"certificate\s+SHA-256\s+digest:\s*([0-9A-Fa-f]+)", result.stdout, re.IGNORECASE
    )
    if not fingerprints:
        raise ValueError(
            f"apksigner ({apksigner}) could not find any signer certificate in {apk_path.name}.\n"
            f"stdout: {result.stdout.strip()}\nstderr: {result.stderr.strip()}"
        )
    return [normalize_fingerprint(fp) for fp in fingerprints], True


def aab_signer_fingerprints(aab_path):
    fingerprints = []
    with tempfile.TemporaryDirectory(prefix="aab-certs-") as tmp_dir:
        entries = []
        with zipfile.ZipFile(aab_path) as archive:
            for index, name in enumerate(archive.namelist()):
                if name.startswith("META-INF/") and name.endswith((".RSA", ".DSA", ".EC")):
                    target = Path(tmp_dir) / f"cert-{index}{Path(name).suffix}"
                    target.write_bytes(archive.read(name))
                    entries.append(target)

        if not entries:
            raise ValueError(f"{aab_path.name} does not contain a JAR signing certificate (unsigned bundle)")

        if shutil.which("keytool") is None:
            return [], False

        for entry in entries:
            result = subprocess.run(
                ["keytool", "-J-Duser.language=en", "-J-Duser.country=US", "-printcert", "-file", str(entry)],
                capture_output=True,
                text=True,
                check=True,
            )
            fingerprints.extend(
                normalize_fingerprint(fp)
                for fp in re.findall(r"SHA256:\s*([0-9A-Fa-f:]+)", result.stdout)
            )

    if not fingerprints:
        raise ValueError(f"keytool could not read signer fingerprints from {aab_path.name}")
    return fingerprints, True


def verify_archive(path, expected_cert_sha256=None):
    if path.stat().st_size == 0:
        raise ValueError(f"{path.name} is empty")

    if path.name.endswith((".aab", ".apk")):
        with zipfile.ZipFile(path) as archive:
            bad_entry = archive.testzip()
            if bad_entry is not None:
                raise ValueError(f"{path.name} is corrupt at entry {bad_entry}")
            names = set(archive.namelist())
            if path.name.endswith(".aab"):
                required = {"BundleConfig.pb", "base/manifest/AndroidManifest.xml"}
            else:
                required = {"AndroidManifest.xml", "classes.dex"}
            missing = required - names
            if missing:
                raise ValueError(f"{path.name} is missing entries: {', '.join(sorted(missing))}")

    if path.name.endswith(".apk"):
        fingerprints, precise = apk_signer_fingerprints(path)
    elif path.name.endswith(".aab"):
        fingerprints, precise = aab_signer_fingerprints(path)
    else:
        return

    if expected_cert_sha256:
        expected = normalize_fingerprint(expected_cert_sha256)
        if not HEX_64.match(expected):
            raise ValueError(f"Expected certificate SHA-256 '{expected_cert_sha256}' is not a valid SHA-256 value")
        if not precise:
            raise RuntimeError(
                f"Cannot verify signing certificate of {path.name}: "
                "apksigner (ANDROID_HOME) or keytool is required"
            )
        if expected not in fingerprints:
            raise ValueError(
                f"{path.name} signer SHA-256 {fingerprints} does not match expected {expected}"
            )


def verify_files(files_map, expected_cert_sha256=None):
    for name, path in files_map.items():
        verify_archive(path, expected_cert_sha256)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        size_mb = path.stat().st_size / (1024 * 1024)
        print(f"  OK {name}: {size_mb:.2f} MiB, sha256={digest}")


def fetch_release(repo, tag, token):
    url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    try:
        with http_get(url, token=token) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise RuntimeError(f"GitHub API error HTTP {exc.code} fetching release {tag}") from exc


def download_asset(asset, token):
    with http_get(asset["url"], token=token, accept="application/octet-stream") as response:
        return response.read()


def attempt_remote(repo, tag, required_assets, token, work_dir, expected_cert_sha256):
    release = fetch_release(repo, tag, token)
    problems = []
    if release is None:
        problems.append(f"Release with tag {tag} does not exist in {repo}")
    else:
        if release.get("draft"):
            problems.append(f"Release {tag} is still a draft")

    assets_by_name = {asset["name"]: asset for asset in (release or {}).get("assets", [])}
    local_map = {}
    for name in required_assets:
        asset = assets_by_name.get(name)
        if asset is None or asset.get("state") != "uploaded" or asset.get("size", 0) <= 0:
            problems.append(f"Asset '{name}' is not uploaded yet (or is empty) on release {tag}")
            continue
        content = download_asset(asset, token)
        if len(content) != asset["size"]:
            problems.append(
                f"Asset '{name}' size mismatch: expected {asset['size']} bytes, downloaded {len(content)}"
            )
            continue
        target = work_dir / name
        target.write_bytes(content)
        local_map[name] = target

    if problems:
        return problems

    verify_files(local_map, expected_cert_sha256)
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tag", nargs="?", help="Release tag to verify, e.g. v3.3.0")
    parser.add_argument("--timeout", type=int, default=900, help="Max seconds to wait (0 for a single check)")
    parser.add_argument("--interval", type=int, default=20, help="Seconds between attempts")
    parser.add_argument("--assets", default=DEFAULT_ASSETS, help="Comma-separated required asset names")
    parser.add_argument("--expected-cert-sha256", default=os.environ.get("EXPECTED_CERT_SHA256", ""),
                        help="Expected signer certificate SHA-256 fingerprint")
    parser.add_argument("--local-dir", help="Verify files from a local directory instead of GitHub")
    args = parser.parse_args()

    required_assets = [a.strip() for a in args.assets.split(",") if a.strip()]
    expected_cert = args.expected_cert_sha256 or None

    if args.local_dir:
        base = Path(args.local_dir)
        files_map = {}
        missing = []
        for name in required_assets:
            found = list(base.rglob(name))
            if found:
                files_map[name] = found[0]
            else:
                missing.append(str(base / name))
        if missing:
            print("ERROR: Missing local release files: " + ", ".join(missing), file=sys.stderr)
            return 1
        verify_files(files_map, expected_cert)
        print("Local release artifacts verified successfully.")
        return 0

    if not args.tag:
        parser.error("tag is required unless --local-dir is used")

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY", "softwaremagico/ThinkMachine-Advisor")
    deadline = time.monotonic() + max(0, args.timeout)
    attempt = 0

    while True:
        attempt += 1
        print(f"[attempt {attempt}] Verifying release {args.tag} in {repo}...", flush=True)
        try:
            with tempfile.TemporaryDirectory(prefix="verify-release-") as tmp:
                problems = attempt_remote(
                    repo, args.tag, required_assets, token, Path(tmp), expected_cert
                )
        except (urllib.error.URLError, RuntimeError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
            problems = [str(exc)]

        if not problems:
            print(f"Release {args.tag} verified successfully on attempt {attempt}.")
            return 0

        for problem in problems:
            print(f"  - {problem}", flush=True)

        if args.timeout <= 0 or time.monotonic() >= deadline:
            print(f"ERROR: Release {args.tag} failed verification after {attempt} attempt(s).", file=sys.stderr)
            return 1

        remaining = max(0, deadline - time.monotonic())
        sleep_seconds = min(args.interval, remaining) if args.interval > 0 else 1
        time.sleep(min(sleep_seconds, remaining) if remaining > 0 else 0)


if __name__ == "__main__":
    sys.exit(main())
