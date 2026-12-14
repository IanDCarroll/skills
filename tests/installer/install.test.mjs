import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { makeSystem } from "../../skills/tools/optional-tools/lib/system.mjs";
import { skillContext, install, detect, remove, describe, controlHosts } from "../../skills/tools/optional-tools/lib/commands.mjs";
import { EXIT } from "../../skills/tools/optional-tools/lib/exit-codes.mjs";

const PLATFORM = { os: "linux", cpu: "x64", libc: "glibc" };

// A skill with one tool, "demo", pinned in a lockfile.
// older: pin sets to fall back to, newest first, as { name, engines, lockVersion }.
function world(t, { engines = ">=18", lockVersion = "1.0.0", older = [], olderPins = older.map((o) => o.name) } = {}) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "optional-tools-"));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const skillDir = path.join(base, "skills", "engineering", "demo-skill");
  fs.mkdirSync(skillDir, { recursive: true });
  fs.writeFileSync(path.join(skillDir, "package.json"), JSON.stringify({
    name: "demo-skill-tools", private: true, dependencies: { demo: lockVersion },
    tools: [{ package: "demo", bin: "demo", purpose: "does a demo", source: "https://example.com/demo" }],
    ...(olderPins.length ? { olderPins } : {}),
  }));
  writeLock(skillDir, engines, lockVersion);
  for (const set of older) {
    const dir = path.join(skillDir, "older-pins", set.name);
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, "package.json"), JSON.stringify({ name: "demo-skill-tools", private: true, dependencies: { demo: set.lockVersion } }));
    writeLock(dir, set.engines, set.lockVersion);
  }
  const root = path.join(base, "tools");
  return { base, skillDir, root };
}

function writeLock(dir, engines, lockVersion) {
  fs.writeFileSync(path.join(dir, "package-lock.json"), JSON.stringify({
    lockfileVersion: 3, packages: { "": {}, "node_modules/demo": {
      version: lockVersion, engines: { node: engines },
      resolved: `https://registry.npmjs.org/demo/-/demo-${lockVersion}.tgz`, integrity: "sha512-AAAA" } },
  }));
}

// Real files, fake processes: npm "installs" by writing the package, and nothing touches the network.
function fakeSystem(w, overrides = {}) {
  const real = makeSystem({ env: { IANDCARROLL_SKILLS_TOOLS: w.root, ...(overrides.env ?? {}) }, platform: "linux" });
  const calls = { npm: [], probes: [], stopChild: 0, stopSignals: [], exits: [], toolCwds: [], configCwds: [] };
  let stopHandler = null;
  const sys = {
    ...real,
    npm: () => ({ command: "node", prefix: ["npm-cli.js"], shown: "npm-cli.js" }),
    npmConfig: (npm, key, cwd) => { calls.configCwds.push(cwd); return null; },
    // The fake says linux on every OS, so the tools folder is the person's own here.
    folderInfo: () => ({ mode: 0o40700, uid: 501 }),
    uid: () => 501,
    async runNpm(npm, args, cwd) {
      calls.npm.push({ args, cwd, lock: fs.readFileSync(path.join(cwd, "package-lock.json"), "utf8") });
      if (overrides.duringNpm) await overrides.duringNpm({ stop: (signal) => stopHandler(signal), cwd });
      const scripted = overrides.npmResults?.[calls.npm.length - 1];
      if (scripted) {
        fs.mkdirSync(args.find((a) => a.startsWith("--logs-dir=")).slice("--logs-dir=".length), { recursive: true });
        return scripted;
      }
      if (overrides.npmResult) {
        const logsDir = args.find((a) => a.startsWith("--logs-dir=")).slice("--logs-dir=".length);
        fs.mkdirSync(logsDir, { recursive: true });
        fs.writeFileSync(path.join(logsDir, "debug-0.log"), overrides.npmLog ?? "");
        return overrides.npmResult;
      }
      const pkg = path.join(cwd, "node_modules", "demo");
      fs.mkdirSync(path.join(cwd, "node_modules", ".bin"), { recursive: true });
      fs.mkdirSync(pkg, { recursive: true });
      fs.writeFileSync(path.join(pkg, "package.json"), JSON.stringify({ name: "demo", bin: { demo: overrides.packageBin ?? "cli.js" } }));
      fs.writeFileSync(path.join(cwd, "node_modules", ".bin", "demo"), "");
      return { status: 0, signal: null, stdout: "", stderr: "" };
    },
    runTool: (file, script, cwd) => {
      calls.toolCwds.push(cwd);
      overrides.duringTool?.((signal) => stopHandler?.(signal));
      return overrides.toolResult ?? { status: 0, signal: null, errorCode: null, stdout: "1.0.0", stderr: "" };
    },
    async probe(host, port) { calls.probes.push(`${host}:${port}`); return overrides.probe?.(host, (signal) => stopHandler(signal)) ?? { host, dns: true, tcp: true }; },
    stopChild: (signal) => { calls.stopChild++; calls.stopSignals.push(signal ?? "SIGTERM"); },
    exitNow: (code) => { calls.exits.push(code); },
    onStop: (handler) => { stopHandler = handler; return () => { stopHandler = null; }; },
    stop: (signal) => stopHandler?.(signal),
    ...(overrides.sys ?? {}),
  };
  return { sys, calls };
}

