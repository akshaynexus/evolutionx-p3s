//! Adapt logged Android builds to the official AK Code progress reporter.
use akcode_progress::{
    parse_progress_line, parse_transfer_line, BuildReporter, BuildState, EnvConfig, LaneHandle,
    TransferProgress, TransportMode,
};
use std::env;
use std::ffi::OsString;
use std::fs::{self, File};
use std::io::{self, BufRead, BufReader, Write};
use std::os::unix::process::{CommandExt, ExitStatusExt};
use std::process::{Command, ExitCode};
use std::time::Duration;

#[derive(Default)]
struct AndroidLog {
    setup: Option<&'static str>,
    transfer: Option<TransferProgress>,
    file: Option<String>,
    ninja: bool,
    rom: bool,
    packaging_ota: bool,
    recovery: bool,
    counts: Option<(u64, u64)>,
    verified: bool,
}

// Allow only public release basenames. Ignore paths, query strings, other
// command output and arbitrary text from rsync.
fn release_file(line: &str) -> Option<&str> {
    let name = line
        .strip_prefix("Sending ")
        .or_else(|| line.strip_prefix("Receiving "))?
        .rsplit('/')
        .next()?;
    match name {
        "boot.img"
        | "dtbo.img"
        | "recovery.img"
        | "vbmeta.img"
        | "vendor_boot.img"
        | "recovery-vbmeta-odin.tar"
        | "SHA256SUMS"
        | "README.txt"
        | "p3s.json"
        | "p3sks.json" => Some(name),
        _ if name.starts_with("SM-") => {
            let suffix = name
                .strip_prefix("SM-G998B-20261229-")
                .or_else(|| name.strip_prefix("SM-G998N-20261229-"))?;
            matches!(
                suffix,
                "KernelSU-Next.zip"
                    | "KernelSU-Next-boot.img"
                    | "KernelSU-Next-boot.tar"
                    | "restore-boot.zip"
                    | "restore-boot.tar"
            )
            .then_some(name)
        }
        _ => {
            let (date, rest) = name.strip_prefix("EvolutionX-17.0-")?.split_once('-')?;
            (date.len() == 8
                && date.bytes().all(|c| c.is_ascii_digit())
                && matches!(
                    rest,
                    "p3s-12.5-Unofficial.zip" | "p3sks-12.5-Unofficial.zip"
                ))
            .then_some(name)
        }
    }
}

