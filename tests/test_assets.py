"""Consistency checks for icons, translations and brand images."""

import json
from pathlib import Path

from PIL import Image
import yaml

from custom_components.syno_extended.api import (
    DOCKER_CONTAINER_STATES,
    DOCKER_PROJECT_STATES,
    VMM_AUTORUN,
    VMM_ERRORS,
    VMM_GUEST_STATES,
    VMM_HOST_STATES,
    VMM_STORAGE_STATES,
)
from custom_components.syno_extended.binary_sensor import (
    DISK_BINARY_SENSORS,
    TEMPERATURE_WARNING,
    VOLUME_BINARY_SENSORS,
)
from custom_components.syno_extended.button import (
    CONTAINER_RESTART,
    DOWNLOAD_BUTTONS,
    VM_FORCE_POWER_OFF,
)
from custom_components.syno_extended.const import API_GROUPS
from custom_components.syno_extended.select import VM_AUTOSTART
from custom_components.syno_extended.sensor import (
    CONTAINER_SENSORS,
    DISK_SENSORS,
    DOWNLOAD_SENSORS,
    INTERFACE_SENSORS,
    LAST_BOOT,
    PROJECT_SENSORS,
    SYSTEM_SENSORS,
    UTILIZATION_SENSORS,
    VM_SENSORS,
    VMM_HOST_SENSORS,
    VMM_STORAGE_SENSORS,
    VOLUME_SENSORS,
)
from custom_components.syno_extended.services import (
    ADD_DOWNLOAD_SCHEMA,
    SERVICE_ADD_DOWNLOAD,
)
from custom_components.syno_extended.switch import (
    CONTAINER_ON_STATES,
    CONTAINER_RUNNING,
    DOWNLOAD_SCHEDULE,
    PROJECT_RUNNING,
    VM_POWER,
)
from custom_components.syno_extended.update import DSM_UPDATE

ALL_SENSORS = (
    *SYSTEM_SENSORS,
    *VM_SENSORS,
    *VMM_HOST_SENSORS,
    *VMM_STORAGE_SENSORS,
    *DOWNLOAD_SENSORS,
    *CONTAINER_SENSORS,
    *PROJECT_SENSORS,
    LAST_BOOT,
    *UTILIZATION_SENSORS,
    *INTERFACE_SENSORS,
    *VOLUME_SENSORS,
    *DISK_SENSORS,
)

COMPONENT = Path(__file__).parents[1] / "custom_components" / "syno_extended"
LANGUAGES = ("strings.json", "translations/de.json", "translations/en.json")


def test_every_sensor_has_an_icon_and_a_name() -> None:
    """Each sensor translation key has an icon and a translated name.

    Sensors without translation key take name and icon from their device class.
    """
    icons = json.loads((COMPONENT / "icons.json").read_text())["entity"]["sensor"]
    keys = {
        description.translation_key
        for description in ALL_SENSORS
        if description.translation_key
    }
    assert {d.key for d in ALL_SENSORS if not d.translation_key} == {"temperature"}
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


def test_vmm_translations() -> None:
    """States, names with placeholders and error messages are translated."""
    icons = json.loads((COMPONENT / "icons.json").read_text())["entity"]
    assert icons["switch"][VM_POWER.translation_key]["default"].startswith("mdi:")
    assert icons["button"][VM_FORCE_POWER_OFF.translation_key]["default"]
    assert icons["select"][VM_AUTOSTART.translation_key]["default"]
    for language in LANGUAGES:
        strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        entity = strings["entity"]
        assert entity["switch"][VM_POWER.translation_key]["name"]
        assert entity["button"][VM_FORCE_POWER_OFF.translation_key]["name"]
        select = entity["select"][VM_AUTOSTART.translation_key]
        assert select["name"]
        assert set(select["state"]) == set(VMM_AUTORUN.values())
        for key, states in (
            ("vm_status", VMM_GUEST_STATES),
            ("vmm_host_status", VMM_HOST_STATES),
            ("vmm_storage_status", VMM_STORAGE_STATES),
        ):
            assert set(entity["sensor"][key]["state"]) == set(states)
        # Hosts and storages are entities of the NAS: the name tells which one.
        for description in (*VMM_HOST_SENSORS, *VMM_STORAGE_SENSORS):
            assert "{name}" in entity["sensor"][description.translation_key]["name"]
        reasons = {*VMM_ERRORS.values(), "unknown", "request_failed"}
        messages = {
            key: message["message"]
            for key, message in strings["exceptions"].items()
            if key.startswith("vmm_")
        }
        assert set(messages) == {f"vmm_{reason}" for reason in reasons}
        for message in messages.values():
            assert "{name}" in message


