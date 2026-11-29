"""Tests for the Windows portable Thonny ZIP build script and repository artifacts."""

from __future__ import annotations

import configparser
import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

from thonnycontrib.assistant_translate.config import DEFAULT_OPTIONS, OPTION_SERVER_URL

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "build_windows_portable.py"


def _load_script_module():
    if not SCRIPT_PATH.exists():
        pytest.fail(f"Expected build script at {SCRIPT_PATH}")
    spec = importlib.util.spec_from_file_location("build_windows_portable", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _create_synthetic_base_zip(
    zip_path: Path,
    *,
    prefix: str = "",
    existing_ini: str | None = None,
    include_site_packages: bool = True,
) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{prefix}portable_thonny.ini", "[general]\n")
        if include_site_packages:
            zf.writestr(f"{prefix}Lib/site-packages/existing.txt", "keep-me\n")
        if existing_ini is not None:
            zf.writestr(f"{prefix}user_data/configuration.ini", existing_ini)
    return zip_path


def test_public_portable_zip_from_flat_base_zip(tmp_path: Path) -> None:
    mod = _load_script_module()
    base_zip = _create_synthetic_base_zip(tmp_path / "base.zip")
    out_zip = tmp_path / "out" / "portable.zip"

    exit_code = mod.main(["--base-zip", str(base_zip), "--output", str(out_zip)])
    assert exit_code == 0
    assert out_zip.exists()

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())
        assert "portable_thonny.ini" in names
        assert zf.read("Lib/site-packages/existing.txt").decode("utf-8") == "keep-me\n"
        assert "Lib/site-packages/thonnycontrib/assistant_translate/__init__.py" in names
        assert "Lib/site-packages/thonnycontrib/assistant_translate/config.py" in names
        assert "Lib/site-packages/thonny_assistant_translate-0.1.0.dist-info/METADATA" in names
        assert "user_data/configuration.ini" in names

        raw_ini = zf.read("user_data/configuration.ini").decode("utf-8")
        assert "'https://tr-thonny.bala.pp.ua'" not in raw_ini
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(raw_ini)
        assert parser.get("assistant_translate", "server_url") == "https://tr-thonny.bala.pp.ua"
        assert parser.get("assistant_translate", "api_key") == ""


def test_nested_root_prefix_in_base_zip(tmp_path: Path) -> None:
    mod = _load_script_module()
    base_zip = _create_synthetic_base_zip(tmp_path / "nested.zip", prefix="thonny-5.0.1/")
    out_zip = tmp_path / "nested-out.zip"

    result = mod.build_portable_zip(base_zip=base_zip, output=out_zip)
    assert result == out_zip

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())
        assert "thonny-5.0.1/portable_thonny.ini" in names
        assert "thonny-5.0.1/Lib/site-packages/thonnycontrib/assistant_translate/config.py" in names
        assert "thonny-5.0.1/Lib/site-packages/thonny_assistant_translate-0.1.0.dist-info/METADATA" in names
        assert "thonny-5.0.1/user_data/configuration.ini" in names


def test_default_output_names_and_classroom_api_key_with_percent_and_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_script_module()
    monkeypatch.chdir(tmp_path)
    base_zip = _create_synthetic_base_zip(tmp_path / "base.zip")

    public_stderr = io.StringIO()
    assert mod.main(["--base-zip", str(base_zip)], stderr=public_stderr) == 0
    expected_public = (
        tmp_path
        / "dist"
        / "thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0.zip"
    )
    assert expected_public.exists()
    assert public_stderr.getvalue() == ""

    class_stderr = io.StringIO()
    exit_code = mod.main(
        ["--base-zip", str(base_zip), "--api-key", "secret%class-key"],
        stderr=class_stderr,
    )
    assert exit_code == 0
    expected_class = (
        tmp_path
        / "dist"
        / "thonny-5.0.1-windows-portable-x64-assistant-translate-0.1.0-with-key.zip"
    )
    assert expected_class.exists()

    warning_text = class_stderr.getvalue()
    assert "WARNING" in warning_text.upper()
    assert "publish" in warning_text.lower()

    with zipfile.ZipFile(expected_class, "r") as zf:
        raw_ini = zf.read("user_data/configuration.ini").decode("utf-8")
        assert "'secret%class-key'" not in raw_ini
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(raw_ini)
        assert parser.get("assistant_translate", "api_key") == "secret%class-key"