impl AndroidLog {
    // Setup can last longer than an incremental build. Only send fixed
    // descriptions, never the device paths or arguments from Make and Soong.
    fn setup_detail(line: &str) -> Option<&'static str> {
        match line {
            "=== Isolating pinned kernel sources ===" => Some("Preparing the pinned kernel"),
            "=== Checking Exynos 2100 configuration ===" => {
                Some("Checking the Exynos 2100 configuration")
            }
            "=== Checking KernelSU Next build options ===" => Some("Checking KernelSU Next hooks"),
            "=== Checking kernel headers and built-in driver ===" => {
                Some("Compiling the built-in driver")
            }
            "=== Building isolated Linux 5.4 for p3s and p3sks ===" => {
                Some("Compiling Linux 5.4 and modules")
            }
            "=== Verifying private kernel ===" => Some("Verifying kernel and module versions"),
            "=== Staging SourceForge files ===" => Some("Staging SourceForge files"),
            "=== Uploading to SourceForge ===" => Some("Uploading to SourceForge"),
            "=== Checking files inside Cloudflare ===" => Some("Checking files inside Cloudflare"),
            "=== Staging R2 inside Cloudflare ===" => {
                Some("Cloudflare relay · Reading R2 in the cloud")
            }
            "=== Cloudflare relay to SourceForge ===" => Some("Cloudflare relay → SourceForge"),
            "=== Checking remote SourceForge checksums ===" => {
                Some("Verifying remote SourceForge checksums")
            }
            "=== Checking Cloudflare release ===" => Some("Checking Cloudflare release"),
            "=== Uploading to Cloudflare R2 ===" => Some("Uploading to Cloudflare R2"),
            "=== Verifying Cloudflare R2 ===" => Some("Verifying Cloudflare R2"),
            "=== Downloading from Cloudflare R2 ===" => Some("Downloading from Cloudflare R2"),
            "=== Downloading from SourceForge ===" => Some("Downloading from SourceForge"),
            "=== Downloading Samsung firmware ===" => Some("Downloading Samsung firmware"),
            "=== Checking Samsung firmware ===" => Some("Checking Samsung firmware"),
            "=== Checking download checksum ===" => Some("Checking download checksum"),
            "=== Publishing update feed ===" => Some("Publishing update feed"),
            "=== Verifying SourceForge files ===" => Some("Verifying SourceForge files"),
            "=== Copying Android sources to SSD ===" => Some("Copying Android sources to SSD"),
            "=== Checking SSD sources ===" => Some("Checking SSD sources"),
            "Running product configuration..." => Some("Configuring Android"),
            "TARGET_PRODUCT=twrp_p3s" => Some("Configuring recovery"),
            "Running globs..." | "Globs changed, rerunning soong..." => {
                Some("Generating build graph")
            }
            _ => {
                let (_, action) = line.strip_prefix('[')?.split_once("] ")?;
                match action {
                    "bootstrap blueprint" => Some("Generating build graph"),
                    action if action.starts_with("regenerate globs shard ") => {
                        Some("Generating build graph")
                    }
                    "initializing Make module parser" | "initializing build system ..." => {
                        Some("Reading Android makefiles")
                    }
                    "finishing Make module rules" => Some("Resolving module dependencies"),
                    "finishing Make packaging rules" => Some("Preparing packaging rules"),
                    "writing make module actions" | "writing build rules ..." => {
                        Some("Writing Ninja rules")
                    }
                    _ => None,
                }
            }
        }
    }

    // The Android setup steps print several independent 100% counters. Only
    // accept target counts after Soong hands the actual build to Ninja.
    fn observe(&mut self, raw: &[u8]) -> bool {
        let line = String::from_utf8_lossy(raw);
        let line = line.trim();
        if line.is_empty() {
            return false;
        }
        if line.starts_with("=== Evolution X p3s build (") {
            *self = Self {
                setup: Some("Configuring Android"),
                rom: true,
                ..Self::default()
            };
            return true;
        }
        self.recovery |= line == "TARGET_PRODUCT=twrp_p3s";
        self.verified = if self.recovery {
            line.starts_with("Verified ")
                && ["SM-G998B", "SM-G998N"]
                    .iter()
                    .any(|model| line.contains(&format!(" bytes for {model}. Local files in ")))
        } else if self.rom {
            line == "=== Evolution X build complete ==="
        } else {
            line.starts_with("#### build completed successfully") && line.ends_with("####")
        };
        if line == "Starting ninja..." {
            self.setup = None;
            self.ninja = true;
            self.packaging_ota = false;
            self.counts = None;
            return true;
        }
        if !self.ninja {
            if let Some(
                stage @ ("Uploading to SourceForge"
                | "Cloudflare relay · Reading R2 in the cloud"
                | "Cloudflare relay → SourceForge"
                | "Uploading to Cloudflare R2"
                | "Downloading from Cloudflare R2"
                | "Downloading from SourceForge"
                | "Downloading Samsung firmware"
                | "Copying Android sources to SSD"),
            ) = self.setup
            {
                if let Some(name) = release_file(line) {
                    if self.file.as_deref() == Some(name) {
                        return false;
                    }
                    self.file = Some(name.to_owned());
                    return true;
                }
                if let Some(mut sample) = parse_transfer_line(line) {
                    // rsync describes the rate but only the caller knows the direction.
                    sample.label = stage;
                    if self
                        .transfer
                        .is_some_and(|old| old.percent > sample.percent || old == sample)
                    {
                        return false;
                    }
                    self.transfer = Some(sample);
                    return true;
                }
            }
            let detail = Self::setup_detail(line);
            if detail.is_none() || detail == self.setup {
                return false;
            }
            self.file = None;
            self.setup = detail;
            self.transfer = None;
            return true;
        }
        if !line.starts_with('[') {
            return false;
        }
        // Never copy compiler arguments, paths or raw log lines to the session.
        let Some(detail) = parse_progress_line(line).and_then(|p| p.detail) else {
            return false;
        };
        let Some((a, b)) = detail.split_once('/') else {
            return false;
        };
        let (Ok(done), Ok(total)) = (a.parse::<u64>(), b.parse::<u64>()) else {
            return false;
        };
        if total == 0
            || done > total
            || self
                .counts
                .is_some_and(|(prev, n)| done < prev || (prev, n) == (done, total))
        {
            return false;
        }
        // Ninja prints "Package OTA" only once the packaging command returns.
        // The target-files step is the last visible update before that work.
        if self.rom && !self.recovery && !self.packaging_ota {
            self.packaging_ota = line.split_once("] ").is_some_and(|(_, action)| {
                action.starts_with("Building target files: ") || action.starts_with("Package OTA: ")
            });
        }
        self.counts = Some((done, total));
        true
    }
}

