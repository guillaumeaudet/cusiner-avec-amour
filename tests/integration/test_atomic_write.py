"""Integration test: atomic build failure leaves prior output untouched."""

from pathlib import Path

from docbuilder.output.writer import atomic_build


def test_atomic_write_failure_preserves_target(tmp_path: Path) -> None:
    target = tmp_path / "old"
    target.mkdir()
    sentinel = target / "marker.txt"
    sentinel.write_text("previous good build", encoding="utf-8")

    def failing_populate(staging: Path) -> None:
        raise RuntimeError("boom")

    try:
        atomic_build(target, failing_populate)
    except RuntimeError:
        pass
    else:
        assert False, "expected RuntimeError"

    assert sentinel.exists()
    assert sentinel.read_text(encoding="utf-8") == "previous good build"
    # Staging dir should be removed.
    staging = target.parent / (target.name + ".staging")
    assert not staging.exists()
