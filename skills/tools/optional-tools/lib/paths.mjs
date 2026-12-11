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

// Why a tools folder is unsafe on macOS and Linux, or null. Another account
// that can write to it could replace the tools between installs. Windows keeps
// the default under the person's own profile, so it is not checked there.
// A folder above it is safe if it is the person's or root's, and anyone else who
// can write in it is held back by the sticky bit of a root-owned folder, as in /tmp.
export function sharedRoot({ platform, folder, uid, parents = [] }) {
  if (platform === "win32") return null;
  const reasons = [];
  if (folder.uid !== uid) reasons.push("it belongs to another account");
  if (folder.mode & 0o002) reasons.push("anyone can write to it");
  else if (folder.mode & 0o020) reasons.push("others in its group can write to it");
  const unsafe = parents.find((p) => {
    if (p.uid !== uid && p.uid !== 0) return true;
    const othersWrite = p.mode & 0o022;
    return othersWrite && !(p.uid === 0 && p.mode & 0o1000);
  });
  if (unsafe) reasons.push(`${unsafe.path}, a folder above it, can be renamed or replaced by another account`);
  return reasons.length ? reasons.join(" and ") : null;
}

// Every folder above dir, nearest first, up to the top of the disk.
export function parentFolders(dir) {
  const parents = [];
  for (let at = path.dirname(dir); ; at = path.dirname(at)) {
    parents.push(at);
    if (path.dirname(at) === at) return parents;
  }
}
