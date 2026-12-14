// The installer's only contact with the computer: files, processes, the
// network and signals. Everything that decides what to do lives elsewhere.
import fs from "node:fs";
import fsp from "node:fs/promises";
import dns from "node:dns";
import net from "node:net";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { locateNpm } from "./npm-locate.mjs";

const RETRYABLE = new Set(["EPERM", "EBUSY", "EACCES", "ENOTEMPTY"]);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function withTimeout(promise, ms) {
  let timer;
  return Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error("timeout")), ms); })])
    .finally(() => clearTimeout(timer));
}

export function makeSystem({ env = process.env, platform = process.platform, timeoutMs = 5000 } = {}) {
  let child = null;

  const sys = {
    platform,
    env,
    exists: (file) => fs.existsSync(file),
    readText: (file) => fs.readFileSync(file, "utf8"),
    readTextOrNull: (file) => { try { return fs.readFileSync(file, "utf8"); } catch { return null; } },
    writeText: (file, text) => fs.writeFileSync(file, text),
    copy: (from, to) => fs.copyFileSync(from, to),
    // Only the person can write the folders it makes, whatever their umask.
    mkdir: (dir) => fs.mkdirSync(dir, { recursive: true, mode: 0o700 }),
    folderInfo: (dir) => { const { mode, uid } = fs.statSync(dir); return { mode, uid }; },
    uid: () => (process.getuid ? process.getuid() : -1),
    list: (dir) => { try { return fs.readdirSync(dir); } catch { return []; } },
    removeNow: (target) => fs.rmSync(target, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }),
    newestFile: (dir) => {
      const files = sys.list(dir).map((name) => path.join(dir, name)).filter((f) => fs.statSync(f).isFile());
      return files.sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0] ?? null;
    },
    // Windows refuses to move a folder while antivirus or an indexer has a file in it open, so retry for a while.
    async rename(from, to) {
      for (let attempt = 0; ; attempt++) {
        try { return await fsp.rename(from, to); } catch (error) {
          if (!RETRYABLE.has(error.code) || attempt >= 20) throw error;
          await sleep(250);
        }
      }
    },
    async remove(target) {
      await fsp.rm(target, { recursive: true, force: true, maxRetries: 10, retryDelay: 250 });
    },
    isAlive(pid) {
      try { process.kill(pid, 0); return true; } catch (error) { return error.code === "EPERM"; }
    },
    npm() {
      return locateNpm({ env, platform, execPath: process.execPath, exists: sys.exists });
    },
    // Runs npm, keeping its output for diagnosis. npm runs no install scripts here, so it has no children to stop.
    runNpm(npm, args, cwd) {
      return new Promise((resolve) => {
        const out = [];
        const err = [];
        child = spawn(npm.command, [...npm.prefix, ...args], { cwd, env, windowsHide: true });
        child.stdout.on("data", (d) => out.push(d));
        child.stderr.on("data", (d) => err.push(d));
        child.on("error", (error) => { child = null; resolve({ status: null, signal: null, errorCode: error.code, stdout: "", stderr: String(error.message) }); });
        child.on("close", (status, signal) => {
          child = null;
          resolve({ status, signal, stdout: Buffer.concat(out).toString(), stderr: Buffer.concat(err).toString() });
        });
      });
    },
    npmConfig(npm, key, cwd) {
      const result = spawnSync(npm.command, [...npm.prefix, "config", "get", key], { cwd, env, encoding: "utf8", windowsHide: true, timeout: 15000 });
      return result.status === 0 ? result.stdout.trim() : null;
    },
    stopChild(signal = "SIGTERM") {
      if (child) child.kill(signal);
    },
    exitNow: (code) => process.exit(code),
    // On Windows a tool's .cmd shim needs a shell, so run the tool's own script with this Node instead.
    // cwd keeps the check out of the folder the installer was started in, whose files it should not trust.
    runTool(file, script, cwd) {
      const [command, args] = platform === "win32" ? [process.execPath, [script, "--version"]] : [file, ["--version"]];
      const result = spawnSync(command, args, { cwd, env, encoding: "utf8", windowsHide: true, timeout: 60000 });
      return { status: result.status, signal: result.signal, errorCode: result.error?.code ?? null, stdout: result.stdout ?? "", stderr: result.stderr ?? "" };
    },
    async probe(host, port) {
      let address;
      try {
        ({ address } = await withTimeout(dns.promises.lookup(host), timeoutMs));
      } catch {
        return { host, dns: false, tcp: false };
      }
      const tcp = await new Promise((resolve) => {
        const socket = net.connect({ host: address, port });
        const done = (ok) => { socket.destroy(); resolve(ok); };
        socket.setTimeout(timeoutMs, () => done(false));
        socket.once("connect", () => done(true));
        socket.once("error", () => done(false));
      });
      return { host, dns: true, tcp };
    },
    // Runs cleanup when the person stops the installer (Ctrl+C, closing the terminal, a kill).
    onStop(handler) {
      const signals = platform === "win32" ? ["SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"] : ["SIGINT", "SIGTERM", "SIGHUP"];
      const listener = (signal) => handler(signal);
      for (const signal of signals) process.on(signal, listener);
      return () => { for (const signal of signals) process.off(signal, listener); };
    },
  };
  return sys;
}
