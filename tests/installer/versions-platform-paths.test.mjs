import { test } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { lowerBound, requiredNode, satisfies, unsupportedNode } from "../../skills/tools/optional-tools/lib/versions.mjs";
import { appliesToPlatform, missingBuilds } from "../../skills/tools/optional-tools/lib/platform.mjs";
import { toolsRoot, staleStaging, stagingName, previousName, sharedRoot, parentFolders } from "../../skills/tools/optional-tools/lib/paths.mjs";
import { readTools, binScript } from "../../skills/tools/optional-tools/lib/tools.mjs";
import { detectState } from "../../skills/tools/optional-tools/lib/detect-state.mjs";
import { FIND_REUSE, readJson } from "./helpers.mjs";

const MAC = { os: "darwin", cpu: "arm64", libc: null };
const lock = readJson(path.join(FIND_REUSE, "package-lock.json"));
const olderLock = readJson(path.join(FIND_REUSE, "older-pins", "node20", "package-lock.json"));

test("a range's floor is its lowest branch, and open-ended ranges have none", () => {
  assert.deepEqual(lowerBound(">= 20.0.0"), [20, 0, 0]);
  assert.deepEqual(lowerBound("^18.17||>=20"), [18, 17, 0]);
  assert.deepEqual(lowerBound(">=1.2 <2"), [1, 2, 0]);
  assert.deepEqual(lowerBound("18 - 22"), [18, 0, 0]);
  assert.deepEqual(lowerBound("^16 || 18.4 - 20"), [16, 0, 0]);
  assert.deepEqual(lowerBound("18.4 - 20 || >=22"), [18, 4, 0]);
  assert.equal(lowerBound("*"), null);
  assert.equal(lowerBound("<3"), null);
  assert.equal(lowerBound(">=18 || *"), null);
});

test("a version is in a range only if one branch allows it, gaps included", () => {
  const cases = [
    ["^22||^24||>=26", { "22.1.0": true, "23.11.1": false, "24.0.0": true, "25.9.0": false, "26.15.0": true, "20.11.0": false }],
    [">= 20.0.0", { "20.0.0": true, "19.9.9": false }],
    ["^18.17||>=20", { "18.16.0": false, "18.17.0": true, "19.0.0": false, "20.1.0": true }],
    ["18 - 22", { "17.9.0": false, "18.0.0": true, "22.9.9": true, "23.0.0": false }],
    ["~20.1", { "20.1.5": true, "20.2.0": false }],
    [">=1.2 <2", { "1.9.0": true, "2.0.0": false }],
    ["<=22", { "22.5.0": true, "23.0.0": false }],
    [">22", { "22.5.0": false, "23.0.0": true }],
    ["20", { "20.4.0": true, "21.0.0": false }],
    ["*", { "0.1.0": true }],
  ];
  for (const [range, versions] of cases) {
    for (const [version, expected] of Object.entries(versions)) assert.equal(satisfies(version, range), expected, `${version} in ${range}`);
  }
});

test("the packages that do not support a Node version are named with their ranges", () => {
  const fake = { packages: { "": {}, "node_modules/a": { engines: { node: ">=18" } }, "node_modules/b": { engines: { node: "^22||>=24" } },
    "node_modules/c": { os: ["win32"], engines: { node: ">=30" } } } };
  assert.deepEqual(unsupportedNode(fake, MAC, "23.11.1"), [{ package: "b", range: "^22||>=24" }]);
  assert.deepEqual(unsupportedNode(fake, MAC, "24.0.0"), []);
});

test("find-reuse's newest tools need Node 22.13 on a long-term line, and its older pins Node 20", () => {
  assert.deepEqual(requiredNode(lock, MAC), [22, 13, 0]);
  assert.deepEqual(unsupportedNode(lock, MAC, "23.11.1").map((u) => u.package), ["dependency-cruiser", "watskeburt"]);
  assert.deepEqual(requiredNode(olderLock, MAC), [20, 0, 0]);
});

test("a package limited to other platforms does not raise the Node floor", () => {
  const fake = { packages: { "node_modules/a": { engines: { node: ">=18" } }, "node_modules/b": { os: ["win32"], engines: { node: ">=22" } } } };
  assert.deepEqual(requiredNode(fake, MAC), [18, 0, 0]);
});

