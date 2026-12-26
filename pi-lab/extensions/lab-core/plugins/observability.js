export const manifest = {
  name: "observability",
  version: "1.0.0",
  description: "Lab status, experiments, alerts and the observability stream",
  permissions: ["lab-read", "observability"],
};

export default function (pi, host) {
  function snap() {
    return host.jsonOr(
      () => host.py("observability_hub.py", ["--root", host.ROOT, "--json"]), {});
  }

  pi.registerTool({
    name: "lab_status",
    label: "Lab Status",
    description: "Current lab state: cycles, experiments, claims, alerts, receipts.",
    parameters: host.Type.Object({}),
    async execute() {
      const s = snap();
      const l = s.lab || {};
      const lines = [
        `cycles: ${l.cycles ?? 0}  experiments: ${l.experiments ?? 0}  claims: ${l.claims ?? 0}  hypotheses: ${l.hypotheses ?? 0}`,
        `backend: ${l.backend ?? "none"}  weight ledger ok: ${l.weight_ledger_ok}`,
        `receipts: ${JSON.stringify(l.receipts || {})}`,
        `red team: ${Object.values(l.red_team || {}).filter(Boolean).length}/${Object.keys(l.red_team || {}).length} blocked`,
      ];
      return host.textResult(lines.join("\n"), s);
    },
  });

  pi.registerTool({
    name: "lab_experiments",
    label: "Lab Experiments",
    description: "Recent experiments with effect sizes and gate/replication outcomes.",
    parameters: host.Type.Object({
      limit: host.Type.Optional(host.Type.Number({ description: "max rows" })),
    }),
    async execute(_id, params) {
      const s = snap();
      const limit = Math.max(1, Math.min(50, Number(params.limit || 8)));
      const hist = (s.lab?.history || []).filter((h) => h.experiment).slice(-limit);
      const lines = hist.map((h) =>
        `${h.experiment}  ${h.promote ? "PROMOTE" : "no-promote"}  effect=${h.effect}  claim=${h.claim}  receipt=${h.experiment_receipt || "-"}`);
      return host.textResult(lines.join("\n") || "no experiments yet", { experiments: hist });
    },
  });

  pi.registerTool({
    name: "lab_observe",
    label: "Lab Observability",
    description: "Recent pi/organism events and lab alerts.",
    parameters: host.Type.Object({
      limit: host.Type.Optional(host.Type.Number({ description: "max events" })),
    }),
    async execute(_id, params) {
      const s = snap();
      const limit = Math.max(1, Math.min(100, Number(params.limit || 15)));
      const events = (s.pi_events || []).slice(-limit);
      const alerts = s.lab?.alerts || [];
      const lines = [
        ...alerts.map((a) => `alert [${a.severity}] ${a.kind}: ${a.detail}`),
        ...events.map((e) => `${e.kind}: ${JSON.stringify(e.payload).slice(0, 160)}`),
      ];
      return host.textResult(lines.join("\n") || "no events yet", { events, alerts });
    },
  });

  pi.registerCommand("lab", {
    description: "Show lab status",
    handler: async (_a, ctx) => {
      const out = host.py("observability_hub.py", ["--root", host.ROOT, "--json"]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1800), "info");
      else console.log(out);
    },
  });
}
