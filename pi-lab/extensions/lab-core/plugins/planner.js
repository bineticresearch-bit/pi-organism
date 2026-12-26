export const manifest = {
  name: "planner",
  version: "1.0.0",
  description: "Goal stack: create goals, pull next step, update status, budgets",
  permissions: ["organism", "lab-read", "lab-write"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "plan_create",
    label: "Create Plan",
    description: "Create a goal with steps, priority and step budget.",
    parameters: host.Type.Object({
      goal: host.Type.String(),
      steps: host.Type.Optional(host.Type.String({ description: "comma-separated steps" })),
      priority: host.Type.Optional(host.Type.Number()),
      budget: host.Type.Optional(host.Type.Number()),
    }),
    async execute(_id, p) {
      const args = ["--root", host.ROOT, "--create", p.goal];
      if (p.steps) args.push("--steps", p.steps);
      if (p.priority != null) args.push("--priority", String(p.priority));
      if (p.budget != null) args.push("--budget", String(p.budget));
      const out = host.py("planner.py", args);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "plan_next",
    label: "Next Plan Step",
    description: "Pop the next actionable step from the goal stack (respects budget).",
    parameters: host.Type.Object({}),
    async execute() {
      const out = host.py("planner.py", ["--root", host.ROOT, "--next"]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "plan_update",
    label: "Update Plan",
    description: "Mark a step or goal done/blocked/open with an optional note.",
    parameters: host.Type.Object({
      goal_id: host.Type.String(),
      step_id: host.Type.Optional(host.Type.String()),
      status: host.Type.Optional(host.Type.String()),
      note: host.Type.Optional(host.Type.String()),
    }),
    async execute(_id, p) {
      const args = ["--root", host.ROOT, "--update", p.goal_id,
        "--status", p.status || "done"];
      if (p.step_id) args.push("--step", p.step_id);
      if (p.note) args.push("--note", p.note);
      const out = host.py("planner.py", args);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerCommand("plan", {
    description: "Plan: /plan status | /plan <goal>",
    handler: async (args, ctx) => {
      const a = String(args || "").trim();
      const out = a && a !== "status"
        ? host.py("planner.py", ["--root", host.ROOT, "--create", a])
        : host.py("planner.py", ["--root", host.ROOT, "--status"]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info"); else console.log(out);
    },
  });
}
