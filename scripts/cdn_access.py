"""Keep the Evolution X Worker and R2 publisher credentials in the Linux login keyring."""

import argparse
from getpass import getpass, GetPassWarning
import os
from pathlib import Path
import re
import subprocess
import sys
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


def keyring(group, values=None):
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


def store(group):
    # Store both halves of an R2 key together, including when replacing a key.
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        if sys.stdin.isatty():
            values = [getpass(name + " (hidden): ") for name in FIELDS[group]]
        else:
            values = sys.stdin.read().removesuffix("\n").split("\n")
    keyring(group, values)
    print("Saved " + ", ".join(FIELDS[group]))


def deploy():
    # No R2 credentials, progress tokens, shell profile or arbitrary command arguments.
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "TERM") if key in os.environ}
    env.update(credentials("worker"), WRANGLER_SEND_METRICS="false")
    return subprocess.run(["wrangler", "deploy", "--config", "ota/wrangler.jsonc"],
                          env=env, cwd=ROOT).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("store", help="Save or replace one entry using hidden input")
    save.add_argument("group", choices=FIELDS)
    commands.add_parser("status", help="Report availability without showing values")
    commands.add_parser("deploy", help="Deploy the website to the live Worker using the saved token")
    args = parser.parse_args()
    if args.command == "store":
        store(args.group)
    elif args.command == "deploy":
        return deploy()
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