async function run(w, sys, options = {}) {
  const said = [];
  const printed = [];
  const c = skillContext({ skillDir: w.skillDir, sys, home: w.base, platformInfo: PLATFORM });
  const result = await install(c, sys, (s) => said.push(s), (s) => printed.push(s), { pid: 4242, nodeVersion: "20.11.0", ...options });
  return { ...result, said: said.join("\n"), printed, c };
}

test("a successful install announces each step, prints only the bin folder, and detect then finds it", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.ok);
  assert.deepEqual(r.printed, [path.join(w.root, "demo-skill", "node_modules", ".bin")]);
  for (const words of ["Checking Node and npm", "never into your repo", "Install scripts are off", "security software", "Done."]) {
    assert.ok(r.said.includes(words), words);
  }
  assert.deepEqual(fs.readdirSync(w.root), ["demo-skill"]);
  assert.ok(calls.npm[0].args.includes("--ignore-scripts"));
  assert.ok(calls.npm[0].args.includes("--engine-strict"));
  assert.ok(calls.npm[0].args.includes("--registry=https://registry.npmjs.org/"));
  assert.equal(detect(r.c, sys, () => {}, () => {}).exitCode, EXIT.ok);
});

test("a Node older than the tools need stops before anything is written", async (t) => {
  const w = world(t, { engines: ">=20" });
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys, { nodeVersion: "18.19.0" });
  assert.equal(r.exitCode, EXIT.prerequisite);
  assert.match(r.said, /Node 18\.19\.0, and the tools need 20\.0\.0 or newer/);
  assert.equal(calls.npm.length, 0);
  assert.equal(fs.existsSync(w.root), false);
});

test("a missing npm is reported as such", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, { sys: { npm: () => null } });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.prerequisite);
  assert.match(r.said, /npm was not found/);
});

test("stopping during the download stops npm and removes everything it made", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, {
    duringNpm: async ({ stop }) => stop("SIGINT"),
    npmResult: { status: null, signal: "SIGTERM", stdout: "", stderr: "" },
  });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.interrupted);
  assert.equal(calls.stopChild, 1);
  assert.match(r.said, /Stopped \(SIGINT\)\. Cleaning up/);
  assert.match(r.said, /Cleaned up: removed .*\.staging-demo-skill-4242/);
  assert.equal(fs.existsSync(w.root), false, "the tools folder it created is gone too");
});

test("a second stop ends the install at once, killing npm, for when npm or the cleanup hangs", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, {
    duringNpm: async ({ stop }) => { stop("SIGINT"); stop("SIGINT"); },
    npmResult: { status: null, signal: "SIGKILL", stdout: "", stderr: "" },
  });
  const r = await run(w, sys);
  assert.deepEqual(calls.stopSignals, ["SIGTERM", "SIGKILL"]);
  assert.deepEqual(calls.exits, [EXIT.interrupted]);
  assert.match(r.said, /Stopped again \(SIGINT\)\. Exiting now without cleaning up; the next install or remove clears what is left\./);
});

