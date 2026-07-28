"""Tests for template manifest margin support."""

import pytest
from pydantic import ValidationError

from docbuilder.templates.manifest import Margins, TemplateManifest


def test_margins_default_to_0_75_inches() -> None:
    margins = Margins()
    assert margins.top == 0.75
    assert margins.bottom == 0.75
    assert margins.left == 0.75
    assert margins.right == 0.75


def test_margins_content_box() -> None:
    margins = Margins(top=1.0, bottom=1.5, left=0.5, right=0.5)
    x, y, w, h = margins.content_box(8.5, 11.0)
    assert x == 0.5
    assert y == 1.0
    assert w == 7.5
    assert h == 8.5


def test_margins_reject_negative_values() -> None:
    with pytest.raises(ValidationError):
        Margins(top=-0.1)


def test_margins_coerce_numeric_strings() -> None:
    margins = Margins.model_validate(
        {"top": "1.25", "bottom": "0.75", "left": "1", "right": "0"}
    )
    assert margins.top == 1.25
    assert margins.bottom == 0.75
    assert margins.left == 1.0
    assert margins.right == 0.0


def test_margins_reject_non_numeric_strings() -> None:
    with pytest.raises(ValidationError):
        Margins.model_validate({"top": "not-a-number"})


def test_template_manifest_parses_margins() -> None:
    manifest = TemplateManifest.model_validate(
        {
            "name": "test",
            "description": "Test template",
            "fields": ["title", "body"],
            "margins": {"top": 1.0, "bottom": 1.0, "left": 1.0, "right": 1.0},
        }
    )
    assert manifest.margins.top == 1.0
    assert manifest.margins.right == 1.0


def test_template_manifest_margins_optional() -> None:
    manifest = TemplateManifest.model_validate(
        {"name": "test", "fields": ["title"]}
    )
    assert manifest.margins.left == 0.75
