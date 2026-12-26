export const manifest = {
  name: "reasoning",
  version: "1.0.0",
  description: "Challenge decomposition, theorem registry, formal checks, equation solver",
  permissions: ["organism", "lab-read", "lab-write"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "decompose_challenge",
    label: "Decompose Challenge",
    description: "Decompose a challenge into elementary properties, relational neighbors and higher-order relations.",
    parameters: host.Type.Object({ text: host.Type.String({ description: "challenge text" }) }),
    async execute(_id, p) {
      const out = host.py("reasoning_cli.py", ["--root", host.ROOT, "--decompose", p.text]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "theorems_consider",
    label: "Consider Theorems",
    description: "Return relevant + universal theorems and equation systems, with symbolic verification status.",
    parameters: host.Type.Object({ text: host.Type.String({ description: "problem text" }) }),
    async execute(_id, p) {
      const out = host.py("reasoning_cli.py", ["--root", host.ROOT, "--theorems", p.text]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "verify_formula",
    label: "Verify Formula",
    description: "Check whether an algebraic identity lhs == rhs holds (symbolic polynomial or sampled numeric).",
    parameters: host.Type.Object({
      lhs: host.Type.String(), rhs: host.Type.String(),
    }),
    async execute(_id, p) {
      const out = host.py("reasoning_cli.py", ["--root", host.ROOT,
        "--verify-formal", p.lhs, p.rhs]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerTool({
    name: "solve_equation_system",
    label: "Solve Equation System",
    description: "Solve a linear system (JSON {equations:[[..]], rhs:[..]}); classifies unique / infinite / inconsistent.",
    parameters: host.Type.Object({ spec: host.Type.String({ description: "JSON system" }) }),
    async execute(_id, p) {
      const out = host.py("reasoning_cli.py", ["--root", host.ROOT, "--solve", p.spec]);
      return host.textResult(out, host.jsonOr(() => out, {}));
    },
  });
  pi.registerCommand("decompose", {
    description: "Decompose a challenge: /decompose <text>",
    handler: async (args, ctx) => {
      const out = host.py("reasoning_cli.py", ["--root", host.ROOT, "--decompose", String(args || "")]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info"); else console.log(out);
    },
  });
  pi.registerCommand("theorems", {
    description: "Consider theorems for a problem: /theorems <text>",
    handler: async (args, ctx) => {
      const out = host.py("reasoning_cli.py", ["--root", host.ROOT, "--theorems", String(args || "")]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info"); else console.log(out);
    },
  });
}
