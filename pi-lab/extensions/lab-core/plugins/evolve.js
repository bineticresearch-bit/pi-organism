export const manifest = {
  name: "evolve",
  version: "1.0.0",
  description: "Infrastructure evolution agent: assess, propose, safely evolve and self-check the AI infrastructure",
  permissions: ["organism", "lab-read", "lab-write"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "infra_assess",
    label: "Assess Infrastructure",
    description: "Score the lab/AI infrastructure and list concrete gaps.",
    parameters: host.Type.Object({}),
    async execute() {
      const out = host.py("infra.py", ["--root", host.ROOT, "--assess"]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "infra_propose",
    label: "Propose Infrastructure Evolution",
    description: "Turn the top infrastructure gaps into planner goals.",
    parameters: host.Type.Object({}),
    async execute() {
      const out = host.py("infra.py", ["--root", host.ROOT, "--propose"]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "infra_evolve",
    label: "Evolve Infrastructure",
    description: "Apply safe reversible infrastructure improvements, re-run self-check and record a receipt.",
    parameters: host.Type.Object({
      dry_run: host.Type.Optional(host.Type.Boolean()),
    }),
    async execute(_id, p) {
      const args = ["--root", host.ROOT, "--evolve"];
      if (p.dry_run) args.push("--dry-run");
      const out = host.py("infra.py", args, 180000);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerCommand("evolve", {
    description: "Infrastructure evolution: /evolve assess|propose|run",
    handler: async (args, ctx) => {
      const a = String(args || "").trim();
      const mode = a === "assess" ? "--assess" : a === "propose" ? "--propose" : "--evolve";
      const out = host.py("infra.py", ["--root", host.ROOT, mode], 180000);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 2000), "info"); else console.log(out);
    },
  });
}
