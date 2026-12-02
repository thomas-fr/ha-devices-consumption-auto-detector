"""Watt Detective core: Home Assistant-independent NILM algorithms.

This package must never import ``homeassistant``; it only depends on numpy.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("watt-detective-core")
except PackageNotFoundError:  # pragma: no cover - only when running from a raw checkout
    __version__ = "0.0.0"

__all__ = ["__version__"]
