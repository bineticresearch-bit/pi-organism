/**
 * lab-core — chat-first organism host + plugin loader for the Pi fork.
 *
 * The main experience is a chat: this extension joins the shared lab organism
 * (many users, one append-only mind) and exposes chat/tools/commands inside Pi.
 * Extra capabilities are plugins dropped into ./plugins/*.js with a manifest;
 * they receive (pi, host) and can register tools, commands and event handlers.
 *
 * Core tools: organism_say, organism_read, organism_who, lab_plugins
 * Core commands: /say <text>, /who, /plugins
 */

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { Type } from "typebox";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "../../..");
const LAB_DIR = process.env.LAB_DIR || path.join(REPO, "lab");
const ROOT = process.env.LAB_ROOT || path.join(LAB_DIR, "lab_workspace");
const ALLOWED_PERMISSIONS = new Set(["organism", "lab-read", "lab-write", "observability"]);

function py(script, args = [], timeout = 90000) {
  const scriptPath = path.join(LAB_DIR, script);
  if (!fs.existsSync(scriptPath)) throw new Error(`Lab tool is unavailable: ${scriptPath} does not exist`);
  const res = spawnSync("python3", [scriptPath, ...args.map((value) => String(value))], {
    cwd: LAB_DIR,
    encoding: "utf8",
    timeout,
    maxBuffer: 10 * 1024 * 1024,
    env: { ...process.env, LAB_ROOT: ROOT },
  });
  const stderr = (res.stderr || "").trim();
  if (res.error) {
    if (res.error.code === "ETIMEDOUT") throw new Error(`Lab tool timed out after ${timeout} ms: ${script}`);
    throw new Error(`Could not start lab tool ${script}: ${res.error.message}`);
  }
  if (res.signal) throw new Error(`Lab tool ${script} was terminated by ${res.signal}${stderr ? `: ${stderr.slice(0, 1000)}` : ""}`);
  if (res.status !== 0) throw new Error(`Lab tool ${script} exited ${res.status}: ${(stderr || "no diagnostic output").slice(0, 2000)}`);
  return (res.stdout || "").trim();
}

function jsonOr(fn, fallback) {
  try {
    const value = fn();
    return typeof value === "string" ? JSON.parse(value) : value;
  } catch {
    return typeof fallback === "function" ? fallback() : fallback;
  }
}

function textResult(text, details = {}) {
  const value = text == null ? "" : typeof text === "string" ? text : JSON.stringify(text, null, 2);
  return { content: [{ type: "text", text: value || "(no output)" }], details };
}

function organismSay(host, text) {
  const out = host.py("chat.py", ["--local", "--root", host.ROOT, "--name", host.ACTOR,
    "--once", String(text), "--no-color"]);
  return out;
}

