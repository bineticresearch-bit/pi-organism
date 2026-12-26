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
      role: host.Type.String({ description: "researcher, Ada, Bram, Cy, Dee, Eli, Fay" }),
      task: host.Type.String(),
      job: host.Type.Optional(host.Type.String()),
    }),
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
