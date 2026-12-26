export const manifest = {
  name: "approvals",
  version: "1.0.0",
  description: "Guard destructive / self-modifying tool calls; audit every approval decision",
  permissions: ["organism", "lab-read"],
};

const DANGEROUS_BASH = [
  /\brm\s+-rf\b/, /\bmkfs\b/, /\bdd\s+if=/, /:>\s*\//,
  /git\s+push\s+--force/, /--force\b.*\bpush\b/,
  /curl[^|]*\|\s*(sh|bash)/, /wget[^|]*\|\s*(sh|bash)/,
  /\bsudo\b/, /\bshutdown\b/, /\breboot\b/, /\bkill\s+-9\s+-1\b/,
];
const PROTECTED_PATHS = [
  "pi-fork/dist/", "pi-fork/extensions/lab-core/index.js",
  "pi-fork/run.sh", "pi-fork/prune.sh",
  "pi-lab/dist/", "pi-lab/extensions/lab-core/index.js",
  "pi-lab/run.sh", "pi-lab/prune.sh",
];
const RISKY_TOOLS = new Set([
  "lab_claim_submit", "memory_remember", "plan_create", "plan_update",
  "subagent_spawn", "infra_propose", "infra_evolve",
]);

function inspect(toolName, input) {
  const s = JSON.stringify(input || {});
  if (toolName === "bash" || toolName === "powershell") {
    const cmd = String((input && (input.command || input.cmd)) || s);
    for (const re of DANGEROUS_BASH) {
      if (re.test(cmd)) return { risky: true, reason: `dangerous command pattern ${re}` };
    }
  }
  if (toolName === "write" || toolName === "edit") {
    const p = String((input && (input.path || input.file_path)) || s);
    for (const prot of PROTECTED_PATHS) {
      if (p.includes(prot)) return { risky: true, reason: `self-modify protected path ${prot}` };
    }
  }
  if (RISKY_TOOLS.has(toolName)) {
    if (toolName === "infra_evolve" && input?.dry_run === true) return { risky: false };
    return { risky: true, reason: `${toolName} changes durable lab state or initiates work` };
  }
  return { risky: false };
}

export default function (pi, host) {
  const decisions = [];

  pi.on("tool_call", async (event, ctx) => {
    const toolName = event?.toolName || event?.name || "unknown";
    const verdict = inspect(toolName, event?.input);
    if (!verdict.risky) return;

    const auto = process.env.LAB_APPROVE === "1";
    let approved = auto;
    if (!auto && ctx?.hasUI && ctx?.ui?.confirm) {
      try {
        approved = await ctx.ui.confirm("Approve risky action?",
          `${toolName}: ${verdict.reason}`);
      } catch {
        approved = false;
      }
    }
    const rec = { ts: Date.now() / 1000, tool: toolName, reason: verdict.reason,
                  approved, auto };
    decisions.push(rec);
    host.logEvent(approved ? "approval_granted" : "approval_denied", rec);
    if (!approved) {
      return { block: true,
        reason: `${verdict.reason} (requires approval: set LAB_APPROVE=1 or confirm in UI)` };
    }
  });

  pi.registerTool({
    name: "approvals_status",
    label: "Approvals Status",
    description: "Show the action-approval policy and recent approval decisions.",
    parameters: host.Type.Object({}),
    async execute() {
      const text = [
        "policy: destructive shell commands and edits to protected runtime paths require approval",
        "approval: LAB_APPROVE=1 or interactive UI confirm",
        `decisions: ${JSON.stringify(decisions.slice(-10))}`,
      ].join("\n");
      return host.textResult(text, { decisions: decisions.slice(-20) });
    },
  });
}
