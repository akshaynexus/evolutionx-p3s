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
            "settings get system screen_brightness_mode": "1",
            "dumpsys display": f"""Display Devices: size=2
  DisplayDeviceInfo{{type VIRTUAL, owner {check.GEARHEAD} (uid 10040)}}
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

        def adb(args, **kwargs):
            self.assertEqual(args[:2], ["adb", "shell"])
            if args[2] == "logcat":
                self.assertIn("-d", args)
                self.assertNotIn("-c", args)
                result = ("nl80211: connect failed -22 secret-password\n"
                          "CTRL-EVENT-ASSOC-REJECT ssid=secret-network\n"
                          "CTRL-EVENT-CONNECTED aa:bb:cc:dd:ee:ff")
            else:
                result = data[" ".join(args[2:])]
            return subprocess.CompletedProcess(args, 0, stdout=result)

        run.side_effect = adb
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            check.main()
        for sensitive in ("secret", "aa:bb", "10222", "10333", "999999", check.GEARHEAD):
            self.assertNotIn(sensitive, out.getvalue())
        report = json.loads(out.getvalue())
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
        self.assertIsNone(check.call(None)["receiver_active"])
        self.assertIsNone(check.wifi(None, None)["recent_markers"])
        self.assertFalse(check.wifi("Wifi is not connected", "")["connected"])
        self.assertIsNone(check.battery(None)["google"])
        self.assertIsNone(check.projection(None, None, None, None)["virtual_display"])
        with patch("scripts.check_device.subprocess.run", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(SystemExit, "authorized phone"):
                check.main()

    def test_stub_and_disconnected_accessory(self):
        projection = check.projection("Display Devices: size=1\n  DisplayDeviceInfo{type INTERNAL}",
                                      "current_functions=ADB\nconfigured=false",
                                      "versionCode=12565520 minSdk=28", "")
        self.assertTrue(projection["dec24_stub"])
        for name in ("virtual_display", "usb_accessory", "usb_configured", "role_held"):
            self.assertFalse(projection[name])


if __name__ == "__main__":
    unittest.main()
