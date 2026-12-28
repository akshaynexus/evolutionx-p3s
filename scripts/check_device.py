#!/usr/bin/env python3
"""Read p3s diagnostic counters over ADB. Never print raw shell or log output."""

import json
import re
import subprocess
import sys

GEARHEAD = "com.google.android.projection.gearhead"
PACKAGES = {"launcher": "com.google.android.apps.nexuslauncher",
            "google": "com.google.android.googlequicksearchbox"}


def shell(*command):
    try:
        result = subprocess.run(["adb", "shell", *command], timeout=30, text=True,
                                errors="replace", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def number(text, pattern):
    match = re.search(pattern, text or "", re.M)
    if match:
        value = match[1]
        return float(value) if "." in value else int(value)


def flag(text, key):
    match = re.search(r"^\s*" + key + r"=(true|false)\b", text or "", re.M)
    return match[1] == "true" if match else None


def brightness(display):
    state = (display or "").partition("Automatic Brightness Controller State:")[2]
    hbm = re.search(r"^\s*mHbmMode=(off|hdr|sunlight)\b", display or "", re.M)
    return {
        "automatic_setting": number(shell("settings", "get", "system", "screen_brightness_mode"),
                                    r"^([01])$"),
        "panel_port": number(display, r"mLoadedFrom=[^,\n]*/display_port_(0|129)\.xml"),
        "software_auto": flag(display, "mUseSoftwareAutoBrightnessConfig"),
        "sensor_enabled": flag(state, "mLightSensorEnabled"),
        "lux_valid": flag(state, "mAmbientLuxValid"),
        "lux": number(state, r"^\s*mAmbientLux=(\d{1,7}(?:\.\d{1,8})?)$"),
        "auto_level": number(state, r"^\s*mScreenAutoBrightness=([01](?:\.\d{1,10})?)$"),
        "high_brightness_mode": hbm[1] if hbm else None,
    }


def attempts(metrics):
    # Read the text dump. The wifiMetricsProto command clears the event history.
    events = (metrics or "").partition("mConnectionEvents:")[2]
    if not events:
        return None
    recent = []
    for line in events.partition("mWifiLogProto.numSavedNetworks=")[0].splitlines():
        if not line.lstrip().startswith("startTime=") or "CURRENTLY OPEN EVENT" in line:
            continue
        fields = dict(re.findall(r", (\w+)=([A-Z_0-9]+)(?=,|$)", line))
        if fields.get("networkType") not in ("TYPE_WPA2", "TYPE_WPA3"):
            continue
        allowed = {
            "level2FailureCode": {"NONE", "ASSOCIATION_REJECTION", "AUTHENTICATION_FAILURE",
                                  "SSID_TEMP_DISABLED", "CONNECT_NETWORK_FAILED",
                                  "NETWORK_DISCONNECTION", "ASSOCIATION_TIMED_OUT", "DHCP",
                                  "FAILURE_NETWORK_NOT_FOUND", "FAILURE_NO_RESPONSE"},
            "level2FailureReason": {"AUTH_FAILURE_NONE", "AUTH_FAILURE_TIMEOUT",
                                    "AUTH_FAILURE_WRONG_PSWD", "DISCONNECTION_NON_LOCAL"},
            "connectivityLevelFailureCode": {"NONE", "DHCP", "NO_INTERNET", "UNWANTED"},
        }
        event = {"security": fields["networkType"].removeprefix("TYPE_")}
        for key, choices in allowed.items():
            value = fields.get(key)
            event[key] = value if value in choices else None
        recent.append(event)
    return recent[-3:]


def wifi(status, log, metrics=None):
    # A connection attempt can produce several messages. These are markers,
    # not counts of failed networks or proof that a passphrase was wrong.
    markers = {
        "invalid_argument": r"nl80211:.*(?:-22\b|Invalid argument)",
        "auth_rejected": r"CTRL-EVENT-AUTH-REJECT",
        "assoc_rejected": r"CTRL-EVENT-ASSOC-REJECT",
        "handshake_failed": r"4-Way Handshake failed|WRONG_KEY|AUTH_FAILURE_WRONG_PSWD",
        "connected": r"CTRL-EVENT-CONNECTED",
        "ip_failed": r"DHCP failure|DHCP failed|handleIPv4Failure",
    }
    return {
        "connected": ("Wifi is connected to " in status) if status else None,
        "frequency_mhz": number(status, r"^WifiInfo: .*Frequency: (\d{4})\s*MHz"),
        "security_type": number(status, r"^WifiInfo: .*Security type: (\d{1,2}),"),
        "recent_attempts": attempts(metrics),
        "recent_markers": {k: len(re.findall(v, log, re.I)) for k, v in markers.items()}
                          if log is not None else None,
    }


def call(audio):
    voice = (audio or "").partition("- STREAM_VOICE_CALL")[2].split("\n- ", 1)[0]
    mode = re.search(r"^- Actual mode = MODE_(IN_CALL|IN_COMMUNICATION|NORMAL|RINGTONE)\b",
                     audio or "", re.M)
    devices = re.search(r"^\s*Devices: ([^\n]+)", voice, re.M)
    return {
        "mode": mode[1] if mode else None,
        "receiver_active": bool(re.search(r"\bearpiece\b", devices[1])) if devices else None,
        "volume": number(voice, r"^\s*streamVolume:\s*(\d{1,3})$"),
        "max": number(voice, r"^\s*Max:\s*(\d{1,3})$"),
    }


def battery(stats):
    # Android 17 BatteryStats checkin-format records for the primary user.
    # -c reads the current interval. --checkin would consume stored reports.
    result = {
        "on_battery_ms": number(stats, r"^9,0,l,bt,\d+,(\d{1,15}),"),
        "total_estimated_mah": number(stats, r"^9,0,l,pws,[\d.]+,(\d{1,7}(?:\.\d{1,10})?),"),
    }
    for name, package in PACKAGES.items():
        uid = number(stats, r"^9,0,i,uid,(\d{1,6})," + re.escape(package) + "$")
        if uid is None:
            result[name] = None
            continue
        values = {"estimated_mah": number(stats, rf"^9,{uid},l,pwi,uid,(\d{{1,7}}(?:\.\d{{1,10}})?),")}
        for kind, keys in (("cpu", ("user_cpu_ms", "system_cpu_ms")),
                           ("awl", ("partial_wake_ms", "background_partial_wake_ms"))):
            row = re.search(rf"^9,{uid},l,{kind},(\d{{1,15}}),(\d{{1,15}})(?:,|$)", stats, re.M)
            values.update(zip(keys, map(int, row.groups()) if row else (None, None)))
        result[name] = values
    return result


def projection(display, usb, package, holders):
    # Exclude the hidden preinstalled stub when Play has installed an update.
    active = (package or "").split("Hidden system packages:", 1)[0]
    version = number(active, r"^\s*versionCode=(\d{1,10})\b")
    devices = (display or "").partition("Display Devices: size=")[2]
    functions = re.search(r"^\s*current_functions=(\[[^]]*]|[A-Z_]+)", usb or "", re.M)
    accessory = bool(functions and "ACCESSORY" in functions[1])
    if not functions and not flag(usb, "current_functions_applied"):
        accessory = None
    gearhead = any("type VIRTUAL" in line and f"owner {GEARHEAD} (uid " in line
                   for line in devices.splitlines() if line.lstrip().startswith("DisplayDeviceInfo{"))
    return {
        "android_auto_version_code": version,
        "dec24_stub": version == 12565520 if version is not None else None,
        "role_held": GEARHEAD in holders.split(";") if holders is not None else None,
        "usb_configured": flag(usb, "configured"),
        "usb_functions_applied": flag(usb, "current_functions_applied"),
        "usb_accessory": accessory,
        "virtual_display": gearhead if devices else None,
    }


def main():
    date = number(shell("getprop", "ro.build.date.utc"), r"^(\d{10})$")
    if date is None:
        sys.exit("Cannot read the build date. Select one authorized phone with ANDROID_SERIAL.")
    display = shell("dumpsys", "display")
    report = {
        "build_date_utc_seconds": date,
        "brightness": brightness(display),
        "call": call(shell("dumpsys", "audio")),
        "projection": projection(display, shell("dumpsys", "usb"),
                                 shell("dumpsys", "package", GEARHEAD),
                                 shell("cmd", "role", "get-role-holders", "--user", "0",
                                       "android.app.role.SYSTEM_AUTOMOTIVE_PROJECTION")),
        "wifi": wifi(shell("cmd", "wifi", "status"),
                     shell("logcat", "-b", "main", "-b", "system", "-d", "-t", "2000", "-s",
                           "wpa_supplicant:I", "WifiClientModeImpl:D", "WifiMonitor:D",
                           "SupplicantStaIfaceCallbackAidlImpl:D", "DhcpClient:I"),
                     shell("dumpsys", "wifi")),
        "since_charge": battery(shell("dumpsys", "batterystats", "-c", "--charged")),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