def test_server_url_override_and_invalid_url_rejection(tmp_path: Path) -> None:
    mod = _load_script_module()
    base_zip = _create_synthetic_base_zip(tmp_path / "base.zip")
    valid_out = tmp_path / "valid.zip"

    assert (
        mod.main(
            [
                "--base-zip",
                str(base_zip),
                "--output",
                str(valid_out),
                "--server-url",
                "https://custom.example.org/",
            ]
        )
        == 0
    )
    with zipfile.ZipFile(valid_out, "r") as zf:
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(zf.read("user_data/configuration.ini").decode("utf-8"))
        assert parser.get("assistant_translate", "server_url") == "https://custom.example.org"

    for bad_url in ("ftp://bad", ""):
        bad_out = tmp_path / f"bad-{hash(bad_url)}.zip"
        with pytest.raises(ValueError):
            mod.build_portable_zip(base_zip=base_zip, output=bad_out, server_url=bad_url)
        assert not bad_out.exists()

        err_buf = io.StringIO()
        code = mod.main(
            ["--base-zip", str(base_zip), "--output", str(bad_out), "--server-url", bad_url],
            stderr=err_buf,
        )
        assert code != 0
        assert not bad_out.exists()


def test_cached_base_zip_download(tmp_path: Path) -> None:
    mod = _load_script_module()
    cache_dir = tmp_path / "cache"
    calls: list[str] = []

    def fake_download(url: str, dest: Path) -> None:
        calls.append(url)
        _create_synthetic_base_zip(dest)

    out1 = tmp_path / "out1.zip"
    out2 = tmp_path / "out2.zip"

    mod.build_portable_zip(output=out1, cache_dir=cache_dir, download_fn=fake_download)
    mod.build_portable_zip(output=out2, cache_dir=cache_dir, download_fn=fake_download)

    assert calls == [
        "https://github.com/thonny/thonny/releases/download/v5.0.1/thonny-5.0.1-windows-portable-x64.zip"
    ]
    assert out1.exists()
    assert out2.exists()


def test_preserves_existing_configuration_ini_sections(tmp_path: Path) -> None:
    mod = _load_script_module()
    existing_ini = "[general]\nlanguage = uk_UA\n"
    base_zip = _create_synthetic_base_zip(tmp_path / "base.zip", existing_ini=existing_ini)
    out_zip = tmp_path / "out.zip"

    rendered = mod.write_thonny_configuration_ini(
        existing_ini,
        server_url="https://tr-thonny.bala.pp.ua",
        api_key="k%1",
    )
    assert "'https://tr-thonny.bala.pp.ua'" not in rendered
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(rendered)
    assert parser.get("general", "language") == "uk_UA"
    assert parser.get("assistant_translate", "server_url") == "https://tr-thonny.bala.pp.ua"
    assert parser.get("assistant_translate", "api_key") == "k%1"

    mod.build_portable_zip(base_zip=base_zip, output=out_zip)
    with zipfile.ZipFile(out_zip, "r") as zf:
        zparser = configparser.ConfigParser(interpolation=None)
        zparser.read_string(zf.read("user_data/configuration.ini").decode("utf-8"))
        assert zparser.get("general", "language") == "uk_UA"
        assert zparser.get("assistant_translate", "server_url") == "https://tr-thonny.bala.pp.ua"


def test_corrupted_or_incomplete_base_zip_fails_atomically(tmp_path: Path) -> None:
    mod = _load_script_module()

    corrupt_zip = tmp_path / "corrupt.zip"
    corrupt_zip.write_text("not a zip", encoding="utf-8")
    out_corrupt = tmp_path / "out_corrupt.zip"

    with pytest.raises(ValueError):
        mod.build_portable_zip(base_zip=corrupt_zip, output=out_corrupt)
    assert not out_corrupt.exists()

    incomplete_zip = _create_synthetic_base_zip(
        tmp_path / "incomplete.zip", include_site_packages=False
    )
    out_incomplete = tmp_path / "out_incomplete.zip"
    err_buf = io.StringIO()
    code = mod.main(
        ["--base-zip", str(incomplete_zip), "--output", str(out_incomplete)],
        stderr=err_buf,
    )
    assert code != 0
    assert not out_incomplete.exists()


def test_gitignore_and_p02_default_server_url_invariant() -> None:
    gitignore_lines = {
        line.strip()
        for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert {"dist/", "build/", "*.zip", "*.whl"} <= gitignore_lines
    assert DEFAULT_OPTIONS[OPTION_SERVER_URL] == ""


def test_bilingual_readme_structure_and_instructions() -> None:
    readme_path = REPO_ROOT / "README.md"
    assert readme_path.is_file()
    content = readme_path.read_text(encoding="utf-8")

    assert "[English](#english)" in content
    assert "[Українська](#українська)" in content
    assert "## English" in content
    assert "## Українська" in content

    en_part, uk_part = content.split("## Українська", maxsplit=1)
    for section in (en_part, uk_part):
        assert "thonny-5.0.1-windows-portable-x64" in section
        assert "Manage plug-ins" in section
        assert "pip" in section
        assert "Server URL" in section
        assert "https://tr-thonny.bala.pp.ua" in section
        assert "API Key" in section
        assert "scripts/build_windows_portable.py" in section
        assert "--api-key" in section
        assert "-with-key.zip" in section