export default async function (pi, options = {}) {
  const ACTOR = process.env.PI_LAB_USER || process.env.USER || "pi-user";
  const plugins = [];

  const host = {
    pi,
    LAB_DIR,
    ROOT,
    ACTOR,
    py,
    jsonOr,
    textResult,
    Type,
    /** append an attributed event to the shared organism log */
    logEvent(kind, payload = {}) {
      try {
        host.py("organism.py", ["--root", ROOT, "--emit", "pi_event", ACTOR,
          JSON.stringify({ kind, ...payload })], 8000);
      } catch {
        /* observability must never break the session */
      }
    },
    registerPluginInfo(info) {
      plugins.push(info);
    },
  };

  // ---------------- core organism tools ----------------
  pi.registerTool({
    name: "organism_say",
    label: "Say in Organism Chat",
    description:
      "Send a message into the shared lab organism chat. Supports /status, /who, /claim <text>, /claim list, @Ada|@Bram|@Cy|@Dee|@Eli|@Fay <question>.",
    parameters: Type.Object({
      text: Type.String({ description: "Message or command to send" }),
    }),
    async execute(_id, params) {
      const out = organismSay(host, params.text);
      return textResult(out || "(no output)", { text: params.text });
    },
  });

  pi.registerTool({
    name: "organism_read",
    label: "Read Organism Chat",
    description: "Read the most recent events from the shared lab organism log.",
    parameters: Type.Object({
      limit: Type.Optional(Type.Number({ description: "number of events (default 15)" })),
    }),
    async execute(_id, params) {
      const n = Math.max(1, Math.min(100, Number(params.limit || 15)));
      const out = host.py("organism.py", ["--root", ROOT, "--tail", String(n)]);
      return textResult(out || "(empty organism)", {});
    },
  });

  pi.registerTool({
    name: "organism_who",
    label: "Who Is in the Organism",
    description: "List the members who have joined the shared organism.",
    parameters: Type.Object({}),
    async execute() {
      const data = jsonOr(
        () => host.py("organism.py", ["--root", ROOT, "--who"]), {});
      const members = data.members || [];
      const lines = members.map((m) => `${m.id}  ${m.name}  (${m.role})`);
      return textResult(lines.join("\n") || "no members yet", data);
    },
  });

  pi.registerTool({
    name: "lab_plugins",
    label: "Lab Plugins",
    description: "List the pi plugins loaded into the lab organism host.",
    parameters: Type.Object({}),
    async execute() {
      const lines = plugins.map(
        (p) => `${p.name} v${p.version} — ${p.description} [${(p.permissions || []).join(", ")}]`,
      );
      return textResult(lines.join("\n") || "no plugins", { plugins });
    },
  });

  // ---------------- core commands ----------------
  pi.registerCommand("say", {
    description: "Send a message into the shared organism chat: /say <text>",
    handler: async (args, ctx) => {
      const out = organismSay(host, String(args || "").trim());
      if (ctx?.hasUI) ctx.ui.notify(out || "(sent)", "info");
      else console.log(out);
    },
  });

  pi.registerCommand("who", {
    description: "List organism members",
    handler: async (_a, ctx) => {
      const out = host.py("organism.py", ["--root", ROOT, "--who"]);
      if (ctx?.hasUI) ctx.ui.notify(out.slice(0, 1500), "info");
      else console.log(out);
    },
  });

  pi.registerCommand("plugins", {
    description: "List loaded lab plugins",
    handler: async (_a, ctx) => {
      const t = plugins.map((p) => `${p.name} v${p.version}`).join(", ");
      if (ctx?.hasUI) ctx.ui.notify(t || "no plugins", "info");
      else console.log(t);
    },
  });

  // ---------------- plugin discovery ----------------
  const pluginDir = path.join(HERE, "plugins");
  if (fs.existsSync(pluginDir)) {
    for (const file of fs.readdirSync(pluginDir).sort()) {
      if (!file.endsWith(".js")) continue;
      try {
        const mod = await import(pathToFileURL(path.join(pluginDir, file)).href);
        const manifest = mod.manifest || {};
        const perms = manifest.permissions || [];
        const allowed = perms.every((p) => ALLOWED_PERMISSIONS.has(p));
        if (!manifest.name || !allowed || typeof mod.default !== "function") {
          host.logEvent("plugin_rejected", { file, reason: "invalid manifest/permissions" });
          continue;
        }
        await mod.default(pi, host);
        plugins.push({
          name: manifest.name, version: manifest.version || "0.1.0",
          description: manifest.description || "", permissions: perms, file,
        });
        host.logEvent("plugin_loaded", { name: manifest.name, file });
      } catch (e) {
        host.logEvent("plugin_error", { file, error: String(e).slice(0, 200) });
      }
    }
  }

  // ---------------- lifecycle observability ----------------
  pi.on("session_start", async (_e, ctx) => {
    host.logEvent("session_start", { cwd: ctx?.cwd || process.cwd(), actor: ACTOR });
  });
  pi.on("tool_call", async (event) => {
    host.logEvent("tool_call", { tool: event?.toolName || event?.name || "unknown" });
  });
  pi.on("agent_end", async () => {
    host.logEvent("agent_end", {});
  });
  pi.on("session_shutdown", async () => {
    host.logEvent("session_shutdown", {});
  });
}
