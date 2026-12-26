export const manifest = {
  name: "engineers",
  version: "1.0.0",
  description: "Talk to the six AI engineers (Ada, Bram, Cy, Dee, Eli, Fay) from chat",
  permissions: ["organism", "lab-read"],
};

export default function (pi, host) {
  pi.registerTool({
    name: "lab_engineers",
    label: "Lab Engineers",
    description: "List the AI engineers and their roles.",
    parameters: host.Type.Object({}),
    async execute() {
      const data = host.jsonOr(
        () => host.py("engineer_chat.py", ["--root", host.ROOT, "--list"]), {});
      const lines = Object.entries(data).map(([n, v]) => `${n} (${v.role}) — ${v.brief}`);
      return host.textResult(lines.join("\n") || "no engineers", data);
    },
  });

  pi.registerTool({
    name: "lab_talk",
    label: "Talk to Engineer",
    description: "Talk to a lab engineer and get a reply grounded in lab results.",
    parameters: host.Type.Object({
      engineer: host.Type.String({ description: "Ada, Bram, Cy, Dee, Eli or Fay" }),
      message: host.Type.String({ description: "Question or message" }),
    }),
    async execute(_id, params) {
      const rec = host.jsonOr(
        () => host.py("engineer_chat.py", ["--root", host.ROOT, "--talk",
          String(params.engineer), String(params.message), "--json"]),
        { ok: false, error: "engineer chat failed" });
      if (!rec.ok) return host.textResult(rec.error || "engineer error", rec);
      return host.textResult(`${rec.to} (${rec.role}): ${rec.reply}`, rec);
    },
  });

  pi.registerCommand("engineer", {
    description: "Talk to an engineer: /engineer <Name> <message>",
    handler: async (args, ctx) => {
      const parts = String(args || "").trim().split(/\s+/);
      const name = parts.shift();
      if (!name) {
        if (ctx?.hasUI) ctx.ui.notify("usage: /engineer <Name> <message>", "warn");
        return;
      }
      const rec = host.jsonOr(
        () => host.py("engineer_chat.py", ["--root", host.ROOT, "--talk", name,
          parts.join(" "), "--json"]), { ok: false, error: "failed" });
      const out = rec.ok ? `${rec.to} (${rec.role}): ${rec.reply}` : (rec.error || "error");
      if (ctx?.hasUI) ctx.ui.notify(out, "info");
      else console.log(out);
    },
  });
}
