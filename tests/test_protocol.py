"""The vendored ooni_connect_bluetooth library: packets, services, client."""

import logging
from enum import IntEnum
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.exc import BleakError

from custom_components.ooni_connect.ooni_connect_bluetooth import SUPPORTED_DEVICES
from custom_components.ooni_connect.ooni_connect_bluetooth.client import Client
from custom_components.ooni_connect.ooni_connect_bluetooth.const import (
    MainService,
    ManufacturerData,
)
from custom_components.ooni_connect.ooni_connect_bluetooth.exceptions import (
    BaseError,
    DecodeError,
    WriteFailed,
)
from custom_components.ooni_connect.ooni_connect_bluetooth.packets import (
    Packet,
    PacketNotify,
    TemperatureUnit,
    from_nullable,
    from_nullable_enum,
    from_scaled_nullable,
    to_nullable,
    to_scaled_nullable,
)
from custom_components.ooni_connect.ooni_connect_bluetooth.services import (
    Characteristic,
    NotifyCharacteristic,
    Service,
    pretty_name,
)

from .conftest import CELSIUS, ECO, NO_READING, PROBE_1, PROBE_2, ble_device, packet

CLIENT = "custom_components.ooni_connect.ooni_connect_bluetooth.client"


# ---------------------------------------------------------------------------
# Packets
# ---------------------------------------------------------------------------
def test_decodes_a_notification() -> None:
    decoded = PacketNotify.decode(
        packet(
            flags=CELSIUS | PROBE_1,
            ambient_a=455,
            ambient_b=430,
            probe_p1=72,
            probe_p2=NO_READING,
            battery=64,
        )
    )

    assert decoded == PacketNotify(
        battery=64,
        ambient_a=455,
        ambient_b=430,
        probe_p1=72,
        probe_p2=NO_READING,
        probe_p1_connected=True,
        probe_p2_connected=False,
        eco_mode=False,
        temperature_unit=TemperatureUnit.CELCIUS,
    )


def test_decodes_the_temperatures_little_endian() -> None:
    raw = bytes([0x14, 0x00, 0x91, 0x01, 0xFC, 0xFF, 0x00, 0x00, 0x01, 0x02, 0x50])

    decoded = PacketNotify.decode(bytearray(raw))

    assert decoded.raw == raw
    assert isinstance(decoded.raw, bytes)

    assert decoded.ambient_a == 401  # 0x0191
    assert decoded.ambient_b == 0xFFFC == NO_READING
    assert decoded.probe_p1 == 0
    assert decoded.probe_p2 == 0x0201
    assert decoded.battery == 0x50


@pytest.mark.parametrize(
    ("flags", "probe_1", "probe_2", "eco", "unit"),
    [
        (0x00, False, False, False, TemperatureUnit.FARENHEIT),
        (CELSIUS, False, False, False, TemperatureUnit.CELCIUS),
        (CELSIUS | PROBE_1 | PROBE_2, True, True, False, TemperatureUnit.CELCIUS),
        (PROBE_2 | ECO, False, True, True, TemperatureUnit.FARENHEIT),
        (0xFF, True, True, True, TemperatureUnit.CELCIUS),
    ],
)
def test_decodes_the_flags(
    flags: int, probe_1: bool, probe_2: bool, eco: bool, unit: TemperatureUnit
) -> None:
    decoded = PacketNotify.decode(packet(flags=flags))

    assert decoded.probe_p1_connected is probe_1
    assert decoded.probe_p2_connected is probe_2
    assert decoded.eco_mode is eco
    assert decoded.temperature_unit is unit


def test_longer_notifications_are_decoded() -> None:
    assert PacketNotify.decode(packet() + b"\x00\x01").battery == 87


@pytest.mark.parametrize("length", [0, 1, 6, 10])
def test_short_notifications_are_refused(length: int) -> None:
    with pytest.raises(DecodeError, match="Packet too short"):
        PacketNotify.decode(packet()[:length])


def test_temperature_units() -> None:
    assert TemperatureUnit.CELCIUS == "C"
    assert TemperatureUnit.FARENHEIT == "F"


def test_packets_are_notified_only() -> None:
    with pytest.raises(NotImplementedError):
        Packet.decode(b"")
    with pytest.raises(NotImplementedError):
        Packet().encode()
    with pytest.raises(NotImplementedError):
        PacketNotify.request()


class Mode(IntEnum):
    OFF = 0
    ON = 1


