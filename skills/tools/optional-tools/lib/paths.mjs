// Where tools go. Always a folder of the user's, never the repo being worked on.
import path from "node:path";

export function toolsRoot({ platform, env, home }) {
  if (env.IANDCARROLL_SKILLS_TOOLS) return env.IANDCARROLL_SKILLS_TOOLS;
  const p = platform === "win32" ? path.win32 : path.posix;
  if (platform === "win32") {
    return p.join(env.LOCALAPPDATA || p.join(home, "AppData", "Local"), "iandcarroll-skills", "tools");
  }
  return p.join(env.XDG_CACHE_HOME || p.join(home, ".cache"), "iandcarroll-skills", "tools");
}

export const STAGING_PREFIX = ".staging-";

export function stagingName(skill, pid) {
  return `${STAGING_PREFIX}${skill}-${pid}`;
}

// Where an install sets the old tools aside while it moves the new ones into place.
export function previousName(skill, pid) {
  return stagingName(`previous-${skill}`, pid);
}

export function lastErrorLogName(skill) {
  return `.last-error-${skill}.log`;
}

// Staging and set-aside folders whose installer is no longer running, for
// example after a forced stop or a power cut. Those of live installers are left alone.
export function staleStaging(entries, isAlive, skill = null) {
  return entries.filter((entry) => {
    if (!entry.startsWith(STAGING_PREFIX)) return false;
    const match = /^(.+)-(\d+)$/.exec(entry.slice(STAGING_PREFIX.length));
    if (!match) return false;
    if (skill !== null && match[1] !== skill && match[1] !== `previous-${skill}`) return false;
    return !isAlive(Number(match[2]));
  });
}
