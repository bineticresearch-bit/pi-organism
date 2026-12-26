/** Add OpenAI/Anthropic/Google-compatible providers from the Pi chat UI. */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const manifest = {
  name: "custom-provider",
  version: "1.0.0",
  description: "Interactive custom provider setup and models.json management",
  permissions: ["lab-read", "lab-write"],
};

const API_OPTIONS = [
  { label: "OpenAI Chat Completions (Ollama, LM Studio, vLLM, SGLang)", value: "openai-completions" },
  { label: "OpenAI Responses", value: "openai-responses" },
  { label: "Anthropic Messages", value: "anthropic-messages" },
  { label: "Google Generative AI", value: "google-generative-ai" },
];

function agentDir() {
  const envName = "PI_LAB_CODING_AGENT_DIR";
  return process.env[envName] || path.join(os.homedir(), ".pi-lab", "agent");
}

function modelsPath() {
  return path.join(agentDir(), "models.json");
}

function readConfig() {
  const file = modelsPath();
  if (!fs.existsSync(file)) return { $schema: "https://pi.dev/schemas/models.schema.json", providers: {} };
  const value = JSON.parse(fs.readFileSync(file, "utf8"));
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("models.json root must be an object");
  value.providers ||= {};
  return value;
}

function atomicWrite(config) {
  const file = modelsPath();
  fs.mkdirSync(path.dirname(file), { recursive: true, mode: 0o700 });
  const temp = `${file}.tmp-${process.pid}`;
  fs.writeFileSync(temp, `${JSON.stringify(config, null, 2)}\n`, { mode: 0o600 });
  fs.renameSync(temp, file);
  try { fs.chmodSync(file, 0o600); } catch { /* Windows/filesystems without chmod */ }
  return file;
}

function providerId(value) {
  const id = String(value || "").trim().toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "");
  if (!id) throw new Error("Provider ID is required");
  return id;
}

function positiveInt(value, fallback) {
  const n = Number.parseInt(String(value || ""), 10);
  return Number.isFinite(n) && n > 0 ? n : fallback;
}

function envNameFor(id) {
  return `${id.toUpperCase().replace(/[^A-Z0-9]+/g, "_")}_API_KEY`;
}

async function ask(ctx, title, placeholder, required = true) {
  const value = await ctx.ui.input(title, placeholder);
  if (value === undefined) throw new Error("cancelled");
  const trimmed = value.trim();
  if (required && !trimmed) throw new Error(`${title} is required`);
  return trimmed;
}

async function setup(ctx) {
  if (!ctx?.hasUI) throw new Error("Interactive provider setup requires the TUI");
  const id = providerId(await ask(ctx, "Provider ID", "e.g. ollama, lmstudio, company-ai"));
  const name = await ask(ctx, "Display name", id, false) || id;
  const api = await ctx.ui.select("Provider API", API_OPTIONS.map((x) => x.label));
  if (!api) throw new Error("cancelled");
  const apiId = API_OPTIONS.find((x) => x.label === api)?.value;
  const baseUrl = await ask(ctx, "Base URL", apiId === "openai-completions" ? "http://localhost:11434/v1" : "https://api.example.com/v1");
  const modelId = await ask(ctx, "Model ID", "e.g. qwen2.5-coder:7b");
  const modelName = await ask(ctx, "Model name", modelId, false) || modelId;
  const contextWindow = positiveInt(await ask(ctx, "Context window", "32768", false), 32768);
  const maxTokens = positiveInt(await ask(ctx, "Maximum output tokens", "4096", false), 4096);
  const envName = envNameFor(id);
  const keyChoice = await ctx.ui.select("Authentication", [
    `Environment variable ${envName} (recommended)`,
    "No authentication / local dummy key",
    "Enter key now (stored in models.json)",
  ]);
  if (!keyChoice) throw new Error("cancelled");
  let apiKey;
  if (keyChoice.startsWith("Environment")) apiKey = `$${envName}`;
  else if (keyChoice.startsWith("No authentication")) apiKey = "local";
  else apiKey = await ask(ctx, "API key", "stored locally with file mode 0600");

  const config = readConfig();
  if (config.providers[id]) {
    const replace = await ctx.ui.confirm("Replace provider?", `${id} already exists in models.json`);
    if (!replace) throw new Error("cancelled");
  }
  config.providers[id] = {
    name,
    baseUrl,
    api: apiId,
    apiKey,
    models: [{
      id: modelId,
      name: modelName,
      reasoning: false,
      input: ["text"],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
      contextWindow,
      maxTokens,
    }],
  };
  const file = atomicWrite(config);
  await ctx.modelRegistry.refresh({ allowNetwork: false });
  return { id, modelId, file, envName: apiKey.startsWith("$") ? envName : undefined };
}

function listProviders() {
  const config = readConfig();
  return Object.entries(config.providers || {}).map(([id, p]) => ({
    id,
    name: p.name || id,
    api: p.api || "inherited",
    baseUrl: p.baseUrl || "inherited",
    models: (p.models || []).map((m) => m.id),
  }));
}

export default function (pi, host) {
  pi.registerCommand("provider-add", {
    description: "Add a custom model provider interactively",
    handler: async (_args, ctx) => {
      try {
        const result = await setup(ctx);
        const envHint = result.envName ? ` Set ${result.envName}, then reopen /model.` : " Open /model to select it.";
        ctx.ui.notify(`Added ${result.id}/${result.modelId}.${envHint}`, "info");
        host.logEvent("custom_provider_added", { provider: result.id, model: result.modelId });
      } catch (error) {
        if (String(error?.message || error) !== "cancelled") ctx.ui.notify(`Provider setup failed: ${error.message || error}`, "error");
      }
    },
  });

  pi.registerCommand("providers", {
    description: "List custom providers from models.json",
    handler: async (_args, ctx) => {
      try {
        const rows = listProviders();
        const text = rows.length
          ? rows.map((p) => `${p.id} — ${p.api} — ${p.models.join(", ") || "no models"}\n  ${p.baseUrl}`).join("\n")
          : "No custom providers. Run /provider-add or choose Add custom provider in /model.";
        ctx.ui.notify(text, "info");
      } catch (error) {
        ctx.ui.notify(`Could not read providers: ${error.message || error}`, "error");
      }
    },
  });

  pi.registerTool({
    name: "custom_provider_list",
    label: "Custom Providers",
    description: "List custom providers configured in models.json. Use /provider-add interactively to add one.",
    parameters: host.Type.Object({}),
    annotations: { readOnlyHint: true, destructiveHint: false },
    async execute() {
      const providers = listProviders();
      return host.textResult(JSON.stringify({ path: modelsPath(), providers }, null, 2), { providers });
    },
  });
}