def test_nullable_helpers() -> None:
    assert from_nullable(b"\x01\x02", 0xFFFF) == 0x0102
    assert from_nullable(b"\xff\xff", 0xFFFF) is None
    assert to_nullable(0x0102, 2, 0xFFFF) == b"\x01\x02"
    assert to_nullable(None, 2, 0xFFFF) == b"\xff\xff"
    assert from_scaled_nullable(b"\x00\x7b", 10, 0xFFFF) == pytest.approx(12.3)
    assert from_scaled_nullable(b"\xff\xff", 10, 0xFFFF) is None
    assert to_scaled_nullable(12.3, 2, 10, 0xFFFF) == b"\x00\x7b"
    assert to_scaled_nullable(None, 2, 10, 0xFFFF) == b"\xff\xff"
    assert from_nullable_enum(b"\x01", Mode, 0xFF) is Mode.ON
    assert from_nullable_enum(b"\x07", Mode, 0xFF) == 7
    assert from_nullable_enum(b"\xff", Mode, 0xFF) is None


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------
def test_the_main_service() -> None:
    assert MainService.uuid == "0000cee0-0000-1000-8000-00805f9b34fb"
    assert Service.registry[MainService.uuid] is MainService
    assert list(MainService.characteristics()) == [MainService.notify]
    assert MainService.notify.uuid == "69400002-b5a3-f393-e0a9-e50e24dcca99"
    assert MainService.notify.name == "Notify"
    assert Characteristic.registry[MainService.notify.uuid] is MainService.notify
    assert {"Ooni_DT_Hub"} == SUPPORTED_DEVICES


def test_the_notify_characteristic_passes_packets_through() -> None:
    assert NotifyCharacteristic.decode(b"\x01\x02") == b"\x01\x02"
    assert NotifyCharacteristic.encode(b"\x01\x02") == b"\x01\x02"


def test_characteristics_decode_nothing_by_default() -> None:
    plain = Characteristic("00000000-0000-0000-0000-000000000001")

    with pytest.raises(NotImplementedError, match="Decoding"):
        plain.decode(b"")
    with pytest.raises(NotImplementedError, match="Encoding"):
        plain.encode(b"")


def test_pretty_name() -> None:
    assert pretty_name("notify") == "Notify"
    assert pretty_name("battery_level") == "Battery Level"


def test_manufacturer_data() -> None:
    assert ManufacturerData.company == 34714  # 0x879A
    assert ManufacturerData.decode(b"\x00") == ManufacturerData()


def test_errors() -> None:
    assert issubclass(DecodeError, BaseError)
    assert issubclass(WriteFailed, BaseError)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
@pytest.fixture
def bleak_client() -> MagicMock:
    client = MagicMock(name="BleakClient")
    client.address = "AA:BB:CC:DD:EE:FF"
    client.is_connected = True
    client.start_notify = AsyncMock()
    client.disconnect = AsyncMock()
    return client


async def test_connect_and_receive_packets(
    bleak_client: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    received: list[Packet] = []
    disconnected = MagicMock()
    with patch(f"{CLIENT}.establish_connection", return_value=bleak_client) as connect:
        client = await Client.connect(
            ble_device(),
            notify_callback=received.append,
            disconnected_callback=disconnected,
            max_attempts=2,
        )

    assert client.is_connected
    assert connect.call_args.kwargs["max_attempts"] == 2
    uuid, notify = bleak_client.start_notify.call_args.args
    assert uuid == MainService.notify.uuid

    notify(MagicMock(), bytearray(packet(ambient_a=420)))
    notify(MagicMock(), bytearray(b"\x14"))

    assert [p.ambient_a for p in received] == [420]
    assert "Failed to decode" in caplog.text

    caplog.set_level(logging.INFO)
    connect.call_args.kwargs["disconnected_callback"](bleak_client)
    disconnected.assert_called_once_with()

    await client.disconnect()
    bleak_client.disconnect.assert_awaited_once()


async def test_connect_without_callbacks(bleak_client: MagicMock) -> None:
    with patch(f"{CLIENT}.establish_connection", return_value=bleak_client) as connect:
        client = await Client.connect(ble_device())

    _, notify = bleak_client.start_notify.call_args.args
    notify(MagicMock(), bytearray(packet()))
    connect.call_args.kwargs["disconnected_callback"](bleak_client)

    assert connect.call_args.kwargs["max_attempts"] == 3
    assert client.is_connected


async def test_connect_disconnects_when_the_notifications_fail(
    bleak_client: MagicMock,
) -> None:
    bleak_client.start_notify.side_effect = BleakError("no characteristic")

    with (
        patch(f"{CLIENT}.establish_connection", return_value=bleak_client),
        pytest.raises(BleakError, match="no characteristic"),
    ):
        await Client.connect(ble_device())

    bleak_client.disconnect.assert_awaited_once()


def test_a_client_with_a_callback(bleak_client: MagicMock) -> None:
    callback = MagicMock()
    client = Client(bleak_client, callback)

    client.notify_callbacks(PacketNotify.decode(packet()))

    callback.assert_called_once()
