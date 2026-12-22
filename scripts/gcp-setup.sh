#!/usr/bin/env bash
#
# Bootstrap an Ubuntu/Debian GCP VM (e.g. c3-standard-88 / n2-standard-64 Spot VM
# with Local NVMe SSD) for fast Evolution X Android 17 builds.
#
# Run once on a fresh GCP VM:
#   ./scripts/gcp-setup.sh
#
set -euo pipefail

echo "=== Installing Android 17 build dependencies ==="
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
    bc bison build-essential ccache cpio curl e2fsprogs flex g++-multilib \
    gcc-multilib git git-lfs gnupg gperf imagemagick jq lib32ncurses-dev \
    lib32readline-dev lib32z1-dev libelf-dev liblz4-tool libncurses-dev \
    libsdl1.2-dev libssl-dev libxml2 libxml2-utils lz4 lzop mdadm \
    openjdk-21-jdk openssl pngcrush python-is-python3 python3 rsync \
    schedtool squashfs-tools unzip xsltproc zip zlib1g-dev \
    android-sdk-libsparse-utils
else
  echo "Non-Debian/Ubuntu host detected; ensure build dependencies are installed manually."
fi

echo "=== Installing latest repo tool ==="
mkdir -p "$HOME/.local/bin"
if ! command -v repo >/dev/null 2>&1; then
  curl -fsSL https://storage.googleapis.com/git-repo-downloads/repo -o "$HOME/.local/bin/repo"
  chmod a+x "$HOME/.local/bin/repo"
fi
export PATH="$HOME/.local/bin:$PATH"

echo "=== Configuring git & git-lfs ==="
git lfs install --skip-repo
if [ -z "$(git config --global user.name || true)" ]; then
  git config --global user.name "${GIT_USER_NAME:-EvolutionX Builder}"
fi
if [ -z "$(git config --global user.email || true)" ]; then
  git config --global user.email "${GIT_USER_EMAIL:-builder@localhost}"
fi
git config --global color.ui false

echo "=== Detecting & mounting GCP Local NVMe SSDs (if present) ==="
BUILD_MNT="${BUILD_MNT:-/mnt/disks/build}"
if ! mountpoint -q "$BUILD_MNT"; then
  # Find unmounted Google Local SSD devices (/dev/disk/by-id/google-local-nvme-ssd-*)
  mapfile -t NVME_DEVS < <(ls /dev/disk/by-id/google-local-nvme-ssd-* 2>/dev/null || true)
  if [ "${#NVME_DEVS[@]}" -gt 0 ]; then
    sudo mkdir -p "$BUILD_MNT"
    if [ "${#NVME_DEVS[@]}" -eq 1 ]; then
      DEV="${NVME_DEVS[0]}"
      echo "Formatting single Local NVMe SSD $DEV -> $BUILD_MNT"
      sudo mkfs.ext4 -F -O ^has_journal "$DEV"
      sudo mount -o discard,defaults,noatime "$DEV" "$BUILD_MNT"
    else
      echo "Creating RAID-0 across ${#NVME_DEVS[@]} Local NVMe SSDs -> $BUILD_MNT"
      sudo mdadm --create /dev/md0 --level=0 --raid-devices="${#NVME_DEVS[@]}" "${NVME_DEVS[@]}" --force
      sudo mkfs.ext4 -F -O ^has_journal /dev/md0
      sudo mount -o discard,defaults,noatime /dev/md0 "$BUILD_MNT"
    fi
    sudo chown -R "$(id -u):$(id -g)" "$BUILD_MNT"
    mkdir -p "$BUILD_MNT/evox-cnb" "$BUILD_MNT/evox-ccache" "$BUILD_MNT/p3s-firmware" "$BUILD_MNT/artifacts"
    echo "Mounted Local NVMe build workspace at $BUILD_MNT"
  else
    echo "No GCP Local NVMe SSDs detected; using ${HOME}/builds"
    mkdir -p "$HOME/builds/evox-cnb" "$HOME/builds/evox-ccache" "$HOME/builds/p3s-firmware" "$HOME/builds/evox-p3s-artifacts"
  fi
fi

echo "=== System summary ==="
nproc
free -h | head -n 3
df -h "$BUILD_MNT" "$HOME" 2>/dev/null || df -h /
echo "GCP setup complete. Next run: ./scripts/gcp-full-build.sh"
