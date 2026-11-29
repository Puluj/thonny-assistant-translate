"""Build a portable Windows Thonny 5.0.1 ZIP with thonny-assistant-translate preinstalled."""

from __future__ import annotations

import argparse
import configparser
import io
import os
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO
from urllib.parse import urlsplit

DEFAULT_THONNY_VERSION = "5.0.1"
DEFAULT_PLUGIN_VERSION = "0.1.0"
DEFAULT_SERVER_URL = "https://tr-thonny.bala.pp.ua"
DEFAULT_BASE_ZIP_FILENAME = f"thonny-{DEFAULT_THONNY_VERSION}-windows-portable-x64.zip"
DEFAULT_BASE_ZIP_URL = (
    f"https://github.com/thonny/thonny/releases/download/"
    f"v{DEFAULT_THONNY_VERSION}/{DEFAULT_BASE_ZIP_FILENAME}"
)
DEFAULT_CACHE_DIR = Path("build/cache")
DEFAULT_OUTPUT_DIR = Path("dist")

_SITE_PACKAGES_MARKER = "Lib/site-packages/"
_CONFIG_REL_PATH = "user_data/configuration.ini"
_API_KEY_WARNING = (
    "WARNING: API key is embedded in this portable archive. "
    "Do NOT publish or share this archive publicly."
)


