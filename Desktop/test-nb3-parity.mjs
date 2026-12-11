import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const MODES = ["multi-pass", "combined-pass-1", "single-pass"];
const CONFIG_PATH = path.resolve("./nb3_multipass_workflow.json");
const PS_SCRIPT_PATH = path.resolve("./Run-Nb3Workflow.ps1");
const MJS_SCRIPT_PATH = path.resolve("./run-nb3-workflow.mjs");

function normalizeOutput(raw) {
  return String(raw ?? "")
    .replace(/\r\n/g, "\n")
    .replace(/\r/g, "\n")
    .trim();
}

function runPowerShell(mode) {
  const stdout = execFileSync(
    "pwsh",
    ["-NoProfile", "-File", PS_SCRIPT_PATH, "-ConfigPath", CONFIG_PATH, "-Mode", mode],
    { encoding: "utf8" }
  );
  return normalizeOutput(stdout);
}

function runNodeRunner(mode) {
  const stdout = execFileSync(
    "node",
    [MJS_SCRIPT_PATH, "--config", CONFIG_PATH, "--mode", mode],
    { encoding: "utf8" }
  );
  return normalizeOutput(stdout);
}

function main() {
  for (const target of [CONFIG_PATH, PS_SCRIPT_PATH, MJS_SCRIPT_PATH]) {
    if (!fs.existsSync(target)) {
      throw new Error(`Required file not found: ${target}`);
    }
  }

  let failures = 0;

  for (const mode of MODES) {
    const psOut = runPowerShell(mode);
    const mjsOut = runNodeRunner(mode);

    if (psOut === mjsOut) {
      console.log(`[PASS] ${mode}: PowerShell and Node.js outputs match.`);
    } else {
      failures += 1;
      console.error(`[FAIL] ${mode}: Output mismatch.`);
      console.error("--- PowerShell ---");
      console.error(psOut);
      console.error("--- Node.js ---");
      console.error(mjsOut);
    }
  }

  if (failures > 0) {
    process.exitCode = 1;
    throw new Error(`Parity check failed for ${failures} mode(s).`);
  }

  console.log(`\nAll ${MODES.length} modes verified with 100% output parity.`);
}

main();