test("a refused download is checked against the network, and the staging folder is removed", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, {
    env: { IANDCARROLL_SKILLS_PROBE_HOSTS: "a.test,b.test:8443" },
    npmResult: { status: 1, signal: null, stdout: "", stderr: "npm error Exit handler never called!\n" },
    npmLog: "171 http fetch GET https://registry.npmjs.org/x.tgz attempt 1 failed with ECONNREFUSED\n",
    probe: (host) => ({ host, dns: true, tcp: host !== "registry.npmjs.org" }),
  });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.blocked);
  assert.deepEqual(calls.probes.sort(), ["a.test:443", "b.test:8443", "registry.npmjs.org:443"]);
  // Not the folder the installer was started in, which may be a repo with its own .npmrc.
  assert.deepEqual(calls.configCwds, [calls.npm[0].cwd, calls.npm[0].cwd, calls.npm[0].cwd]);
  assert.match(r.said, /The network blocks the registry/);
  assert.match(r.said, /Who can help: whoever manages this computer/);
  assert.deepEqual(fs.readdirSync(w.root), [".last-error-demo-skill.log"], "only npm's log is kept, for the person to read");
  assert.match(r.said, /\.last-error-demo-skill\.log/);
});

test("a refusal that is not a network error skips the network checks", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, {
    npmResult: { status: 1, signal: null, stdout: "", stderr: "npm error code E403\nnpm error 403 403 Forbidden - GET https://registry.npmjs.org/demo/-/demo-1.0.0.tgz\n" },
  });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.blocked);
  assert.equal(calls.probes.length, 0);
  assert.match(r.said, /demo-1\.0\.0\.tgz was 403 Forbidden/);
});

test("a refused download names the private registry npm is set to use, read in the staging folder", async (t) => {
  const w = world(t);
  const asked = [];
  const { sys, calls } = fakeSystem(w, {
    npmResult: { status: 1, signal: null, stdout: "", stderr: "npm error code E403\nnpm error 403 403 Forbidden - GET https://registry.npmjs.org/demo/-/demo-1.0.0.tgz\n" },
    sys: { npmConfig: (npm, key, cwd) => { asked.push({ key, cwd }); return key === "registry" ? "https://artifacts.example.com/npm/repo/" : null; } },
  });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.blocked);
  assert.match(r.said, /npm on this computer is set to use the registry https:\/\/artifacts\.example\.com\/npm\/repo\/, which may be the one you are meant to use\./);
  assert.deepEqual(asked, [{ key: "registry", cwd: calls.npm[0].cwd }]);
});

test("npm set to the public registry adds no private-registry hint", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, {
    npmResult: { status: 1, signal: null, stdout: "", stderr: "npm error code E403\nnpm error 403 403 Forbidden - GET https://registry.npmjs.org/demo/-/demo-1.0.0.tgz\n" },
    sys: { npmConfig: (npm, key) => (key === "registry" ? "https://registry.npmjs.org/" : null) },
  });
  const r = await run(w, sys);
  assert.doesNotMatch(r.said, /npm on this computer is set to use/);
  assert.match(r.said, /whether you are meant to use a private npm registry/);
});

test("the public registry's address without its last slash is still the public registry, not a mirror", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, {
    env: { IANDCARROLL_SKILLS_REGISTRY: "https://registry.npmjs.org" },
    npmResult: { status: 1, signal: null, stdout: "", stderr: "npm error code E403\nnpm error 403 403 Forbidden - GET https://registry.npmjs.org/demo/-/demo-1.0.0.tgz\n" },
  });
  const r = await run(w, sys);
  assert.match(r.said, /whether you are meant to use a private npm registry/);
});

test("npm's registry setting is looked up only for a failure that could be a block", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, {
    npmResult: { status: 1, signal: null, stdout: "", stderr: "npm error code EINTEGRITY\nnpm error sha512 integrity checksum failed\n" },
  });
  const r = await run(w, sys);
  assert.match(r.said, /did not match its pinned checksum/);
  assert.deepEqual(calls.configCwds, []);
});

