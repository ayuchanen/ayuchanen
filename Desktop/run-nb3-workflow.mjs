import fs from "node:fs";
import path from "node:path";
import { parseArgs } from "node:util";

const VALID_MODES = ["multi-pass", "combined-pass-1", "single-pass"];

export function buildNb3Pass1aPrompt(config, baseRefLabel = "original image") {
  const pass1a = config?.passes?.pass_1a ?? {};
  const removeItems = Array.isArray(pass1a.remove_items) ? pass1a.remove_items.filter(Boolean) : [];
  const items = removeItems.length > 0 ? removeItems.join(" and ") : "unwanted items and clutter";
  const surface = pass1a.restore_surface || "underlying surface";

  const lightingText =
    pass1a.lighting === "even_neutral"
      ? "Keep the lighting even and neutral across the scene."
      : "Keep lighting consistent across the restored surface.";

  const exclusionText = pass1a.exclude_new_objects
    ? "Do not add any new objects during this pass."
    : "";

  return [
    `Using the ${baseRefLabel} as the base, keep the camera angle, framing, and main scene geometry unchanged.`,
    `Remove ${items} cleanly and restore the ${surface} seamlessly with matching texture.`,
    lightingText,
    exclusionText
  ]
    .filter(Boolean)
    .join(" ");
}

export function buildNb3Pass1bPrompt(config, baseRefLabel = "Pass 1a image") {
  const pass1b = config?.passes?.pass_1b ?? {};
  const additions = Array.isArray(pass1b.additions) ? pass1b.additions : [];

  const placementClause =
    additions.length > 0
      ? `${additions.map((entry) => `place a ${entry.item} at the ${entry.anchor}`).join(", and ")}.`
      : "keep the cleared area open with no additional items.";

  const spacingText =
    pass1b.spacing_rule === "distinct_anchors_with_clear_gap"
      ? "Keep each item at its distinct anchor with clear open space between them and no overlap or crowding."
      : "Maintain clear spacing between placed items.";

  const lightingText =
    pass1b.lighting === "even_neutral"
      ? "Keep the lighting even and neutral across the scene so object boundaries and surface contact are clear."
      : "Keep lighting consistent across the scene.";

  return [
    `Using the ${baseRefLabel} as the base, keep the camera angle, restored surface, and existing layout unchanged.`,
    `In the cleared area, ${placementClause}`,
    spacingText,
    lightingText
  ].join(" ");
}

export function buildNb3CombinedPass1Prompt(config, baseRefLabel = "original image") {
  const pass1a = config?.passes?.pass_1a ?? {};
  const pass1b = config?.passes?.pass_1b ?? {};
  const additions = Array.isArray(pass1b.additions) ? pass1b.additions : [];

  const removeItems = Array.isArray(pass1a.remove_items) ? pass1a.remove_items.filter(Boolean) : [];
  const items = removeItems.length > 0 ? removeItems.join(" and ") : "unwanted items and clutter";
  const surface = pass1a.restore_surface || "underlying surface";

  const placementClause =
    additions.length > 0
      ? `${additions.map((entry) => `place a ${entry.item} at the ${entry.anchor}`).join(", and ")}.`
      : "keep the cleared area open with no additional items.";

  const spacingText =
    pass1b.spacing_rule === "distinct_anchors_with_clear_gap"
      ? "Keep each added item at its distinct anchor with clear open space between them and no overlap or crowding."
      : "Maintain clear spacing between placed items.";

  const lightingText =
    pass1a.lighting === "even_neutral" || pass1b.lighting === "even_neutral"
      ? "Keep the lighting even and neutral across the scene so object boundaries and surface contact remain clear."
      : "Keep lighting consistent across the scene.";

  return [
    `Using the ${baseRefLabel} as the base, keep the camera angle, framing, and main scene geometry unchanged.`,
    `First remove ${items} cleanly and restore the ${surface} seamlessly; then in the cleared area, ${placementClause}`,
    spacingText,
    lightingText
  ].join(" ");
}

export function buildNb3Pass2Prompt(config, baseRefLabel = "Pass 1b image") {
  const pass2 = config?.passes?.pass_2 ?? {};
  const warmSource = pass2.warm_source ?? {};
  const coolSource = pass2.cool_source ?? {};

  const ambientText =
    coolSource.level === "low_subdued"
      ? "low, subdued cool ambient light in the wider room and deeper shadows"
      : "soft cool ambient fill light across the wider room and shadows";

  const textureText = pass2.preserve_texture
    ? "while preserving natural material textures and fine surface grain"
    : "";

  const warmTone = String(warmSource.tone ?? "warm_soft").replaceAll("_", " ");
  const warmType = warmSource.type ?? "lamp";
  const warmPos = warmSource.position ?? "back-left";
  const shadowFalloff = String(pass2.shadow_falloff ?? "soft_gradual_feathered").replaceAll("_", " ");
  const edgeHighlights = pass2.edge_highlights ?? "subtle";

  return [
    `Using the ${baseRefLabel} as the base, keep the camera angle, scene geometry, and exact positions of all existing and newly placed items unchanged.`,
    `Cast a ${warmTone} ${warmType} glow from the ${warmPos} across nearby surfaces and edges, paired with ${ambientText}.`,
    `Keep shadow falloff ${shadowFalloff} and preserve ${edgeHighlights} edge highlights along key contours ${textureText}`.trim()
  ].join(" ");
}

