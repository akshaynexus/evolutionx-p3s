# Evolution X download site

The [Worker](../ota/worker.mjs) serves the website and the phone Updater on [evolutionx.appaiproxy.com](https://evolutionx.appaiproxy.com/). Deploying the site changes its code and static assets. Publishing a ROM is a separate [release operation](RELEASING.md#publish).

## Pick the right files

| Page | Supported model | Updater feed |
| --- | --- | --- |
| `/` or `/p3s` | International SM-G998B and SM-G998B/DS · private keys | `signed/p3s.json` |
| `/p3sks` | Korean SM-G998N · private keys | `signed/p3sks.json` |
| `/archive/p3s` | December SM-G998B and SM-G998B/DS · public test keys | `builds/p3s.json` |
| `/archive/p3sks` | December SM-G998N · public test keys | `builds/p3sks.json` |

New visitors go directly to the privately signed builds. Existing links to `/signed/p3s` and `/signed/p3sks` open the same pages. Switching models stays within the current release or the archive. If the signed catalog is missing or invalid, the current page returns HTTP 503 without a download button.

The [signed catalog](../ota/signed.json) supplies the signed feeds, changelogs and file hashes. The [signing pipeline](../tools/signing/README.md) uploads files to a separate R2 prefix before deployment. The Worker checks the stored SHA-256 metadata for each signed download. The December pages link to a clean install guide. Their Updater feeds remain separate, and the signed feeds include only the full 5.4 ROM. The 5.10 alpha and matching restore packages are manual downloads.

Both models report `p3s` to Android. Validate the variant in the URL, ZIP name and release record before presenting any files. An empty archive shows compatibility information only. A read error or an inconsistent record shows a retry page with HTTP 503.

Each release page renders **Downloads**, **Install**, **Root** when supported, **Docs** and a locked **Statistics** tab. A reader can switch sections with the keyboard, keep the current section when changing models, follow a fragment link, or read the guides with JavaScript disabled. The desktop layout keeps the ROM beside matching device files. On smaller screens the same panels stack in reading order.

The [Korean Beta](https://evolutionx.appaiproxy.com/archive/p3sks#testing) has a confirmed boot report and a warning about switching to FHD+. The [international page](https://evolutionx.appaiproxy.com/archive/p3s#testing) separates earlier phone results from December 29 retests. Testing sections are tied to the inspected ROM hashes so a newer ZIP cannot inherit the reports.

The main download and phone update APIs always point to the unrooted ROM. The optional KernelSU section only appears for an exact, inspected ROM SHA-256. The private-key release has its own [allowlist](../ota/kernelsu-signed.json) and files under `signed/<variant>/<release>/kernelsu-next/`. [International](https://evolutionx.appaiproxy.com/archive/p3s#kernelsu) and [Korean](https://evolutionx.appaiproxy.com/archive/p3sks#kernelsu) packages live under each release’s separate `kernelsu-next/` folder. The Worker checks the [allowlist and object hashes](../ota/kernelsu.json) before serving those files.

Keep the [rendered guide](../ota/downloads.mjs), [installation instructions](INSTALL.md), [KernelSU guide](KERNELSU.md), [release process](RELEASING.md) and [XDA post](XDA_POST_20261229.txt) consistent. Firmware, hashes, release date and model guards must match the actual ROM when adding another file set.

The opt-in Linux 5.10 channel at `experimental/p3s.json` and `experimental/p3sks.json` comes from [ota/experimental.json](../ota/experimental.json), not from R2 records. It does not change either stable feed. Its files and how to publish them are described on the `experimental/floppy-5.10` branch in `tools/floppy-510/README.md`.

## Private statistics

Open [Statistics](https://evolutionx.appaiproxy.com/#statistics) on the production HTTPS site. Both variant pages share the same dashboard. Sign in with the maintainer password and choose 7, 14 or 30 UTC days, including today. Select **Daily counts** for the chart values. **Refresh** retrieves a new report. **Lock** revokes the current session. The HTTP preview only links to the secure site.

The [Worker](../ota/worker.mjs) counts successful page views, requests for either update API, ROM starts, device file requests, KernelSU files and restores. Downloads count when the Worker answers a whole-file GET or the first range. Subsequent ranges add to traffic. HEAD, single-byte probes, errors, checksums and metadata files are excluded. A retry of the first range can count again. The size reflects the response offered to the client, including any part lost on disconnect.

These are CDN requests. They cannot identify users, prove installation, measure completion or include direct SourceForge downloads. Counting starts with deployment. The [SQLite-backed Durable Object](../ota/main.mjs) aggregates by UTC day, model, category and published file path, pruning days outside the 30-day window on new traffic. Writes run in the background so a storage outage can undercount activity without breaking downloads. There is no public API for submitting counters. No raw IP addresses, user agents, query parameters, device identifiers or visitor cookies are stored in the counters.

The [authentication handler](../ota/statistics.mjs) verifies a salted [scrypt](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt) hash stored in the [Worker secret](https://developers.cloudflare.com/workers/configuration/secrets/) `STATS_PASSWORD_HASH`. It rejects access if configuration is missing. A [Cloudflare rate limit](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/) allows five login requests per minute per source at each location, using a keyed digest of the connecting address. Only the authenticated response contains the report. The Worker stores a digest of each short-lived session, sends a Secure, HttpOnly, SameSite=Strict cookie and checks the 15-minute expiry on the server. Changing the secret invalidates earlier sessions. Private responses have caching disabled.

### Change the statistics password

Use a new password of at least 16 characters from a password manager. Save it there before rotation. On a machine with the stored account ID, a signed-in Wrangler and the QA tools described below, run this **live change** once.

```bash
PATH="$qa/node_modules/.bin:$PATH" python3 scripts/cdn_access.py stats-password --wrangler-login
```

Omit `--wrangler-login` to use the saved Worker token. The command prompts twice, derives a new verifier locally and feeds it to Wrangler through standard input. It creates a new live Worker version. Keep the password and verifier out of command arguments, repository files, shell profiles and logs. Do not send a password via a URL. A normal code deployment preserves the secret. Keep the `ReleaseStatistics` class, database binding and migration history when updating the Worker.

## Save access once

Use separate credentials for each task. The account ID is an identifier shared by the two Cloudflare operations. The project name and hostname are public configuration.

| Keyring entry | Values in prompt order | Access needed |
| --- | --- | --- |
| `account` | `CLOUDFLARE_ACCOUNT_ID` | The account containing the existing Worker and bucket |
| `worker` | `CLOUDFLARE_API_TOKEN` | [Editor for the existing Worker](https://developers.cloudflare.com/workers/authorization/workers/) `evolutionx-p3s-cnb` |
| `r2` | `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` | [R2 S3 credentials](https://developers.cloudflare.com/r2/api/tokens/) with Object Read & Write restricted to bucket `evolutionx-p3s-cnb` |
| SSH agent | The existing SourceForge SSH identity | Write access to the `evolutionx-p3s` project as `akshaynexus` |

Only `account` and `worker` are needed to deploy the website. The current Worker reads R2 through the `ROM` binding. Leave the bucket private. An unchanged custom domain needs no route edit. Changing the domain or routes also requires Workers Routes Write for the affected zone. Avoid a global API key.

On a Linux host with systemd user credentials, store the account ID and R2 pair once. Only store a Worker token if you use token-based site deployment. A current Wrangler sign-in can deploy the site without that extra token. Run only the commands for entries that are missing or need rotation.

```bash
python3 scripts/cdn_access.py status
python3 scripts/cdn_access.py store account --systemd
python3 scripts/cdn_access.py store r2 --systemd
python3 scripts/cdn_access.py store worker --systemd
```

Enter values at the hidden prompts. The helper verifies an encrypt/decrypt round trip, then replaces each complete entry atomically in `~/.config/evolutionx-p3s/credentials`. It stores only encrypted bytes with mode 0600. These credentials are tied to the user and host. Keep a separate password-manager backup. The helper checks systemd before requesting input, so an unavailable service does not leave a prompt waiting for a desktop unlock.

A desktop user can use [Secret Service](https://manpages.debian.org/unstable/libsecret-tools/secret-tool.1.en.html) by installing `secret-tool`, unlocking the keyring and omitting `--systemd`. Existing encrypted entries take priority. Status reports availability without printing values.

For [approved uploads](RELEASING.md#publish), set only the lookup flag in the shell. For Fish, run `set -Ux EVO_CDN_KEYRING 1` once. For Bash, add `export EVO_CDN_KEYRING=1` to `~/.bashrc`. Keep API keys and SSH keys out of profiles, chat, command arguments and build logs. CI can use its own secret manager and boto3 credentials. SourceForge uses a separate authenticated SSH identity.

## Check and deploy the site

Node 24 and the following development tools were used for local checks. The optional browser tests intercept requests in Chromium, use synthetic release data and run axe checks in light and dark themes. They do not connect to production. The browser needs a host with the Chromium sandbox enabled.

```bash
node tests/ota-worker.test.mjs
node tests/ota-signed.test.mjs
node tests/ota-statistics.test.mjs
python3 -B -m unittest discover -s tests -p 'test_cdn_access.py' -v

qa="$PWD/out/cdn-qa"
npm install --prefix "$qa" --no-save --ignore-scripts --no-audit --no-fund \
  wrangler@4.168.0 playwright-core@1.64.1 axe-core@4.11.1
"$qa/node_modules/.bin/playwright-core" install --only-shell chromium
NODE_PATH="$qa/node_modules" node tests/ota-browser.mjs
bundle="$(mktemp -d "$qa/bundle.XXXXXX")"
"$qa/node_modules/.bin/wrangler" deploy --dry-run --config ota/wrangler.jsonc --outdir "$bundle"
NODE_PATH="$qa/node_modules" node tests/ota-statistics-runtime.mjs "$bundle/main.js"
```

After reviewing the dry run and approving a website deployment, run the following **live deployment** command. It supplies the stored account ID and Worker token to Wrangler.

```bash
PATH="$qa/node_modules/.bin:$PATH" python3 scripts/cdn_access.py deploy
```

An existing account session can instead use `"$qa/node_modules/.bin/wrangler" deploy --keep-vars --config ota/wrangler.jsonc` for the approved deployment. Check both model pages, CSS and JS, the two feeds, release notes and the [API views](RELEASING.md#update-service). Check binary availability with HTTP HEAD, preserving HEAD across mirror redirects. Compare the local hashes, R2 metadata and the remote rsync checksum results. Never pull a ROM back to the build machine just to verify a transfer. Test Updater on hardware separately.

## Assets and credits

[Workers Static Assets](https://developers.cloudflare.com/workers/static-assets/binding/) serves [ota/public](../ota/public/) without an HTML or SPA fallback. The Worker generates the HTML and the update responses. The layout takes cues from [Material 3 Expressive](https://design.google/library/expressive-material-design-google-research) and uses local fonts and artwork.

- [Google Sans Flex Latin WOFF2](https://fonts.gstatic.com/s/googlesansflex/v28/t5svIQcYNIWbFgDgAAzZ34auoVyXkJCOvoOmPWNbN5hF8Ju1x5Vwd0N3l9sIcwowNJwGpVd4AZzz0v6lJ4qFXNZhGjLvDSkV4W6GGn8.woff2) is distributed under the [SIL Open Font License](../ota/public/assets/OFL.txt).
- The phone illustration was drawn for this project. Its emblem and the header mark use cropped, recolored paths from [Evolution X Settings](https://github.com/Evolution-X/packages_apps_Settings/blob/8b95afe01407ddf89f19efc36ef31f3d5e030c6a/res/values/evolution_logo_paths.xml) under the [Apache License 2.0](../ota/public/assets/Apache-2.0.txt).
