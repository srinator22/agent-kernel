"""Loads every module that defines operations, so that core.OPS is complete."""

import importlib

MODULES = ["inventor_api", "geom", "extract", "ops", "checks", "picking", "pictures", "exporting", "building"]


def load(reload: bool = False) -> list[str]:
    """Import the modules in order; with reload, read them from disk again."""
    for n in MODULES:
        m = importlib.import_module(f".{n}", __package__)
        if reload:
            importlib.reload(m)
    return MODULES
