"""Base entities for Syno Extended."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import (
    AddConfigEntryEntitiesCallback,
    EntityPlatform,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .api import (
    DOCKER_ERROR_START_FAILED,
    SynoApiError,
    SynoContainer,
    SynoContainerError,
    SynoDisk,
    SynoDownloadTaskError,
    SynoProject,
    SynoStorage,
    SynoSystemInfo,
    SynoUtilization,
    SynoVmGuest,
    SynoVmHost,
    SynoVmmError,
    SynoVmStorage,
    SynoVolume,
)
from .const import DOMAIN, MANUFACTURER
from .coordinator import (
    SUPPORTS_VIA_DEVICE_ID,
    SynoContainerCoordinator,
    SynoContainerData,
    SynoDownloadCoordinator,
    SynoPollCoordinator,
    SynoSystemCoordinator,
    SynoVmmCoordinator,
    SynoVmmData,
    container_device_identifier,
    project_device_identifier,
    vm_device_identifier,
)

VM_MODEL = "Virtual machine"
CONTAINER_MODEL = "Container"


def nas_device_attributes(info: SynoSystemInfo, name: str) -> dict[str, Any]:
    """Return the attributes of the NAS device; the serial number identifies it.

    As a plain dict, for the device registry and for ``DeviceInfo``: unpacking
    a ``DeviceInfo`` is deprecated since Home Assistant 2026.12.
    """
    return {
        "identifiers": {(DOMAIN, info.serial)},
        "name": name,
        "manufacturer": MANUFACTURER,
        "model": info.model,
        "serial_number": info.serial,
        "sw_version": info.version_string,
    }


def nas_device_info(info: SynoSystemInfo, name: str) -> DeviceInfo:
    """Return the device info of the NAS for its entities."""
    return DeviceInfo(**nas_device_attributes(info, name))


class SynoSystemEntity(CoordinatorEntity[SynoSystemCoordinator]):
    """Entity belonging to the NAS device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SynoSystemCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        info = coordinator.data
        self._attr_unique_id = f"{info.serial}_{description.key}"
        self._attr_device_info = nas_device_info(info, coordinator.config_entry.title)


class SynoChildEntity(Entity):
    """Entity of a device below the NAS: a machine, container or project.

    Home Assistant derives an entity ID from the names of device and entity
    only, so objects of the same name on two NAS would differ by a counter.
    Suggests an ID that starts with the name of the NAS instead, as the IDs
    of the NAS device do. An entity that is already registered keeps its ID.
    """

    # Name of the NAS and of the object, set by the subclass.
    _nas_name: str
    _object_name: str

    def add_to_platform_start(
        self,
        hass: HomeAssistant,
        platform: EntityPlatform,
        parallel_updates: asyncio.Semaphore | None,
    ) -> None:
        """Suggest the entity ID once the name of the entity is known."""
        super().add_to_platform_start(hass, platform, parallel_updates)
        if self.entity_id is None:
            parts = (self._nas_name, self._object_name, self.suggested_object_id)
            object_id = slugify(" ".join(part for part in parts if part))
            self.entity_id = f"{platform.domain}.{object_id}"


def _via_nas(coordinator: SynoVmmCoordinator) -> dict[str, Any]:
    """Return the link of a child device to the NAS device."""
    if SUPPORTS_VIA_DEVICE_ID:
        return {"via_device_id": coordinator.nas_device_id}
    return {"via_device": (DOMAIN, coordinator.serial)}


def vm_device_info(coordinator: SynoVmmCoordinator, guest: SynoVmGuest) -> DeviceInfo:
    """Return the device info of a virtual machine, below the NAS device."""
    return DeviceInfo(
        identifiers={vm_device_identifier(coordinator.serial, guest.id)},
        name=guest.name,
        manufacturer=MANUFACTURER,
        model=VM_MODEL,
        **_via_nas(coordinator),
    )