test("a tool stopped on start fails the install and leaves the old tools in place", async (t) => {
  const w = world(t);
  const first = fakeSystem(w);
  await run(w, first.sys);
  const installed = fs.readFileSync(path.join(w.root, "demo-skill", "installed-lock.json"), "utf8");
  fs.writeFileSync(path.join(w.skillDir, "package-lock.json"), installed.replace(/1\.0\.0/g, "1.0.1"));
  const { sys } = fakeSystem(w, { toolResult: { status: null, signal: "SIGKILL", errorCode: null, stdout: "", stderr: "" } });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.toolBlocked);
  assert.match(r.said, /Security software stopped a tool from running/);
  assert.deepEqual(fs.readdirSync(w.root), ["demo-skill"]);
  assert.equal(fs.readFileSync(path.join(w.root, "demo-skill", "installed-lock.json"), "utf8"), installed);
});

test("a stop during the tool check is reported as a stop, not as a tool that failed", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, {
    // The tool check blocks, so the stop is handled only after the tool, also stopped by Ctrl+C, has exited.
    duringTool: (stop) => setImmediate(() => stop("SIGINT")),
    toolResult: { status: null, signal: "SIGINT", errorCode: null, stdout: "", stderr: "" },
  });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.interrupted);
  assert.doesNotMatch(r.said, /Could not install/);
  assert.equal(fs.existsSync(w.root), false);
});

test("staging folders of installs that stopped are removed; a running install's is not", async (t) => {
  const w = world(t);
  fs.mkdirSync(path.join(w.root, ".staging-demo-skill-111"), { recursive: true });
  fs.mkdirSync(path.join(w.root, ".staging-other-222"), { recursive: true });
  const { sys } = fakeSystem(w, { sys: { isAlive: (pid) => pid === 222 } });
  const r = await run(w, sys);
  assert.match(r.said, /Removing 1 unfinished install folder\(s\) .*\.staging-demo-skill-111/);
  assert.deepEqual(fs.readdirSync(w.root).sort(), [".staging-other-222", "demo-skill"]);
});

test("a folder that cannot be written points at IANDCARROLL_SKILLS_TOOLS", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, { sys: { mkdir: () => { throw Object.assign(new Error("no"), { code: "EACCES", path: "/locked" }); } } });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.folder);
  assert.match(r.said, /Writing \/locked failed \(EACCES\)/);
});

test("an approved mirror replaces the public registry", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, { env: { IANDCARROLL_SKILLS_REGISTRY: "https://mirror.test/npm/" } });
  const r = await run(w, sys);
  assert.ok(calls.npm[0].args.includes("--registry=https://mirror.test/npm/"));
  assert.match(r.said, /from mirror\.test\./);
});

test("detect refuses tools installed from older pins, and remove deletes them and the empty tools folder", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w);
  const { c } = await run(w, sys);
  fs.writeFileSync(path.join(w.skillDir, "package-lock.json"), "{}");
  const fresh = skillContext({ skillDir: w.skillDir, sys, home: w.base, platformInfo: PLATFORM });
  const said = [];
  assert.equal(detect(fresh, sys, (s) => said.push(s), () => {}).exitCode, 1);
  assert.match(said[0], /older pins/);
  const printed = [];
  describe(fresh, sys, () => {}, (s) => printed.push(s));
  await remove(c, sys, (s) => said.push(s));
  assert.equal(fs.existsSync(w.root), false);
  assert.match(said.at(-1), /Cleaned up: removed/);
});

test("remove leaves the folders of an install that is still running", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, { sys: { isAlive: (pid) => pid === 222 } });
  const { c } = await run(w, sys);
  for (const name of [".staging-demo-skill-111", ".staging-demo-skill-222", ".staging-previous-demo-skill-222"]) {
    fs.mkdirSync(path.join(w.root, name));
  }
  const said = [];
  await remove(c, sys, (s) => said.push(s));
  assert.deepEqual(fs.readdirSync(w.root).sort(), [".staging-demo-skill-222", ".staging-previous-demo-skill-222"]);
  assert.match(said.at(-1), /\.staging-demo-skill-111/);
});

test("remove deletes nothing for a folder that is not a skill with tools, such as /", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w);
  await run(w, sys);
  for (const dir of ["/", w.base]) {
    const c = skillContext({ skillDir: dir, sys, home: w.base, platformInfo: PLATFORM });
    const said = [];
    assert.equal((await remove(c, sys, (s) => said.push(s))).exitCode, EXIT.usage);
    assert.match(said.join("\n"), /has no package-lock\.json, so it is not a skill with tools\. Nothing was removed\./);
  }
  assert.deepEqual(fs.readdirSync(w.root), ["demo-skill"]);
});

