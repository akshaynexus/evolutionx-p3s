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
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#define PAGE_SIZE 4096
#define kzalloc(s,f) calloc(1,s)
#define kfree(p) free(p)
#define test_bit(i,p) (*(p) & (1UL << (i)))
#define set_bit(i,p) (*(p) |= 1UL << (i))
#define clear_bit(i,p) (*(p) &= ~(1UL << (i)))
struct usb_notify_dev {
    struct otg_notify *o_notify;
    unsigned long usb_data_enabled;
    void (*set_disable)(struct usb_notify_dev *, int);
};
struct device { struct usb_notify_dev *data; };
struct device_attribute { int unused; };
#define dev_get_drvdata(d) ((d)->data)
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
struct otg_notify { struct usb_notify *u_notify; int booting_delay_sec, booting_delay_sync_usb, disable_control; };
struct usb_notify {
    struct otg_notify *o_notify;
    struct otg_booting_delay b_delay;
    struct { bool first_restrict; int secure_lock; unsigned long disable_state; } udev;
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
static int policy_calls, policy;
static void set_policy(struct usb_notify_dev *dev, int type) {
    ++policy_calls;
    policy = type;
    // Deliver the policy change synchronously instead of scheduling the workqueue.
    apply_disable(dev->o_notify, NOTIFY_EVENT_ALL_DISABLE, type == NOTIFY_BLOCK_TYPE_ALL);
}

int main(void) {
    struct usb_notify dev = {0};
    struct otg_notify port = {.u_notify=&dev, .booting_delay_sec=1, .disable_control=1};
    dev.o_notify = &port;
    setup_lock_state(&dev);
    assert((dev.udev.secure_lock == USB_NOTIFY_INIT_STATE) == usb_sl_enabled());
    assert((dev.lock_state == USB_NOTIFY_INIT_STATE) == usb_sl_enabled());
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
    if (ONE_UI) assert(pending);
    if (REQUIRE_IMMEDIATE && !ONE_UI) {
        assert(!pending && !waits && !usb_sl_enabled());
        // An adapter already connected during boot must also be delivered once.
        port.booting_delay_sec = 1;
        send_otg_notify(&port, NOTIFY_EVENT_HOST, 1);
        assert(deliveries == 1);
        reserve_state_check(&dev.b_delay.booting_work.work);
        assert(deliveries == 2 && !waits && !blocked);

        port.booting_delay_sec = 1;
        send_otg_notify(&port, NOTIFY_EVENT_HOST, 1);
        send_otg_notify(&port, NOTIFY_EVENT_HOST, 0);
        reserve_state_check(&dev.b_delay.booting_work.work);
        assert(deliveries == 2 && !waits && !blocked);
    }

    // Android's USB HAL writes this sysfs attribute independently of usb_sl.
    struct usb_notify_dev udev = {.o_notify=&port, .usb_data_enabled=1, .set_disable=set_policy};
    struct device device = {.data=&udev};
    assert(!check_block_event(&port, NOTIFY_EVENT_HOST));
    assert(usb_data_enabled_store(&device, NULL, "0", 1) == 1);
    assert(!udev.usb_data_enabled && policy == NOTIFY_BLOCK_TYPE_ALL && policy_calls == 1);
    assert(check_block_event(&port, NOTIFY_EVENT_HOST) && check_block_event(&port, NOTIFY_EVENT_VBUS));
    assert(usb_data_enabled_store(&device, NULL, "bad", 3) < 0);
    assert(!udev.usb_data_enabled && policy_calls == 1);
    assert(check_block_event(&port, NOTIFY_EVENT_HOST));
    assert(usb_data_enabled_store(&device, NULL, "1", 1) == 1);
    assert(udev.usb_data_enabled && policy == NOTIFY_BLOCK_TYPE_NONE && policy_calls == 2);
    assert(!check_block_event(&port, NOTIFY_EVENT_HOST) && !check_block_event(&port, NOTIFY_EVENT_VBUS));
}
"""


def check(kernel, *, required, modern=False):
    notify = kernel / "drivers/usb/notify"
    driver = (notify / "usb_notify.c").read_text()
    header = (kernel / "include/linux/usb_notify.h").read_text()
    helper = kernel / "include/linux" / ("floppykernel.h" if modern else "workarounds.h")
    assert ".booting_delay_sec = 1," in (notify / "usb_notifier.c").read_text()
    assert "usb_sl_disable=0" in (kernel / "init/main.c").read_text()
    if required:
        name = "vendor/p3s.config" if modern else "exynos2100-unified_defconfig"
        config = (kernel / "arch/arm64/configs" / name).read_text()
        assert "CONFIG_DEFAULT_SUPPORT_AOSP=y" in config
        assert "# CONFIG_DISABLE_LOCKSCREEN_USB_RESTRICTION is not set" in config
    source = stubs + "".join(definition(header, "enum " + name + " {") + ";\n"
                             for name in ("otg_notify_events", "otg_notify_evt_type", "usb_lock_state",
                                          "otg_notify_block_type"))
    source += "#if ONE_UI\nstatic bool is_aosp_mode(void) { return false; }\n#else\n"
    source += definition(helper.read_text(), "static inline bool is_aosp_mode(")
    source += "#endif\n"
    source += definition((notify / "usb_notify_sysfs.h").read_text(), "static inline bool usb_sl_enabled(")
    source += definition((notify / "usb_notify_sysfs.c").read_text(), "static ssize_t usb_data_enabled_store(")
    # Run both initializers from set_otg_notify, including any real AOSP guards.
    setup = definition(driver, "int set_otg_notify(").splitlines()
    source += "static void setup_lock_state(struct usb_notify *u_notify) {\n"
    for field in ("udev.secure_lock", "lock_state"):
        assignment = f"u_notify->{field} = USB_NOTIFY_INIT_STATE;"
        at, = [i for i, line in enumerate(setup) if line.strip() == assignment]
        if setup[at - 1].strip() == "if (usb_sl_enabled())":
            source += setup[at - 1] + "\n"
        source += setup[at] + "\n"
    source += "}\n"
    source += "".join(definition(driver, name + "(") for name in (
        "static int check_event_type", "static bool check_block_event",
        "static void reserve_state_check", "void send_otg_notify"))
    handler = definition(driver, "static void otg_notify_state(")
    start = handler.index("case NOTIFY_EVENT_ALL_DISABLE:")
    end = handler.index("case NOTIFY_EVENT_HOST_DISABLE:", start)
    source += """static void apply_disable(struct otg_notify *n, int event, int enable) {
        struct usb_notify *u_notify = n->u_notify;
        switch (event) {
    """ + handler[start:end] + """
        default: assert(0);
        }
    no_save_event: return;
    }
    """
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "otg"
        for one_ui in (0, 1):
            print(kernel.name, "One UI" if one_ui else "AOSP", flush=True)
            subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", f"-DREQUIRE_IMMEDIATE={int(required)}",
                            f"-DONE_UI={one_ui}", "-x", "c", "-", "-o", binary],
                           input=source + exercise, text=True, check=True)
            subprocess.run([binary], check=True)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--compare", type=Path, help="Optional FloppyKernel 2.0 (5.10) source directory")
parser.add_argument("--require-510", type=Path, help="Require the experimental 5.10 AOSP path to pass")
args = parser.parse_args()
check(Path(os.environ["EVO_ROOT"]) / "kernel/samsung/universal2100", required=True)
if args.compare:
    check(args.compare, required=False, modern=True)
if args.require_510:
    check(args.require_510, required=True, modern=True)
