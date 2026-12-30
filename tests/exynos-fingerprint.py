#!/usr/bin/env python3
"""Run the 5.10 QBT driver against a fake PMIC, GPIO controller and SPI clocks."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def definition(text, name):
    start = text.index(name + "(")
    return text[start:text.index("\n}", start) + 2] + "\n"


stubs = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define ENABLE_SENSORS_FPRINT_SECURE
#define EPROBE_DEFER 517
#define IS_ERR(p) ((intptr_t)(p) < 0)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define pr_info(...)
#define pr_debug(...)
#define pr_err(...)
#define dev_err(...)
struct device { int of_node; };
struct platform_device { struct device dev; };
enum of_gpio_flags { OF_GPIO_ACTIVE_LOW = 1 };
struct gpio { int gpio, irq, active_low; };
struct boosting { int min_cpufreq_limit; };
struct qbt2000_drvdata {
    struct device *dev;
    struct gpio fw_ipc, fd_gpio;
    struct boosting *boosting;
    int ldogpio;
    const char *btp_vdd, *sensor_position, *model_info, *chipid;
    int *regulator_1p8;
    bool enabled_ldo, enabled_wuhb, enabled_ipc;
};
static int rail, provider, vote_error, delays, gpio_mask, irq_mask;
static int ipc_gpio = 3, wuhb_gpio = 1, ldo_gpio = -ENOENT;
#define of_get_named_gpio(node,name,index) (!strcmp(name,"qcom,ipc-gpio") ? ipc_gpio : ldo_gpio)
#define of_get_named_gpio_flags(node,name,index,flags) (*(flags)=0,wuhb_gpio)
#define of_property_read_string(node,k,v) (*(v)="VDD_BTP_1P8",0)
#define of_property_read_u32(...) (-ENOENT)
#define of_property_read_string_index(...) (-ENOENT)
#define gpio_is_valid(n) ((n)>=0)
#define GPIOF_IN 0
#define GPIOF_OUT_INIT_LOW 1
#define gpio_to_irq(n) ((n)+10)
#define gpio_set_value(...) assert(0)
#define INIT_WORK(...)
#define enable_irq_wake(...)
#define devm_request_any_context_irq(d,i,...) claim(&irq_mask,i)
#define devm_request_threaded_irq(d,i,...) claim(&irq_mask,i)
#define qbt2000_disable_wuhb(d) ((d)->enabled_wuhb=false)
#define qbt2000_disable_ipc(d) ((d)->enabled_ipc=false)
static int claim(int *mask, int n) {
    if (*mask & (1 << n)) return -EBUSY;
    *mask |= (1 << n);
    return 0;
}
static int devm_gpio_request_one(struct device *dev, int n, int f, const char *name) {
    return claim(&gpio_mask,n);
}
static int *devm_regulator_get_optional(struct device *dev, const char *name) {
    assert(!strcmp(name, "VDD_BTP_1P8"));
    return provider ? (int *)(intptr_t)provider : &rail;
}
static int regulator_set_load(int *r, int ua) {
    assert(r==&rail && ua==500000);
    return 0;
}
static int regulator_enable(int *r) {
    if (!vote_error) ++*r;
    return vote_error;
}
static int regulator_disable(int *r) {
    assert(*r>0);
    if (!vote_error) --*r;
    return vote_error;
}
static void usleep_range(int low, int high) {
    assert(low>=2000 && high>=low);
    ++delays;
}
struct spi_clk_setting {
    int *fp_spi_pclk, *fp_spi_sclk, spi_speed;
    bool enabled_clk;
};
static int awake, pclk, sclk, rate, fail;
#define __pm_stay_awake(p) (++awake)
#define __pm_relax(p) (--awake)
static int clk_prepare_enable(int *clock) {
    if (fail==(clock==&pclk ? 1 : 2)) return -EIO;
    ++*clock;
    return 0;
}
static void clk_disable_unprepare(int *clock) { assert(*clock==1); --*clock; }
static int clk_get_rate(int *clock) { return rate; }
static int clk_set_rate(int *clock, int requested) {
    if (fail==3) return -EIO;
    rate=requested;
    return 0;
}
"""