test("remove and install leave a folder in the tools folder that the installer did not make", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w);
  const mine = path.join(w.root, "demo-skill");
  fs.mkdirSync(mine, { recursive: true });
  fs.writeFileSync(path.join(mine, "notes.txt"), "keep");
  const c = skillContext({ skillDir: w.skillDir, sys, home: w.base, platformInfo: PLATFORM });
  const said = [];
  await remove(c, sys, (s) => said.push(s));
  assert.equal(fs.readFileSync(path.join(mine, "notes.txt"), "utf8"), "keep");
  assert.match(said.join("\n"), new RegExp(`${mine.replace(/[\\/.]/g, "\\$&")} was not made by this installer, so it was left alone\.`));
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.folder);
  assert.equal(calls.npm.length, 0);
  assert.equal(fs.readFileSync(path.join(mine, "notes.txt"), "utf8"), "keep");
  assert.match(r.said, /was not made by this installer, so it was left alone\. Move it, or set IANDCARROLL_SKILLS_TOOLS to another folder\./);
});

test("a registry setting that is not an https address is refused before anything is written", async (t) => {
  for (const bad of ["mirror.test/npm", "ftp://mirror.test/npm/", "http://mirror.test/npm/"]) {
    const w = world(t);
    const { sys, calls } = fakeSystem(w, { env: { IANDCARROLL_SKILLS_REGISTRY: bad } });
    const r = await run(w, sys);
    assert.equal(r.exitCode, EXIT.usage);
    assert.equal(calls.npm.length, 0);
    assert.equal(fs.existsSync(w.root), false);
    assert.match(r.said, new RegExp(`IANDCARROLL_SKILLS_REGISTRY is "${bad.replace(/[./]/g, "\\$&")}", which is not an https address\\. Set it to the mirror's https address, such as https://mirror\\.example\\.com/npm/, or unset it to use the public registry\\.`));
  }
});

test("a registry setting with a sign-in in it is refused without showing the sign-in", async (t) => {
  for (const bad of ["https://someone:s3cret@artifacts.example.com/npm/repo/", "http://token@mirror.test/npm/"]) {
    const w = world(t);
    const { sys, calls } = fakeSystem(w, { env: { IANDCARROLL_SKILLS_REGISTRY: bad } });
    const r = await run(w, sys);
    assert.equal(r.exitCode, EXIT.usage);
    assert.equal(calls.npm.length, 0);
    assert.doesNotMatch(r.said, /s3cret|token@|someone/);
    assert.match(r.said, /IANDCARROLL_SKILLS_REGISTRY has a user name or password in it\. Set it to the address alone, such as https?:\/\/(artifacts\.example\.com|mirror\.test)\/npm\/(repo\/)?, and sign in to the registry with npm instead\./);
  }
});

test("a plain http registry is allowed only on this computer, for a local test mirror", async (t) => {
  for (const local of ["http://localhost:4873/", "http://127.0.0.1:4873/", "http://[::1]:4873/"]) {
    const w = world(t);
    const { sys, calls } = fakeSystem(w, { env: { IANDCARROLL_SKILLS_REGISTRY: local } });
    const r = await run(w, sys);
    assert.equal(r.exitCode, EXIT.ok, local);
    assert.ok(calls.npm[0].args.includes(`--registry=${local}`));
  }
});

test("each tool is checked from the staging folder, not the folder the installer was started in", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.ok);
  assert.deepEqual(calls.toolCwds, [path.join(w.root, ".staging-demo-skill-4242")]);
});

test("a tool whose command points outside its package is not run, and nothing is installed", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, { packageBin: "../../../bin/sh" });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.failed);
  assert.deepEqual(calls.toolCwds, []);
  assert.equal(fs.existsSync(w.root), false);
  assert.match(r.said, /demo 1\.0\.0 names no command "demo" inside its own folder, so it was not run\./);
});