struct Job {
    build: BuildReporter,
    lane: LaneHandle,
    lane_id: String,
    default_label: &'static str,
}

impl Job {
    fn new(label: &str, pid: u32, start: u64) -> Self {
        // A retry updates its previous row. ROM and recovery labels include
        // the model and branch so unrelated builds keep separate rows.
        let mut config = EnvConfig::from_env();
        let group = config
            .group_id
            .get_or_insert_with(|| "evolutionx-p3s".into())
            .clone();
        let workspace = env::var("EVOX_PROGRESS_WORKSPACE")
            .unwrap_or_else(|_| env!("CARGO_MANIFEST_DIR").into());
        let id = config.build_id_for(&workspace, label);
        let build = BuildReporter::new(id, label)
            .with_transport(TransportMode::HttpOnly)
            .group_id(group)
            .pid(pid)
            .with_resource_sampling(Duration::from_secs(3));
        // Reusing a failed lane means resuming the old attempt in AK Code.
        // A new worker gets a fresh timer and resource peak under the same
        // build ID. Reattaching to a running worker keeps its original lane.
        let lane_id = format!("android-{pid}-{start}");
        let default_label = match label.split(" · ").next() {
            Some("Cloudflare R2") => "Cloudflare R2",
            Some("CDN verification") => "CDN verification",
            Some("SourceForge") => "SourceForge",
            Some("Samsung firmware") => "Samsung firmware",
            _ => "Android",
        };
        let lane = build.lane(&lane_id, default_label);
        lane.set_state(BuildState::Indeterminate);
        build.set_detail(if default_label == "Android" {
            "Preparing build"
        } else {
            "Preparing transfer"
        });
        Self {
            build,
            lane,
            lane_id,
            default_label,
        }
    }

    fn report(&self, log: &AndroidLog) {
        // Rename the same lane on file changes. The counter and ETA cover the
        // whole transfer, even when two files change at the same percentage.
        let name = log.file.as_deref().unwrap_or(self.default_label);
        self.build.lane(&self.lane_id, name);
        let stage = |action: &str| match log.file.as_deref() {
            Some(file) => format!("{action} · {file}"),
            None => action.to_owned(),
        };
        if let Some((done, total)) = log.counts {
            self.lane.set_progress(done, total, "targets");
            if done == total {
                self.build.set_detail("Checking outputs");
            } else if log.packaging_ota {
                self.build.set_detail("Packaging OTA");
            }
        } else if let Some(sample) = log.transfer {
            self.lane
                .set_transfer_with_stage(&stage(sample.label), &sample);
            self.build.set_detail(sample.detail(&stage(sample.label)));
        } else if log.ninja {
            self.build.set_detail("Building with Ninja");
        } else if let Some(detail) = log.setup {
            self.lane.set_state(BuildState::Indeterminate);
            self.build.set_detail(stage(detail));
        }
    }

