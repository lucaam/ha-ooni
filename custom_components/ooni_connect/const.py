"""Constants for the Ooni Connect Bluetooth integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "ooni_connect"
MANUFACTURER: Final = "Ooni"
MODEL: Final = "Connect Digital Temperature Hub"

#: How often the coordinator checks the connection. The readings are pushed
#: by the hub (notifications): this interval only drives the reconnection.
UPDATE_INTERVAL: Final = timedelta(seconds=60)
#: Seconds to wait after a failed connection attempt before the next one.
MIN_RETRY_INTERVAL: Final = 60
#: Seconds to wait when a Bluetooth proxy has no free connection slot (the
#: slots stay reserved for 30-60 s after a dropped attempt).
OUT_OF_SLOTS_RETRY_INTERVAL: Final = 300
#: Attempts of bleak-retry-connector per connection: kept low so that one run
#: does not use up the connection slots of a proxy.
CONNECT_MAX_ATTEMPTS: Final = 3
#: Seconds an unload waits for a running connection attempt to end (it then
#: closes its connection) before cancelling it.
SHUTDOWN_TIMEOUT: Final = 10

#: Advertised by some hubs (manifest.json matches them too); the hub of a
#: Koda 2 Max advertises only its name, with the manufacturer id 0xFFFF.
MANUFACTURER_ID: Final = 0x879A
SERVICE_UUID: Final = "0000cee0-0000-1000-8000-00805f9b34fb"
