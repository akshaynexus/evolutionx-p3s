// Only reachable through an authenticated account's private service binding.
// No public route, Worker secret, R2 credentials, console output or scheduled trigger.
import { DurableObject } from "cloudflare:workers";

export class Mirror extends DurableObject {
  async fetch(request) {
    const path = new URL(request.url).pathname;
    const container = this.ctx.container;
    if (request.method === "POST" && path === "/shutdown") {
      if (container.running) await container.destroy();
      return Response.json({ running: container.running });
    }
    if (!container.running) {
      // Status and upload calls must never start a new job implicitly.
      if (request.method !== "GET" || path !== "/ready") {
        return Response.json({ state: "stopped" }, { status: 409 });
      }
      container.start({ image: container.images.base, instance: "standard-1", enableInternet: true });
    }
    await container.setInactivityTimeout(180_000);
    const port = container.getTcpPort(8080);
    if (path === "/ready") {
      for (let i = 0; i < 40; i++) {
        try {
          const response = await port.fetch("http://container/ready");
          if (response.ok) return response;
        } catch { /* process is still starting */ }
        await new Promise(resolve => setTimeout(resolve, 500));
      }
      return new Response(null, { status: 503 });
    }
    // Only an authorized upload carries a body. Keep the account's proxy
    // credentials and all other headers outside the container.
    const upload = path.startsWith("/upload/");
    return port.fetch("http://container" + path, {
      method: request.method,
      body: upload ? await request.arrayBuffer() : undefined,
    });
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const allowed = request.method === "GET"
      ? /^\/(ready|check|status\/[0-9]{1,7})$/.test(url.pathname)
      : request.method === "POST" && /^\/(shutdown|(?:stage|upload)\/v12\.5-[0-9]{8}-p3s(?:ks)?)$/.test(url.pathname);
    const length = request.headers.get("Content-Length") ?? "0";
    const upload = url.pathname.startsWith("/upload/");
    if (url.origin !== "https://mirror.internal" || url.search || !allowed ||
        !/^(0|[1-9]\d{0,3})$/.test(length) || Number(length) > 8192 ||
        (upload ? !request.body || length === "0" : length !== "0")) {
      return new Response(null, { status: 404 });
    }
    return env.MIRROR.getByName("release").fetch(request);
  },
};