    fn end(&self, success: bool, reason: &str) {
        if success {
            self.build.set_detail("Finished");
            self.build.finish();
        } else {
            self.build.fail(reason);
        }
    }
}

fn command(args: &[OsString]) -> Command {
    let mut child = Command::new(&args[0]);
    child
        .args(&args[1..])
        .env("AKCODE_PROGRESS", "0")
        .env_remove("EVOX_PROGRESS_WORKSPACE")
        .env_remove("T3CODE_PROGRESS_TOKEN")
        .env_remove("AKCODE_PROGRESS_TOKEN")
        .env_remove("AKCODE_PROGRESS_REMOTE_TOKEN");
    child
}

fn run(label: &str, args: &[OsString], enabled: bool) -> io::Result<i32> {
    if !enabled {
        return Err(command(args).exec());
    }
    // Merge both streams at the pipe, preserving ordering, binary bytes and
    // the child's exit status without interpreting the command as shell text.
    let Ok((reader, writer)) = io::pipe() else {
        eprintln!("AK Code progress unavailable. Running without a log pipe.");
        return Err(command(args).exec());
    };
    let mut child = command(args)
        .stdout(writer.try_clone()?)
        .stderr(writer)
        .spawn()?;
    let pid = child.id();
    let start = process(pid).map_or(0, |(start, _)| start);
    let job = Job::new(label, pid, start);
    let mut log = AndroidLog::default();
    let mut input = BufReader::new(reader);
    let mut output = io::stdout().lock();
    let mut buf = Vec::new();
    let mut log_error = None;
    loop {
        buf.clear();
        match input.read_until(b'\n', &mut buf) {
            Ok(0) => break,
            Ok(_) => {
                if log_error.is_none() {
                    log_error = output.write_all(&buf).err();
                }
                if log.observe(&buf) {
                    job.report(&log);
                }
            }
            Err(err) => {
                log_error = Some(err);
                break;
            }
        }
    }
    drop(input);
    if log_error.is_none() {
        log_error = output.flush().err();
    }
    let status = child.wait();
    let code = match status {
        Ok(exit) => exit
            .code()
            .unwrap_or_else(|| 128 + exit.signal().unwrap_or(1)),
        Err(err) => {
            job.build.fail("Could not read build exit status");
            return Err(err);
        }
    };
    if let Some(err) = log_error {
        job.build.fail("Build log I/O failed");
        if code == 0 {
            return Err(err);
        }
    } else {
        if matches!(code, 129 | 130 | 143)
            || (code == 20 && log.setup == Some("Uploading to SourceForge"))
        {
            job.build.cancel();
        } else {
            job.end(code == 0, &format!("Command exited with status {code}"));
        }
    }
    Ok(code)
}

// Linux /proc field 22 distinguishes the watched process from a reused PID.
fn process(pid: u32) -> Option<(u64, bool)> {
    let stat = fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
    let mut fields = stat.rsplit_once(") ")?.1.split_whitespace();
    let state = fields.next()?;
    if matches!(state, "Z" | "X") {
        return None;
    }
    let start = fields.nth(18)?.parse().ok()?;
    Some((start, matches!(state, "T" | "t")))
}

fn follow(label: &str, pid: u32, file: File) -> io::Result<i32> {
    let (start, _) = process(pid)
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "No live build at this PID"))?;
    let job = Job::new(label, pid, start);
    let mut log = AndroidLog::default();
    let mut input = BufReader::new(file);
    let mut buf = Vec::new();
    let mut paused = false;
    let mut ended = false;
    loop {
        let mut changed = false;
        loop {
            match input.read_until(b'\n', &mut buf) {
                Err(err) => {
                    job.build.fail("Could not follow the build log");
                    return Err(err);
                }
                Ok(0) if !ended || buf.is_empty() => break,
                Ok(_) if buf.last() != Some(&b'\n') && !ended => break,
                Ok(_) => {
                    changed |= log.observe(&buf);
                    buf.clear();
                }
            }
        }
        // Emit one snapshot after catching up, without replaying old ETAs.
        if changed {
            if log.counts.is_some() && !log.packaging_ota {
                job.build.set_detail("Building with Ninja");
            }
            job.report(&log);
        }
        if ended {
            break;
        }
        let Some((_, stopped)) = process(pid).filter(|(id, _)| *id == start) else {
            ended = true;
            continue; // Drain bytes written between the last EOF and process exit.
        };
        if stopped != paused || (changed && stopped) {
            paused = stopped;
            job.lane.set_state(if paused {
                BuildState::Paused
            } else if log.counts.is_some() {
                BuildState::Normal
            } else {
                BuildState::Indeterminate
            });
        }
        std::thread::sleep(Duration::from_millis(500));
    }
    // An attached process isn't our child. Only a final verification marker
    // can confirm success. A counter reaching its total is insufficient.
    let success = log.ninja && log.verified;
    job.end(success, "Build ended without a confirmed result");
    Ok(if success { 0 } else { 1 })
}

