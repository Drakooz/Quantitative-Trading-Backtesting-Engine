"""Freeze exact PyPI wheels for the Windows x64 Python 3.13 release."""
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if sys.platform != "win32" or platform.machine().upper() not in {"AMD64", "X86_64"}:
        raise SystemExit("Generate the lock on Windows x64.")
    if sys.version_info[:2] != (3, 13) or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Python 3.13.")

    with TemporaryDirectory() as temp:
        report = Path(temp) / "wheels.json"
        subprocess.run(
            [sys.executable, "-m", "pip", "--isolated", "install", "--dry-run",
             "--ignore-installed", "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
             "--report", str(report), "-r", str(ROOT / "requirements-windows.in")],
            check=True, cwd=ROOT,
        )
        entries = json.loads(report.read_text(encoding="utf-8"))["install"]

    pins = []
    for item in entries:
        artifact = item["download_info"]
        url = urlsplit(artifact["url"])
        if url.scheme != "https" or url.hostname != "files.pythonhosted.org" or not url.path.endswith(".whl"):
            raise SystemExit("Expected only wheels from the official PyPI index.")
        digest = artifact["archive_info"]["hashes"]["sha256"]
        metadata = item["metadata"]
        pins.append(f'{metadata["name"]}=={metadata["version"]} --hash=sha256:{digest}')
    header = "# Generated with tools/lock_windows.py for Windows x64 / Python 3.13.\n"
    (ROOT / "requirements-windows.lock").write_text(
        header + "\n".join(sorted(pins, key=str.casefold)) + "\n", encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    main()
