#!/usr/bin/env python3
"""Exercise Samsung's OTG notification path with a simulated AOSP boot and USB adapter."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def definition(text, signature):
    start = text.index(signature)
    return text[start:text.index("\n}", start) + 2] + "\n"


# Stub only the workqueue and notifier boundary. Record a wait whose condition
# is false so the test can deliver the next event without blocking the process.
stubs = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#define pr_info(...)
#define pr_err(...)
#define notify_event_lock(...)
#define notify_event_unlock(...)
#define send_usb_restrict_uevent(...)
#define send_external_notify(...)
#define check_time_secure_restrict_cond(...) false
#define container_of(p,t,f) ((t*)((char*)(p) - offsetof(t,f)))
#define to_delayed_work(w) container_of(w,struct delayed_work,work)
struct work_struct { int unused; };
struct delayed_work { struct work_struct work; };
struct otg_booting_delay { struct delayed_work booting_work; unsigned long reserve_state; };
struct otg_notify { struct usb_notify *u_notify; int booting_delay_sec, booting_delay_sync_usb; };
struct usb_notify {
    struct otg_notify *o_notify;
    struct otg_booting_delay b_delay;
    struct { bool first_restrict; } udev;
    int lock_state, skip_possible_usb, allowlist_restricted;
};
int waits, wakes, deliveries, blocked;
#define wait_event_interruptible(q,ready) do { if (!(ready)) { waits++; return; } } while (0)
#define wake_up_interruptible(q) do { wakes++; } while (0)
#define set_notify_disable(a,b) do { blocked++; } while (0)
#define blocking_notifier_call_chain(a,b,c) do { assert(0); } while (0)
#define atomic_notifier_call_chain(a,b,c) do { if ((b)==NOTIFY_EVENT_HOST) deliveries++; } while (0)
static bool is_usb_sl_disabled(void) { return false; }
"""

exercise = r"""
int main(void) {
    struct usb_notify dev = {0};
    struct otg_notify port = {.u_notify=&dev, .booting_delay_sec=1};
    dev.o_notify = &port;
    if (usb_sl_enabled()) dev.lock_state = USB_NOTIFY_INIT_STATE;
    reserve_state_check(&dev.b_delay.booting_work.work);
    send_otg_notify(&port, NOTIFY_EVENT_HOST, 1);
    bool pending = dev.b_delay.reserve_state == NOTIFY_EVENT_HOST;
    printf("host notifications=%d pending=%d waits=%d wakes=%d\n", deliveries, pending, waits, wakes);
    if (pending) {
        assert(waits == 1 && !wakes && !deliveries);
        // Simulate the OS reporting a user unlock and resuming the waiting worker.
        dev.lock_state = USB_NOTIFY_UNLOCK;
        reserve_state_check(&dev.b_delay.booting_work.work);
    }
    assert(deliveries == 1 && !blocked);
    if (REQUIRE_IMMEDIATE) assert(!pending);
}
"""


def check(kernel, *, required):
    notify = kernel / "drivers/usb/notify"
    driver = (notify / "usb_notify.c").read_text()
    header = (kernel / "include/linux/usb_notify.h").read_text()
    helper = kernel / "include/linux" / ("workarounds.h" if required else "floppykernel.h")
    assert ".booting_delay_sec = 1," in (notify / "usb_notifier.c").read_text()
    assert "usb_sl_disable=0" in (kernel / "init/main.c").read_text()
    if required:
        config = (kernel / "arch/arm64/configs/exynos2100-unified_defconfig").read_text()
        assert "CONFIG_DEFAULT_SUPPORT_AOSP=y" in config
        assert "# CONFIG_DISABLE_LOCKSCREEN_USB_RESTRICTION is not set" in config
    source = stubs + "".join(definition(header, "enum " + name + " {") + ";\n"
                             for name in ("otg_notify_events", "otg_notify_evt_type", "usb_lock_state"))
    source += definition(helper.read_text(), "static inline bool is_aosp_mode(")
    source += definition((notify / "usb_notify_sysfs.h").read_text(), "static inline bool usb_sl_enabled(")
    source += "".join(definition(driver, name + "(") for name in (
        "static int check_event_type", "static void reserve_state_check", "void send_otg_notify"))
    print(kernel.name, flush=True)
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "otg"
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", f"-DREQUIRE_IMMEDIATE={int(required)}",
                        "-x", "c", "-", "-o", binary], input=source + exercise, text=True, check=True)
        subprocess.run([binary], check=True)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--compare", type=Path, help="Optional FloppyKernel 2.0 (5.10) source directory")
args = parser.parse_args()
check(Path(os.environ["EVO_ROOT"]) / "kernel/samsung/universal2100", required=True)
if args.compare:
    check(args.compare, required=False)
