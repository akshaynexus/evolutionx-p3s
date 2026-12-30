"""Keep Evolution X credentials in systemd user credentials or the Linux login keyring."""

import argparse
from getpass import getpass, GetPassWarning
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import warnings

SERVICE = "evolutionx.appaiproxy.com"
ROOT = Path(__file__).resolve().parents[1]
FIELDS = {
    "account": ("CLOUDFLARE_ACCOUNT_ID",),
    "worker": ("CLOUDFLARE_API_TOKEN",),
    "r2": ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"),
}


def validate(group, values):
    if len(values) != len(FIELDS[group]) or any(not re.fullmatch(r"[!-~]+", v) for v in values):
        raise ValueError(f"Invalid {group} entry. Supply one non-empty value per field.")
    if group == "account" and not re.fullmatch("[0-9a-f]{32}", values[0]):
        raise ValueError("Expected a 32-character lowercase hexadecimal Cloudflare account ID.")


def encrypted_path(group):
    return Path.home() / ".config" / "evolutionx-p3s" / "credentials" / (group + ".cred")


def systemd_creds(group, action, data):
    # No interactive unlock. Do not allow credentials encrypted with a null key.
    flag = "--with-key=host" if action == "encrypt" else "--refuse-null"
    args = ["systemd-creds", "--user", "--no-ask-password", "--name=" + SERVICE + "." + group,
            flag, action, "-", "-"]
    try:
        result = subprocess.run(args, input=data, capture_output=True, timeout=12)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("The systemd user credential service is unavailable.") from None
    if result.returncode or not result.stdout:
        raise RuntimeError(f"Could not {action} the {group} entry with systemd-creds.")
    return result.stdout


def save_encrypted(group, values):
    validate(group, values)
    path = encrypted_path(group)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    plain = "\n".join(values).encode()
    protected = systemd_creds(group, "encrypt", plain)
    if systemd_creds(group, "decrypt", protected) != plain:
        raise RuntimeError("Encrypted entry failed verification. Previous entry retained.")
    # Only ciphertext touches disk. Replace a key pair as a single mode-0600 file.
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        with tempfile.NamedTemporaryFile(dir=staging, delete=False) as tmp:
            tmp.write(protected)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)


def keyring(group, values=None):
    path = encrypted_path(group)
    if path.exists():
        if values is not None:
            return save_encrypted(group, values)
        parts = systemd_creds(group, "decrypt", path.read_bytes()).decode().split("\n")
        validate(group, parts)
        return dict(zip(FIELDS[group], parts))
    # Attributes and labels are searchable. Only the payload may contain credentials.
    args = ["secret-tool"]
    if values is None:
        args.append("lookup")
    else:
        validate(group, values)
        args.extend(["store", "--label", "Evolution X CDN · " + group])
    args.extend(["service", SERVICE, "usage", group])
    try:
        result = subprocess.run(args, capture_output=True, text=True,
                                input=None if values is None else "\n".join(values), timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Check secret-tool and unlock the login keyring.") from None
    if result.returncode:
        if values is None:
            return None
        raise RuntimeError(f"Unable to save {group} in the login keyring.")
    if values is None:
        parts = result.stdout.removesuffix("\n").split("\n")
        validate(group, parts)
        return dict(zip(FIELDS[group], parts))


def credentials(group):
    result = {}
    for part in ("account", group):
        entry = keyring(part)
        if not entry:
            raise RuntimeError(f"Missing or locked {part} entry. Check scripts/cdn_access.py status.")
        result.update(entry)
    return result


def store(group, *, systemd=False):
    # Once the account uses systemd, new keys use the same store.
    systemd = systemd or encrypted_path(group).exists() or encrypted_path("account").exists()
    if systemd:
        probe = systemd_creds(group, "encrypt", b"check")
        if systemd_creds(group, "decrypt", probe) != b"check":
            raise RuntimeError("Credential service unavailable. No key was requested.")
        print("Using systemd user credentials.", flush=True)
    elif sys.stdin.isatty():
        print("Using the desktop login keyring. Unlock it first or use --systemd.", flush=True)
    # Store both halves of an R2 key together, including when replacing a key.
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        if sys.stdin.isatty():
            values = [getpass(name + " (hidden): ") for name in FIELDS[group]]
        else:
            values = sys.stdin.read().removesuffix("\n").split("\n")
    if systemd:
        save_encrypted(group, values)
    else:
        keyring(group, values)
    print("Saved " + ", ".join(FIELDS[group]))


def worker_environment(*, wrangler_login=False):
    # No R2 credentials, progress tokens, shell profile or arbitrary command arguments.
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "TERM") if key in os.environ}
    access = keyring("account") if wrangler_login else credentials("worker")
    if not access:
        raise RuntimeError("Missing Cloudflare account. Check scripts/cdn_access.py status.")
    env.update(access, WRANGLER_SEND_METRICS="false")
    return env


def statistics_hash(password):
    """Return the salted verifier expected by ota/statistics.mjs."""
    if (not password.strip() or len(password.encode("utf-16-le")) > 512
            or any(c in password for c in "\n\r\0")):
        raise ValueError("Choose a non-empty, single-line password of at most 256 characters.")
    salt = os.urandom(16)
    result = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=5, dklen=32)
    return f"scrypt$16384$8$5${salt.hex()}${result.hex()}"


def rotate_statistics_password(*, wrangler_login=False):
    env = worker_environment(wrangler_login=wrangler_login)
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        if sys.stdin.isatty():
            password = getpass("New statistics password (hidden): ")
            if password != getpass("Confirm statistics password (hidden): "):
                raise ValueError("Passwords differ. No change made.")
        else:
            password = sys.stdin.read(1026).removesuffix("\n")
    verifier = statistics_hash(password)
    # Wrangler reads the verifier via stdin. Suppress CLI diagnostics that
    # could reproduce the request payload on failure.
    result = subprocess.run(["wrangler", "secret", "put", "STATS_PASSWORD_HASH",
                             "--config", "ota/wrangler.jsonc"], env=env, cwd=ROOT,
                            input=verifier.encode("ascii"), capture_output=True)
    if result.returncode:
        raise RuntimeError("Could not confirm the password change. Check the live Worker version before retrying.")
    print("Updated the statistics password. Previous sessions will no longer authenticate.")


def deploy():
    env = worker_environment()
    return subprocess.run(["wrangler", "deploy", "--config", "ota/wrangler.jsonc"],
                          env=env, cwd=ROOT).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("store", help="Save or replace one entry using hidden input")
    save.add_argument("group", choices=FIELDS)
    save.add_argument("--systemd", action="store_true", help="Use user-scoped systemd encryption without a desktop prompt")
    commands.add_parser("status", help="Report availability without showing values")
    commands.add_parser("deploy", help="Deploy the website to the live Worker using the saved token")
    stats = commands.add_parser("stats-password", help="Rotate the live statistics password and expire sessions")
    stats.add_argument("--wrangler-login", action="store_true", help="Use the current Wrangler session")
    args = parser.parse_args()
    if args.command == "store":
        store(args.group, systemd=args.systemd)
    elif args.command == "deploy":
        return deploy()
    elif args.command == "stats-password":
        rotate_statistics_password(wrangler_login=args.wrangler_login)
    else:
        for group, names in FIELDS.items():
            print(", ".join(names), "available" if keyring(group) else "missing or locked")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EOFError, GetPassWarning):
        sys.exit("Secure input unavailable. Use an interactive terminal or protected standard input.")
    except (RuntimeError, ValueError, OSError) as error:
        sys.exit(str(error))
