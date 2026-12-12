"""Helpers of the tests."""

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from custom_components.ooni_connect.const import DOMAIN

from .conftest import ADDRESS


def entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    """The entity id of ``key``, found by its unique id (as the registry does)."""
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{ADDRESS}_{key}")
    assert found is not None, key
    return found


def state(hass: HomeAssistant, platform: str, key: str) -> State:
    """The state of the entity of ``key``."""
    found = hass.states.get(entity_id(hass, platform, key))
    assert found is not None, key
    return found
