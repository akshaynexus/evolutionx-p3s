# Remove system apps

The system partitions are read-only, even with root. This module hides apps instead, so disabling or removing it brings them back. Not tested on a phone.

You can often skip root: `adb shell pm uninstall -k --user 0 <package>` removes an app for your user, and `adb shell cmd package install-existing <package>` restores it.

1. KernelSU Next only: first install [meta-overlayfs](https://github.com/KernelSU-Modules-Repo/meta-overlayfs/releases/tag/v1.3.1) in the Manager and reboot. Without a metamodule, KernelSU mounts no module files. Magisk needs nothing extra.
2. Create `Download/debloat.txt` on the phone with one package name per line. List names with `adb shell pm list packages -s`. `#` starts a comment.
3. Install `debloat-module.zip` from the Manager's Modules page and reboot.

To change the list, edit the file and install the ZIP again.

Removing an app the system needs can stop the phone from booting. To recover, hold Volume Down during boot to start in safe mode, which disables modules, then remove this module.
