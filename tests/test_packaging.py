import importlib
import inspect
from pathlib import Path
import sys
import tomllib

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_pyproject_metadata_matches_spec() -> None:
    pyproject_path = REPO_ROOT / "pyproject.toml"
    assert pyproject_path.is_file() is True

    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))

    assert data["project"]["name"] == "thonny-assistant-translate"
    assert data["project"]["requires-python"] == ">=3.10"
    assert data["project"]["dependencies"] == []
    assert data["project"]["optional-dependencies"]["dev"] == ["pytest>=8"]
    assert data["tool"]["setuptools"]["packages"]["find"]["namespaces"] is True
    assert data["tool"]["setuptools"]["packages"]["find"]["include"] == [
        "thonnycontrib*"
    ]


def test_pep420_namespace_has_no_init_py() -> None:
    namespace_dir = REPO_ROOT / "thonnycontrib"
    assert namespace_dir.is_dir() is True
    assert (namespace_dir / "__init__.py").exists() is False

    namespace_pkg = importlib.import_module("thonnycontrib")
    assert namespace_pkg.__file__ is None
    resolved_paths = [str(Path(path).resolve()) for path in namespace_pkg.__path__]
    assert str(namespace_dir.resolve()) in resolved_paths


def test_plugin_import_exposes_load_plugin_headless_without_tkinter() -> None:
    module = importlib.import_module("thonnycontrib.assistant_translate")

    assert module.__name__ == "thonnycontrib.assistant_translate"
    assert hasattr(module, "load_plugin") is True
    assert callable(module.load_plugin) is True

    signature = inspect.signature(module.load_plugin)
    required_params = [
        param
        for param in signature.parameters.values()
        if param.default is inspect.Parameter.empty
        and param.kind
        not in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        )
    ]
    assert required_params == []
    assert "tkinter" not in sys.modules
