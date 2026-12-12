"""The files Home Assistant and HACS read agree with the code.

hassfest and the HACS action check their schemas in CI; these tests check
what they do not: that the manifest, hacs.json, the translations, the brand
images and the pinned versions are consistent with each other.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image

from custom_components.ooni_connect import const
from custom_components.ooni_connect.binary_sensor import BINARY_SENSORS
from custom_components.ooni_connect.ooni_connect_bluetooth.const import (
    MainService,
    ManufacturerData,
)
from custom_components.ooni_connect.sensor import SENSOR_TYPES

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / const.DOMAIN
TRANSLATIONS = COMPONENT / "translations"
PLACEHOLDER = re.compile(r"\{(\w+)\}")
#: Keys of hacs.json (HACS_MANIFEST_JSON_SCHEMA of HACS, extra keys refused).
HACS_KEYS = {
    "content_in_root",
    "country",
    "filename",
    "hacs",
    "hide_default_branch",
    "homeassistant",
    "persistent_directory",
    "render_readme",
    "zip_release",
    "name",
}


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _leaves(node: dict[str, Any], path: str = "") -> dict[str, str]:
    leaves = {}
    for key, value in node.items():
        here = f"{path}.{key}" if path else key
        if isinstance(value, dict):
            leaves.update(_leaves(value, here))
        else:
            leaves[here] = value
    return leaves


EN = _json(TRANSLATIONS / "en.json")


def test_manifest() -> None:
    manifest = _json(COMPONENT / "manifest.json")

    # hassfest: domain and name first, then the other keys sorted.
    keys = list(manifest)
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])
    assert manifest["domain"] == const.DOMAIN
    assert manifest["name"] == "Ooni Connect"
    # The release workflow writes the version: the repository keeps 0.0.0.
    assert manifest["version"] == "0.0.0"
    # bleak and bleak-retry-connector come with Home Assistant's bluetooth.
    assert manifest["requirements"] == []
    assert manifest["issue_tracker"].startswith("https://github.com/")
    # The hub of a Koda 2 Max advertises its name only (no service UUID,
    # manufacturer 0xFFFF); others may advertise the id or the service.
    assert manifest["bluetooth"] == [
        {"local_name": "Ooni_DT_Hub"},
        {"local_name": "Ooni_DT_*"},
        {"manufacturer_id": const.MANUFACTURER_ID},
        {"service_uuid": const.SERVICE_UUID},
    ]
    assert ManufacturerData.company == const.MANUFACTURER_ID
    assert MainService.uuid == const.SERVICE_UUID
    assert manifest["iot_class"] == "local_push"


def test_hacs_json() -> None:
    hacs = _json(ROOT / "hacs.json")

    assert set(hacs) <= HACS_KEYS
    assert hacs["name"] == _json(COMPONENT / "manifest.json")["name"]
    assert hacs["zip_release"] is True
    assert hacs["filename"].endswith(".zip")


def test_minimum_home_assistant_is_tested() -> None:
    minimum = _json(ROOT / "hacs.json")["homeassistant"]
    pinned = re.search(
        r"homeassistant==(\d+\.\d+)\.\d+",
        (ROOT / "requirements-test-min.txt").read_text(encoding="utf-8"),
    )

    assert pinned is not None
    assert minimum == f"{pinned[1]}.0"


def test_entities_are_translated() -> None:
    used = {("sensor", d.key, d.translation_key) for d in SENSOR_TYPES} | {
        ("binary_sensor", d.key, d.translation_key) for d in BINARY_SENSORS
    }
    translated = {
        (platform, key, key) for platform, keys in EN["entity"].items() for key in keys
    }

    # Keys and translation keys are the same, and never change (unique ids).
    assert used == translated
    assert {key for _, key, _ in used} == {
        "battery",
        "ambient_a",
        "ambient_b",
        "probe_p1",
        "probe_p2",
        "status_connected",
        "probe_p1_connected",
        "probe_p2_connected",
        "eco_mode",
    }


def test_no_strings_json() -> None:
    # Home Assistant reads translations/*.json for custom integrations.
    assert not (COMPONENT / "strings.json").exists()


@pytest.mark.parametrize(
    "path",
    sorted(p for p in TRANSLATIONS.glob("*.json") if p.name != "en.json"),
    ids=lambda p: p.name,
)
def test_translations_match_english(path: Path) -> None:
    english = _leaves(EN)
    other = _leaves(_json(path))

    assert set(other) == set(english)
    for key, text in english.items():
        assert set(PLACEHOLDER.findall(other[key])) == set(PLACEHOLDER.findall(text)), (
            key
        )


def test_languages() -> None:
    assert {p.stem for p in TRANSLATIONS.glob("*.json")} == {"de", "en", "it"}


@pytest.mark.parametrize(("name", "size"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_brand_images(name: str, size: int) -> None:
    with Image.open(COMPONENT / "brand" / name) as image:
        assert image.format == "PNG"
        assert image.size == (size, size)
        assert image.mode == "RGBA"
        # Transparent around the rounded panel.
        assert image.getpixel((0, 0))[3] == 0


def test_ruff_is_pinned_once() -> None:
    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text("utf-8"))
    rev = next(
        repo["rev"]
        for repo in hooks["repos"]
        if repo["repo"] == "https://github.com/astral-sh/ruff-pre-commit"
    )
    pinned = re.search(
        r"^ruff==(\S+)$",
        (ROOT / "requirements-lint.txt").read_text(encoding="utf-8"),
        re.MULTILINE,
    )

    assert pinned is not None
    assert rev == f"v{pinned[1]}"
