"""Atomic build output writer."""

import shutil
from collections.abc import Callable
from pathlib import Path


def atomic_build(target: Path, populate: Callable[[Path], None]) -> None:
    """Run ``populate(staging)`` and atomically publish to ``target``.

    On success: remove the existing ``target`` (if any) and rename ``staging``.
    On failure: remove ``staging`` and re-raise, leaving ``target`` untouched.
    A ``shutil.move`` fallback handles cross-device rename failures.
    """
    target = Path(target)
    staging = target.parent / (target.name + ".staging")

    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    try:
        populate(staging)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    if target.exists():
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

    try:
        staging.rename(target)
    except OSError:
        # Cross-device fallback (errno 18).
        shutil.move(str(staging), str(target))
