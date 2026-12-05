"""Validate the checked-in checksum manifest and relative Markdown links."""

import hashlib
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r"([0-9a-fA-F]{64}) [ *](.+)")
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\s)]+))")
FENCE = re.compile(r"^\s*([\x60]{3,}|~{3,})(.*)$")


def local_target(base, name):
    target = (base / name).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError("path leaves repository")
    return target


def check_manifest(errors):
    seen = set()
    manifest = ROOT / "MANIFEST.sha256"
    for number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        match = ENTRY.fullmatch(line)
        if not match:
            errors.append(f"MANIFEST.sha256:{number}: malformed checksum entry")
            continue
        digest, name = match.groups()
        try:
            if Path(name).is_absolute():
                raise ValueError("absolute path")
            target = local_target(ROOT, name)
            if target in seen:
                raise ValueError("duplicate target")
            seen.add(target)
            if not target.is_file():
                raise ValueError("target is not a file")
            with target.open("rb") as source:
                actual = hashlib.file_digest(source, "sha256").hexdigest()
            if actual != digest.lower():
                raise ValueError("SHA-256 mismatch")
        except (OSError, ValueError) as error:
            errors.append(f"MANIFEST.sha256:{number}: {name}: {error}")
    if not seen:
        errors.append("MANIFEST.sha256: no checksum entries")
    return len(seen)


def check_links(errors):
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "*.md"], cwd=ROOT
    ).decode("utf-8").split("\0")
    checked = 0
    for name in filter(None, names):
        doc = local_target(ROOT, name)
        fence = ""
        for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            block = FENCE.match(line)
            if block:
                marker, tail = block[1], block[2]
                if not fence:
                    fence = marker
                    continue
                if marker[0] == fence[0] and len(marker) >= len(fence) and not tail.strip():
                    fence = ""
                    continue
            if fence:
                continue
            for match in LINK.finditer(line):
                destination = match[1] or match[2]
                try:
                    url = urlsplit(destination)
                    if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                        continue
                    checked += 1
                    target = local_target(doc.parent, unquote(url.path))
                    if not target.exists():
                        raise ValueError("target does not exist")
                except (OSError, ValueError) as error:
                    errors.append(f"{name}:{number}: {destination}: {error}")
    return checked


def main():
    errors = []
    files = check_manifest(errors)
    links = check_links(errors)
    for error in errors:
        print(error)
    print(f"Checked {files} checksum entries and {links} relative Markdown links.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
