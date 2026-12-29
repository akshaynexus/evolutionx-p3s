# Build progress in AK Code

When AK Code is running or hosting this session, use its progress system for long builds, syncs and downloads. Keep progress visible in the current thread even when output goes to a log. Use the official [akshaynexus/akcode-progress](https://github.com/akshaynexus/akcode-progress) Rust crate pinned in [Cargo.toml](tools/android-progress/Cargo.toml) and its lockfile. Do not implement a second sender, parser or progress protocol in a script.

1. Keep the injected progress environment available to the reporter. Honor `AKCODE_PROGRESS=0`. Keep tokens out of command arguments, output, logs and source files. Never dump the environment.
2. Use one reporter per job. Let AK Code read native Ninja, Git, download or OSC progress in an interactive terminal. Run `scripts/build.sh` and `scripts/ultrafox.sh build` normally. Both automatically use [scripts/ak-progress.sh](scripts/ak-progress.sh) for logged builds. During setup the reporter names the current stage, such as generating the build graph or reading makefiles. Target counts start with the main Ninja phase. During **Packaging OTA**, Ninja can hold the same count for several minutes. Check ZIP growth and free space on the output volume before diagnosing a stall. A 100% counter alone does not confirm success.
3. Use a fresh log for each run. Set `AKCODE_PROGRESS_DEBUG=1` to confirm backend delivery. Check for `akcode-progress HTTP 200`, advancing counters and the command's exit status. If reporting fails, keep the build running and tell the user what could be verified. Use the model and branch that match the task.
4. Reuse the same label for a retry or a `--follow` attachment in the same thread and checkout. The crate derives a stable ID so the new attempt replaces the previous failed or finished entry. A new log, PID or terminal does not require a new ID. Keep parallel jobs distinct by model, branch and target. If simultaneous jobs need the same label, set a different `AKCODE_PROGRESS_BUILD_ID` for each and reuse it for its retries. Never clear unrelated tasks.

```bash
mkdir -p out
build_log="$(mktemp out/p3s-build.XXXXXX)"
AKCODE_PROGRESS_DEBUG=1 bash scripts/build.sh all >"$build_log" 2>&1
```

For another logged Android command use `scripts/ak-progress.sh "$label" -- command args...`. For an existing job, confirm its PID and dedicated log and check whether a reporter is already attached. Use `scripts/ak-progress.sh "$label" --follow "$build_log" "$build_pid"` only when needed. It observes the Linux process without signaling it. An attached job needs a final success marker because its exit status is unavailable. Never restart or resume a build just to show progress.

For an authorized release, `scripts/upload-sourceforge.sh` reports staging, transfer progress and remote verification in one AK Code entry. Wait for the remote checksum comparison before announcing the link. The `--stage` option stays local and never starts an upload. For [optional BOOT files](docs/RELEASING.md#optional-kernelsu-files), wrap the separate `cdn` or `sourceforge` command in `scripts/ak-progress.sh` with the provider, model and date in the label. The reporter adds the active filename. Check public links using HTTP HEAD. Keep any [off-host relay](tools/sourceforge-relay/README.md) separate from local transfers.

When viewing a session through Tailscale or T3 Connect, keep the injected local settings if the job runs on that session's host. For a separate worker, use the [crate's remote settings](https://github.com/akshaynexus/akcode-progress/tree/7bf783e43804970e5bba434960cae43efa125f35#reporting-from-another-build-machine) with an explicitly trusted destination and its own progress token and thread ID. Never forward credentials implicitly. Leave shell profiles and existing jobs alone.

The helper uses Rust 1.87 or newer and tries the locked Cargo cache first. HTTPS support is enabled only for an HTTPS destination. For host checks, run `cargo test --locked --manifest-path tools/android-progress/Cargo.toml` and `python3 -B tests/ak-progress.py` after fetching the dependency. The integration tests use a temporary loopback receiver and mock jobs.
