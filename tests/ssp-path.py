#!/usr/bin/env python3
"""Check executable and page ownership in the pinned Exynos SSP driver."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--floppy510", type=Path)
args = parser.parse_args()
kernel = args.floppy510 or Path(os.environ["EVO_ROOT"]) / "kernel/samsung/universal2100"
samsung = kernel / "drivers/soc/samsung"
driver = ((samsung / "exynos" if args.floppy510 else samsung) / "exynos-ssp.c").read_text()
start = driver.index("static int exynos_ssp_get_path(")
get_path = driver[start:driver.index("\n}", start) + 2]

source = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>
#define SSP_RET_OK 0
#define SSP_MAX_USER_PATH_LEN 128
#define PAGE_SIZE 4096
#define GFP_KERNEL 0
#define ssp_err(...) ((void)0)
#define IS_ERR(p) ((p) == (char *)(intptr_t)-ENOENT)
#define PTR_ERR(p) ((int)(intptr_t)(p))
struct device;
struct task_struct;
struct file { int f_path; };
static struct file exe;
static int refs, pages;
static char page[PAGE_SIZE];
enum { OK, NO_PAGE, NO_EXE, BAD_PATH } scenario;

static char *__get_free_page(int flags) {
    if (scenario == NO_PAGE) return NULL;
    assert(!pages++);
    return page;
}
static void free_page(unsigned long ptr) {
    assert(ptr == (unsigned long)page && pages-- == 1);
}
static struct file *get_task_exe_file(struct task_struct *task) {
    if (scenario == NO_EXE) return NULL;
    assert(!refs++);
    return &exe;
}
static void fput(struct file *file) {
    assert(file == &exe && refs-- == 1);
}
static char *d_path(int *path, char *buf, int size) {
    assert(refs == 1 && path == &exe.f_path && size == PAGE_SIZE);
    if (scenario == BAD_PATH) return (char *)(intptr_t)-ENOENT;
    return strcpy(buf, "/vendor/bin/hermesd");
}
""" + get_path + r"""
int main(void) {
    char result[SSP_MAX_USER_PATH_LEN];
    for (scenario = OK; scenario <= BAD_PATH; ++scenario) {
        int status = exynos_ssp_get_path(NULL, NULL, result);
        assert(!refs && !pages);
        if (scenario == OK)
            assert(status == 0 && !strcmp(result, "/vendor/bin/hermesd"));
        else
            assert(status == (scenario == NO_PAGE ? -ENOMEM : -ENOENT));
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    test = Path(tmp) / "ssp-path"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", test],
                   input=source, text=True, check=True)
    subprocess.run([test], check=True, cwd=tmp)
print("Exynos SSP releases its executable and scratch page on success and failure.")
