// The pin sets a skill can install from: its own lockfile first, then the older
// pins it lists, for computers whose Node or registry cannot take the newest.
import { requiredNode, parseVersion, compareVersions, formatVersion, unsupportedNode } from "./versions.mjs";
import { missingBuilds } from "./platform.mjs";

export const OLDER_PINS = "older-pins";
const SET_NAME = /^[A-Za-z0-9_-][A-Za-z0-9._-]*$/;

// The folder names in package.json's "olderPins", newest first.
export function olderPinNames(packageJson) {
  const names = packageJson?.olderPins ?? [];
  if (!Array.isArray(names)) return { names: [], problems: ['"olderPins" is not a list of folder names'] };
  const problems = names
    .filter((name) => typeof name !== "string" || !SET_NAME.test(name))
    .map((name) => `"olderPins" entry ${JSON.stringify(name)} is not a folder name in ${OLDER_PINS}/`);
  return { names: problems.length ? [] : names, problems };
}

// The lowest Node any set can run on, which is what the tools need at the least.
export function lowestNode(sets, platformInfo) {
  return sets.map((set) => requiredNode(set.lock, platformInfo) ?? [0, 0, 0]).reduce((low, v) => (compareVersions(v, low) < 0 ? v : low));
}

export const pinsLabel = (set) => (set.name ? `the older pins (${set.name})` : "the newest pins");

// Why each set cannot be used here, or null: { kind: "node", required } when Node is
// below every package's floor, { kind: "nodeGap", unsupported } when it sits in a gap
// a range leaves, such as 23 in ^22||>=24, or { kind: "build", missing }.
export function misfits(sets, { nodeVersion, platformInfo }) {
  const actual = parseVersion(nodeVersion);
  return sets.map((set) => {
    const required = requiredNode(set.lock, platformInfo) ?? [0, 0, 0];
    if (compareVersions(actual, required) < 0) return { kind: "node", required };
    const unsupported = unsupportedNode(set.lock, platformInfo, nodeVersion);
    if (unsupported.length) return { kind: "nodeGap", unsupported };
    const missing = missingBuilds(set.lock, platformInfo);
    return missing.length ? { kind: "build", missing } : null;
  });
}

export const supportsList = (unsupported) => unsupported.map((u) => `${u.package} supports ${u.range}`).join(", ");

// Why a set was skipped, to follow "Skipping the newest pins, which".
export function misfitReason(misfit, { nodeVersion, platformName }) {
  if (misfit.kind === "node") return `need Node ${formatVersion(misfit.required)} or newer; you have ${nodeVersion}`;
  if (misfit.kind === "nodeGap") return `do not support Node ${nodeVersion}: ${supportsList(misfit.unsupported)}`;
  return `have no build for ${platformName}`;
}

// An npm failure that older pins could get past: the registry lacks a pinned
// version, or refuses it, as a curated mirror does with versions it has not approved.
export function notCarried(failure) {
  return /^(E404|ETARGET|ENOVERSIONS|E403)$/.test(failure.code ?? "") || [403, 404].includes(failure.status);
}
