# AK Code sessions

Use AK Progress whenever AK Code is active. Follow [AGENTS.md](AGENTS.md) and use the pinned `akshaynexus/akcode-progress` Rust crate through `scripts/ak-progress.sh`. The ROM and Ultra Fox entry points already report redirected builds. Check delivery and live counts in the current thread, protect the destination token and avoid duplicate reporters. Attach to an existing job without restarting it. The shared guide covers same-machine sessions, Tailscale and T3 Connect.

Keep a job's label stable across retries so its old progress entry is replaced. Use distinct labels or explicit build IDs for parallel jobs.

@AGENTS.md
