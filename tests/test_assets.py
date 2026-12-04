"""Consistency checks for icons, translations and brand images."""

import json
from pathlib import Path

from PIL import Image

from custom_components.syno_extended.const import API_GROUPS
from custom_components.syno_extended.sensor import SYSTEM_SENSORS

COMPONENT = Path(__file__).parents[1] / "custom_components" / "syno_extended"
LANGUAGES = ("strings.json", "translations/de.json", "translations/en.json")


def test_every_sensor_has_an_icon_and_a_name() -> None:
    """Each sensor translation key has an icon and a translated name.

    Sensors without translation key take name and icon from their device class.
    """
    icons = json.loads((COMPONENT / "icons.json").read_text())["entity"]["sensor"]
    keys = {
        description.translation_key
        for description in SYSTEM_SENSORS
        if description.translation_key
    }
    assert {d.key for d in SYSTEM_SENSORS if not d.translation_key} == {"temperature"}
    assert keys == set(icons)
    for key in keys:
        assert icons[key]["default"].startswith("mdi:")
    for language in LANGUAGES:
        strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        assert set(strings["entity"]["sensor"]) == keys
        for key in keys:
            assert strings["entity"]["sensor"][key]["name"]


def test_translations_have_the_same_keys() -> None:
    """strings.json equals the English translation; German has the same keys."""

    def keys(value: object, prefix: str = "") -> set[str]:
        if not isinstance(value, dict):
            return {prefix}
        return {k for key, item in value.items() for k in keys(item, f"{prefix}.{key}")}

    strings, german, english = (
        json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        for language in LANGUAGES
    )
    assert strings == english
    assert keys(strings) == keys(german)


def test_api_groups_are_translated() -> None:
    """Every API group has a name in the selection dialog."""
    for language in LANGUAGES:
        strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        assert set(strings["selector"]["api_groups"]["options"]) == set(API_GROUPS)


def test_brand_images() -> None:
    """Brand icons follow the Home Assistant brand image requirements."""
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        with Image.open(COMPONENT / "brand" / name) as image:
            assert image.format == "PNG"
            assert image.size == (size, size)
            assert image.mode == "RGBA"
            # Trimmed: the visible content reaches all edges.
            assert image.getbbox() == (0, 0, size, size)


def test_runtime_requirements_are_installed_for_tests() -> None:
    """requirements_test.txt pins every requirement of the manifest identically."""
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    test_requirements = (
        (COMPONENT.parents[1] / "requirements_test.txt").read_text().splitlines()
    )
    for requirement in manifest["requirements"]:
        assert requirement in test_requirements
