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
