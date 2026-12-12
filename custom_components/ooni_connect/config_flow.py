"""The configuration flow: Bluetooth discovery or a choice among nearby hubs."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

import voluptuous as vol
from bleak import BleakClient
from bleak_retry_connector import establish_connection
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_NAME

from .const import DOMAIN, MANUFACTURER_ID, SERVICE_UUID

_LOGGER = logging.getLogger(__name__)
#: Seconds the connection check of the config flow waits for the hub.
CHECK_TIMEOUT = 10


def is_ooni_hub(info: BluetoothServiceInfoBleak) -> bool:
    """Whether an advertisement is of an Ooni hub.

    The hub of a Koda 2 Max advertises only its name (``Ooni_DT_Hub``);
    others may advertise the manufacturer id or the service of the protocol.
    """
    name = info.name or ""
    return (
        name.upper().startswith("OONI")
        or MANUFACTURER_ID in info.manufacturer_data
        or SERVICE_UUID in (uuid.lower() for uuid in info.service_uuids)
    )


class OoniConnectConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Ooni Connect Bluetooth."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_devices: dict[str, str] = {}
        self._address: str = ""
        self._name: str = ""
        self._rssi: int | None = None

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle bluetooth discovery."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured(reload_on_update=False)

        # Also abort if an existing entry (possibly created without a unique_id)
        # already has this address in its data. Patch its unique_id while we're
        # here so future rediscoveries are caught by
        # _abort_if_unique_id_configured.
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_ADDRESS) == discovery_info.address:
                if entry.unique_id is None:
                    self.hass.config_entries.async_update_entry(
                        entry, unique_id=discovery_info.address
                    )
                return self.async_abort(reason="already_configured")

        if not is_ooni_hub(discovery_info):
            return self.async_abort(reason="not_ooni_device")

        device_name = discovery_info.name or discovery_info.address
        self._address = discovery_info.address
        self._name = device_name
        self._rssi = discovery_info.rssi
        self.context["title_placeholders"] = {"name": device_name}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm discovery."""
        if user_input is not None:
            return await self.async_step_connection_check()

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": self._name},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialized by the user (manual search)."""
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            self._name = self._discovered_devices[self._address]
            # Set unique_id to prevent duplicates if the device is later
            # rediscovered
            await self.async_set_unique_id(self._address)
            self._abort_if_unique_id_configured(reload_on_update=False)
            # Find RSSI from the discovery info if available
            for info in async_discovered_service_info(self.hass):
                if info.address == self._address:
                    self._rssi = info.rssi
                    break
            return await self.async_step_connection_check()

        current_addresses = self._async_current_ids()
        for discovery_info in async_discovered_service_info(self.hass):
            address = discovery_info.address
            if address in current_addresses:
                continue
            if is_ooni_hub(discovery_info):
                self._discovered_devices[address] = discovery_info.name or address

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_ADDRESS): vol.In(self._discovered_devices)}
            ),
        )

    async def async_step_connection_check(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Attempt a BLE connection and warn the user if it fails."""
        if user_input is not None:
            # User acknowledged the warning (or form was submitted): create the
            # entry
            return self.async_create_entry(
                title=self._name,
                data={CONF_ADDRESS: self._address, CONF_NAME: self._name},
            )

        # If the device is already connected via an existing coordinator, skip
        # the test to avoid kicking out the live connection.
        if self._is_already_connected():
            return self.async_create_entry(
                title=self._name,
                data={CONF_ADDRESS: self._address, CONF_NAME: self._name},
            )

        # Try to connect once to check reachability
        connection_ok, error_message = await self._try_connect()

        if connection_ok:
            return self.async_create_entry(
                title=self._name,
                data={CONF_ADDRESS: self._address, CONF_NAME: self._name},
            )

        # Connection failed: show warning.
        # Do NOT set errors={} here: when there is no data_schema, HA renders
        # only the error banner and skips the description entirely.
        # All troubleshooting info (including the exact error) is in the
        # description.
        _LOGGER.warning(
            "Config flow connection check failed for %s (%s): %s",
            self._name,
            self._address,
            error_message,
        )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="connection_check",
            description_placeholders={
                "name": self._name,
                "rssi": str(self._rssi) if self._rssi is not None else "unknown",
                "error": error_message,
            },
        )

    def _is_already_connected(self) -> bool:
        """Return True if an existing coordinator is connected to this address."""
        for coordinator in self.hass.data.get(DOMAIN, {}).values():
            if getattr(coordinator, "address", None) == self._address and getattr(
                coordinator, "is_connected", False
            ):
                return True
        return False

    async def _try_connect(self) -> tuple[bool, str]:
        """Try a single BLE connection attempt with a short timeout.

        Returns (True, "") on success, (False, error_message) on failure.
        """
        ble_device = async_ble_device_from_address(
            self.hass, self._address, connectable=True
        )
        if not ble_device:
            msg = f"Device {self._address} not found in Bluetooth scanner"
            _LOGGER.debug("Config flow: %s", msg)
            return False, msg

        client: BleakClient | None = None
        try:
            _LOGGER.debug("Config flow: attempting connection to %s", self._address)
            async with asyncio.timeout(CHECK_TIMEOUT):
                client = await establish_connection(
                    BleakClient,
                    device=ble_device,
                    name="Ooni Config Check",
                    max_attempts=1,
                )
        except TimeoutError:
            return False, f"Connection timed out after {CHECK_TIMEOUT} seconds"
        except Exception as err:  # noqa: BLE001 (the BLE stack raises anything)
            _LOGGER.debug("Config flow: connection check failed: %s", err)
            # Strip the advice suffix that bleak_retry_connector appends
            # ("Interference/range; External Bluetooth adapter...") to keep it
            # concise
            message = str(err)
            if ": Interference/range" in message:
                message = message.split(": Interference/range", maxsplit=1)[0]
            return False, message
        else:
            if client.is_connected:
                _LOGGER.debug("Config flow: connection successful")
                return True, ""
            return False, "Connection established but device disconnected immediately"
        finally:
            if client is not None:
                with contextlib.suppress(Exception):
                    await client.disconnect()
