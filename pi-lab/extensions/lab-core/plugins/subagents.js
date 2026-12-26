export const manifest = {
  name: "subagents",
  version: "1.0.0",
  description: "Spawn role-scoped worker subagents and collect attributed results",
  permissions: ["organism", "lab-read", "lab-write"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "subagent_spawn",
    label: "Spawn Subagent",
    description: "Run a role-scoped worker on a task (jobs: think, decompose, claim, recall, status).",
    parameters: host.Type.Object({
      role: host.Type.Union(["researcher", "Ada", "Bram", "Cy", "Dee", "Eli", "Fay"].map((v) => host.Type.Literal(v)), { description: "worker role" }),
      task: host.Type.String({ minLength: 1 }),
      job: host.Type.Optional(host.Type.Union(["think", "decompose", "claim", "recall", "status"].map((v) => host.Type.Literal(v)))),
    }),
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false },
    async execute(_id, p) {
      const out = host.py("subagent.py", ["--root", host.ROOT, "--role", p.role,
        "--task", p.task, "--job", p.job || "think"]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerCommand("spawn", {
    description: "Spawn a subagent: /spawn <role> <task>",
    handler: async (args, ctx) => {
      const parts = String(args || "").trim().split(/\s+/);
      const role = parts.shift() || "researcher";
      const task = parts.join(" ") || "status";
      const out = host.py("subagent.py", ["--root", host.ROOT, "--role", role,
        "--task", task, "--job", "think"]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info"); else console.log(out);
    },
  });
}
