"""Keep the HTML compiler independent of the Canvas client and its environment."""

__all__ = ["CanvasClient", "cli"]


def __getattr__(name):
    if name == "CanvasClient":
        from .client import CanvasClient

        return CanvasClient
    if name == "cli":
        from .main import cli

        return cli
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
