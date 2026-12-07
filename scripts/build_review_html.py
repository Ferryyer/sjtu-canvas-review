"""Expose the standalone HTML compiler through the repository CLI."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_compiler_path = (
    Path(__file__).resolve().parents[1]
    / "skills" / "sjtu-canvas-review-html" / "scripts" / "build_review_html.py"
)
_spec = spec_from_file_location("_sjtu_review_html", _compiler_path)
_compiler = module_from_spec(_spec)
_spec.loader.exec_module(_compiler)

main = _compiler.main
__all__ = [name for name in vars(_compiler) if not name.startswith("_")]


def __getattr__(name):
    return getattr(_compiler, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_compiler)))


if __name__ == "__main__":
    raise SystemExit(main())
