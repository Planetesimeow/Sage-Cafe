import shell from "../public/index.html?raw";
import { serveGreetings } from "./greetings.mjs";

export default {
  async fetch(request: Request, env: Cloudflare.Env) {
    const path = new URL(request.url).pathname;
    if (path.startsWith("/api/shiori/greetings/")) {
      return serveGreetings(request, env, path.slice("/api/shiori/greetings/".length));
    }
    if ((path === "/" || path === "/index.html") && ["GET","HEAD"].includes(request.method)) {
      return new Response(request.method === "HEAD" ? null : shell, {
        headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache" }
      });
    }
    return env.ASSETS ? env.ASSETS.fetch(request) : new Response(null, {status:404});
  }
};
