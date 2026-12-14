// Version ranges, reduced to what the installer needs: the oldest Node a
// lockfile's packages accept.
import { appliesToPlatform } from "./platform.mjs";

export function parseVersion(text) {
  const match = /(\d+)(?:\.(\d+))?(?:\.(\d+))?/.exec(String(text ?? ""));
  return match ? [Number(match[1]), Number(match[2] ?? 0), Number(match[3] ?? 0)] : null;
}

export function compareVersions(a, b) {
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] - b[i];
  return 0;
}

export function formatVersion(v) {
  return v.join(".");
}

// The lowest version a range allows, or null when it sets no floor ("*", "<3").
// Each "||" branch is a way to satisfy the range, so the floor is the lowest branch's.
function branchFloor(branch) {
  // A hyphen range "A - B" allows A up to B, so its floor is A.
  const hyphen = /^\s*(\S+)\s+-\s+\S+\s*$/.exec(branch);
  if (hyphen) return parseVersion(hyphen[1]);
  const comparators = branch.trim().replace(/([<>=^~]+)\s+/g, "$1").split(/\s+/).filter(Boolean);
  let floor = null;
  for (const comparator of comparators) {
    if (comparator.startsWith("<") || comparator === "*" || /^[xX]/.test(comparator)) continue;
    const v = parseVersion(comparator);
    if (v && (floor === null || compareVersions(v, floor) > 0)) floor = v;
  }
  return floor;
}

export function lowerBound(range) {
  const floors = String(range ?? "").split("||").map(branchFloor);
  if (floors.some((floor) => floor === null)) return null;
  return floors.reduce((low, v) => (compareVersions(v, low) < 0 ? v : low));
}

// The newest floor among the packages that will install on this platform.
export function requiredNode(lock, platform) {
  let required = null;
  for (const [key, pkg] of Object.entries(lock.packages ?? {})) {
    if (key === "" || !pkg.engines?.node || !appliesToPlatform(pkg, platform)) continue;
    const floor = lowerBound(pkg.engines.node);
    if (floor && (required === null || compareVersions(floor, required) > 0)) required = floor;
  }
  return required;
}

// A version as written, "22" or "22.1" or "22.1.3", with the first version past
// everything it covers: "22" covers every 22.x, so it ends at 23.0.0.
function partial(text) {
  const match = /^[vV=]*(\d+)(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?/.exec(text);
  if (!match) return null;
  const parts = [match[1], match[2], match[3]].filter((p) => p !== undefined && /^\d+$/.test(p)).map(Number);
  const low = [parts[0], parts[1] ?? 0, parts[2] ?? 0];
  const end = parts.length === 1 ? [parts[0] + 1, 0, 0] : parts.length === 2 ? [parts[0], parts[1] + 1, 0] : [parts[0], parts[1], parts[2] + 1];
  return { low, end };
}

const atLeast = (v, w) => compareVersions(v, w) >= 0;
const below = (v, w) => compareVersions(v, w) < 0;

function comparatorAllows(v, comparator) {
  if (comparator === "*" || /^[xX]/.test(comparator) || comparator === "") return true;
  const [, op] = /^(\^|~|>=|<=|>|<|=)?/.exec(comparator);
  const p = partial(comparator.slice((op ?? "").length));
  if (!p) return false;
  switch (op) {
    case "^": return atLeast(v, p.low) && below(v, p.low[0] > 0 ? [p.low[0] + 1, 0, 0] : [0, p.low[1] + 1, 0]);
    case "~": return atLeast(v, p.low) && below(v, [p.low[0], p.low[1] + 1, 0]);
    case ">=": return atLeast(v, p.low);
    case ">": return atLeast(v, p.end);
    case "<=": return below(v, p.end);
    case "<": return below(v, p.low);
    default: return atLeast(v, p.low) && below(v, p.end);
  }
}

function branchAllows(v, branch) {
  const hyphen = /^\s*(\S+)\s+-\s+(\S+)\s*$/.exec(branch);
  if (hyphen) {
    const [low, high] = [partial(hyphen[1]), partial(hyphen[2])];
    return Boolean(low && high) && atLeast(v, low.low) && below(v, high.end);
  }
  return branch.trim().replace(/([<>=^~]+)\s+/g, "$1").split(/\s+/).every((c) => comparatorAllows(v, c));
}

// Whether a version is in a range, for the range forms package engines use.
export function satisfies(version, range) {
  const v = parseVersion(version);
  return String(range ?? "").split("||").some((branch) => branchAllows(v, branch));
}

// The packages that will install on this platform and do not support this Node, with their ranges.
export function unsupportedNode(lock, platform, version) {
  return Object.entries(lock.packages ?? {})
    .filter(([key, pkg]) => key !== "" && pkg.engines?.node && appliesToPlatform(pkg, platform) && !satisfies(version, pkg.engines.node))
    .map(([key, pkg]) => ({ package: key.replace(/^.*node_modules\//, ""), range: pkg.engines.node }));
}
