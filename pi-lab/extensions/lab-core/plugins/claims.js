export const manifest = {
  name: "claims",
  version: "1.0.0",
  description: "Submit, list and verify claim bundles through the organism chat",
  permissions: ["organism", "lab-read", "lab-write"],
};

function say(host, text) {
  return host.py("chat.py", ["--local", "--root", host.ROOT, "--name", host.ACTOR,
    "--once", text, "--no-color"]);
}

export default function (pi, host) {
  pi.registerTool({
    name: "lab_claim_submit",
    label: "Submit Claim",
    description: "Submit a claim to the verification pipeline: pre-register -> sealed eval -> replicate -> signed bundle.",
    parameters: host.Type.Object({
      claim: host.Type.String({ minLength: 1, description: "The claim to verify" }),
    }),
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false },
    async execute(_id, params) {
      const out = say(host, `/claim ${params.claim}`);
      return host.textResult(out || "(submitted)", { claim: params.claim });
    },
  });

  pi.registerTool({
    name: "lab_claim_list",
    label: "List Claims",
    description: "List claim bundles with verdicts and effect sizes.",
    parameters: host.Type.Object({}),
    annotations: { readOnlyHint: true, destructiveHint: false },
    async execute() {
      const rows = host.jsonOr(
        () => host.py("claim_pipeline.py", ["list", "--root", host.ROOT, "--json"]), []);
      const lines = rows.map((r) => `${r.claim_id}  ${r.verdict}  ${r.effect}  ${r.claim}`);
      return host.textResult(lines.join("\n") || "no claims yet", { claims: rows });
    },
  });

  pi.registerTool({
    name: "lab_claim_verify",
    label: "Verify Claim",
    description: "Re-check a claim bundle's pre-registration, gate, replication and receipts.",
    parameters: host.Type.Object({
      claim_id: host.Type.String({ minLength: 1, pattern: "^claim-[0-9]+$", description: "e.g. claim-0001" }),
    }),
    annotations: { readOnlyHint: true, destructiveHint: false },
    async execute(_id, params) {
      const res = host.jsonOr(
        () => host.py("claim_pipeline.py", ["verify", params.claim_id, "--root", host.ROOT, "--json"]),
        { ok: false, error: "verify failed to parse" });
      return host.textResult(JSON.stringify(res, null, 2), res);
    },
  });

  pi.registerCommand("claim", {
    description: "Claim pipeline: /claim <text> | /claim list | /claim verify <id>",
    handler: async (args, ctx) => {
      const a = String(args || "").trim();
      const out = a.startsWith("list")
        ? host.py("claim_pipeline.py", ["list", "--root", host.ROOT])
        : a.startsWith("verify")
          ? host.py("claim_pipeline.py", ["verify", a.split(/\s+/).pop(), "--root", host.ROOT, "--json"])
          : say(host, `/claim ${a || "local plasticity rule beats random init"}`);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 2000), "info");
      else console.log(out);
    },
  });
}
