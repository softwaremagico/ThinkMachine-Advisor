#!/usr/bin/env python3
"""Bump versionName and versionCode in an Android Gradle build file.

Usage:
    python3 scripts/bump_version.py patch            # 3.3.0 -> 3.3.1, versionCode + 1
    python3 scripts/bump_version.py minor            # 3.3.0 -> 3.4.0
    python3 scripts/bump_version.py major            # 3.3.0 -> 4.0.0
    python3 scripts/bump_version.py 3.5.0            # explicit version
    python3 scripts/bump_version.py 3.5.0 --version-code 61 --dry-run
"""

import argparse
import re
import sys
from pathlib import Path

VERSION_CODE_RE = re.compile(r"(^[ \t]*versionCode[ \t=]+)(\d+)", re.MULTILINE)
VERSION_NAME_RE = re.compile(r"(^[ \t]*versionName[ \t=]+)(['\"])([^'\"]+)(['\"])", re.MULTILINE)
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def bump_version(content, version_arg, version_code=None):
    code_match = VERSION_CODE_RE.search(content)
    name_match = VERSION_NAME_RE.search(content)
    if not code_match or not name_match:
        raise ValueError("Could not find versionCode and versionName in defaultConfig")

    current_code = int(code_match.group(2))
    current_name = name_match.group(3)
    semver = SEMVER_RE.match(current_name)
    if not semver:
        raise ValueError(f"Current versionName '{current_name}' is not a semantic version X.Y.Z")

    if version_arg in ("major", "minor", "patch"):
        major, minor, patch = (int(part) for part in semver.groups())
        if version_arg == "major":
            major, minor, patch = major + 1, 0, 0
        elif version_arg == "minor":
            minor, patch = minor + 1, 0
        else:
            patch += 1
        new_name = f"{major}.{minor}.{patch}"
    else:
        if not SEMVER_RE.match(version_arg):
            raise ValueError(f"Target version '{version_arg}' must be X.Y.Z or major/minor/patch")
        new_name = version_arg

    new_code = version_code if version_code is not None else current_code + 1
    if new_code <= current_code:
        raise ValueError(f"New versionCode ({new_code}) must be greater than current versionCode ({current_code})")

    content = VERSION_CODE_RE.sub(lambda m: f"{m.group(1)}{new_code}", content, count=1)
    content = VERSION_NAME_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{new_name}{m.group(2)}", content, count=1
    )
    return content, current_code, current_name, new_code, new_name


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version", help="major, minor, patch, or an explicit X.Y.Z version")
    parser.add_argument("--version-code", type=int, default=None, help="Explicit new integer versionCode")
    parser.add_argument("--file", default="app/build.gradle", help="Path to module build.gradle")
    parser.add_argument("--dry-run", action="store_true", help="Print changes without writing the file")
    args = parser.parse_args()

    path = Path(args.file)
    original = path.read_text(encoding="utf-8")
    try:
        updated, old_code, old_name, new_code, new_name = bump_version(
            original, args.version, args.version_code
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"versionName: {old_name} -> {new_name}")
    print(f"versionCode: {old_code} -> {new_code}")
    if not args.dry_run:
        path.write_text(updated, encoding="utf-8")
        print(f"Updated {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
