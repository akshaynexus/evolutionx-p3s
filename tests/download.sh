#!/usr/bin/env bash
set -euo pipefail
src="${EVO_ROOT:?Set EVO_ROOT to the patched cnb tree}/packages/apps/Updater/app/src/main/java/org/evolution/updater/download"
sdk="$EVO_ROOT/prebuilts/sdk/current/public/android.jar"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
javac -cp "$sdk" -d "$work" "$src"/{DownloadClient,HttpURLConnectionClient,ParallelDownloadClient}.java \
  "$(dirname "$0")/DownloadTest.java"
java -ea -Xmx256m -cp "$work:$sdk" org.evolution.updater.download.DownloadTest "$work/partial.zip"
