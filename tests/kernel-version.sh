#!/usr/bin/env bash
# Exercise the real version script with a tiny kernel checkout and a mock Android build.
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
version_script="${1:-${EVO_ROOT:-$HOME/builds/evox-cnb}/kernel/samsung/universal2100/scripts/setlocalversion}"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/home" EVO_ROOT="$tmp/src" ARTIFACTS_DIR="$tmp/files"
export CCACHE_DISK="$tmp/cache" CCACHE_DIR="$tmp/cache" CCACHE_EXEC=/bin/true EVOX_DISABLE_MEM_SCOPE=1
# Mock builds must not publish progress for the user's real device or branch.
export AKCODE_PROGRESS=0 EVO_BRANCH=cnb EVO_VARIANT=p3s
unset BRANCH KMI_GENERATION EVOX_CACHE_KERNEL_VERSION LOCALVERSION
kernel="$EVO_ROOT/kernel/samsung/universal2100"
mkdir -p "$EVO_ROOT/build" "$HOME" "$EVO_ROOT/obj/include/config" "$kernel/scripts"
cp "$version_script" "$kernel/scripts/setlocalversion"
git init -q "$kernel"
git -C "$kernel" add scripts/setlocalversion
git -C "$kernel" -c user.name=test -c user.email=test@example.com commit -qm test
printf '%s\n' 'CONFIG_LOCALVERSION="-Floppy-V-"' 'CONFIG_LOCALVERSION_AUTO=y' > "$EVO_ROOT/obj/include/config/auto.conf"

cat > "$EVO_ROOT/build/envsetup.sh" <<'MOCK'
lunch() { :; }
m() {
  local src="$PWD/kernel/samsung/universal2100" attempt
  if [[ ${EVOX_CACHE_KERNEL_VERSION:-1} == 0 ]]; then
    test ! -e "$src/.scmversion"
  else
    test "$(cat "$src/.scmversion")" = "$expected"
  fi
  for attempt in 1 2 3; do
    test "$(cd obj && sh "$src/scripts/setlocalversion" "$src")" = "-Floppy-V-$expected"
  done
  if [[ ${FAIL_BUILD:-0} == 1 ]]; then return 16; fi
}
MOCK

build="$repo_root/scripts/build.sh"
export expected="-g$(git -C "$kernel" rev-parse HEAD | cut -c1-12)"
GIT_TRACE="$tmp/calls" "$build" all
test "$(grep -c 'git .*status -uno' "$tmp/calls")" = 1
test ! -e "$kernel/.scmversion"
test ! -d "$kernel/.evox-scm"

echo '# dirty' >> "$kernel/scripts/setlocalversion"
expected="$expected-dirty"
"$build" recovery
EVOX_CACHE_KERNEL_VERSION=0 "$build" boot
if FAIL_BUILD=1 "$build" boot; then exit 1; else test "$?" = 16; fi
test ! -e "$kernel/.scmversion"
test ! -d "$kernel/.evox-scm"

# Simulate a previous build that exited without running its trap.
mkdir "$kernel/.evox-scm"
echo old > "$kernel/.evox-scm/.scmversion"
ln "$kernel/.evox-scm/.scmversion" "$kernel/.scmversion"
"$build" evolution
test ! -e "$kernel/.scmversion"
test ! -d "$kernel/.evox-scm"

echo custom > "$kernel/.scmversion"
expected=custom "$build" all
test "$(cat "$kernel/.scmversion")" = custom
mv "$kernel/.scmversion" "$tmp/external-version"
ln -s "$tmp/external-version" "$kernel/.scmversion"
expected=custom "$build" boot
test -L "$kernel/.scmversion"
test "$(cat "$tmp/external-version")" = custom

# A competing build must leave the current build's version and lock alone.
(
  flock -n 9
  if "$build" boot > "$tmp/competing" 2>&1; then exit 1; fi
  grep -q 'Another build is using' "$tmp/competing"
  test -L "$kernel/.scmversion"
) 9<"$kernel"
echo "Kernel version cache tests passed"
