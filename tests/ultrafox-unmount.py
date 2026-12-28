#!/usr/bin/env python3
"""Exercise the release loop from a prepared OrangeFox source tree with fake mounts."""
from pathlib import Path
import subprocess
import sys
import tempfile

workspace = Path(sys.argv[1])
recovery = workspace / "work/fox_12.1/bootable/recovery"
header = (recovery / "p3s-crypto.hpp").read_text()
start = header.index("bool released = true;", header.index("inline bool ReleaseVendor()"))
end = header.index("return released;", start) + len("return released;")
installer = (recovery / "twrpinstall/twinstall.cpp").read_text()
guard = installer.index("if (!p3s::ReleaseVendor())")
assert installer[guard:].splitlines()[1].strip() == "return -1;"
assert guard < installer.index("Run_Update_Binary(", installer.index("int TWinstall_zip("))

source = r"""
#include <cassert>
#include <cerrno>
#include <cstring>
#include <map>
#include <string>
#define LOGERR(...) ((void)0)
#define LOGINFO(...) ((void)0)
static const char *paths[] = {"/system_ext", "/vendor_dlkm", "/vendor", "/product", "/odm"};
static std::map<std::string, int> calls;
static std::string target;
static int fault, busy;
static int umount2(const char *path, int flags) {
    assert(flags == 0);
    int attempt = ++calls[path];
    if (path != target) return 0;
    errno = attempt <= busy ? EBUSY : fault;
    return errno ? -1 : 0;
}
static void usleep(int) {}
static bool release() {
    calls.clear();
""" + header[start:end] + r"""
}
int main() {
    assert(release());
    for (auto path : paths) {
        assert(calls[path] == 1);
        target = path;
        for (int error : {0, EINVAL, ENOENT, EPERM, EIO, EBUSY}) {
            fault = error;
            assert(release() == (!error || error == EINVAL || error == ENOENT));
            assert(calls[path] == (error == EBUSY ? 25 : 1));
        }
        fault = 0;
        busy = 2;
        assert(release() && calls[path] == 3);
        busy = 0;
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    test = Path(temp) / "unmount"
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Werror", "-x", "c++", "-", "-o", test],
                   input=source, text=True, check=True)
    subprocess.run([test], check=True, cwd=temp)
print("All five unmount paths passed fault and retry tests before the installer runs.")
