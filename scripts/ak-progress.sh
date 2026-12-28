#!/usr/bin/env bash
# Source this to opt a build into AK Code, or run it directly for another Android job.
evox_ak_requested() {
    local setting="${AKCODE_PROGRESS:-}"
    case "${setting,,}" in
        0|false) return 1 ;;
        1|true) return 0 ;;
    esac
    [[ -n "${AKCODE_PROGRESS_REMOTE_URL:-}${T3CODE_PROGRESS_URL:-}${AKCODE_PROGRESS_URL:-}" ]]
}

evox_ak_build() {
    evox_ak_requested || return 0
    # AK Code already reads progress from its own interactive terminal.
    [[ ! -t 1 || -n "${AKCODE_PROGRESS_REMOTE_URL:-}" ]] || return 0
    exec bash "${BASH_SOURCE[0]}" "$1" -- "${@:2}"
}

if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
    return 0
fi
set -euo pipefail

if [[ -z "${1:-}" || ! ( "${2:-}" == -- && $# -ge 3 || "${2:-}" == --follow && $# == 4 ) ]]; then
    echo "Usage: $0 LABEL -- COMMAND [ARGS...] | $0 LABEL --follow LOG PID" >&2
    exit 2
fi

evox_without_ak() {
    unset AKCODE_PROGRESS_TOKEN T3CODE_PROGRESS_TOKEN AKCODE_PROGRESS_REMOTE_TOKEN
    export AKCODE_PROGRESS=0
}

if evox_ak_requested; then
    root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
    target="$root/out/ak-progress/host"
    args=(build --quiet --locked --manifest-path "$root/tools/android-progress/Cargo.toml")
    if [[ "${AKCODE_PROGRESS_REMOTE_URL:-}" == https://* ]]; then
        target="$root/out/ak-progress/https"
        args+=(--features https)
    fi
    args+=(--target-dir "$target")
    if command -v cargo >/dev/null && (
        evox_without_ak
        cargo "${args[@]}" --offline 2>/dev/null ||
            CARGO_NET_RETRY=1 CARGO_HTTP_TIMEOUT=15 cargo "${args[@]}"
    ); then
        # Launches and --follow may run from different directories. Keep the
        # same workspace identity on a retry, even with a new log and PID.
        export EVOX_PROGRESS_WORKSPACE="$root"
        exec "$target/debug/evox-android-progress" "$@"
    fi
    echo "AK Code progress unavailable. Check Cargo and the pinned dependency." >&2
fi

[[ $2 == -- ]] || { echo "Cannot attach without AK Code progress." >&2; exit 1; }
shift 2
evox_without_ak
exec "$@"
