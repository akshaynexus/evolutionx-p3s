# Optional private SourceForge relay

Use the [local publisher](../../docs/RELEASING.md#transfer-only-an-authorized-release) when the verified release is already on the upload host. Nothing in the regular publisher deploys this relay. It is for a one-off, separately authorized transfer of a **regular ROM** from the live CDN to SourceForge. It cannot publish KernelSU files or change a feed.

The container downloads the nine public files **inside Cloudflare**, verifies them against a reviewed checksum list and uploads them one at a time over SSH. The local client receives status messages. Container, registry and network usage can count toward the account’s bill.

## Before starting

- Get explicit permission to run the relay and to send the selected SSH identity to Cloudflare for this transfer. Anyone who obtains that identity has its SourceForge permissions. Prefer a temporary identity with access limited to the project. A local SSH agent alone cannot authenticate this off-host job.
- Use an isolated Cloudflare session for the correct account with Worker and Container access. Review the deployment and confirm no other job owns the configured names. Leave the production download Worker, user’s normal Wrangler session and R2 credentials alone.
- Independently verify the public FRS host key in [known_hosts](known_hosts). A failed pin check is a reason to stop. Verify the release metadata, all nine public HEAD responses and the reviewed eight-entry checksum file before staging. The checksum file itself is the ninth file.

## Build a narrow context

Run from the repository root. Set `tag` to one approved tag. Use a fresh directory outside the checkout. Include only the selected manifest and the files listed here.

```bash
umask 077
ctx="$(mktemp -d)"
mkdir -p "$ctx/scripts" "$ctx/ota/checksums"
cp tools/sourceforge-relay/{Dockerfile,worker.mjs,wrangler.jsonc,relay.py,known_hosts} "$ctx/"
cp scripts/{cdn_bundle.py,ota.py,sf-transfer.sh,transfers.py} "$ctx/scripts/"
cp "ota/checksums/${tag:?Set an approved release tag}.sha256" "$ctx/ota/checksums/"
```

Review the context before building. Keep all credentials, profiles, logs, `.git`, ROMs and other output outside it. Build a Linux amd64 image from that directory and push it to the private registry. Pin `containers[0].images.base` to the returned registry image digest in a disposable copy of `wrangler.jsonc`. Keep the Worker source alongside that copy. Use the [project Wrangler version](../../docs/CDN.md#check-and-deploy-the-site) for a dry run and then the separately authorized deployment. Record the Worker version, container application ID and image digest.

Before supplying a key, confirm that the deployed version matches the reviewed one, with no public route, workers.dev URL, previews, logging, SSH server, R2 bindings or scheduled triggers. The client uses a private account service binding. Never deploy `client.jsonc` as a public proxy.

## One transfer

Use Node 24 with Wrangler on `NODE_PATH`. The client must use the same isolated Cloudflare login. Keep the approved OpenSSH identity at mode 0600. It must work with noninteractive `ssh-add`. Do not remove a passphrase to use this tool. Avoid shell tracing and debug logging.

```bash
client=tools/sourceforge-relay/client.mjs
node "$client" check
bash scripts/ak-progress.sh "Cloudflare staging · $tag" -- node "$client" stage "$tag"
node "$client" status
```

`check` starts a container. Confirm the pin, free space, approved tag and final `staged` state. The next command sends the approved identity through a private request to the temporary agent. Set `keyfile` to its local path. Open it only in the child running the client.

```bash
bash scripts/ak-progress.sh "SourceForge relay · $tag" -- \
  bash -c 'exec node "$1" upload "$2" 3<"$3"' _ "$client" "$tag" "${keyfile:?Select the approved key}"
```

The client reads descriptor 3 and the container passes the bytes to `ssh-add` on stdin. The agent lifetime is capped at two hours. The container terminates the agent after the attempt and removes staging. Keep the observer attached. An idle container can stop after three minutes.

If disconnected, check `node "$client" status` and use `node "$client" follow "$tag"` to observe an existing job. Never replay an uncertain POST. After a failure or restart, reconcile the remote folder before considering any retry. Require `verified` after the rsync checksum comparison, then check the public mirror headers. Do not download the ROM to the operator’s machine.

## Tear down

After success or failure, stop the one-off instance using `node "$client" shutdown`. Verify that it stopped. Remove only the recorded container application, temporary Worker and Durable Object namespace, and registry image. Verify their absence in the account and check that the production deployment is unchanged. Remove the temporary login, local context and any temporary identity. Revoke access on SourceForge for a disposable identity. Shutdown alone does not delete cloud resources.
