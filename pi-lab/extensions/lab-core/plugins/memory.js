export const manifest = {
  name: "memory",
  version: "1.0.0",
  description: "Research memory: recall over KB + organism, remember claims with provenance",
  permissions: ["organism", "lab-read", "lab-write"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "memory_recall",
    label: "Memory Recall",
    description: "Recall relevant knowledge from the KB, claims and shared organism chat.",
    parameters: host.Type.Object({
      query: host.Type.String(),
      k: host.Type.Optional(host.Type.Number()),
    }),
    async execute(_id, p) {
      const out = host.py("memory_cli.py", ["--root", host.ROOT, "--recall", p.query,
        "--k", String(p.k || 6)]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "memory_remember",
    label: "Memory Remember",
    description: "Store a claim in the knowledge base with provenance and an organism receipt.",
    parameters: host.Type.Object({
      text: host.Type.String(),
      status: host.Type.Optional(host.Type.String()),
    }),
    async execute(_id, p) {
      const out = host.py("memory_cli.py", ["--root", host.ROOT, "--remember", p.text,
        "--status", p.status || "unknown"]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerCommand("recall", {
    description: "Recall from research memory: /recall <query>",
    handler: async (args, ctx) => {
      const out = host.py("memory_cli.py", ["--root", host.ROOT, "--recall", String(args || "")]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info"); else console.log(out);
    },
  });
  pi.registerCommand("remember", {
    description: "Remember a fact/claim: /remember <text>",
    handler: async (args, ctx) => {
      const out = host.py("memory_cli.py", ["--root", host.ROOT, "--remember", String(args || "")]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1200), "info"); else console.log(out);
    },
  });
}
