"""Select a paired iPad from devicectl's JSON without exposing discovery data."""

import json
import re
import sys
from pathlib import Path


class DeviceSelectionError(ValueError):
    """Discovery did not provide an eligible, unambiguous device."""


def select_device(payload: object, requested: str = "") -> tuple[str, str]:
    """Prefer connected iPads; let devicectl wake a paired, disconnected tunnel."""
    if not isinstance(payload, dict) or not isinstance(payload.get("result"), dict):
        raise DeviceSelectionError("Invalid device discovery response.")
    devices = payload["result"].get("devices")
    if not isinstance(devices, list):
        raise DeviceSelectionError("Invalid device discovery response.")
    candidates = []
    matches = 0
    for device in devices:
        if not isinstance(device, dict):
            continue
        hardware = device.get("hardwareProperties") or {}
        connection = device.get("connectionProperties") or {}
        properties = device.get("deviceProperties") or {}
        if not all(isinstance(value, dict) for value in (hardware, connection, properties)):
            continue
        if hardware.get("deviceType") != "iPad":
            continue
        udid = hardware.get("udid")
        if not isinstance(udid, str) or not re.fullmatch(r"[A-Za-z0-9-]+", udid):
            continue
        if requested and requested not in (udid, device.get("identifier"), properties.get("name")):
            continue
        matches += 1
        transport = connection.get("transportType")
        if connection.get("pairingState") != "paired" or transport not in ("wired", "localNetwork"):
            continue
        # A cached localNetwork device may need an active info request to open its tunnel.
        rank = (connection.get("tunnelState") == "connected", transport == "wired")
        candidates.append((rank, udid, transport))
    if requested and matches > 1:
        raise DeviceSelectionError("Device selection is ambiguous; set HOTSPOT_DEVICE to a UDID.")
    if not candidates:
        raise DeviceSelectionError("No paired iPad with a wired or local network transport was found.")
    _, udid, transport = max(candidates, key=lambda candidate: candidate[0])
    return udid, transport


def main() -> int:
    try:
        payload = json.loads(Path(sys.argv[1]).read_text())
        udid, transport = select_device(payload, sys.argv[2] if len(sys.argv) > 2 else "")
    except (OSError, ValueError):
        print("Could not select a paired iPad. Check pairing and network discovery.", file=sys.stderr)
        return 1
    print(f"{udid}\t{transport}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