class SynoVmEntity(SynoChildEntity, CoordinatorEntity[SynoVmmCoordinator]):
    """Entity of a virtual machine; each machine is a device of its own."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SynoVmmCoordinator,
        guest: SynoVmGuest,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._guest_id = guest.id
        self._nas_name = coordinator.config_entry.title
        self._object_name = guest.name
        self._attr_unique_id = f"{coordinator.serial}_vm_{guest.id}_{description.key}"
        self._attr_device_info = vm_device_info(coordinator, guest)

    @property
    def guest(self) -> SynoVmGuest | None:
        """Return the virtual machine, None if it is no longer reported."""
        return self.coordinator.data.guests.get(self._guest_id)

    @property
    def available(self) -> bool:
        """Return whether the last update worked and listed the machine."""
        return (
            super().available
            and "guests" not in self.coordinator.data.failed
            and self.guest is not None
        )

    async def _async_guest_action(self, action: str) -> None:
        """Run an action of the machine and fetch its new state."""
        await self._async_change(
            self.coordinator.client.async_vmm_guest_action(self._guest_id, action)
        )

    async def _async_change(self, request: Awaitable[None]) -> None:
        """Send a change of the machine and fetch its new state."""
        name = guest.name if (guest := self.guest) else self._guest_id
        try:
            await request
        except SynoVmmError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=f"vmm_{err.reason}",
                translation_placeholders={"name": name, "code": str(err.code)},
            ) from err
        except SynoApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="vmm_request_failed",
                translation_placeholders={"name": name},
            ) from err
        await self.coordinator.async_refresh_after_change()


class SynoVmmObjectEntity[T: (SynoVmHost, SynoVmStorage)](
    CoordinatorEntity[SynoVmmCoordinator]
):
    """Entity of a host or storage of Virtual Machine Manager.

    Belongs to the NAS device; the name of the host or storage is part of the
    entity name (placeholder ``name``).
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SynoVmmCoordinator,
        kind: str,
        item: T,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity; ``kind`` is ``hosts`` or ``storages``."""
        super().__init__(coordinator)
        self.entity_description = description
        self._kind = kind
        self._item_id = item.id
        self._attr_unique_id = (
            f"{coordinator.serial}_vmm_{kind}_{item.id}_{description.key}"
        )
        self._attr_translation_placeholders = {"name": item.name}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, coordinator.serial)})

    @property
    def item(self) -> T | None:
        """Return the host or storage, None if it is no longer reported."""
        return getattr(self.coordinator.data, self._kind).get(self._item_id)

    @property
    def available(self) -> bool:
        """Return whether the last update worked and listed the object."""
        return (
            super().available
            and self._kind not in self.coordinator.data.failed
            and self.item is not None
        )


@callback
def async_add_object_entities[
    T: (SynoVmmData, SynoContainerData, SynoStorage, SynoUtilization)
](
    coordinator: (
        SynoVmmCoordinator
        | SynoContainerCoordinator
        | SynoPollCoordinator[SynoStorage]
        | SynoPollCoordinator[SynoUtilization]
    ),
    async_add_entities: AddConfigEntryEntitiesCallback,
    get_ids: Callable[[T], Iterable[str]],
    create: Callable[[str], Iterable[Entity]],
) -> Callable[[], None]:
    """Add entities for objects of an API group as they appear.

    ``create`` returns the entities of one object (machine, host, storage,
    container, volume, drive or network interface).
    Entities of objects that are no longer reported are removed, so the object
    gets new entities if it shows up again. Returns the function that stops
    the tracking; pass it to ``entry.async_on_unload``.
    """
    known: dict[str, list[Entity]] = {}

    @callback
    def _async_update() -> None:
        if coordinator.data is None:
            return  # No successful update yet.
        current = set(get_ids(coordinator.data))
        registry = er.async_get(coordinator.hass)
        for object_id in set(known) - current:
            for entity in known.pop(object_id):
                # Already gone if its device (a virtual machine) was removed.
                if entity.entity_id and registry.async_get(entity.entity_id):
                    registry.async_remove(entity.entity_id)
        new: list[Entity] = []
        for object_id in current - set(known):
            known[object_id] = list(create(object_id))
            new.extend(known[object_id])
        if new:
            async_add_entities(new)

    _async_update()
    return coordinator.async_add_listener(_async_update)


# Name used by the platforms of Virtual Machine Manager.
async_add_vmm_entities = async_add_object_entities


class SynoPollEntity[T](CoordinatorEntity[SynoPollCoordinator[T]]):
    """Entity of a group with a single request; belongs to the NAS device.

    For an object of the group (a volume or drive) ``object_key`` tells kind
    and ID and ``name`` is part of the entity name (placeholder ``name``).
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SynoPollCoordinator[T],
        description: EntityDescription,
        object_key: str | None = None,
        name: str | None = None,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        parts = (coordinator.serial, coordinator.group, object_key, description.key)
        self._attr_unique_id = "_".join(part for part in parts if part)
        if name is not None:
            self._attr_translation_placeholders = {"name": name}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, coordinator.serial)})

    @property
    def available(self) -> bool:
        """Return whether the last update worked."""
        return super().available and self.coordinator.data is not None