test("a tools folder another account can write is refused before anything is downloaded into it", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w, { sys: { folderInfo: () => ({ mode: 0o41777, uid: 0 }), uid: () => 501 } });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.folder);
  assert.equal(calls.npm.length, 0);
  assert.deepEqual(fs.readdirSync(w.root), []);
  assert.match(r.said, new RegExp(`Could not install demo-skill's tools: The tools folder is shared with other accounts\\.`));
  assert.match(r.said, /it belongs to another account and anyone can write to it, so they could replace the tools/);
  assert.match(r.said, /Set IANDCARROLL_SKILLS_TOOLS to a folder only you can write/);
});

test("a tools folder inside a folder another account can write is refused too", async (t) => {
  const w = world(t);
  const open = (dir) => (dir === w.base ? { mode: 0o40777, uid: 502 } : { mode: 0o40700, uid: 501 });
  const { sys, calls } = fakeSystem(w, { sys: { folderInfo: open } });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.folder);
  assert.equal(calls.npm.length, 0);
  assert.match(r.said, new RegExp(`${w.base.replace(/[\\/.]/g, "\\$&")}, a folder above it, can be renamed or replaced by another account`));
});

test("detect does not hand out tools from a folder another account can write", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w);
  const { c } = await run(w, sys);
  const said = [];
  const printed = [];
  const shared = { ...sys, folderInfo: () => ({ mode: 0o41777, uid: 0 }), uid: () => 501 };
  assert.equal(detect(c, shared, (s) => said.push(s), (s) => printed.push(s)).exitCode, 1);
  assert.deepEqual(printed, []);
  assert.match(said.join("\n"), new RegExp(`The tools in ${w.root.replace(/[\\/.]/g, "\\$&")} are not used: it belongs to another account and anyone can write to it, so another account could have replaced them\\.`));
});

test("a lockfile package npm could not check is refused before anything is downloaded", async (t) => {
  const w = world(t);
  const file = path.join(w.skillDir, "package-lock.json");
  const lock = JSON.parse(fs.readFileSync(file, "utf8"));
  delete lock.packages["node_modules/demo"].integrity;
  fs.writeFileSync(file, JSON.stringify(lock));
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.usage);
  assert.equal(calls.npm.length, 0);
  assert.equal(fs.existsSync(w.root), false);
  assert.match(r.said, /demo-skill's package-lock\.json pins packages npm cannot check: node_modules\/demo has no sha512 checksum\./);
  assert.match(r.said, /so what is downloaded is what was reviewed\. Restore the lockfile from the skills repo\./);
});

test("a lockfile that is not valid JSON is named, not reported as an unexpected error", async (t) => {
  const w = world(t);
  fs.writeFileSync(path.join(w.skillDir, "package-lock.json"), "{ not json");
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.usage);
  assert.equal(calls.npm.length, 0);
  assert.match(r.said, /demo-skill's package-lock\.json is not valid JSON \(.+\)\. Restore it from the skills repo\./);
});

test("control hosts take an optional port", () => {
  assert.deepEqual(controlHosts({}), [{ host: "example.com", port: 443 }, { host: "wikipedia.org", port: 443 }]);
  assert.deepEqual(controlHosts({ IANDCARROLL_SKILLS_PROBE_HOSTS: "127.0.0.1:8080, x.test" }), [{ host: "127.0.0.1", port: 8080 }, { host: "x.test", port: 443 }]);
});

test("stopping during the network checks reports the stop, not the failure", async (t) => {
  const w = world(t);
  const { sys } = fakeSystem(w, {
    npmResult: { status: 1, signal: null, stdout: "", stderr: "" },
    npmLog: "171 http fetch GET https://registry.npmjs.org/x.tgz attempt 1 failed with ECONNREFUSED\n",
    probe: (host, stop) => { stop("SIGINT"); return { host, dns: true, tcp: true }; },
  });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.interrupted);
  assert.doesNotMatch(r.said, /Could not install/);
  assert.match(r.said, /Cleaned up: removed/);
});

