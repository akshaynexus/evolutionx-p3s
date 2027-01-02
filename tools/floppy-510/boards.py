#!/usr/bin/env python3
"""Validate revision tables and the effective USB and QBT wiring after overlay application."""
import argparse
import ctypes as ct
from pathlib import Path
import struct

MODELS = {"p3s": "EUR_OPENX", "p3sks": "KOR_SINGLEX"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def entries(table):
    require(len(table) >= 32, "Truncated DT table")
    magic, size, header, stride, count, start, page, version = struct.unpack_from(">8I", table)
    require((magic, header, stride, start, page, version) == (0xD7B7AB1E, 32, 32, 32, 2048, 0),
            "Unexpected Samsung DT table header")
    end = start + count * stride
    require(end <= size <= len(table) and 1 <= count <= 9, "Invalid DT table bounds")
    for index in range(count):
        at = start + stride * index
        length, offset = struct.unpack_from(">II", table, at)
        require(offset == end and length >= 40 and offset + length <= size, "Invalid DT entry")
        blob = table[offset:offset + length]
        require(struct.unpack_from(">II", blob) == (0xD00DFEED, length), "Invalid FDT size")
        yield table[at + 8:at + stride], blob
        end = offset + length
    require(end == size, "Unexpected data in DT table")


class Tree:
    """Use Android's libfdt to resolve both local and base-tree references."""

    def __init__(self, lib, data):
        self.lib = lib
        self.data = ct.create_string_buffer(data)
        require(lib.fdt_check_header(self.data) == 0, "Invalid FDT header")

    def merged(self, overlay):
        result = ct.create_string_buffer(4 * 1024 * 1024)
        require(self.lib.fdt_open_into(self.data, result, len(result)) == 0, "Cannot expand DTB")
        require(self.lib.fdt_overlay_apply(result, overlay.data) == 0, "Incompatible DTBO and base DTB")
        return Tree(self.lib, result.raw[:struct.unpack_from(">I", result, 4)[0]])

    def node(self, path):
        return self.lib.fdt_path_offset(self.data, path.encode())

    def prop(self, path, key):
        offset = self.node(path)
        require(offset >= 0, f"Missing {path}")
        length = ct.c_int()
        value = self.lib.fdt_getprop(self.data, offset, key.encode(), ct.byref(length))
        require(value and length.value >= 0, f"Missing {path}/{key}")
        return ct.string_at(value, length.value)

    def check(self, path, key, *values):
        expected = b"".join(v.encode() + b"\0" if isinstance(v, str) else struct.pack(">I", v)
                            for v in values)
        require(self.prop(path, key) == expected, f"Incorrect {path}/{key}")

    def ref(self, path):
        return struct.unpack(">I", self.prop(path, "phandle"))[0]

    def absent(self, path, key):
        length = ct.c_int()
        value = self.lib.fdt_getprop(self.data, self.node(path), key.encode(), ct.byref(length))
        # libfdt returns -FDT_ERR_NOTFOUND for a missing property.
        require(not value and length.value == -1, f"Unexpected {path}/{key} or invalid node")


def check_hardware(tree, variant, rev):
    usb = "/usb@10E00000"
    tree.check("/usb_notifier", "compatible", "samsung,usb-notifier")
    tree.check("/usb_notifier", "udc", tree.ref(usb))
    tree.absent("/usb_notifier", "samsung,unsupport-disable-usb")
    tree.check(usb, "compatible", "samsung,exynos-dwusb")
    tree.check(usb + "/dwc3", "compatible", "synopsys,dwc3")
    for node in (usb, usb + "/dwc3", "/usb_notifier"):
        tree.check(node, "status", "okay")

    smd = "/samsung_mobile_device"
    tree.check(smd + "/battery", "battery,otg_name", "max77705-otg")
    regulator = "/acpm_mfd_bus@15960000/s2mps23mfd@1f/regulators/"
    gpio = "/pinctrl@14EC0000/"
    fp = smd + "/qbt2000"
    if rev >= 16:
        charger = "/hsi2c@10570000/max77705@66"
        tree.check(charger, "status", "okay")
        tree.check(charger, "compatible", "maxim,max77705")
        tree.check(charger + "/max77705_pdic", "status", "okay")
        tree.check(charger + "/max77705_pdic", "support_pd_role_swap")
        tree.check(fp, "compatible", "qcom,qbt2000")
        tree.check(fp, "qcom,chipid", "QBT2608")
        tree.check(fp, "qcom,btp-regulator", "VDD_BTP_1P8")
        tree.check(fp, "VDD_BTP_1P8-supply", tree.ref(regulator + "LDO24"))
        tree.check(regulator + "LDO24", "regulator-name", "VDD_BTP_1P8")
        tree.check(regulator + "LDO24", "regulator-min-microvolt", 1800000)
        clk = tree.ref("/clock-controller@0x1A330000")
        tree.check(fp, "clocks", clk, 0x6DF, clk, 0x6F1)
        tree.check(fp, "clock-names", "gate_spi_clk", "ipclk_spi")
        tree.check(fp, "pinctrl-0", tree.ref(gpio + "btp-ipc"), tree.ref(gpio + "btp-wuhb"))
        for pin, line in (("ipc", 3), ("wuhb", 1)):
            tree.check(fp, f"qcom,{pin}-gpio", tree.ref(gpio + "gpa1"), line, 0)
            tree.check(gpio + "btp-" + pin, "samsung,pins", f"gpa1-{line}")
    else:
        require(tree.node(fp) < 0, "Early prototypes have no QBT node in the reference firmware")

    korean = variant == "p3sks"
    require((tree.node(smd + "/sec-mst") >= 0) == korean, "Mixed regional overlays")
    require((tree.node(smd + "/pass-through") >= 0) != korean, "Wrong charging configuration")
    if korean:
        power = tree.ref("/pinctrl@14E30000/gpm10")
        tree.check(smd + "/sec-mst", "sec-mst,mst-pwr-gpio", power, 0, 0)
        tree.check("/hsi2c@10580000/mfc-charger@3b", "battery,mst_pwr_en", power, 0, 0)
        for key, value in (("hyst_reg", 21), ("proxthresh_reg", 34), ("regproxctrl3_reg", 12)):
            tree.check("/hsi2c@11EB0000/sx9360-i2c@28", "sx9360," + key, value)
        if rev >= 16:
            tree.check(regulator + "LDO28", "regulator-min-microvolt", 1600000)
            tree.check(regulator + "LDO28", "regulator-max-microvolt", 1950000)
        if rev >= 18:
            tree.check("/acpm_mfd_bus@15961000/s2mps24mfd@2f/regulators/LDO20",
                       "regulator-name", "vdd_ldo20s")
        if rev == 19:
            tree.check(regulator + "LDO27", "regulator-always-on")
        if rev >= 19:
            tree.check("/sec_thermistor@12", "status", "okay")


def verify(library, base, dtbo, variant):
    lib = ct.CDLL(str(library))
    lib.fdt_getprop.restype = ct.c_void_p
    tree = Tree(lib, base)
    last = 23 if variant == "p3sks" else 22
    ranges = [(2, 15), *((i, i) for i in range(16, last)), (last, 32)]
    rows = list(entries(dtbo))
    require(len(rows) == len(ranges), f"Wrong overlay count for {variant}")
    for (info, blob), (low, high) in zip(rows, ranges):
        # Samsung KOO AP and the working Global images encode these differently.
        endian = ">" if variant == "p3sks" else "<"
        require(info == struct.pack(endian + "6I", 0, 0, low, high, 0, 0),
                f"Incorrect DT table metadata for {variant} r{low}")
        overlay = Tree(lib, blob)
        overlay.check("/", "compatible", "SAMSUNG,P3S_" + MODELS[variant], "SAMSUNG,EXYNOS2100")
        overlay.check("/", "dtbo-hw_rev", low)
        overlay.check("/", "dtbo-hw_rev_end", high)
        check_hardware(tree.merged(overlay), variant, low)
    print(f"{variant} passed {len(rows)} overlays, r02–32, QBT2608 from r16")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("build", type=Path)
    args = parser.parse_args()
    base = (args.build / "obj/arch/arm64/boot/dts/exynos/exynos2100.dtb").read_bytes()
    for variant in MODELS:
        verify(args.library, base, (args.build / "images" / f"{variant}-dtbo.img").read_bytes(), variant)