export function buildNb3SinglePassPrompt(config, baseRefLabel = "original image") {
  const pass1a = config?.passes?.pass_1a ?? {};
  const pass1b = config?.passes?.pass_1b ?? {};
  const pass2 = config?.passes?.pass_2 ?? {};
  const additions = Array.isArray(pass1b.additions) ? pass1b.additions : [];

  const removeItems = Array.isArray(pass1a.remove_items) ? pass1a.remove_items.filter(Boolean) : [];
  const items = removeItems.length > 0 ? removeItems.join(" and ") : "unwanted items and clutter";
  const surface = pass1a.restore_surface || "underlying surface";

  const placementClause =
    additions.length > 0
      ? `${additions.map((entry) => `place a ${entry.item} at the ${entry.anchor}`).join(", and ")}.`
      : "keep the cleared area open with no additional items.";

  const spacingText =
    pass1b.spacing_rule === "distinct_anchors_with_clear_gap"
      ? "Keep each added item at its distinct anchor with clear open space between them and no overlap or crowding."
      : "Maintain clear spacing between placed items.";

  const warmSource = pass2.warm_source ?? {};
  const coolSource = pass2.cool_source ?? {};
  const ambientText =
    coolSource.level === "low_subdued"
      ? "low, subdued cool ambient light in the wider room and deeper shadows"
      : "soft cool ambient fill light across the wider room and shadows";
  const textureText = pass2.preserve_texture
    ? "while preserving natural material textures and fine surface grain"
    : "";

  const warmTone = String(warmSource.tone ?? "warm_soft").replaceAll("_", " ");
  const warmType = warmSource.type ?? "lamp";
  const warmPos = warmSource.position ?? "back-left";
  const shadowFalloff = String(pass2.shadow_falloff ?? "soft_gradual_feathered").replaceAll("_", " ");
  const edgeHighlights = pass2.edge_highlights ?? "subtle";

  return [
    `Using the ${baseRefLabel} as the base, keep the camera angle, framing, and main scene geometry unchanged.`,
    `Remove ${items} cleanly, restore the ${surface} seamlessly, and in the cleared area, ${placementClause}`,
    spacingText,
    `Cast a ${warmTone} ${warmType} glow from the ${warmPos} across nearby surfaces and edges, paired with ${ambientText}.`,
    `Keep shadow falloff ${shadowFalloff} and preserve ${edgeHighlights} edge highlights along key contours ${textureText}`.trim()
  ].join(" ");
}

export function generatePromptsForMode(config, mode = "multi-pass") {
  if (!VALID_MODES.includes(mode)) {
    throw new Error(`Invalid mode "${mode}". Expected one of: ${VALID_MODES.join(", ")}`);
  }

  switch (mode) {
    case "multi-pass":
      return {
        Pass_1a: buildNb3Pass1aPrompt(config, "original image"),
        Pass_1b: buildNb3Pass1bPrompt(config, "Pass 1a image"),
        Pass_2: buildNb3Pass2Prompt(config, "Pass 1b image")
      };
    case "combined-pass-1":
      return {
        Pass_1_Combined: buildNb3CombinedPass1Prompt(config, "original image"),
        Pass_2: buildNb3Pass2Prompt(config, "Pass 1 image")
      };
    case "single-pass":
      return {
        Single_Pass: buildNb3SinglePassPrompt(config, "original image")
      };
  }
}

export function formatPromptBundle(prompts) {
  const lines = [];
  for (const [key, value] of Object.entries(prompts)) {
    lines.push(`=== ${key} ===`);
    lines.push(value);
    lines.push("");
  }
  return lines.join("\n").trimEnd();
}

export function writePromptsToFiles(prompts, mode, outDir) {
  fs.mkdirSync(outDir, { recursive: true });

  for (const [key, value] of Object.entries(prompts)) {
    const fileName = `${mode}_${key}.txt`;
    const filePath = path.join(outDir, fileName);
    fs.writeFileSync(filePath, `${value}\n`, "utf8");
  }

  const bundlePath = path.join(outDir, `${mode}_all_prompts.txt`);
  fs.writeFileSync(bundlePath, `${formatPromptBundle(prompts)}\n`, "utf8");
}

function runCli() {
  const { values } = parseArgs({
    options: {
      config: { type: "string", default: "./nb3_multipass_workflow.json" },
      mode: { type: "string", default: "multi-pass" },
      "out-dir": { type: "string" }
    },
    allowPositionals: false
  });

  const resolvedConfigPath = path.resolve(values.config);
  if (!fs.existsSync(resolvedConfigPath)) {
    throw new Error(`Config file not found: ${resolvedConfigPath}`);
  }

  const rawJson = fs.readFileSync(resolvedConfigPath, "utf8");
  const config = JSON.parse(rawJson);
  const prompts = generatePromptsForMode(config, values.mode);
  const combinedOutput = formatPromptBundle(prompts);

  console.log(combinedOutput);

  if (values["out-dir"]) {
    const resolvedOutDir = path.resolve(values["out-dir"]);
    writePromptsToFiles(prompts, values.mode, resolvedOutDir);
    console.log(`\n[Saved] ${resolvedOutDir}`);
  }
}

const isMainModule =
  process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);

if (isMainModule) {
  runCli();
}
