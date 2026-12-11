// How to run npm without a shell, so paths with spaces need no quoting on any
// platform: run npm's own script with this Node when it can be found, else
// the npm command on PATH (not on Windows, where that is a .cmd file that
// needs a shell). Relative locations are skipped: they resolve against the
// folder the installer runs in, often a repo it should not trust.
import path from "node:path";

const CLI = ["node_modules", "npm", "bin", "npm-cli.js"];

export function locateNpm({ env, platform, execPath, exists }) {
  const p = platform === "win32" ? path.win32 : path.posix;
  const pathDirs = String(env.PATH ?? env.Path ?? "").split(platform === "win32" ? ";" : ":").filter((dir) => dir && p.isAbsolute(dir));
  const execpath = env.npm_execpath ?? "";
  const scripts = [
    /npm-cli\.js$/.test(execpath) && p.isAbsolute(execpath) ? execpath : null,
    platform === "win32" ? p.join(p.dirname(execPath), ...CLI) : p.join(p.dirname(execPath), "..", "lib", ...CLI),
    ...pathDirs.map((dir) => (platform === "win32" ? p.join(dir, ...CLI) : p.join(dir, "..", "lib", ...CLI))),
  ].filter(Boolean);
  const script = scripts.find(exists);
  if (script) return { command: execPath, prefix: [script], shown: script };
  if (platform !== "win32") {
    const onPath = pathDirs.map((dir) => p.join(dir, "npm")).find(exists);
    if (onPath) return { command: onPath, prefix: [], shown: onPath };
  }
  return null;
}
