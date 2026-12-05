"""Select a paired iPad from devicectl's JSON without exposing discovery data."""

import argparse
import json
import re
import sys
from pathlib import Path


class DeviceSelectionError(ValueError):
    """Discovery did not provide an eligible, unambiguous device."""


def select_device(payload: object, requested: str = "", *, network_only: bool = False) -> tuple[str, str]:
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
        if hardware.get("deviceType") != "iPad" or hardware.get("reality") != "physical":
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
        if network_only and transport != "localNetwork":
            continue
        rank = (connection.get("tunnelState") == "connected", transport == "wired")
        candidates.append((rank, udid, transport))
    if requested and matches > 1:
        raise DeviceSelectionError("Device selection is ambiguous; set HOTSPOT_DEVICE to a UDID.")
    if not candidates:
        raise DeviceSelectionError("No paired iPad with a wired or local network transport was found.")
    best_rank = max(candidate[0] for candidate in candidates)
    preferred = [candidate for candidate in candidates if candidate[0] == best_rank]
    if len(preferred) != 1:
        raise DeviceSelectionError("Multiple eligible iPads were found; set HOTSPOT_DEVICE to a UDID.")
    _, udid, transport = preferred[0]
    return udid, transport


def validate_details(payload: object, *, network_only: bool = False) -> str:
    if not isinstance(payload, dict) or not isinstance(payload.get("result"), dict):
        raise DeviceSelectionError("Invalid device details response.")
    result = payload["result"]
    hardware = result.get("hardwareProperties")
    connection = result.get("connectionProperties")
    properties = result.get("deviceProperties")
    if not all(isinstance(value, dict) for value in (hardware, connection, properties)):
        raise DeviceSelectionError("Incomplete device details response.")
    if hardware.get("deviceType") != "iPad" or hardware.get("reality") != "physical":
        raise DeviceSelectionError("The selected device is not a physical iPad.")
    transport = connection.get("transportType")
    if connection.get("pairingState") != "paired" or transport not in ("wired", "localNetwork"):
        raise DeviceSelectionError("The iPad is not paired with an available transport.")
    if network_only and transport != "localNetwork":
        raise DeviceSelectionError("The iPad is reachable by cable, not over the local network.")
    if properties.get("developerModeStatus") != "enabled":
        raise DeviceSelectionError("Developer Mode is not enabled on the iPad. Return to the Mac with the cable.")
    return transport


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("requested", nargs="?", default="")
    parser.add_argument("--network-only", action="store_true")
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    try:
        payload = json.loads(args.path.read_text())
        if args.details:
            print(validate_details(payload, network_only=args.network_only))
            return 0
        udid, transport = select_device(payload, args.requested, network_only=args.network_only)
    except DeviceSelectionError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print("Could not read device discovery data.", file=sys.stderr)
        return 1
    print(f"{udid}\t{transport}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