def test_download_station_translations() -> None:
    """Switch, buttons and error messages of Download Station are translated."""
    icons = json.loads((COMPONENT / "icons.json").read_text())["entity"]
    descriptions = (("switch", DOWNLOAD_SCHEDULE),) + tuple(
        ("button", description) for description in DOWNLOAD_BUTTONS
    )
    for platform, description in descriptions:
        assert icons[platform][description.translation_key]["default"].startswith(
            "mdi:"
        )
    for language in LANGUAGES:
        strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        for platform, description in descriptions:
            name = strings["entity"][platform][description.translation_key]["name"]
            # Entities of the NAS: the name tells that it is Download Station.
            assert name.startswith("Download Station ")
        for description in DOWNLOAD_SENSORS:
            name = strings["entity"]["sensor"][description.translation_key]["name"]
            assert name.startswith("Download Station ")
        exceptions = strings["exceptions"]
        assert "{count}" in exceptions["download_tasks_refused"]["message"]
        assert "{codes}" in exceptions["download_tasks_refused"]["message"]
        assert exceptions["download_request_failed"]["message"]
        assert "{code}" in exceptions["download_create_failed"]["message"]
        assert exceptions["download_entry_not_found"]["message"]
        assert exceptions["download_entry_ambiguous"]["message"]


def test_actions_are_described() -> None:
    """Every action has fields in services.yaml, an icon and translations."""
    fields = {SERVICE_ADD_DOWNLOAD: {str(key) for key in ADD_DOWNLOAD_SCHEMA.schema}}
    described = yaml.safe_load((COMPONENT / "services.yaml").read_text())
    icons = json.loads((COMPONENT / "icons.json").read_text())["services"]
    assert set(described) == set(icons) == set(fields)
    for service, names in fields.items():
        assert set(described[service]["fields"]) == names
        assert icons[service]["service"].startswith("mdi:")
        for language in LANGUAGES:
            strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
            texts = strings["services"][service]
            assert texts["name"] and texts["description"]
            assert set(texts["fields"]) == names
            for field in texts["fields"].values():
                assert field["name"] and field["description"]


def test_container_manager_translations() -> None:
    """States, switch, button and error messages of containers are translated."""
    icons = json.loads((COMPONENT / "icons.json").read_text())["entity"]
    assert icons["switch"][CONTAINER_RUNNING.translation_key]["default"]
    assert icons["switch"][PROJECT_RUNNING.translation_key]["default"]
    assert set(DOCKER_CONTAINER_STATES) >= CONTAINER_ON_STATES
    for language in LANGUAGES:
        strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        entity = strings["entity"]
        assert entity["switch"][CONTAINER_RUNNING.translation_key]["name"]
        assert entity["button"][CONTAINER_RESTART.translation_key]["name"]
        assert entity["switch"][PROJECT_RUNNING.translation_key]["name"]
        assert set(entity["sensor"]["project_status"]["state"]) == set(
            DOCKER_PROJECT_STATES
        )
        assert set(entity["sensor"]["container_status"]["state"]) == set(
            DOCKER_CONTAINER_STATES
        )
        messages = {
            key: message["message"]
            for key, message in strings["exceptions"].items()
            if key.startswith(("container_", "project_"))
        }
        assert set(messages) == {
            "container_start_failed",
            "container_refused",
            "container_request_failed",
            "project_refused",
            "project_request_failed",
        }
        for message in messages.values():
            assert "{name}" in message


def test_dsm_group_translations() -> None:
    """Volumes and drives are named in the entity name; the update has a name."""
    for language in LANGUAGES:
        strings = json.loads((COMPONENT / language).read_text(encoding="utf-8"))
        entity = strings["entity"]
        for description in VOLUME_SENSORS:
            name = entity["sensor"][description.translation_key]["name"]
            assert name.startswith("Volume {name} ")
        for description in DISK_SENSORS:
            name = entity["sensor"][description.translation_key]["name"]
            assert name.startswith("{name} ")
        assert entity["update"][DSM_UPDATE.translation_key]["name"]
        for description in INTERFACE_SENSORS:
            name = entity["sensor"][description.translation_key]["name"]
            assert name.startswith(("Network {name} ", "Netzwerk {name} "))
        binary = entity["binary_sensor"]
        assert binary[TEMPERATURE_WARNING.translation_key]["name"]
        for description in DISK_BINARY_SENSORS:
            assert binary[description.translation_key]["name"].startswith("{name} ")
        for description in VOLUME_BINARY_SENSORS:
            name = binary[description.translation_key]["name"]
            assert name.startswith("Volume {name} ")
        assert set(binary) == {
            TEMPERATURE_WARNING.translation_key,
            *(description.translation_key for description in DISK_BINARY_SENSORS),
            *(description.translation_key for description in VOLUME_BINARY_SENSORS),
        }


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
