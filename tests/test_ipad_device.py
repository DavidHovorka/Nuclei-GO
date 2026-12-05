import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.ipad_device import DeviceSelectionError, select_device, validate_details


def device(identifier="IPAD-1", *, transport="localNetwork", paired=True, connected=True, reality="physical"):
    return {
        "identifier": f"core-{identifier}",
        "hardwareProperties": {"deviceType": "iPad", "reality": reality, "udid": identifier},
        "connectionProperties": {
            "transportType": transport,
            "pairingState": "paired" if paired else "unpaired",
            "tunnelState": "connected" if connected else "disconnected",
        },
        "deviceProperties": {"name": "Test iPad", "developerModeStatus": "enabled"},
    }


def payload(*devices):
    return {"result": {"devices": list(devices)}}


def test_connected_network_device_is_selected():
    assert select_device(payload(device())) == ("IPAD-1", "localNetwork")


def test_connected_device_is_preferred_over_cached_device():
    assert select_device(payload(device("OLD", connected=False), device()))[0] == "IPAD-1"


def test_wired_device_is_preferred_unless_network_is_required():
    devices = payload(device("CABLE", transport="wired"), device("NETWORK"))
    assert select_device(devices)[0] == "CABLE"
    assert select_device(devices, network_only=True)[0] == "NETWORK"


def test_disconnected_paired_network_device_can_be_probed():
    assert select_device(payload(device(connected=False))) == ("IPAD-1", "localNetwork")


@pytest.mark.parametrize("requested", ["IPAD-1", "core-IPAD-1", "Test iPad"])
def test_explicit_identifier_is_supported(requested):
    assert select_device(payload(device()), requested)[0] == "IPAD-1"


@pytest.mark.parametrize(
    "devices",
    [
        payload(),
        payload(device(reality="simulated")),
        payload(device(paired=False)),
        payload(device(transport="unknown")),
        payload({"hardwareProperties": []}),
        payload({"hardwareProperties": {"deviceType": "iPad", "udid": "IPAD-1"}}),
        payload(device("bad id")),
        [],
        {"result": {}},
        {"result": {"devices": None}},
    ],
)
def test_ineligible_or_malformed_discovery_fails(devices):
    with pytest.raises(DeviceSelectionError):
        select_device(devices)


def test_simulator_never_beats_physical_device():
    assert select_device(payload(device("SIM", transport="wired", reality="simulated"), device()))[0] == "IPAD-1"


def test_ambiguous_default_selection_is_rejected():
    with pytest.raises(DeviceSelectionError, match="Multiple"):
        select_device(payload(device("FIRST"), device("SECOND")))


def test_ambiguous_name_is_rejected():
    with pytest.raises(DeviceSelectionError, match="ambiguous"):
        select_device(payload(device("FIRST"), device("SECOND")), "Test iPad")


def test_missing_requested_device_does_not_fall_back():
    with pytest.raises(DeviceSelectionError):
        select_device(payload(device()), "MISSING")


def test_network_only_never_silently_uses_cable():
    with pytest.raises(DeviceSelectionError):
        select_device(payload(device(transport="wired")), network_only=True)


def test_live_details_validate_physical_pairing_and_developer_mode():
    assert validate_details({"result": device()}) == "localNetwork"


@pytest.mark.parametrize("value", ["disabled", None])
def test_disabled_developer_mode_stops_installation(value):
    details = device()
    details["deviceProperties"]["developerModeStatus"] = value
    with pytest.raises(DeviceSelectionError, match="Developer Mode"):
        validate_details({"result": details})


def test_details_transport_is_checked_again_after_probe():
    with pytest.raises(DeviceSelectionError, match="cable"):
        validate_details({"result": device(transport="wired")}, network_only=True)


@pytest.mark.parametrize("details", [None, {}, {"result": []}, {"result": {"hardwareProperties": []}}])
def test_malformed_details_fail(details):
    with pytest.raises(DeviceSelectionError):
        validate_details(details)


@pytest.mark.parametrize("network", [False, True])
def test_check_script_probes_without_signing_or_building(tmp_path, network):
    repository = Path(__file__).resolve().parents[1]
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("ipad_device.py", "ipad_install.sh"):
        shutil.copy(repository / "scripts" / name, scripts / name)
    binaries = tmp_path / "bin"
    binaries.mkdir()
    probe = binaries / "xcrun"
    probe.write_text(
        "#!/usr/bin/env python3\n"
        "import json,sys\n"
        f"device={device()!r}\n"
        "args=sys.argv\n"
        "result={'devices':[device]} if 'list' in args else device\n"
        "with open(args[args.index('--json-output')+1], 'w') as stream:\n"
        "    json.dump({'result':result},stream)\n"
    )
    probe.chmod(0o755)
    environment = dict(os.environ, PATH=f"{binaries}{os.pathsep}{os.environ['PATH']}")
    for key in ("HOTSPOT_TEAM", "HOTSPOT_DEVICE"):
        environment.pop(key, None)
    result = subprocess.run(
        ["bash", str(scripts / "ipad_install.sh"), "--check", *(["--network-only"] if network else [])],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "paired via localNetwork" in result.stdout
    assert "Building" not in result.stdout
    assert list((tmp_path / ".cache").iterdir()) == []


def test_cli_explains_selection_failure_without_device_data(tmp_path):
    discovery = tmp_path / "devices.json"
    discovery.write_text(json.dumps(payload(device("FIRST"), device("SECOND"))))
    script = Path(__file__).resolve().parents[1] / "scripts" / "ipad_device.py"
    result = subprocess.run(["python3", str(script), str(discovery)], capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert "Multiple eligible" in result.stderr
    assert "FIRST" not in result.stderr
    assert "SECOND" not in result.stderr
