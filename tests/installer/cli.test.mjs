// The installer as a person runs it: a real process, real folders and real signals, with npm faked.
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { ROOT } from "./helpers.mjs";

const CLI = path.join(ROOT, "skills", "tools", "optional-tools", "optional-tools.mjs");
const FAKE_NPM = path.join(ROOT, "tests", "installer", "fixtures", "fake-npm-cli.js");

function world(t) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "optional-tools-cli-"));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const skillDir = path.join(base, "demo-skill");
  fs.mkdirSync(skillDir);
  fs.writeFileSync(path.join(skillDir, "package.json"), JSON.stringify({
    name: "demo-skill-tools", private: true, dependencies: { demo: "1.0.0" },
    tools: [{ package: "demo", bin: "demo", purpose: "does a demo", source: "https://example.com/demo" }],
  }));
  fs.writeFileSync(path.join(skillDir, "package-lock.json"), JSON.stringify({
    lockfileVersion: 3, packages: { "": {}, "node_modules/demo": {
      version: "1.0.0", engines: { node: ">=18" },
      resolved: "https://registry.npmjs.org/demo/-/demo-1.0.0.tgz", integrity: "sha512-AAAA" } },
  }));
  return { base, skillDir, root: path.join(base, "tools") };
}

function start(w, args, mode, extraEnv = {}) {
  const env = {
    ...process.env,
    npm_execpath: FAKE_NPM,
    FAKE_NPM: mode,
    FAKE_NPM_STARTED: path.join(w.base, "started"),
    IANDCARROLL_SKILLS_TOOLS: w.root,
    IANDCARROLL_SKILLS_REGISTRY: "http://127.0.0.1:1/",
    IANDCARROLL_SKILLS_PROBE_HOSTS: "127.0.0.1:1",
    ...extraEnv,
  };
  const child = spawn(process.execPath, [CLI, ...args], { env });
  const done = new Promise((resolve) => {
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });
    child.on("close", (code) => resolve({ code, stdout, stderr }));
  });
  return { child, done };
}

const exec = (w, args, mode) => start(w, args, mode).done;

test("no command prints the usage to stderr and exits 2", async (t) => {
  const r = await exec(world(t), [], "ok");
  assert.equal(r.code, 2);
  assert.match(r.stderr, /usage: node optional-tools\.mjs/);
  assert.equal(r.stdout, "");
});

test("--help prints the usage to stdout and exits 0", async (t) => {
  const r = await exec(world(t), ["--help"], "ok");
  assert.equal(r.code, 0);
  assert.match(r.stdout, /Exit codes:/);
});

test("install prints only the bin folder on stdout, and detect and remove agree with it", async (t) => {
  const w = world(t);
  const installed = await exec(w, ["install", w.skillDir], "ok");
  assert.equal(installed.code, 0, installed.stderr);
  const bin = path.join(w.root, "demo-skill", "node_modules", ".bin");
  assert.equal(installed.stdout.trim(), bin);
  const detected = await exec(w, ["detect", w.skillDir], "ok");
  assert.equal(detected.code, 0);
  assert.equal(detected.stdout.trim(), bin);
  const removed = await exec(w, ["remove", w.skillDir], "ok");
  assert.equal(removed.code, 0);
  assert.equal(fs.existsSync(w.root), false);
  assert.equal((await exec(w, ["detect", w.skillDir], "ok")).code, 1);
});

test("a refused download explains itself, says the fallback, keeps only npm's log, and exits 5", async (t) => {
  const w = world(t);
  const r = await exec(w, ["install", w.skillDir], "refused");
  assert.equal(r.code, 5);
  assert.equal(r.stdout, "");
  assert.match(r.stderr, /What happened: npm could not download the tools from 127\.0\.0\.1 on port 1 \(ECONNREFUSED/);
  assert.match(r.stderr, /Network checks:/);
  assert.match(r.stderr, /Tools not used to analyze; proceeding with manual alone\./);
  assert.deepEqual(fs.readdirSync(w.root), [".last-error-demo-skill.log"]);
});

test("Ctrl+C during the download stops npm, removes the unfinished install and exits 130", { skip: process.platform === "win32" && "Windows has no signal to send a child process" }, async (t) => {
  const w = world(t);
  const { child, done } = start(w, ["install", w.skillDir], "hang");
  const started = path.join(w.base, "started");
  for (let i = 0; i < 200 && !fs.existsSync(started); i++) await new Promise((r) => setTimeout(r, 50));
  assert.ok(fs.existsSync(started), "the fake npm started");
  child.kill("SIGINT");
  const r = await done;
  assert.equal(r.code, 130, r.stderr);
  assert.match(r.stderr, /Stopped \(SIGINT\)\. Cleaning up before exit; stop again to exit at once\./);
  assert.match(r.stderr, /Cleaned up: removed/);
  assert.equal(fs.existsSync(w.root), false);
});

test("a folder that is not a skill with tools is refused before npm runs", async (t) => {
  const w = world(t);
  fs.rmSync(path.join(w.skillDir, "package-lock.json"));
  const r = await exec(w, ["install", w.skillDir], "hang");
  assert.equal(r.code, 2);
  assert.match(r.stderr, /has no package-lock\.json, so it has no tools to install/);
  assert.equal(fs.existsSync(path.join(w.base, "started")), false);
});

function twoSkills(w) {
  const skills = path.join(w.base, "skills");
  for (const name of ["first", "second"]) fs.cpSync(w.skillDir, path.join(skills, "engineering", name), { recursive: true });
  fs.mkdirSync(path.join(skills, "tools", "no-tools"), { recursive: true });
  return skills;
}

test("install-all installs every skill that pins tools, and remove-all removes them", async (t) => {
  const w = world(t);
  const skills = twoSkills(w);
  const r = await exec(w, ["install-all", skills], "ok");
  assert.equal(r.code, 0, r.stderr);
  assert.deepEqual(fs.readdirSync(w.root).sort(), ["first", "second"]);
  assert.equal((await exec(w, ["remove-all", skills], "ok")).code, 0);
  assert.equal(fs.existsSync(w.root), false);
});

test("install-all stops at the first failure and leaves nothing half installed", async (t) => {
  const w = world(t);
  const skills = twoSkills(w);
  const r = await exec(w, ["install-all", skills], "refused");
  assert.equal(r.code, 5);
  assert.equal((r.stderr.match(/Downloading/g) ?? []).length, 1);
  assert.deepEqual(fs.readdirSync(w.root), [".last-error-first.log"]);
});

test("install-all and remove-all refuse a folder that holds no skills with tools, naming the layout they expect", async (t) => {
  const w = world(t);
  for (const [command, folder] of [["install-all", w.skillDir], ["remove-all", path.join(w.base, "missing")]]) {
    const r = await exec(w, [command, folder], "ok");
    assert.equal(r.code, 2);
    assert.ok(r.stderr.includes(`No skills with tools found in ${folder}. ${command} expects the skills repo's skills folder, laid out as <bucket>/<skill>/package-lock.json.`), r.stderr);
    assert.equal(fs.existsSync(w.root), false);
  }
});

test("detect finds nothing after a failed install", async (t) => {
  const w = world(t);
  await exec(w, ["install", w.skillDir], "refused");
  const r = await exec(w, ["detect", w.skillDir], "ok");
  assert.equal(r.code, 1);
  assert.equal(r.stdout, "");
});
