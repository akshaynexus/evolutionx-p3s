#!/usr/bin/env python3
"""Read p3s diagnostic counters over ADB. Never print raw shell or log output."""

import argparse
import json
import re
import subprocess
import sys

GEARHEAD = "com.google.android.projection.gearhead"
PACKAGES = {"launcher": "com.google.android.apps.nexuslauncher",
            "google": "com.google.android.googlequicksearchbox"}
APERTURE = "org.lineageos.aperture"
PIXEL_CAMERA = "com.google.android.GoogleCamera"
PHOTOS = "com.google.android.apps.photos"
GBOARD = "com.google.android.inputmethod.latin"
CAMERA_CRASH_VERSION = "11.3.038.1034874806.21"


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


def charging(state, current_now, current_average):
    def microamps(value):
        reading = number(value, r"\A(-?[0-9]{1,10})\Z")
        # Android reserves Integer.MIN_VALUE for an unavailable property.
        if reading is not None and -(1 << 31) < reading < (1 << 31):
            return reading

    current = microamps(current_now)
    voltage = number(state, r"^[ \t]*voltage:[ \t]*([1-9][0-9]{0,4})[ \t]*$")
    # Preserve the sign and use cell voltage, even when the charger advertises
    # a different maximum voltage. Do not guess the units from the magnitude.
    watts = None
    if current is not None and voltage is not None:
        watts = round(current * voltage / 1_000_000_000, 4)
    return {
        "current_now_ua": current,
        "current_average_ua": microamps(current_average),
        "battery_voltage_mv": voltage,
        "net_battery_power_w": watts,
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


def markers(log, patterns):
    # Count matching lines in the sampled buffer. Several markers can describe one event.
    if log is None:
        return None
    return {name: len(re.findall(pattern, log, re.I | re.M))
            for name, pattern in patterns.items()}


def vendor_service(name):
    state = shell("getprop", "init.svc.vendor." + name)
    return state if state in ("running", "stopped", "stopping", "restarting") else None


def display_modes(display, panel):
    # The panel_mode index refers to common panel modes (cpdm), not pdm.
    index = number(panel, r"^panel_mode:(\d{1,3})$")
    sizes = r"(1440x3200|1080x2400|720x1600)"
    active = re.search(rf"^cpdm:{index} {sizes}_", panel or "", re.M) if index is not None else None
    internal = next((line for line in (display or "").splitlines()
                     if line.lstrip().startswith("DisplayDeviceInfo{") and ", type INTERNAL" in line), "")
    android = re.search(rf'", {sizes}, modeId ', internal.replace(" x ", "x"))
    return {"android": android[1] if android else None, "panel": active[1] if active else None,
            "match": android[1] == active[1] if android and active else None}


def typec_role(name, choices):
    value = shell("cat", "/sys/class/typec/port0/" + name) or ""
    # Dual-role ports put brackets around the current role, e.g. "host [device]".
    selected = re.findall(r"\[([a-z]+)\]", value)
    role = selected[0] if len(selected) == 1 else value
    return role if role in choices else None


def usb_lock_initial(value):
    # Report only whether Samsung's policy state is still at its boot default.
    if value in ("SKY_DEFAULT", "SUNNY_WORK_MODE", "CLOUDY_WORK_MODE", "RAINY_RESTRICT_MODE"):
        return value == "SKY_DEFAULT"


def qbt_permissions(text):
    """Return only whether both QBT character devices have the HAL's expected access."""
    rows = (text or "").splitlines()
    if len(rows) == 2 and all(re.fullmatch(r"[0-7]{3,4}:\d+:\d+", row) for row in rows):
        return all(row.lstrip("0") == "660:1000:1000" for row in rows)


def driver_events():
    # Match fixed driver messages on the phone. Never copy kernel log lines,
    # fingerprint samples or USB identifiers into the diagnostic report.
    messages = {
        "secure_qbt_probe": "QBT2000 ready, secure=1",
        "sensor_power_error": "failed to turn sensor power",
        "usb_delay_finished": "reserve_state_check booting delay finished",
        "host_attach": "exynos_set_host USB_HOST_ATTACHED",
        "host_detach": "exynos_set_host USB_HOST_DETACHED",
    }
    selected = "|".join(messages.values())
    text = shell(f"logcat -b kernel -d -t 8192 -v raw | grep -Eo '{selected}'")
    return markers(text, messages)


def hardware(display, log):
    kernel = shell("cat", "/proc/version") or ""
    version = re.match(r"Linux version (5\.(?:4|10)\.\d{1,3})\b", kernel)
    modules = shell("cut -d ' ' -f1 /proc/modules")
    drivers = {"fingerprint", "fingerprint_sysfs", "fp_qbt2000", "tzdev", "ion_compat",
               "s2mps23_regulator", "usb_notify_layer", "usb_notifier", "usb_typec_manager",
               "pdic_max77705", "mfd_max77705", "sec_battery", "max77705_charger", "vbus_notifier",
               "dwc3", "dwc3_exynos_usb", "xhci_hcd", "xhci_plat_hcd", "xhci_exynos"}
    # Include null to distinguish an inaccessible listing from no visible QBT nodes.
    nodes = (shell("ls -1 /dev | grep -E '^(null|qbt2000_fd|qbt2000_ipc|qbtspi|tzdev|tziwsock|tziwshmem)$'")
             or "").splitlines()
    control = "/sys/devices/virtual/usb_notify/usb_control/"
    usb = shell("ls", "-1", "/sys/bus/usb/devices")
    volumes = shell("sm", "list-volumes", "public")
    return {
        "kernel_version": version[1] if version else None,
        "experimental_510": bool(re.match(r"Linux version 5\.10\.276-Floppy-v2\.0\.0-p3s\s", kernel))
                            if version else None,
        "listed_modules": sorted(drivers.intersection(modules.splitlines())) if modules else None,
        "resolution": display_modes(display, shell("cat", "/sys/class/lcd/panel/display_mode")),
        "fingerprint_service": vendor_service("fingerprint-default"),
        "visible_qbt_nodes": sorted({"qbt2000_fd", "qbt2000_ipc", "qbtspi"}.intersection(nodes))
                             if "null" in nodes else None,
        "qbt_permissions_match": qbt_permissions(
            shell("stat", "-c", "%a:%u:%g", "/dev/qbt2000_fd", "/dev/qbt2000_ipc")),
        "visible_tee_nodes": sorted({"tzdev", "tziwsock", "tziwshmem"}.intersection(nodes))
                             if "null" in nodes else None,
        "usb_service": vendor_service("usb_default"),
        "usb_data_role": typec_role("data_role", ("host", "device")),
        "usb_power_role": typec_role("power_role", ("source", "sink")),
        "otg_online": number(shell("cat", "/sys/class/power_supply/otg/online"), r"^([01])$"),
        "driver_events": driver_events(),
        "usb_data_enabled": number(shell("cat", control + "usb_data_enabled"), r"^([01])$"),
        "usb_lock_initial": usb_lock_initial(shell("cat", control + "usb_sl")),
        "usb_device_count": len(re.findall(r"^\d+-\d+(?:\.\d+)*$", usb, re.M)) if usb is not None else None,
        "mounted_public_volumes": len(re.findall(r"^public:\S+ mounted(?:_ro)? ", volumes, re.M))
                                  if volumes is not None else None,
        "recent_markers": markers(log, {
            "resolution_mismatch": r"DECON reports \d+x\d+ after requesting \d+x\d+",
            "restore_failed": r"Could not restore \d+x\d+ after failed mode change",
            "fingerprint_open_failed": r"Can't open fingerprint, error:",
            "fingerprint_callback_failed": r"Can't register fingerprint module callback, error:",
            "fingerprint_calibration_timeout": r"Capture ready wait: \d+ ms since calibration request \(timed out",
            "fingerprint_failed": r"ss_fingerprint_(?:enroll|authenticate)\b.*?failed",
        }),
    }


def modem(sim, airplane, radio, mapping=None):
    states = {"UNKNOWN", "ABSENT", "PIN_REQUIRED", "PUK_REQUIRED", "NETWORK_LOCKED",
              "READY", "NOT_READY", "PERM_DISABLED", "CARD_IO_ERROR", "CARD_RESTRICTED",
              "LOADED", "PRESENT"}
    mapped = None
    if mapping and "Logical SIM slot sub id mapping:" in mapping:
        mapped = len({slot for slot, sub in re.findall(
            r"^\s*Logical SIM slot ([01]): subId=(\d{1,10})$", mapping, re.M)
                      if int(sub) < 2147483647})
    return {
        "sim_states": [s if s in states else None for s in sim.split(",")[:2]] if sim else None,
        "mapped_slots": mapped,
        "airplane_mode": number(airplane, r"^([01])$"),
        # RadioConfig logs the numeric response once. RILRequest also logs the same
        # failure as a CommandException, so don't add that second line to the count.
        "recent_markers": markers(radio, {
            "preferred_data_error_38": r"\bSET_PREFERRED_DATA_MODEM error 38\b",
            "dds_retries_scheduled": r"onDdsSwitchResponse: Scheduling DDS switch retry",
            "dds_retries_sent": r"EVENT_MODEM_COMMAND_RETRY: resend modem command",
            "dds_idle_skips": r"onDdsSwitchResponse: skip DDS retry without active subscriptions",
            "dds_successes": r"onDdsSwitchResponse: DDS switch success",
        }),
    }


def crash_buffer(log):
    if log is None:
        return None
    counts = {"pixel_camera": 0, "unsupported_camera_provider": 0, "gboard": 0}
    # AndroidRuntime with -v raw. Attribute the cause only within its own fatal report.
    for block in re.split(r"(?m)^FATAL EXCEPTION:[^\n]*", log)[1:]:
        process = re.search(r"^Process: ([\w.]+)(?::[\w.]+)?, PID: \d+", block, re.M)
        if not process:
            continue
        if process[1] == PIXEL_CAMERA:
            counts["pixel_camera"] += 1
            if ("CameraContentProvider" in block
                    and "UnsupportedOperationException: Device is not recognized or not supported"
                    in block):
                counts["unsupported_camera_provider"] += 1
        elif process[1] == GBOARD:
            counts["gboard"] += 1
    return counts


def camera_package(value):
    if value is None:
        return None
    return {APERTURE: "aperture", PIXEL_CAMERA: "pixel_camera"}.get(value, "other")


def camera_handler(action):
    result = shell("cmd", "package", "resolve-activity", "--brief", "--user", "0",
                   "-a", "android.media.action." + action)
    if result == "No activity found":
        return "none"
    component = re.search(r"^([\w.]+)/([\w.$]+)$", result or "", re.M)
    if not component:
        return None
    if component[1] == "android" and component[2].endswith("ResolverActivity"):
        return "chooser"
    return camera_package(component[1])


def apps(packages, camera, gesture, crashes, log):
    versions = {key: number(packages, rf"^package:{re.escape(package)} versionCode:(\d{{1,10}})$")
                for key, package in (("aperture", APERTURE), ("pixel_camera", PIXEL_CAMERA),
                                     ("photos", PHOTOS), ("gboard", GBOARD))}
    bad_version = None
    if versions["pixel_camera"] is not None:
        info = (shell("dumpsys", "package", PIXEL_CAMERA) or "").split("Hidden system packages:")[0]
        version = re.search(r"^\s*versionName=(\S+)", info, re.M)
        if version:
            bad_version = version[1] == CAMERA_CRASH_VERSION
    return {
        "version_codes": versions,
        "reported_pixel_camera_version": bad_version,
        "camera_devices": number(camera, r"^Number of camera devices: (\d{1,3})$"),
        "camera_handler": camera_handler("STILL_IMAGE_CAMERA"),
        "secure_camera_handler": camera_handler("STILL_IMAGE_CAMERA_SECURE"),
        "gesture_override": "none" if gesture == "" else camera_package(gesture),
        "crash_buffer": crash_buffer(crashes),
        "recent_markers": markers(log, {
            "photos_camera_dependency_deaths": (
                r"Killing \d+:com\.google\.android\.apps\.photos[:/].*depends on provider "
                r"com\.google\.android\.GoogleCamera/"),
            "x_cached_binder_kills": (
                r"Killing \d+:com\.twitter\.android[:/].*excessive binder traffic during cached"),
            "protonvpn_cached_binder_kills": (
                r"Killing \d+:ch\.protonvpn\.android[:/].*excessive binder traffic during cached"),
            "camera_request_errors": (
                r"^.*(?:ExynosCamera|Camera3-Device).*\b(?:CAMERA3_MSG_)?ERROR_REQUEST\b"),
        }),
    }


def features(text):
    names = set(re.findall(r"^feature:([\w.]+)(?:=\d+)?$", text or "", re.M))
    if not names:
        return None
    return {key: name in names for key, name in {
        "camera_full": "android.hardware.camera.level.full",
        "camera_raw": "android.hardware.camera.capability.raw",
        "camera_concurrent": "android.hardware.camera.concurrent",
        "pixel_experience": "com.google.android.feature.PIXEL_EXPERIENCE",
        "hardware_keystore": "android.hardware.hardware_keystore",
        "strongbox": "android.hardware.strongbox_keystore",
        "device_id_attestation": "android.software.device_id_attestation",
        "device_unique_attestation": "android.hardware.device_unique_attestation",
        "app_attest_key": "android.hardware.keystore.app_attest_key",
    }.items()}


def attestation(log):
    # Build.*_FOR_ATTESTATION reads the explicit override, then the vendor field.
    # Check only non-unique product properties and return comparisons, never values.
    expected = {"brand": "samsung", "manufacturer": "samsung", "device": "p3s",
                "name": "p3sxxx", "model": "SM-G998B"}
    korean = dict(expected, name="p3sksx", model="SM-G998N")
    stock, stock_korean, consistent = {}, {}, {}
    for field, value in expected.items():
        vendor = shell("getprop", f"ro.product.vendor.{field}")
        override = shell("getprop", f"ro.product.{field}_for_attestation")
        stock[field] = vendor == value if vendor else None
        stock_korean[field] = vendor == korean[field] if vendor else None
        consistent[field] = (override in ("", "unknown", vendor)
                             if vendor and override is not None else None)

    def override_enabled(name):
        setting = shell("settings", "get", "system", f"spoof_{name}_enabled")
        if setting in ("0", "1"):
            return setting == "1"
        if setting == "null":
            default = shell("getprop", "ro.evolution.spoof." + name)
            if default in ("true", "false", "0", "1"):
                return default in ("true", "1")
            if default == "":
                return True  # Evolution X 17 framework default on the December release.
        return None

    return {
        "vendor_matches_sm_g998b": stock,
        "vendor_matches_sm_g998n": stock_korean,
        "attestation_matches_vendor": consistent,
        "keymaster_service": vendor_service("keymaster-4-0"),
        "strongbox_service": vendor_service("keymaster-4-0_strongbox"),
        "pif_enabled": override_enabled("pif"),
        "trickystore_enabled": override_enabled("trickystore"),
        "recent_markers": markers(log, {
            "tee_integrity_warning": r"Device is compromi[sz]ed: status=0, value=1\b",
            "swd_error_66": r"swd_key_attest\(\).*?-66\b",
            "cannot_attest_ids": r"\bCANNOT_ATTEST_IDS\b",
            "attestation_fallback": r"Hardware attestation unavailable, falling back to keybox",
            "replaced_certificates": r"Post processing successful\. Replacing certificates",
            "play_record_generated": r"Integrity key attestation record generated successfully",
        }),
    }


def recovery(variant):
    """Compare bootloader input with the intended build. Never request a credential."""
    model, firmware = {"p3s": ("SM-G998B", "G998BXXSJHZC2"),
                       "p3sks": ("SM-G998N", "G998NKSSCHZA9")}[variant]
    boot_model = shell("getprop", "ro.boot.em.model")
    loader = shell("getprop", "ro.boot.bootloader")
    device = shell("getprop", "ro.product.device")
    fox = shell("getprop", "ro.orangefox.boot")
    fox_variant = shell("getprop", "ro.orangefox.variant")
    notice = shell("head -n 1 /system/etc/ultrafox.txt")
    unlocked = shell("getprop", "twrp.user.0.decrypt")
    # Keep log lines, serials and storage paths on the phone. Return only fixed phrases.
    patterns = {
        "tee_not_ready": "Samsung TEEGRIS did not become ready in recovery",
        "keymaster_ready": "Samsung Keymaster 4[.]0 registered in recovery",
        "keymaster_timeout": "Samsung Keymaster 4[.]0 did not register",
        "keystore2_ready": "Recovery Keystore2 registered",
        "keystore2_timeout": "Recovery Keystore2 did not register",
        "unmount_error": "Cannot unmount /(vendor_dlkm|system_ext|product|odm|vendor) before installation",
    }
    phrases = "|".join(patterns.values())
    log = shell(f"test -r /tmp/recovery.log && {{ grep -Eo '{phrases}' /tmp/recovery.log "
                "|| test $? -eq 1; }")
    models = (model, model + "/DS") if variant == "p3s" else (model,)
    return {
        "expected_variant": variant,
        "boot_model_matches": boot_model in models if boot_model else None,
        "bootloader_matches": loader == firmware if loader else None,
        "product_is_p3s": device == "p3s" if device else None,
        "orangefox_running": fox == "1" if fox is not None else None,
        "orangefox_variant_matches": fox_variant == f"EvoX-{model}" if fox_variant else None,
        "image_label_matches": (notice.startswith(f"Experimental {model} ({variant}) only.")
                                if notice else None),
        "primary_user_unlocked": unlocked == "1" if unlocked in ("0", "1") else None,
        "recovery_markers": markers(log, patterns),
    }


def main(argv=()):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery", choices=("p3s", "p3sks"),
                        help="Check an already booted Ultra Fox recovery for this variant")
    args = parser.parse_args(argv)
    if args.recovery:
        report = recovery(args.recovery)
        if report["orangefox_running"] is None:
            sys.exit("Cannot read recovery properties. Select one authorized ADB device.")
        print(json.dumps(report, indent=2))
        return
    date = number(shell("getprop", "ro.build.date.utc"), r"^(\d{10})$")
    if date is None:
        sys.exit("Cannot read the build date. Select one authorized phone with ANDROID_SERIAL.")
    display = shell("dumpsys", "display")
    log = shell("logcat", "-b", "main", "-b", "system", "-d", "-t", "6000")
    report = {
        "build_date_utc_seconds": date,
        "hardware": hardware(display, log),
        "apps": apps(shell("cmd", "package", "list", "packages", "--show-versioncode",
                           "--user", "0"), shell("dumpsys", "media.camera"),
                     shell("cmd", "overlay", "lookup", "--user", "0", "com.android.systemui",
                           "com.android.systemui:string/config_cameraGesturePackage"),
                     shell("logcat", "-b", "crash", "-v", "raw", "-d", "-s", "AndroidRuntime:E"),
                     log),
        "features": features(shell("pm", "list", "features")),
        "attestation": attestation(log),
        "modem": modem(shell("getprop", "gsm.sim.state"),
                       shell("settings", "get", "global", "airplane_mode_on"),
                       shell("logcat", "-b", "radio", "-d", "-t", "6000"),
                       # Filter on the phone so ICCIDs and other isub details stay there.
                       shell("dumpsys isub | grep -E '^ *Logical SIM slot '")),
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
        "charging": charging(shell("dumpsys", "battery"),
                             shell("cmd", "battery", "get", "current_now"),
                             shell("cmd", "battery", "get", "current_average")),
        "since_charge": battery(shell("dumpsys", "batterystats", "-c", "--charged")),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
