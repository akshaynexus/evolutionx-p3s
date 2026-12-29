# Evolution X download site

The [Worker](../ota/worker.mjs) serves the website and the phone Updater on [evolutionx.appaiproxy.com](https://evolutionx.appaiproxy.com/). Deploying the site changes its code and static assets. Publishing a ROM is a separate [release operation](RELEASING.md#publish).

## Pick the right files

| Page | Supported model | Stable feed |
| --- | --- | --- |
| `/` or `/p3s` | International SM-G998B and SM-G998B/DS | `builds/p3s.json` |
| `/p3sks` | Korean SM-G998N | `builds/p3sks.json` |

Both models report `p3s` to Android. Validate the variant in the URL, ZIP name and release record before presenting any files. An empty channel shows compatibility information only. A read error or an inconsistent record shows a retry page with HTTP 503.

The full ROM ZIP comes from the selected feed. The matching SourceForge folder supplies `SHA256SUMS`, the Windows Odin archive and the two Linux images. Keep those files together when publishing. The [on-page guide](../ota/downloads.mjs) follows [INSTALL.md](INSTALL.md) and the firmware bases in [RELEASING.md](RELEASING.md). Check them together when the firmware, signing keys or update procedure changes.

During the December rollout the web page offers the verified [December 28 international package](https://sourceforge.net/projects/evolutionx-p3s/files/p3s/v12.5-20261228-p3s/) when the feed still names the exact December 26 ZIP, size and SHA-256. This exception affects only the website. A new or empty feed disables it automatically. Remove the exception and its test after promotion. If the package must be withdrawn before promotion, remove the exception as well.

## Save access once

Use separate credentials for each task. The account ID is an identifier shared by the two Cloudflare operations. The project name and hostname are public configuration.

| Keyring entry | Values in prompt order | Access needed |
| --- | --- | --- |
| `account` | `CLOUDFLARE_ACCOUNT_ID` | The account containing the existing Worker and bucket |
| `worker` | `CLOUDFLARE_API_TOKEN` | [Editor for the existing Worker](https://developers.cloudflare.com/workers/authorization/workers/) `evolutionx-p3s-cnb` |
| `r2` | `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` | [R2 S3 credentials](https://developers.cloudflare.com/r2/api/tokens/) with Object Read & Write restricted to bucket `evolutionx-p3s-cnb` |
| SSH agent | The existing SourceForge SSH identity | Write access to the `evolutionx-p3s` project as `akshaynexus` |

Only `account` and `worker` are needed to deploy the website. The current Worker reads R2 through the `ROM` binding. Leave the bucket private. An unchanged custom domain needs no route edit. Changing the domain or routes also requires Workers Routes Write for the affected zone. Avoid a global API key.

On Linux, unlock the login keyring and install [secret-tool](https://manpages.debian.org/unstable/libsecret-tools/secret-tool.1.en.html). Run each required command from the repository root in a private terminal. Values are entered at hidden prompts. Repeating a store command replaces that entry. Save the two R2 fields together when rotating a key.

```bash
python3 scripts/cdn_access.py store account
python3 scripts/cdn_access.py store worker
python3 scripts/cdn_access.py store r2
python3 scripts/cdn_access.py status
```

Status reports availability only. The helper uses the local Secret Service with public attributes `service=evolutionx.appaiproxy.com` and `usage=account`, `worker` or `r2`. It does not sync to other computers. Keep a backup in a trusted password manager, especially the R2 secret shown when creating the pair. Replace expired or revoked credentials. Never paste secrets into chat, command arguments, build logs or repository files.

For a tested, separately approved ROM release, prefix the usual [publication command](RELEASING.md#publish) with `EVO_CDN_KEYRING=1` to let `scripts/ota.py` pass only the saved R2 pair to boto3. Existing CI environments can keep using their configured account ID and boto3 credentials. Neither mode needs a Worker API token for ROM uploads.

## Check and deploy the site

Node 24 and the following development tools were used for local checks. The optional browser tests intercept requests in Chromium, use synthetic release data and run axe checks in light and dark themes. They do not connect to production. The browser needs a host with the Chromium sandbox enabled.

```bash
node tests/ota-worker.test.mjs
python3 -B -m unittest discover -s tests -p 'test_cdn_access.py' -v

qa="$PWD/out/cdn-qa"
npm install --prefix "$qa" --no-save --ignore-scripts --no-audit --no-fund \
  wrangler@4.168.0 playwright-core@1.64.1 axe-core@4.11.1
"$qa/node_modules/.bin/playwright-core" install --only-shell chromium
NODE_PATH="$qa/node_modules" node tests/ota-browser.mjs
"$qa/node_modules/.bin/wrangler" deploy --dry-run --config ota/wrangler.jsonc
```

After reviewing the dry run and approving a website deployment, run the following **live deployment** command. It supplies the stored account ID and Worker token to Wrangler.

```bash
PATH="$qa/node_modules/.bin:$PATH" python3 scripts/cdn_access.py deploy
```

Check both model pages, a stylesheet, each feed, release notes and a ZIP byte range on the custom hostname. See the [endpoint table](RELEASING.md#update-service). An unpublished model should have no file links. Check Android Updater separately before promoting a new ZIP.

## Assets and credits

[Workers Static Assets](https://developers.cloudflare.com/workers/static-assets/binding/) serves [ota/public](../ota/public/) without an HTML or SPA fallback. The Worker generates the HTML and the update responses. The layout takes cues from [Material 3 Expressive](https://design.google/library/expressive-material-design-google-research) and uses local fonts and artwork.

- [Google Sans Flex Latin WOFF2](https://fonts.gstatic.com/s/googlesansflex/v28/t5svIQcYNIWbFgDgAAzZ34auoVyXkJCOvoOmPWNbN5hF8Ju1x5Vwd0N3l9sIcwowNJwGpVd4AZzz0v6lJ4qFXNZhGjLvDSkV4W6GGn8.woff2) is distributed under the [SIL Open Font License](../ota/public/assets/OFL.txt).
- The phone illustration was drawn for this project. Its emblem and the header mark use cropped, recolored paths from [Evolution X Settings](https://github.com/Evolution-X/packages_apps_Settings/blob/8b95afe01407ddf89f19efc36ef31f3d5e030c6a/res/values/evolution_logo_paths.xml) under the [Apache License 2.0](../ota/public/assets/Apache-2.0.txt).
