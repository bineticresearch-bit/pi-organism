#!/usr/bin/env node
/** Load lab-core into a mock Pi host and exercise every registered tool. */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import core from "./index.js";

const temp = fs.mkdtempSync(path.join(os.tmpdir(), "pi-organism-tools-"));
process.env.LAB_ROOT = path.join(temp, "workspace");
process.env.PI_LAB_CODING_AGENT_DIR = path.join(temp, "agent");
const tools = new Map();
const commands = new Map();
const handlers = new Map();
const pi = {
  registerTool(tool) { if (tools.has(tool.name)) throw new Error(`duplicate tool ${tool.name}`); tools.set(tool.name, tool); },
  registerCommand(name, command) { if (commands.has(name)) throw new Error(`duplicate command ${name}`); commands.set(name, command); },
  on(name, handler) { const rows = handlers.get(name) || []; rows.push(handler); handlers.set(name, rows); return () => {}; },
};

const input = {
  organism_say: { text: "/status" }, organism_read: { limit: 3 }, organism_who: {}, lab_plugins: {},
  approvals_status: {}, lab_claim_list: {}, lab_engineers: {}, custom_provider_list: {},
  infra_assess: {}, infra_propose: {}, infra_evolve: { dry_run: true },
  memory_recall: { query: "plasticity", k: 2 }, memory_remember: { text: "smoke-test fact", status: "test" },
  lab_status: {}, lab_experiments: { limit: 2 }, lab_observe: { limit: 2 },
  plan_create: { goal: "smoke test", steps: "inspect,verify", priority: 1, budget: 2 }, plan_next: {},
  plan_update: { goal_id: "goal-0001", status: "done", note: "smoke" },
  decompose_challenge: { text: "reduce energy per model update" },
  theorems_consider: { text: "energy per update under a fixed budget" },
  verify_formula: { lhs: "(a+b)^2", rhs: "a^2+2*a*b+b^2" },
  solve_equation_system: { spec: JSON.stringify({ equations: [[1, 1], [1, -1]], rhs: [2, 0] }) },
  subagent_spawn: { role: "researcher", task: "status", job: "status" },
  web_search: { query: "pi organism smoke test" },
};
const skip = new Set(["lab_claim_submit", "lab_claim_verify", "lab_talk", "web_fetch"]);
const results = [];
try {
  await core(pi, {});
  for (const [name, tool] of tools) {
    if (skip.has(name)) { results.push({ name, status: "SKIP", reason: "requires external/expensive/specific state" }); continue; }
    try {
      const result = await tool.execute(`smoke-${name}`, input[name] || {}, { signal: AbortSignal.timeout(30_000) });
      const valid = result && Array.isArray(result.content) && Object.hasOwn(result, "details");
      if (!valid) throw new Error("invalid tool result contract");
      results.push({ name, status: "PASS" });
    } catch (error) {
      results.push({ name, status: "FAIL", error: String(error?.message || error) });
    }
  }
} finally {
  fs.rmSync(temp, { recursive: true, force: true });
}
const failures = results.filter((r) => r.status === "FAIL");
console.log(JSON.stringify({ tools: tools.size, commands: commands.size, pass: results.filter((r) => r.status === "PASS").length, skip: results.filter((r) => r.status === "SKIP").length, fail: failures.length, results }, null, 2));
if (failures.length) process.exit(1);
