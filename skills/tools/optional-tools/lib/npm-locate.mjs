// How to run npm without a shell, so paths with spaces need no quoting on any
// platform: run npm's own script with this Node when it can be found, else
// the npm command on PATH (not on Windows, where that is a .cmd file that
// needs a shell).
import path from "node:path";

const CLI = ["node_modules", "npm", "bin", "npm-cli.js"];

export function locateNpm({ env, platform, execPath, exists }) {
  const p = platform === "win32" ? path.win32 : path.posix;
  const pathDirs = String(env.PATH ?? env.Path ?? "").split(platform === "win32" ? ";" : ":").filter(Boolean);
  const scripts = [
    env.npm_execpath && /npm-cli\.js$/.test(env.npm_execpath) ? env.npm_execpath : null,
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
