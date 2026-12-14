// Whether npm can check every package a lockfile pins. npm checks a download
// against the lockfile's checksum only when there is one; without it, npm
// installs whatever the address serves.

export const PINNED_REGISTRY = "https://registry.npmjs.org/";

export function uncheckedPackages(lock) {
  if (!(lock.lockfileVersion >= 2) || typeof lock.packages !== "object") {
    return [`lockfileVersion ${lock.lockfileVersion} is too old; it needs 2 or newer`];
  }
  const problems = [];
  for (const [key, entry] of Object.entries(lock.packages)) {
    if (key === "") continue;
    if (entry.link) { problems.push(`${key} is a link to a folder on this computer`); continue; }
    if (!String(entry.resolved ?? "").startsWith(PINNED_REGISTRY)) problems.push(`${key} does not come from ${PINNED_REGISTRY}`);
    if (!/^sha512-/.test(entry.integrity ?? "")) problems.push(`${key} has no sha512 checksum`);
  }
  return problems;
}
