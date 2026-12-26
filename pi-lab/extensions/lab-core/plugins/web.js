export const manifest = {
  name: "web",
  version: "1.0.0",
  description: "Web search and readable fetch with cache and graceful offline fallback",
  permissions: ["lab-read"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "web_fetch",
    label: "Web Fetch",
    description: "Fetch a URL and return readable text with title and cached flag.",
    parameters: host.Type.Object({ url: host.Type.String({ minLength: 1, description: "Public HTTP(S) URL" }) }),
    annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: true },
    async execute(_id, p) {
      const out = host.py("web.py", ["--root", host.ROOT, "--fetch", p.url]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "web_search",
    label: "Web Search",
    description: "Search the web and return result titles + URLs (graceful when offline).",
    parameters: host.Type.Object({ query: host.Type.String({ minLength: 1 }) }),
    annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: true },
    async execute(_id, p) {
      const out = host.py("web.py", ["--root", host.ROOT, "--search", p.query]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerCommand("web", {
    description: "Web: /web <query> or /web fetch <url>",
    handler: async (args, ctx) => {
      const a = String(args || "").trim();
      const out = a.startsWith("fetch ")
        ? host.py("web.py", ["--root", host.ROOT, "--fetch", a.slice(6).trim()])
        : host.py("web.py", ["--root", host.ROOT, "--search", a]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info"); else console.log(out);
    },
  });
}