def validate_server_url(raw_url: str) -> str:
    """Validate and normalize the backend server URL (http/https, non-empty host)."""
    if not isinstance(raw_url, str):
        raise ValueError("Server URL must be a string.")
    normalized = raw_url.strip().rstrip("/")
    if not normalized or any(ch.isspace() for ch in normalized):
        raise ValueError("Server URL must be a non-empty URL without whitespace.")
    parsed = urlsplit(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Server URL must use http:// or https:// and include a host.")
    return normalized


def write_thonny_configuration_ini(
    existing_text: str | None,
    *,
    server_url: str,
    api_key: str = "",
) -> str:
    """Update or create Thonny configuration.ini content using ConfigParser(interpolation=None)."""
    normalized_url = validate_server_url(server_url)
    parser = configparser.ConfigParser(interpolation=None)
    if existing_text:
        parser.read_string(existing_text)
    if not parser.has_section("assistant_translate"):
        parser.add_section("assistant_translate")
    parser.set("assistant_translate", "server_url", normalized_url)
    parser.set("assistant_translate", "api_key", api_key)

    buffer = io.StringIO()
    parser.write(buffer)
    return buffer.getvalue()


def _default_download_file(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url) as response, open(dest, "wb") as out_file:
        while True:
            chunk = response.read(65536)
            if not chunk:
                break
            out_file.write(chunk)


def resolve_base_zip(
    *,
    base_zip: str | Path | None = None,
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
    download_url: str = DEFAULT_BASE_ZIP_URL,
    download_fn: Callable[[str, Path], None] | None = None,
) -> Path:
    """Return a local base ZIP path, downloading and caching it when needed."""
    if base_zip is not None:
        local_path = Path(base_zip)
        if not local_path.is_file():
            raise ValueError(f"Base ZIP file not found: {local_path}")
        return local_path

    cache_path = Path(cache_dir)
    cached_zip = cache_path / DEFAULT_BASE_ZIP_FILENAME
    if cached_zip.is_file():
        return cached_zip

    cache_path.mkdir(parents=True, exist_ok=True)
    downloader = download_fn or _default_download_file
    fd, tmp_name = tempfile.mkstemp(prefix=".base-", suffix=".zip.tmp", dir=cache_path)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        downloader(download_url, tmp_path)
        os.replace(tmp_path, cached_zip)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
    return cached_zip


def build_plugin_wheel(project_dir: Path, wheel_dir: Path) -> Path:
    """Build a pure-Python wheel for the plugin using pip wheel without network access."""
    wheel_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "wheel",
        "--no-deps",
        "--no-build-isolation",
        "--wheel-dir",
        str(wheel_dir),
        str(project_dir),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Failed to build plugin wheel (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    wheels = sorted(wheel_dir.glob("*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"Expected exactly 1 wheel in {wheel_dir}, found {len(wheels)}")
    return wheels[0]


def _detect_root_prefix(names: Sequence[str]) -> str:
    prefixes: set[str] = set()
    for name in names:
        normalized = name.replace("\\", "/")
        idx = normalized.find(_SITE_PACKAGES_MARKER)
        if idx != -1:
            prefixes.add(normalized[:idx])
    if not prefixes:
        raise ValueError(
            f"Invalid base ZIP: '{_SITE_PACKAGES_MARKER}' directory was not found."
        )
    if len(prefixes) > 1:
        raise ValueError(f"Ambiguous root prefixes in base ZIP: {sorted(prefixes)}")
    return next(iter(prefixes))


def _default_output_path(api_key: str) -> Path:
    suffix = "-with-key" if api_key else ""
    filename = (
        f"thonny-{DEFAULT_THONNY_VERSION}-windows-portable-x64-"
        f"assistant-translate-{DEFAULT_PLUGIN_VERSION}{suffix}.zip"
    )
    return DEFAULT_OUTPUT_DIR / filename


def build_portable_zip(
    *,
    base_zip: str | Path | None = None,
    output: str | Path | None = None,
    server_url: str = DEFAULT_SERVER_URL,
    api_key: str = "",
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
    project_dir: Path | None = None,
    download_fn: Callable[[str, Path], None] | None = None,
    wheel_builder_fn: Callable[[Path, Path], Path] | None = None,
) -> Path:
    """Repackage the portable Thonny Windows ZIP with the plugin and configuration.ini."""
    normalized_url = validate_server_url(server_url)
    resolved_project_dir = (
        Path(project_dir) if project_dir is not None else Path(__file__).resolve().parent.parent
    )
    resolved_base_zip = resolve_base_zip(
        base_zip=base_zip,
        cache_dir=cache_dir,
        download_fn=download_fn,
    )

    try:
        with zipfile.ZipFile(resolved_base_zip, "r") as src_zf:
            src_names = src_zf.namelist()
            root_prefix = _detect_root_prefix(src_names)
            config_zip_path = f"{root_prefix}{_CONFIG_REL_PATH}"
            existing_ini: str | None = None
            if config_zip_path in src_names:
                existing_ini = src_zf.read(config_zip_path).decode("utf-8")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Corrupted base ZIP file: {resolved_base_zip}") from exc

    ini_content = write_thonny_configuration_ini(
        existing_ini,
        server_url=normalized_url,
        api_key=api_key,
    )

    output_path = Path(output) if output is not None else _default_output_path(api_key)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    builder = wheel_builder_fn or build_plugin_wheel

    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        wheel_path = builder(resolved_project_dir, tmp_dir / "wheels")

        wheel_entries: dict[str, bytes] = {}
        with zipfile.ZipFile(wheel_path, "r") as whl_zf:
            for info in whl_zf.infolist():
                if info.is_dir():
                    continue
                target_name = f"{root_prefix}{_SITE_PACKAGES_MARKER}{info.filename}"
                wheel_entries[target_name] = whl_zf.read(info.filename)

        fd, tmp_out_name = tempfile.mkstemp(
            prefix=".portable-", suffix=".zip.tmp", dir=output_path.parent
        )
        os.close(fd)
        tmp_out_path = Path(tmp_out_name)
        try:
            with (
                zipfile.ZipFile(resolved_base_zip, "r") as src_zf,
                zipfile.ZipFile(tmp_out_path, "w", compression=zipfile.ZIP_DEFLATED) as dst_zf,
            ):
                skip_names = set(wheel_entries) | {config_zip_path}
                for info in src_zf.infolist():
                    if info.filename in skip_names:
                        continue
                    dst_zf.writestr(info, src_zf.read(info.filename))
                for target_name, data in wheel_entries.items():
                    dst_zf.writestr(target_name, data)
                dst_zf.writestr(config_zip_path, ini_content.encode("utf-8"))
            os.replace(tmp_out_path, output_path)
        finally:
            if tmp_out_path.exists():
                tmp_out_path.unlink()

    return output_path


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a portable Windows Thonny ZIP with thonny-assistant-translate."
    )
    parser.add_argument("--base-zip", default=None, help="Path to local base Thonny ZIP.")
    parser.add_argument("--output", default=None, help="Output ZIP file path.")
    parser.add_argument(
        "--server-url",
        default=DEFAULT_SERVER_URL,
        help=f"Backend server URL (default: {DEFAULT_SERVER_URL}).",
    )
    parser.add_argument(
        "--api-key",
        default="",
        help="Optional API key to embed for local classroom distribution.",
    )
    parser.add_argument(
        "--cache-dir",
        default=str(DEFAULT_CACHE_DIR),
        help=f"Directory for cached base ZIP (default: {DEFAULT_CACHE_DIR}).",
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    download_fn: Callable[[str, Path], None] | None = None,
    wheel_builder_fn: Callable[[Path, Path], Path] | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entry point for building the portable Windows Thonny ZIP."""
    err_stream = stderr if stderr is not None else sys.stderr
    args = _parse_args(argv)
    if args.api_key:
        print(_API_KEY_WARNING, file=err_stream)

    try:
        build_portable_zip(
            base_zip=args.base_zip,
            output=args.output,
            server_url=args.server_url,
            api_key=args.api_key,
            cache_dir=args.cache_dir,
            download_fn=download_fn,
            wheel_builder_fn=wheel_builder_fn,
        )
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError) as exc:
        print(f"Error: {exc}", file=err_stream)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
