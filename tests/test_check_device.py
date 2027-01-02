import contextlib
import io
import json
import subprocess
import unittest
from unittest.mock import patch

from scripts import check_device as check


class DeviceReport(unittest.TestCase):
    @patch("scripts.check_device.subprocess.run")
    def test_report_contains_only_selected_values(self, run):
        data = {
            "getprop ro.build.date.utc": "1798070400",
            "cat /proc/version": "Linux version 5.10.276-Floppy-v2.0.0-p3s (secret@secret-host) #1",
            "cut -d ' ' -f1 /proc/modules": "fp_qbt2000\nxhci_exynos\nusb_notifier\nsecret_module",
            "stat -c %a:%u:%g /dev/qbt2000_fd /dev/qbt2000_ipc": "660:1000:1000\n660:1000:1000",
            "ls -1 /dev | grep -E '^(null|qbt2000_fd|qbt2000_ipc|qbtspi|tzdev|tziwsock|tziwshmem)$'":
                "null\nqbt2000_fd\nqbt2000_ipc\ntzdev\ntziwsock\nsecret-node",
            "cat /sys/class/lcd/panel/display_mode":
                "pdm:0 1080x2400_60HS\ncpdm:0 1440x3200_120HS\ncpdm:4 1080x2400_120HS\npanel_mode:0",
            "getprop init.svc.vendor.fingerprint-default": "restarting",
            "getprop init.svc.vendor.usb_default": "secret-service",
            "cat /sys/class/typec/port0/data_role": "[host] device",
            "cat /sys/class/typec/port0/power_role": "source [sink]",
            "cat /sys/class/power_supply/otg/online": "1",
            "cat /sys/devices/virtual/usb_notify/usb_control/usb_data_enabled": "1",
            "cat /sys/devices/virtual/usb_notify/usb_control/usb_sl": "SKY_DEFAULT",
            "ls -1 /sys/bus/usb/devices": "1-0:1.0\n1-2\n1-2:1.0\n1-2.1\nusb1\nsecret",
            "sm list-volumes public": "public:8,1 mounted secret-id\npublic:8,2 unmounted secret-id",
            "dumpsys battery": "  Max charging voltage: 9000000\n  voltage: 4100\n  technology: secret",
            "cmd battery get current_now": "3000000",
            "cmd battery get current_average": "2750000",
            "getprop gsm.sim.state": "ABSENT,NOT_READY",
            "settings get global airplane_mode_on": "0",
            "dumpsys isub | grep -E '^ *Logical SIM slot '": "Logical SIM slot sub id mapping:",
            "settings get system spoof_pif_enabled": "null",
            "getprop ro.evolution.spoof.pif": "false",
            "settings get system spoof_trickystore_enabled": "1",
            "getprop init.svc.vendor.keymaster-4-0": "running",
            "getprop init.svc.vendor.keymaster-4-0_strongbox": "secret-service",
            "cmd package list packages --show-versioncode --user 0":
                f"package:{check.APERTURE} versionCode:37\n"
                f"package:{check.GBOARD} versionCode:123\n"
                f"package:{check.PHOTOS} versionCode:456\n"
                "package:secret.app versionCode:999999",
            "cmd package resolve-activity --brief --user 0 -a android.media.action.STILL_IMAGE_CAMERA":
                "priority=0\norg.lineageos.aperture/.CameraActivity",
            "cmd package resolve-activity --brief --user 0 -a android.media.action.STILL_IMAGE_CAMERA_SECURE":
                "secret.app/.SecretActivity",
            "cmd overlay lookup --user 0 com.android.systemui com.android.systemui:string/config_cameraGesturePackage":
                check.PIXEL_CAMERA,
            "pm list features": """feature:android.hardware.camera.capability.raw
feature:android.hardware.hardware_keystore=40
feature:android.hardware.device_unique_attestation.fake
feature:secret""",
            "dumpsys media.camera": "Number of camera devices: 6\nuser=secret",
            "settings get system screen_brightness_mode": "1",
            "dumpsys display": f"""Display Devices: size=2
  DisplayDeviceInfo{{type VIRTUAL, owner {check.GEARHEAD} (uid 10040)}}
  DisplayDeviceInfo{{"Built-in": uniqueId="secret-id", 1080 x 2400, modeId 5, type INTERNAL}}
  mLoadedFrom=/vendor/etc/displayconfig/display_port_129.xml
  mUseSoftwareAutoBrightnessConfig=true
  mHbmMode=off
  mAmbientLux=5000
  Automatic Brightness Controller State:
    mLightSensorEnabled=true
    mAmbientLux=1.5
    mAmbientLuxValid=true
    mScreenAutoBrightness=0.023""",
            "dumpsys audio": """- Actual mode = MODE_IN_COMMUNICATION
- Mode owner: secret-caller
- STREAM_VOICE_CALL:
   Max: 8
   streamVolume:7
   Devices: earpiece(1)
- STREAM_MUSIC:
   Max: 25
   Devices: speaker(2)""",
            "cmd wifi status": """Wifi is connected to secret-network
WifiInfo: SSID: secret-network, BSSID: aa:bb:cc:dd:ee:ff, Security type: 2, Frequency: 2412MHz""",
            "dumpsys wifi": """mConnectionEvents:
startTime=secret-time, SSID=secret-network, level2FailureCode=AUTHENTICATION_FAILURE, connectivityLevelFailureCode=NONE, level2FailureReason=AUTH_FAILURE_WRONG_PSWD, networkType=TYPE_WPA2, networkCreator=CREATOR_USER
startTime=secret-time, level2FailureCode=SECRET_CODE, networkType=TYPE_WPA3, networkCreator=CREATOR_USER
startTime=secret-time, level2FailureCode=NONE, networkType=TYPE_WPA3, CURRENTLY OPEN EVENT
mWifiLogProto.numSavedNetworks=1""",
            "dumpsys usb": """current_functions=[
    ACCESSORY
    ADB
]
current_functions_applied=true
configured=true
serial=secret-car""",
            f"dumpsys package {check.GEARHEAD}": """versionCode=17012345 minSdk=28
Hidden system packages:
  versionCode=12565520""",
            "cmd role get-role-holders --user 0 android.app.role.SYSTEM_AUTOMOTIVE_PROJECTION":
                check.GEARHEAD,
            "dumpsys batterystats -c --charged": f"""9,0,i,uid,10222,{check.PACKAGES['launcher']}
9,0,i,uid,10333,{check.PACKAGES['google']}
9,0,l,bt,1,3456000,10000,4000000
9,0,l,pws,5000,400.4,390,410
9,10222,l,cpu,1100,200,0
9,10222,l,pwi,uid,34.25,0,0,0
9,10333,l,awl,500,450
9,10333,l,wl,secret-tag,100,10
9,10001,l,cpu,999999,999999,0""",
        }
        for name, value in {"brand": "samsung", "device": "p3s", "model": "SM-G998B",
                            "manufacturer": "samsung", "name": "p3sxxx"}.items():
            data[f"getprop ro.product.vendor.{name}"] = value
            data[f"getprop ro.product.{name}_for_attestation"] = "secret-id" if name == "name" else ""

        def adb(args, **kwargs):
            self.assertEqual(args[:2], ["adb", "shell"])
            if args[2].startswith("logcat -b kernel "):
                self.assertIn("| grep -Eo ", args[2])
                result = ("QBT2000 ready, secure=1\nreserve_state_check booting delay finished\n"
                          "exynos_set_host USB_HOST_ATTACHED\nexynos_set_host USB_HOST_DETACHED\n"
                          "exynos_set_host USB_HOST_ATTACHED\nsecret-adapter")
            elif args[2] == "logcat":
                self.assertIn("-d", args)
                self.assertNotIn("-c", args)
                if "radio" in args:
                    result = """RadioConfigResponse: [123] SET_PREFERRED_DATA_MODEM error 38
RILJ: [123]< SET_PREFERRED_DATA_MODEM error: CommandException: INTERNAL_ERR
RadioConfigResponse: [122] SET_PREFERRED_DATA_MODEM error 380
RadioConfigResponse: [121] OTHER_COMMAND error 38
PhoneSwitcher: onDdsSwitchResponse: Scheduling DDS switch retry
PhoneSwitcher: EVENT_MODEM_COMMAND_RETRY: resend modem command on phone 0
PhoneSwitcher: onDdsSwitchResponse: skip DDS retry without active subscriptions
PhoneSwitcher: onDdsSwitchResponse: DDS switch success on phoneId = 1
secret-IMSI 999999"""
                elif "crash" in args:
                    self.assertIn("raw", args)
                    result = f"""FATAL EXCEPTION: main
Process: {check.PIXEL_CAMERA}, PID: 999999
Unable to get provider CameraContentProvider
Caused by: java.lang.UnsupportedOperationException: Device is not recognized or not supported
secret-stack"""
                elif "WifiMonitor:D" in args:
                    result = ("nl80211: connect failed -22 secret-password\n"
                              "CTRL-EVENT-ASSOC-REJECT ssid=secret-network\n"
                              "CTRL-EVENT-CONNECTED aa:bb:cc:dd:ee:ff")
                else:
                    result = """Device is compromized: status=0, value=1
swd_key_attest() returns -66
CANNOT_ATTEST_IDS secret-key
Hardware attestation unavailable, falling back to keybox
Post processing successful. Replacing certificates.
Finsky: Integrity key attestation record generated successfully.
Killing 321:com.google.android.apps.photos/u0a222 (adj 900): depends on provider com.google.android.GoogleCamera/.CameraContentProvider
Killing 322:com.twitter.android/u0a333 (adj 900): excessive binder traffic during cached
Killing 323:ch.protonvpn.android:service/u0a321 (adj 900): excessive binder traffic during cached
ExynosCamera: CAMERA3_MSG_ERROR_REQUEST secret-frame
DECON reports 1440x3200 after requesting 1080x2400
Can't open fingerprint, error: secret-init
Can't register fingerprint module callback, error: secret-callback
Capture ready wait: 5000 ms since calibration request (timed out, continuing)
Capture ready wait: 132 ms since calibration request
ss_fingerprint_authenticate failed secret-template"""
            else:
                result = data[" ".join(args[2:])]
            return subprocess.CompletedProcess(args, 0, stdout=result)

        run.side_effect = adb
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            check.main()
        for sensitive in ("secret", "aa:bb", "10222", "10333", "999999", check.GEARHEAD,
                          check.PIXEL_CAMERA, check.PHOTOS, "SM-G998B", "u0a"):
            self.assertNotIn(sensitive, out.getvalue())
        report = json.loads(out.getvalue())
        hw = report["hardware"]
        self.assertEqual(hw["kernel_version"], "5.10.276")
        self.assertIs(hw["experimental_510"], True)
        self.assertEqual(hw["listed_modules"], ["fp_qbt2000", "usb_notifier", "xhci_exynos"])
        self.assertIs(hw["qbt_permissions_match"], True)
        self.assertEqual(hw["resolution"], {"android": "1080x2400", "panel": "1440x3200", "match": False})
        self.assertEqual(hw["fingerprint_service"], "restarting")
        self.assertEqual(hw["visible_qbt_nodes"], ["qbt2000_fd", "qbt2000_ipc"])
        self.assertEqual(hw["visible_tee_nodes"], ["tzdev", "tziwsock"])
        self.assertIsNone(hw["usb_service"])
        self.assertEqual(hw["usb_data_role"], "host")
        self.assertEqual(hw["usb_power_role"], "sink")
        self.assertEqual(hw["otg_online"], 1)
        self.assertEqual(hw["driver_events"], {"secure_qbt_probe": 1, "sensor_power_error": 0,
                                               "usb_delay_finished": 1, "host_attach": 2, "host_detach": 1})
        self.assertEqual(hw["usb_data_enabled"], 1)
        self.assertIs(hw["usb_lock_initial"], True)
        self.assertEqual(hw["usb_device_count"], 2)
        self.assertEqual(hw["mounted_public_volumes"], 1)
        self.assertEqual(hw["recent_markers"], {"resolution_mismatch": 1, "restore_failed": 0,
                                               "fingerprint_open_failed": 1, "fingerprint_callback_failed": 1,
                                               "fingerprint_calibration_timeout": 1,
                                               "fingerprint_failed": 1})
        self.assertEqual(report["charging"], {
            "current_now_ua": 3_000_000, "current_average_ua": 2_750_000,
            "battery_voltage_mv": 4100, "net_battery_power_w": 12.3,
        })
        self.assertEqual(report["modem"]["sim_states"], ["ABSENT", "NOT_READY"])
        self.assertEqual(report["modem"]["mapped_slots"], 0)
        self.assertEqual(report["modem"]["airplane_mode"], 0)
        self.assertEqual(set(report["modem"]["recent_markers"].values()), {1})
        self.assertEqual(report["apps"]["camera_devices"], 6)
        self.assertEqual(report["apps"]["camera_handler"], "aperture")
        self.assertEqual(report["apps"]["secure_camera_handler"], "other")
        self.assertEqual(report["apps"]["gesture_override"], "pixel_camera")
        self.assertEqual(report["apps"]["version_codes"],
                         {"aperture": 37, "gboard": 123, "pixel_camera": None, "photos": 456})
        self.assertIsNone(report["apps"]["reported_pixel_camera_version"])
        self.assertEqual(report["apps"]["crash_buffer"]["unsupported_camera_provider"], 1)
        self.assertEqual(set(report["apps"]["recent_markers"].values()), {1})
        self.assertTrue(report["features"]["hardware_keystore"])
        self.assertFalse(report["features"]["device_unique_attestation"])
        self.assertTrue(report["features"]["camera_raw"])
        attestation = report["attestation"]
        self.assertEqual(attestation["keymaster_service"], "running")
        self.assertTrue(attestation["trickystore_enabled"])
        self.assertFalse(attestation["pif_enabled"])
        self.assertIsNone(attestation["strongbox_service"])
        self.assertTrue(all(attestation["vendor_matches_sm_g998b"].values()))
        self.assertFalse(attestation["vendor_matches_sm_g998n"]["name"])
        self.assertTrue(attestation["attestation_matches_vendor"]["model"])
        self.assertFalse(attestation["attestation_matches_vendor"]["name"])
        self.assertEqual(set(attestation["recent_markers"].values()), {1})
        self.assertEqual(report["brightness"]["lux"], 1.5)
        self.assertEqual(report["brightness"]["panel_port"], 129)
        self.assertEqual(report["brightness"]["high_brightness_mode"], "off")
        self.assertEqual(report["call"], dict(mode="IN_COMMUNICATION", receiver_active=True,
                                              volume=7, max=8))
        self.assertEqual(report["wifi"]["frequency_mhz"], 2412)
        self.assertEqual(report["wifi"]["security_type"], 2)
        self.assertEqual(report["wifi"]["recent_markers"]["assoc_rejected"], 1)
        self.assertEqual(report["wifi"]["recent_markers"]["invalid_argument"], 1)
        first, second = report["wifi"]["recent_attempts"]
        self.assertEqual((first["security"], first["level2FailureReason"]),
                         ("WPA2", "AUTH_FAILURE_WRONG_PSWD"))
        self.assertIsNone(second["level2FailureCode"])
        self.assertNotIn("SECRET_CODE", out.getvalue())
        self.assertEqual(report["since_charge"]["launcher"]["estimated_mah"], 34.25)
        self.assertEqual(report["since_charge"]["google"]["background_partial_wake_ms"], 450)
        self.assertEqual(report["since_charge"]["total_estimated_mah"], 400.4)
        self.assertIsNone(report["since_charge"]["google"]["user_cpu_ms"])
        self.assertTrue(report["projection"]["usb_accessory"])
        self.assertTrue(report["projection"]["virtual_display"])
        self.assertTrue(report["projection"]["role_held"])
        self.assertFalse(report["projection"]["dec24_stub"])

    def test_failed_or_unavailable_services(self):
        self.assertIs(check.qbt_permissions("660:1000:1000\n600:0:0"), False)
        self.assertIsNone(check.qbt_permissions("660:1000:1000"))
        self.assertIsNone(check.qbt_permissions("permission denied\nsecret"))
        self.assertIsNone(check.features("Permission denied"))
        self.assertIsNone(check.modem(None, "", None)["recent_markers"])
        self.assertIsNone(check.crash_buffer(None))
        with patch.object(check, "shell", return_value=None):
            hw = check.hardware(None, None)
            self.assertTrue(all(x is None for x in hw.pop("resolution").values()))
            self.assertTrue(all(x is None for x in hw.values()))
            apps = check.apps(None, None, None, None, None)
            self.assertIsNone(apps["camera_handler"])
            self.assertIsNone(apps["gesture_override"])
            self.assertIsNone(check.attestation(None)["attestation_matches_vendor"]["model"])
        self.assertIsNone(check.call(None)["receiver_active"])
        self.assertIsNone(check.wifi(None, None)["recent_markers"])
        self.assertFalse(check.wifi("Wifi is not connected", "")["connected"])
        self.assertIsNone(check.battery(None)["google"])
        self.assertIsNone(check.projection(None, None, None, None)["virtual_display"])
        with patch("scripts.check_device.subprocess.run", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(SystemExit, "authorized phone"):
                check.main()

    def test_missing_driver_reads_and_other_kernel_releases(self):
        with patch.object(check, "shell", return_value=None) as shell:
            hw = check.hardware(None, None)
            for key in ("kernel_version", "experimental_510", "driver_events", "otg_online", "qbt_permissions_match"):
                self.assertIsNone(hw[key])
            for release in ("5.4.305-Floppy-V", "5.10.276-Floppy-v2.0.0", "5.10.276-Floppy-v2.0.0-p3s-extra"):
                shell.side_effect = lambda *cmd: f"Linux version {release} (test)" if cmd == ("cat", "/proc/version") else None
                self.assertIs(check.hardware(None, None)["experimental_510"], False)

    def test_current_panel_mode_and_otg_without_exposing_device_strings(self):
        for state in ("SUNNY_WORK_MODE", "CLOUDY_WORK_MODE", "RAINY_RESTRICT_MODE"):
            self.assertIs(check.usb_lock_initial(state), False)
        self.assertIsNone(check.usb_lock_initial("SKY_DEFAULT secret"))
        display = ('DisplayDeviceInfo{"External": uniqueId="private", 1440 x 3200, modeId 1, type EXTERNAL}\n'
                   'DisplayDeviceInfo{"Internal": uniqueId="local:123", 720 x 1600, modeId 9, type INTERNAL}')
        panel = "cpdm:8 720x1600_60HS_120HS_TE_SW_SKIP_1\npanel_mode:8"
        self.assertTrue(check.display_modes(display, panel)["match"])
        self.assertIsNone(check.display_modes(display, "pdm:8 720x1600_60HS\npanel_mode:8")["match"])
        self.assertIsNone(check.display_modes(display, "cpdm:8 private_secret\npanel_mode:8")["panel"])
        with patch.object(check, "shell", side_effect=["host [device]", "[source]", "private", "[host] [device]"]):
            self.assertEqual(check.typec_role("data_role", ("host", "device")), "device")
            self.assertEqual(check.typec_role("power_role", ("source", "sink")), "source")
            self.assertIsNone(check.typec_role("power_role", ("source", "sink")))
            self.assertIsNone(check.typec_role("data_role", ("host", "device")))

    def test_korean_vendor_comparison_does_not_print_identifiers(self):
        vendor = {"brand": "samsung", "device": "p3s", "model": "SM-G998N",
                  "name": "p3sksx", "manufacturer": "samsung"}

        def prop(*args):
            if args[0] == "getprop" and args[1].startswith("ro.product.vendor."):
                return vendor[args[1].split(".")[-1]]
            return ""

        with patch.object(check, "shell", side_effect=prop):
            report = check.attestation(None)
        self.assertTrue(all(report["vendor_matches_sm_g998n"].values()))
        self.assertFalse(report["vendor_matches_sm_g998b"]["model"])
        self.assertTrue(all(report["attestation_matches_vendor"].values()))
        self.assertNotIn("p3sksx", json.dumps(report))

    def test_charging_respects_units_and_direction(self):
        for current, watts in ((3000, 0.0123), (3_000_000, 12.3), (-500_000, -2.05), (0, 0)):
            with self.subTest(current=current):
                report = check.charging("  voltage: 4100", str(current), "-10000")
                self.assertEqual(report["current_now_ua"], current)
                self.assertEqual(report["current_average_ua"], -10000)
                self.assertEqual(report["net_battery_power_w"], watts)

    def test_charging_unavailable_values_stay_unknown(self):
        for value in (None, "unsupported", "-2147483648", "2147483648", "3000000\nsecret"):
            with self.subTest(value=value):
                report = check.charging("  voltage: 4100", value, value)
                self.assertIsNone(report["current_now_ua"])
                self.assertIsNone(report["current_average_ua"])
                self.assertIsNone(report["net_battery_power_w"])
        for state in (None, "  Max charging voltage: 9000000", "voltage: 0", "voltage: 4100 secret"):
            report = check.charging(state, "3000000", None)
            self.assertIsNone(report["battery_voltage_mv"])
            self.assertIsNone(report["net_battery_power_w"])

    def test_recovery_summary_is_read_only_and_model_specific(self):
        raw = ("private Samsung Keymaster 4.0 registered in recovery\n"
               "Recovery Keystore2 registered\n"
               "Cannot unmount /vendor_dlkm before installation: private-error\n"
               "Cannot unmount /product before installation: private-error\n")

        def adb(*args):
            if args[0].startswith("test -r "):
                self.assertIn("grep -Eo", args[0])
                cmd = args[0].replace("/tmp/recovery.log", "/dev/stdin")
                filtered = subprocess.run(["sh", "-c", cmd], input=raw, text=True,
                                          capture_output=True, check=True).stdout
                self.assertNotIn("private", filtered)
                return filtered.strip()
            if args == ("head -n 1 /system/etc/ultrafox.txt",):
                return "Experimental SM-G998N (p3sks) only. private"
            self.assertEqual(args[0], "getprop")
            return {"ro.boot.em.model": "SM-G998N", "ro.boot.bootloader": "G998NKSSCHZA9",
                    "ro.product.device": "p3s", "ro.orangefox.boot": "1",
                    "ro.orangefox.variant": "EvoX-SM-G998N",
                    "twrp.user.0.decrypt": "0"}[args[1]]

        with patch.object(check, "shell", side_effect=adb), contextlib.redirect_stdout(io.StringIO()) as output:
            check.main(["--recovery", "p3sks"])
            wrong = check.recovery("p3s")
        report = json.loads(output.getvalue())
        for key in ("boot_model_matches", "bootloader_matches", "image_label_matches",
                    "orangefox_variant_matches"):
            self.assertTrue(report[key])
            self.assertFalse(wrong[key])
        self.assertFalse(report["primary_user_unlocked"])
        self.assertTrue(report["product_is_p3s"])
        self.assertEqual(report["recovery_markers"]["keymaster_ready"], 1)
        self.assertEqual(report["recovery_markers"]["unmount_error"], 2)
        self.assertNotIn("G998N", output.getvalue())
        self.assertNotIn("private", output.getvalue())

    def test_recovery_missing_data_and_dual_sim_model(self):
        with patch.object(check, "shell", return_value=None), self.assertRaises(SystemExit):
            check.main(["--recovery", "p3s"])
        with patch.object(check, "shell", side_effect=["SM-G998B/DS", "", "p3s", "1",
                                                        "", None, "1", None]):
            report = check.recovery("p3s")
        self.assertTrue(report["boot_model_matches"])
        self.assertTrue(report["primary_user_unlocked"])
        for key in ("bootloader_matches", "image_label_matches", "orangefox_variant_matches",
                    "recovery_markers"):
            self.assertIsNone(report[key])

    def test_crashes_are_grouped_by_fatal_exception(self):
        def fatal(package, reason):
            return f"FATAL EXCEPTION: main\nProcess: {package}, PID: 12\n{reason}\n"

        unsupported = "UnsupportedOperationException: Device is not recognized or not supported"
        crash = fatal(check.PIXEL_CAMERA, "CameraContentProvider\n" + unsupported)
        data = (crash * 19 + fatal(check.PIXEL_CAMERA, "CameraContentProvider")
                + fatal(check.GBOARD + ":service", unsupported) * 15
                + fatal(check.PIXEL_CAMERA + "Port", "CameraContentProvider\n" + unsupported))
        self.assertEqual(check.crash_buffer(data), {
            "pixel_camera": 20, "unsupported_camera_provider": 19, "gboard": 15})
        self.assertEqual(check.crash_buffer("")["gboard"], 0)

    def test_active_camera_version_and_default_chooser(self):
        info = f"versionName={check.CAMERA_CRASH_VERSION}\nHidden system packages:\nversionName=9.6"
        with patch.object(check, "shell", side_effect=[
                info, "android/com.android.internal.app.ResolverActivity", "No activity found"]):
            apps = check.apps(f"package:{check.PIXEL_CAMERA} versionCode:123", "", "", "", "")
        self.assertTrue(apps["reported_pixel_camera_version"])
        self.assertEqual(apps["gesture_override"], "none")
        self.assertEqual(apps["camera_handler"], "chooser")
        self.assertEqual(apps["secure_camera_handler"], "none")

    def test_radio_counts_and_redaction(self):
        lines = "RadioConfigResponse: SET_PREFERRED_DATA_MODEM error 38 (INTERNAL_ERR)\n" * 352
        mapping = "Logical SIM slot sub id mapping:\n  Logical SIM slot 0: subId=2345"
        result = check.modem("READY,secret,extra", "secret", lines, mapping)
        self.assertEqual(result["recent_markers"]["preferred_data_error_38"], 352)
        self.assertEqual(result["sim_states"], ["READY", None])
        self.assertEqual(result["mapped_slots"], 1)
        self.assertNotIn("2345", json.dumps(result))
        self.assertNotIn("secret", json.dumps(result))

    def test_stub_and_disconnected_accessory(self):
        projection = check.projection("Display Devices: size=1\n  DisplayDeviceInfo{type INTERNAL}",
                                      "current_functions=ADB\nconfigured=false",
                                      "versionCode=12565520 minSdk=28", "")
        self.assertTrue(projection["dec24_stub"])
        for name in ("virtual_display", "usb_accessory", "usb_configured", "role_held"):
            self.assertFalse(projection[name])


if __name__ == "__main__":
    unittest.main()
