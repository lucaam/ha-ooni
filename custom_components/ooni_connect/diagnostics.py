"""Diagnostics: the connection and the last packet of the hub."""

from __future__ import annotations

import dataclasses
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import OoniConnectCoordinator


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """The state of the connection and the last packet, raw and decoded."""
    coordinator: OoniConnectCoordinator = hass.data[DOMAIN][entry.entry_id]
    packet = coordinator.data
    return {
        "entry": {"title": entry.title, "data": dict(entry.data)},
        "connection": {
            "connected": coordinator.is_connected,
            "connecting": coordinator.connecting,
            "seconds_to_next_attempt": round(coordinator.seconds_to_next_attempt),
        },
        "last_packet": None
        if packet is None
        else {
            "raw": packet.raw.hex(" "),
            "decoded": {
                key: value
                for key, value in dataclasses.asdict(packet).items()
                if key != "raw"
            },
        },
    }