test("if the new tools cannot be moved into place, the old ones are put back", async (t) => {
  const w = world(t);
  await run(w, fakeSystem(w).sys);
  const installed = fs.readFileSync(path.join(w.root, "demo-skill", "installed-lock.json"), "utf8");
  fs.writeFileSync(path.join(w.skillDir, "package-lock.json"), installed.replace(/1\.0\.0/g, "1.0.1"));
  const { sys } = fakeSystem(w);
  const rename = sys.rename;
  sys.rename = async (from, to) => {
    if (path.basename(from).startsWith(".staging-demo-skill-")) throw Object.assign(new Error("busy"), { code: "EBUSY" });
    return rename(from, to);
  };
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.folder);
  assert.match(r.said, /EBUSY/);
  assert.deepEqual(fs.readdirSync(w.root), ["demo-skill"]);
  assert.equal(fs.readFileSync(path.join(w.root, "demo-skill", "installed-lock.json"), "utf8"), installed);
});

test("a stop during the move into place waits for it, then is reported, so install-all stops too", async (t) => {
  const w = world(t);
  const { sys, calls } = fakeSystem(w);
  const rename = sys.rename;
  sys.rename = async (from, to) => { sys.stop("SIGINT"); return rename(from, to); };
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.interrupted);
  assert.equal(calls.stopChild, 0);
  assert.deepEqual(r.printed, []);
  assert.match(r.said, /Stopped \(SIGINT\) after .*tools were moved into place/);
  assert.deepEqual(fs.readdirSync(w.root), ["demo-skill"]);
});

test("old tools that cannot be deleted after a successful move leave the install a success", async (t) => {
  const w = world(t);
  await run(w, fakeSystem(w).sys);
  const { sys } = fakeSystem(w);
  const remove = sys.remove;
  sys.remove = async (target) => {
    if (path.basename(target).startsWith(".staging-previous-")) throw Object.assign(new Error("busy"), { code: "EBUSY" });
    return remove(target);
  };
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.ok);
  assert.deepEqual(r.printed, [path.join(w.root, "demo-skill", "node_modules", ".bin")]);
  assert.match(r.said, /Could not delete the old tools at .*\.staging-previous-demo-skill-4242 \(EBUSY\); the next install or remove clears them\./);
});

const NOT_CARRIED = { status: 1, signal: null, stdout: "", stderr: "npm error code ETARGET\nnpm error notarget No matching version found for demo@2.0.0.\n" };
const readLock = (dir) => fs.readFileSync(path.join(dir, "package-lock.json"), "utf8");

test("a Node too old for the newest pins installs the older pins, and detect finds them", async (t) => {
  const w = world(t, { engines: ">=22", lockVersion: "2.0.0", older: [{ name: "node20", engines: ">=20", lockVersion: "1.0.0" }] });
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys, { nodeVersion: "20.11.0" });
  assert.equal(r.exitCode, EXIT.ok);
  assert.equal(calls.npm.length, 1);
  assert.match(r.said, /Skipping the newest pins, which need Node 22\.0\.0 or newer; you have 20\.11\.0\./);
  assert.match(r.said, /demo 1\.0\.0/);
  assert.match(r.said, /older pins \(node20\)/);
  const installed = path.join(w.root, "demo-skill");
  assert.equal(fs.readFileSync(path.join(installed, "installed-lock.json"), "utf8"), readLock(path.join(w.skillDir, "older-pins", "node20")));
  assert.equal(detect(r.c, sys, () => {}, () => {}).exitCode, EXIT.ok);
});

test("a registry without the newest pins falls back to the older pins", async (t) => {
  const w = world(t, { engines: ">=20", lockVersion: "2.0.0", older: [{ name: "node20", engines: ">=20", lockVersion: "1.0.0" }] });
  const { sys, calls } = fakeSystem(w, { npmResults: [NOT_CARRIED] });
  const r = await run(w, sys, { nodeVersion: "22.1.0" });
  assert.equal(r.exitCode, EXIT.ok);
  assert.equal(calls.npm.length, 2);
  assert.match(r.said, /The registry does not have the newest pins, or will not serve them \(ETARGET\)\. Trying the older pins \(node20\)\./);
  assert.equal(calls.npm[1].lock, readLock(path.join(w.skillDir, "older-pins", "node20")));
  assert.deepEqual(fs.readdirSync(w.root), ["demo-skill"], "the first attempt left nothing behind");
});