test("os, cpu and libc lists decide where a package installs", () => {
  assert.ok(appliesToPlatform({ os: ["darwin"], cpu: ["arm64"] }, MAC));
  assert.ok(!appliesToPlatform({ os: ["linux"] }, MAC));
  assert.ok(!appliesToPlatform({ os: ["!darwin"] }, MAC));
  assert.ok(appliesToPlatform({ os: ["linux"], libc: ["musl"] }, { os: "linux", cpu: "x64", libc: "musl" }));
  assert.ok(!appliesToPlatform({ os: ["linux"], libc: ["glibc"] }, { os: "linux", cpu: "x64", libc: "musl" }));
});

test("every platform the repo supports has a build of each tool", () => {
  for (const platform of [MAC, { os: "darwin", cpu: "x64" }, { os: "linux", cpu: "x64", libc: "glibc" },
    { os: "linux", cpu: "arm64", libc: "musl" }, { os: "win32", cpu: "x64" }, { os: "win32", cpu: "arm64" }]) {
    assert.deepEqual(missingBuilds(lock, platform), [], JSON.stringify(platform));
  }
});

test("a platform without a build is named with the builds that exist", () => {
  const [gap] = missingBuilds(lock, { os: "freebsd", cpu: "x64" });
  assert.equal(gap.name, "@ast-grep/cli");
  assert.equal(gap.version, "0.51.3");
  assert.ok(gap.builds.includes("win32 x64"));
  assert.ok(gap.builds.includes("linux x64 (glibc)"));
});

test("the tools folder follows each platform's convention and the override", () => {
  assert.equal(toolsRoot({ platform: "darwin", env: {}, home: "/Users/a" }), "/Users/a/.cache/iandcarroll-skills/tools");
  assert.equal(toolsRoot({ platform: "linux", env: { XDG_CACHE_HOME: "/c" }, home: "/home/a" }), "/c/iandcarroll-skills/tools");
  assert.equal(toolsRoot({ platform: "win32", env: { LOCALAPPDATA: "C:\\Users\\a\\AppData\\Local" }, home: "C:\\Users\\a" }),
    "C:\\Users\\a\\AppData\\Local\\iandcarroll-skills\\tools");
  assert.equal(toolsRoot({ platform: "win32", env: { IANDCARROLL_SKILLS_TOOLS: "D:\\t" }, home: "C:\\Users\\a" }), "D:\\t");
});

test("only staging folders of installers that stopped running are stale", () => {
  const entries = [stagingName("find-reuse", 11), stagingName("find-reuse", 22), stagingName("other", 33), "find-reuse", ".last-error-x.log"];
  const alive = (pid) => pid === 22;
  assert.deepEqual(staleStaging(entries, alive), [stagingName("find-reuse", 11), stagingName("other", 33)]);
  assert.deepEqual(staleStaging(entries, alive, "find-reuse"), [stagingName("find-reuse", 11)]);
});

test("a skill's stale folders include the old tools an install set aside before it stopped", () => {
  const entries = [previousName("find-reuse", 11), previousName("find-reuse", 22), previousName("other", 33), stagingName("find-reuse", 44)];
  const alive = (pid) => pid === 22;
  assert.equal(previousName("find-reuse", 11), ".staging-previous-find-reuse-11");
  assert.deepEqual(staleStaging(entries, alive, "find-reuse"), [previousName("find-reuse", 11), stagingName("find-reuse", 44)]);
});

test("find-reuse declares each tool with why and where it comes from, pinned in its lockfile", () => {
  const { tools, problems } = readTools(readJson(path.join(FIND_REUSE, "package.json")), lock);
  assert.deepEqual(problems, []);
  assert.deepEqual(tools.map((t) => `${t.package}@${t.version}`),
    ["jscpd@5.4.3", "dependency-cruiser@18.9.1", "typescript@6.0.3", "@ast-grep/cli@0.51.3"]);
  const older = readTools(readJson(path.join(FIND_REUSE, "older-pins", "node20", "package.json")), olderLock);
  assert.deepEqual(older.problems, []);
  assert.deepEqual(older.tools.map((t) => `${t.package}@${t.version}`),
    ["jscpd@5.4.3", "dependency-cruiser@16.10.4", "typescript@5.9.3", "@ast-grep/cli@0.51.3"]);
});