class SynoStorageEntity(SynoPollEntity[SynoStorage]):
    """Entity of a volume or drive; belongs to the NAS device."""

    def __init__(
        self,
        coordinator: SynoPollCoordinator[SynoStorage],
        kind: str,
        item: SynoVolume | SynoDisk,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity; ``kind`` is ``volumes`` or ``disks``."""
        super().__init__(coordinator, description, f"{kind}_{item.id}", item.name)
        self._kind = kind
        self._item_id = item.id

    @property
    def item(self) -> Any:
        """Return the volume or drive, None if it is not reported."""
        if (data := self.coordinator.data) is None:
            return None
        return getattr(data, self._kind).get(self._item_id)


class SynoDownloadEntity(CoordinatorEntity[SynoDownloadCoordinator]):
    """Entity of Download Station; belongs to the NAS device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SynoDownloadCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = (
            f"{coordinator.serial}_download_station_{description.key}"
        )
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, coordinator.serial)})

    @property
    def available(self) -> bool:
        """Return whether the last update worked."""
        return super().available and self.coordinator.data is not None

    async def _async_change(self, request: Awaitable[None]) -> None:
        """Send a change to Download Station and fetch its new state."""
        try:
            await request
        except SynoDownloadTaskError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="download_tasks_refused",
                translation_placeholders={
                    "count": str(err.count),
                    "codes": ", ".join(str(code) for code in err.codes),
                },
            ) from err
        except SynoApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="download_request_failed",
            ) from err
        await self.coordinator.async_refresh_after_change()


class SynoContainerEntity(SynoChildEntity, CoordinatorEntity[SynoContainerCoordinator]):
    """Entity of a container; each container is a device of its own."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SynoContainerCoordinator,
        container: SynoContainer,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._name = container.name
        self._nas_name = coordinator.config_entry.title
        self._object_name = container.name
        self._attr_unique_id = (
            f"{coordinator.serial}_container_{container.name}_{description.key}"
        )
        # Below its project if it has one, else below the NAS.
        project_id = coordinator.data.container_projects.get(self._name)
        if SUPPORTS_VIA_DEVICE_ID:
            via: dict[str, Any] = {
                "via_device_id": coordinator.parent_device_id(self._name)
            }
        elif project_id:
            via = {
                "via_device": project_device_identifier(coordinator.serial, project_id)
            }
        else:
            via = coordinator.via_nas()
        self._attr_device_info = DeviceInfo(
            identifiers={container_device_identifier(coordinator.serial, self._name)},
            name=container.name,
            manufacturer=MANUFACTURER,
            model=CONTAINER_MODEL,
            **via,
        )

    @property
    def container(self) -> SynoContainer | None:
        """Return the container, None if it is no longer reported."""
        return self.coordinator.data.containers.get(self._name)

    @property
    def available(self) -> bool:
        """Return whether the last update worked and listed the container."""
        return super().available and self.container is not None

    async def _async_container_action(self, action: str) -> None:
        """Run an action of the container and fetch its new state."""
        await _async_docker_action(
            self.coordinator,
            self.coordinator.client.async_container_action(self._name, action),
            "container",
            self._name,
        )


async def _async_docker_action(
    coordinator: SynoContainerCoordinator,
    request: Awaitable[None],
    kind: str,
    name: str,
) -> None:
    """Await an action of Container Manager and fetch the new state.

    ``kind`` is ``container`` or ``project`` and selects the error messages.
    """
    try:
        await request
    except SynoContainerError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=(
                "container_start_failed"
                if kind == "container" and err.code == DOCKER_ERROR_START_FAILED
                else f"{kind}_refused"
            ),
            translation_placeholders={"name": name, "code": str(err.code)},
        ) from err
    except SynoApiError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=f"{kind}_request_failed",
            translation_placeholders={"name": name},
        ) from err
    await coordinator.async_refresh_after_change()


class SynoProjectEntity(SynoChildEntity, CoordinatorEntity[SynoContainerCoordinator]):
    """Entity of a Compose project; each project is a device of its own."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SynoContainerCoordinator,
        project: SynoProject,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._project_id = project.id
        self._name = project.name
        self._nas_name = coordinator.config_entry.title
        self._object_name = project.name
        self._attr_unique_id = (
            f"{coordinator.serial}_project_{project.id}_{description.key}"
        )
        # The coordinator registered the device; this only refers to it.
        self._attr_device_info = DeviceInfo(
            identifiers={project_device_identifier(coordinator.serial, project.id)}
        )

    @property
    def project(self) -> SynoProject | None:
        """Return the project, None if it is no longer reported."""
        return self.coordinator.data.projects.get(self._project_id)

    @property
    def available(self) -> bool:
        """Return whether the last update worked and listed the project."""
        return super().available and self.project is not None

    async def _async_project_action(self, action: str) -> None:
        """Run an action of the project and fetch its new state."""
        await _async_docker_action(
            self.coordinator,
            self.coordinator.client.async_project_action(self._project_id, action),
            "project",
            self._name,
        )