fn dispatch(args: &[OsString]) -> io::Result<i32> {
    let enabled = EnvConfig::from_env().has_http_target();
    if !enabled {
        eprintln!("AK Code progress unavailable. Check the session endpoint and credentials.");
    }
    match args {
        [label, mode, cmd @ ..] if mode == "--" && !cmd.is_empty() => {
            run(&label.to_string_lossy(), cmd, enabled)
        }
        [label, mode, path, pid] if mode == "--follow" && enabled => {
            let pid = pid.to_string_lossy().parse().map_err(|_| {
                io::Error::new(io::ErrorKind::InvalidInput, "Expected a numeric build PID")
            })?;
            follow(&label.to_string_lossy(), pid, File::open(path)?)
        }
        _ => Ok(2),
    }
}

fn main() -> ExitCode {
    match dispatch(&env::args_os().skip(1).collect::<Vec<_>>()) {
        Ok(code) => ExitCode::from(code as u8),
        Err(err) => {
            eprintln!("Android build progress: {err}");
            ExitCode::from(match err.kind() {
                io::ErrorKind::NotFound => 127,
                io::ErrorKind::PermissionDenied => 126,
                _ => 1,
            })
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn transfer_file_names_are_public_and_scoped() {
        let mut log = AndroidLog::default();
        assert!(!log.observe(b"Sending recovery.img"));
        assert!(log.observe(b"=== Uploading to Cloudflare R2 ==="));
        assert!(log.observe(b"Sending p3s/tag/boot.img"));
        assert_eq!(log.file.as_deref(), Some("boot.img"));
        assert!(log.observe(b"Sending p3sks/kernelsu-next/SM-G998N-20261229-KernelSU-Next.zip"));
        assert_eq!(
            log.file.as_deref(),
            Some("SM-G998N-20261229-KernelSU-Next.zip")
        );
        assert!(log.observe(b"Sending SM-G998B-20261229-restore-boot.tar"));
        assert!(!log.observe(b"Sending SM-G998B-20261229-secret.txt"));
        assert!(!log.observe(b"Sending private.zip"));
        assert!(!log.observe(b"Sending vbmeta.img?token=secret"));
        assert!(log.observe(b"Sending EvolutionX-17.0-20261229-p3sks-12.5-Unofficial.zip"));
        assert!(log.observe(b"=== Verifying Cloudflare R2 ==="));
        assert!(log.file.is_none());
    }

    #[test]
    fn reports_rsync_during_the_sourceforge_transfer() {
        let mut log = AndroidLog::default();
        let progress = b"   893,517,824B  26%   5.40MB/s    0:07:34";
        assert!(!log.observe(progress));
        assert!(log.observe(b"=== Uploading to SourceForge ==="));
        assert!(log.observe(progress));
        let first = log.transfer.unwrap();
        assert_eq!(first.percent, 26);
        assert_eq!(first.label, "Uploading to SourceForge");
        assert_eq!(first.bytes_per_second, Some(5662310));
        assert_eq!(first.eta, Some(Duration::from_secs(454)));
        assert!(!log.observe(progress));
        assert!(log.observe(b"3,348,894,702B 100%   3.21MB/s    0:17:24 (xfr#9, to-chk=0/11)"));
        assert_eq!(log.transfer.unwrap().percent, 100);
        assert_eq!(log.transfer.unwrap().eta, None);
        assert!(!log.verified);
        assert!(log.observe(b"=== Verifying SourceForge files ==="));
        assert_eq!(log.transfer, None);
        assert!(!log.observe(progress));
        assert!(log.counts.is_none());
    }

    #[test]
    fn distinguishes_local_source_sync_from_uploads_and_compilation() {
        let mut log = AndroidLog::default();
        assert!(log.observe(b"=== Copying Android sources to SSD ==="));
        assert_eq!(log.setup, Some("Copying Android sources to SSD"));
        assert!(log.observe(b"  10,485,760   36%    3.20MB/s    0:00:06"));
        assert_eq!(log.transfer.unwrap().percent, 36);
        assert!(!log.observe(b"  8,388,608   30%    3.20MB/s    0:00:06"));
        assert!(log.observe(b"=== Checking SSD sources ==="));
        assert_eq!(log.transfer, None);
        assert!(!log.observe(b"  10,485,760  100%    3.20MB/s    0:00:00"));
        assert!(log.counts.is_none());
        assert!(!log.verified);
    }

    #[test]
    fn transfer_rates_are_scoped_and_refresh_at_the_same_percent() {
        let mut log = AndroidLog::default();
        assert!(log.observe(b"=== Uploading to Cloudflare R2 ==="));
        assert!(!log.observe(b"123B 2% sensitive/s 01:00:00"));
        assert!(!log.observe(b"[2/100] do not relay paths"));
        assert!(log.observe(b"1,200B 2% 1.50MiB/s 0:00:15"));
        assert!(log.observe(b"1,300B 2% 2.00MiB/s 0:00:10"));
        assert_eq!(log.transfer.unwrap().bytes_per_second, Some(2097152));
        assert!(log.observe(b"=== Verifying Cloudflare R2 ==="));
        assert!(log.transfer.is_none());
        assert!(log.observe(b"=== Downloading from Cloudflare R2 ==="));
        assert!(log.observe(b"120B 1% 900KiB/s 0:01:01"));
        assert_eq!(
            log.transfer.unwrap().label,
            "Downloading from Cloudflare R2"
        );
        assert!(log.observe(b"=== Checking download checksum ==="));
        assert!(log.transfer.is_none());
        assert!(!log.verified);
    }

    #[test]
    fn reports_setup_stages_without_counting_their_targets() {
        let mut log = AndroidLog::default();
        for (line, expected) in [
            ("Running product configuration...", "Configuring Android"),
            ("[100% 1/1] bootstrap blueprint", "Generating build graph"),
            (
                "[100% 3/3] initializing Make module parser",
                "Reading Android makefiles",
            ),
            (
                "[100% 135/135] finishing Make module rules",
                "Resolving module dependencies",
            ),
            (
                "[100% 137/137] finishing Make packaging rules",
                "Preparing packaging rules",
            ),
            (
                "[100% 161/161] writing make module actions",
                "Writing Ninja rules",
            ),
        ] {
            assert!(log.observe(line.as_bytes()));
            assert!(!log.observe(line.as_bytes()));
            assert!(!log.observe(b"[100% 1/1] unrelated setup step"));
            assert_eq!(log.setup, Some(expected));
            assert_eq!(log.counts, None);
            assert!(!log.ninja && !log.verified);
        }
        assert!(log.observe(b"Starting ninja..."));
        assert_eq!(log.setup, None);
        assert!(!log.observe(b"Running globs..."));
    }

    #[test]
    fn ignores_setup_and_reports_main_ninja_counts() {
        let mut log = AndroidLog::default();
        assert!(!log.observe(b"[100% 316/316] writing packaging rules ..."));
        assert_eq!(log.counts, None);
        assert!(log.observe(b"Starting ninja...\r\n"));
        assert!(log.observe(b"[  1% 317/20020] compiling"));
        assert_eq!(log.counts, Some((317, 20020)));
        assert!(!log.observe(b"[  1% 317/20020] repeated"));
        assert!(!log.observe(b"[8/8] inner build"));
        assert!(!log.observe(b"[ 42% 9999/0] invalid"));
        assert!(!log.observe(b"[ 42% 9999/10] invalid"));
        assert!(log.observe(b"[100% 20020/20020] recoveryimage"));
        assert_eq!(log.counts, Some((20020, 20020)));
        assert!(!log.verified);
    }

    #[test]
    fn packaging_is_scoped_to_a_rom_and_resets_on_a_new_build() {
        let mut log = AndroidLog::default();
        let start = b"=== Evolution X p3s build (test) ===";
        let target = b"[ 99% 37136/37139] Building target files: out/private";
        assert!(log.observe(b"Starting ninja..."));
        assert!(log.observe(target));
        assert!(!log.packaging_ota);
        assert!(log.observe(start));
        assert!(!log.observe(target));
        assert!(log.observe(b"Starting ninja..."));
        assert!(log.observe(b"[ 99% 37135/37139] echo Building target files: out/private"));
        assert!(!log.packaging_ota);
        assert!(log.observe(target));
        assert!(log.packaging_ota);
        assert!(log.observe(b"[ 99% 37137/37139] another action"));
        assert!(log.packaging_ota && !log.verified);
        assert!(log.observe(b"Starting ninja..."));
        assert!(!log.packaging_ota);
        assert!(log.observe(b"[ 99% 37138/37139] Package OTA: out/private"));
        assert!(log.packaging_ota);
        assert!(log.observe(start));
        assert!(!log.packaging_ota && log.counts.is_none());
    }

    #[test]
    fn recovery_needs_the_final_package_check() {
        for model in ["SM-G998B", "SM-G998N"] {
            let mut log = AndroidLog::default();
            assert!(log.observe(b"TARGET_PRODUCT=twrp_p3s"));
            assert_eq!(log.setup, Some("Configuring recovery"));
            assert!(log.observe(b"[ 0% 1/1025] regenerate globs shard 0 of 1024"));
            assert_eq!(log.setup, Some("Generating build graph"));
            assert!(log.observe(b"[100% 1026/1026] initializing build system ..."));
            assert_eq!(log.setup, Some("Reading Android makefiles"));
            assert!(log.observe(b"[100% 1097/1097] writing build rules ..."));
            assert_eq!(log.setup, Some("Writing Ninja rules"));
            assert_eq!(log.counts, None);
            log.observe(b"Starting ninja...");
            log.observe(b"[2/2] build recoveryimage");
            log.observe(b"#### build completed successfully (01:28) ####");
            assert!(!log.verified);
            log.observe(
                format!("Verified 64,000,000 bytes for {model}. Local files in /out").as_bytes(),
            );
            log.observe(b"\n");
            assert!(log.verified);
        }
    }

    #[test]
    fn a_later_error_supersedes_android_success() {
        let mut log = AndroidLog::default();
        log.observe(b"Starting ninja...");
        log.observe(b"[ 99% 476/477] packaging");
        log.observe(b"#### build completed successfully (02:17:41 (hh:mm:ss)) ####");
        assert!(log.verified);
        log.observe(b"scripts/build.sh: unexpected EOF");
        assert!(!log.verified);
        assert!(log.observe(b"=== Evolution X p3s build (later) ==="));
        assert_eq!(log.setup, Some("Configuring Android"));
        assert!(!log.ninja && log.counts.is_none());
        log.observe(b"Starting ninja...");
        log.observe(b"#### build completed successfully (02:17:41 (hh:mm:ss)) ####");
        assert!(!log.verified);
        log.observe(b"=== ccache summary ===");
        log.observe(b"=== Evolution X build complete ===");
        assert!(log.verified);
    }

    #[test]
    fn a_live_pid_has_a_stable_start_time() {
        let me = std::process::id();
        assert!(process(me).is_some_and(|(start, paused)| start != 0 && !paused));
        assert_eq!(process(0), None);
    }
}