test("a tool list with gaps names each gap", () => {
  const { problems } = readTools({ tools: [{ package: "nope", bin: "nope" }] }, { packages: {} });
  assert.deepEqual(problems, ['tools[0] has no "purpose"', 'tools[0] has no "source"', "nope is not in package-lock.json"]);
});

test("a tool name that could reach outside node_modules is refused", () => {
  const lock = { packages: { "node_modules/../evil": { version: "1" }, "node_modules/ok": { version: "1" } } };
  const tool = (pkg, bin) => ({ package: pkg, bin, purpose: "p", source: "s" });
  const { problems } = readTools({ tools: [tool("../evil", "ok"), tool("ok", "../../bin/sh"), tool("ok", ".."), tool("@scope/ok", "ok")] },
    { packages: { ...lock.packages, "node_modules/@scope/ok": { version: "1" } } });
  assert.deepEqual(problems, [
    'tools[0] package "../evil" is not an npm package name',
    'tools[1] bin "../../bin/sh" is not a command name',
    'tools[2] bin ".." is not a command name',
  ]);
});

test("a package's command script must sit inside the package", () => {
  assert.equal(binScript({ bin: { demo: "bin/cli.js" } }, "demo"), "bin/cli.js");
  assert.equal(binScript({ bin: "./cli.js" }, "demo"), "./cli.js");
  assert.equal(binScript({ bin: { demo: "../../other/cli.js" } }, "demo"), null);
  assert.equal(binScript({ bin: { demo: "/usr/bin/env" } }, "demo"), null);
  assert.equal(binScript({ bin: { demo: "C:\\Windows\\cmd.exe" } }, "demo"), null);
  assert.equal(binScript({ bin: { demo: "bin\\..\\..\\x.js" } }, "demo"), null);
});

test("a tools folder another account can write is named, because it could swap the tools", () => {
  const me = 501;
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40755, uid: me }, uid: me }), null);
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40775, uid: me }, uid: me }), "others in its group can write to it");
  assert.equal(sharedRoot({ platform: "darwin", folder: { mode: 0o41777, uid: 0 }, uid: me }), "it belongs to another account and anyone can write to it");
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40777, uid: me }, uid: me }), "anyone can write to it");
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40755, uid: 0 }, uid: me }), "it belongs to another account");
  const mine = { path: "/home/someone", mode: 0o40755, uid: me };
  const top = { path: "/", mode: 0o40755, uid: 0 };
  const tmp = { path: "/tmp", mode: 0o41777, uid: 0 };
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40700, uid: me }, uid: me, parents: [mine, { path: "/home", mode: 0o40755, uid: 0 }, top] }), null);
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40700, uid: me }, uid: me, parents: [tmp, top] }), null);
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40700, uid: me }, uid: me, parents: [{ path: "/srv/team", mode: 0o40777, uid: 0 }, top] }),
    "/srv/team, a folder above it, can be renamed or replaced by another account");
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40700, uid: me }, uid: me, parents: [{ path: "/srv/team", mode: 0o40775, uid: me }, top] }),
    "/srv/team, a folder above it, can be renamed or replaced by another account");
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40700, uid: me }, uid: me, parents: [{ path: "/home/other", mode: 0o40755, uid: 502 }, top] }),
    "/home/other, a folder above it, can be renamed or replaced by another account");
  assert.equal(sharedRoot({ platform: "linux", folder: { mode: 0o40700, uid: me }, uid: me, parents: [{ path: "/srv/sticky", mode: 0o41777, uid: 502 }, top] }),
    "/srv/sticky, a folder above it, can be renamed or replaced by another account");
  assert.equal(sharedRoot({ platform: "win32", folder: { mode: 0o40666, uid: 0 }, uid: -1 }), null);
});

test("detect uses tools only when installed from the skill's current pins", () => {
  assert.equal(detectState({ skillLock: "v1", installedLock: "v1", binFolderExists: true }).usable, true);
  assert.match(detectState({ skillLock: "v1", installedLock: null, binFolderExists: false }).reason, /not installed/);
  assert.match(detectState({ skillLock: "v2", installedLock: "v1", binFolderExists: true }).reason, /older pins/);
  assert.match(detectState({ skillLock: "v1", installedLock: "v1", binFolderExists: false }).reason, /not installed/);
});

test("the folders above a tools folder run up to the top of the disk", () => {
  assert.deepEqual(parentFolders("/home/someone/.cache/tools"), ["/home/someone/.cache", "/home/someone", "/home", "/"]);
});