test("a refused download falls back too, and the last refusal is the one reported", async (t) => {
  const refused = { status: 1, signal: null, stdout: "", stderr: "npm error code E403\nnpm error 403 403 Forbidden - GET https://registry.npmjs.org/demo/-/demo-1.0.0.tgz\n" };
  const w = world(t, { older: [{ name: "node20", engines: ">=18", lockVersion: "0.9.0" }] });
  const { sys, calls } = fakeSystem(w, { npmResults: [refused, refused] });
  const r = await run(w, sys);
  assert.equal(r.exitCode, EXIT.blocked);
  assert.equal(calls.npm.length, 2);
  assert.match(r.said, /demo-1\.0\.0\.tgz was 403 Forbidden/);
});

test("a failure the older pins cannot fix does not fall back", async (t) => {
  const w = world(t, { older: [{ name: "node20", engines: ">=18", lockVersion: "0.9.0" }] });
  const { sys, calls } = fakeSystem(w, { npmResults: [{ status: 1, signal: null, stdout: "", stderr: "npm error code EINTEGRITY\nnpm error sha512 integrity checksum failed\n" }] });
  const r = await run(w, sys);
  assert.notEqual(r.exitCode, EXIT.ok);
  assert.equal(calls.npm.length, 1);
});

test("when no pins suit the Node, the oldest pins' need is reported", async (t) => {
  const w = world(t, { engines: ">=22", older: [{ name: "node20", engines: ">=20", lockVersion: "0.9.0" }] });
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys, { nodeVersion: "18.19.0" });
  assert.equal(r.exitCode, EXIT.prerequisite);
  assert.match(r.said, /the tools need 20\.0\.0 or newer/);
  assert.equal(calls.npm.length, 0);
});

test("older pins that are missing or named as a path stop the install as a broken skill", async (t) => {
  for (const olderPins of [["gone"], ["../escape"]]) {
    const w = world(t, { olderPins });
    const { sys, calls } = fakeSystem(w);
    const r = await run(w, sys);
    assert.equal(r.exitCode, EXIT.usage, olderPins[0]);
    assert.match(r.said, /olderPins/);
    assert.equal(calls.npm.length, 0);
  }
});

test("tools installed from pins the skill no longer lists need updating", async (t) => {
  const w = world(t, { engines: ">=22", lockVersion: "2.0.0", older: [{ name: "node20", engines: ">=20", lockVersion: "1.0.0" }] });
  const { sys } = fakeSystem(w);
  const r = await run(w, sys, { nodeVersion: "20.11.0" });
  writeLock(path.join(w.skillDir, "older-pins", "node20"), ">=20", "1.0.1");
  const said = [];
  const c = skillContext({ skillDir: w.skillDir, sys, home: w.base, platformInfo: PLATFORM });
  assert.equal(r.exitCode, EXIT.ok);
  assert.equal(detect(c, sys, (s) => said.push(s), () => {}).exitCode, 1);
  assert.match(said.join("\n"), /older pins than this skill now uses/);
});

test("a Node in a gap of the newest pins' range installs the older pins", async (t) => {
  const w = world(t, { engines: "^22||>=24", lockVersion: "2.0.0", older: [{ name: "node20", engines: ">=20", lockVersion: "1.0.0" }] });
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys, { nodeVersion: "23.11.1" });
  assert.equal(r.exitCode, EXIT.ok);
  assert.equal(calls.npm.length, 1);
  assert.match(r.said, /Skipping the newest pins, which do not support Node 23\.11\.1: demo supports \^22\|\|>=24\./);
  assert.match(r.said, /because the tools need Node 20\.0\.0 or newer/);
  assert.equal(calls.npm[0].lock, readLock(path.join(w.skillDir, "older-pins", "node20")));
});

test("a Node in a gap with no older pins names the range it needs", async (t) => {
  const w = world(t, { engines: "^22||>=24" });
  const { sys, calls } = fakeSystem(w);
  const r = await run(w, sys, { nodeVersion: "23.11.1" });
  assert.equal(r.exitCode, EXIT.prerequisite);
  assert.match(r.said, /This computer has Node 23\.11\.1, and demo supports Node \^22\|\|>=24\./);
  assert.equal(calls.npm.length, 0);
});