exercise = r"""
int main(void) {
    struct platform_device pdev = {0};
    struct boosting boost = {0};
    struct qbt2000_drvdata fp = {.dev=&pdev.dev, .boosting=&boost};
    ipc_gpio=-EPROBE_DEFER;
    assert(qbt2000_read_device_tree(&pdev, &fp)==-EPROBE_DEFER);
    ipc_gpio=3;
    wuhb_gpio=-EPROBE_DEFER;
    assert(qbt2000_read_device_tree(&pdev, &fp)==-EPROBE_DEFER);
    wuhb_gpio=1;
    ldo_gpio=-EPROBE_DEFER;
    assert(qbt2000_read_device_tree(&pdev, &fp)==-EPROBE_DEFER);
    ldo_gpio=-ENOENT;
    provider=-EPROBE_DEFER;
    assert(qbt2000_read_device_tree(&pdev, &fp)==-EPROBE_DEFER);
    provider=-ENODEV;
    assert(qbt2000_read_device_tree(&pdev, &fp)==-ENODEV);
    provider=0;
    assert(qbt2000_read_device_tree(&pdev, &fp)==0);
    assert(fp.regulator_1p8==&rail && !fp.enabled_ldo && !gpio_mask);
    assert(qbt2000_setup_fd_gpio_irq(&pdev, &fp)==0);
    assert(qbt2000_setup_ipc_irq(&pdev, &fp)==0);
    assert(gpio_mask == ((1<<1)|(1<<3)) && irq_mask == ((1<<11)|(1<<13)));
    assert(!fp.enabled_wuhb && !fp.enabled_ipc);

    // An existing consumer must retain its own power vote.
    rail=1;
    vote_error=-EIO;
    assert(qbt2000_power_control(&fp,true)==-EIO && !fp.enabled_ldo && rail==1 && !delays);
    vote_error=0;
    assert(!qbt2000_power_control(&fp,true) && fp.enabled_ldo && rail==2 && delays==1);
    assert(!qbt2000_power_control(&fp,true) && rail==2 && delays==1);
    vote_error=-EBUSY;
    assert(qbt2000_power_control(&fp,false)==-EBUSY && fp.enabled_ldo && rail==2);
    vote_error=0;
    assert(!qbt2000_power_control(&fp,false) && !fp.enabled_ldo && rail==1);
    assert(!qbt2000_power_control(&fp,false) && rail==1);

    struct spi_clk_setting clk = {.fp_spi_pclk=&pclk, .fp_spi_sclk=&sclk, .spi_speed=SPI_CLOCK_MAX};
    for (fail=1; fail<=3; fail++) {
        assert(spi_clk_enable(&clk)==-EIO);
        assert(!clk.enabled_clk && !pclk && !sclk && !awake);
    }
    fail=0;
    assert(!spi_clk_enable(&clk) && !spi_clk_enable(&clk));
    assert(clk.enabled_clk && pclk==1 && sclk==1 && awake==1 && rate==clk.spi_speed*4);
    assert(!spi_clk_disable(&clk) && !spi_clk_disable(&clk));
    assert(!clk.enabled_clk && !pclk && !sclk && !awake);
    puts("QBT deferred probe, IRQ ownership, power votes and secure SPI clock recovery passed");
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path)
    parser.add_argument("--reference", type=Path, help="Compare command numbers and event layout with the 5.4 driver")
    args = parser.parse_args()
    fp = args.kernel / "drivers/input/fingerprint"
    qbt = (fp / "qbt2000_common.c").read_text()
    header = (fp / "qbt2000_common.h").read_text()
    if args.reference:
        stable = (args.reference / "drivers/fingerprint/qbt2000_common.h").read_text()
        def user_interface(text):
            return text[text.index("#define QBT2000_DEV"):text.index("struct qbt2000_drvdata")]
        assert user_interface(header) == user_interface(stable), "QBT userspace protocol differs from 5.4"
        print("QBT commands and firmware events match the 5.4 driver", flush=True)
    lsi = (fp / "fingerprint_common_lsi.c").read_text()
    probe = definition(qbt, "static int qbt2000_probe")
    for supplier in ("qbt2000_read_device_tree", "spi_clk_register", "qbt2000_pinctrl_register",
                     "qbt2000_setup_fd_gpio_irq", "qbt2000_setup_ipc_irq", "fingerprint_register"):
        assert probe.index(supplier + "(") < probe.index("qbt2000_dev_register(")
    assert "rc = qbt2000_power_control(drvdata, data);" in definition(qbt, "static long qbt2000_ioctl")
    speed = next(line for line in header.splitlines()
                 if line.startswith("#define SPI_CLOCK_MAX "))
    source = stubs + speed + "\n"
    source += "".join(definition(qbt, "static int qbt2000_" + name) for name in
                             ("read_device_tree", "setup_fd_gpio_irq", "setup_ipc_irq", "power_control"))
    source += definition(lsi, "int spi_clk_enable") + definition(lsi, "int spi_clk_disable")
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "qbt"
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-Werror", "-x", "c", "-", "-o", binary],
                       input=source + exercise, text=True, check=True)
        subprocess.run([binary], check=True)


if __name__ == "__main__":
    main()
