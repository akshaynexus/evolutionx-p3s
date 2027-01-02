#!/usr/bin/env bash
# Exercise the Android header cleaner and bionic before loading the Soong graph.
set -euo pipefail
android="${1:?Android source tree}"
stage="${2:?Private patched inputs}"
obj="${3:?Preflight kernel objects}"
probe="$stage/headers"
mkdir -p "$probe"
(
    cd "$obj"
    cp --parents usr/include/{asm/sigcontext,asm/signal,asm-generic/signal,linux/eventpoll,linux/sched/types}.h "$probe"
)
cd "$android"
PYTHONDONTWRITEBYTECODE=1 "$stage/vendor/lineage/tools/clean_headers.sh" "$probe"
clang=prebuilts/clang/host/linux-x86/clang-r596125/bin/clang
for arch in arm arm64; do
    case "$arch" in
        arm) target=armv7a-linux-androideabi37 ;;
        arm64) target=aarch64-linux-android37 ;;
    esac
    "$clang" -target "$target" -nostdlibinc -Werror -fsyntax-only -x c \
        -I"$probe/usr/include" -isystem bionic/libc/include \
        -isystem bionic/libc/kernel/uapi/asm-"$arch" -isystem bionic/libc/kernel/uapi \
        -isystem bionic/libc/kernel/android/uapi - <<'END'
#include <sched.h>
#include <signal.h>
#include <sys/time.h>
#include <sys/ucontext.h>
_Static_assert(sizeof(struct sched_param) == sizeof(int), "sched_param");
_Static_assert(sizeof(struct sched_attr) > 0, "sched_attr");
#ifdef __arm__
_Static_assert(sizeof(((struct sigcontext *)0)->arm_pc) == 4, "ARM sigcontext");
#else
_Static_assert(sizeof(((struct sigcontext *)0)->pc) == 8, "arm64 sigcontext");
#endif
END
    echo "Android 17 scheduler and signal headers passed for $target"
done
