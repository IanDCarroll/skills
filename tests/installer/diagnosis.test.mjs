import { test } from "node:test";
import assert from "node:assert/strict";
import { classifyNetwork, proxyFrom, registryEndpoint, VERDICTS } from "../../skills/tools/optional-tools/lib/network.mjs";
import { ADMIN, YOU, diagnoseNpm, nodeTooOld, npmMissing, noBuild, toolBlocked, cannotWrite } from "../../skills/tools/optional-tools/lib/diagnosis.mjs";
import { EXIT } from "../../skills/tools/optional-tools/lib/exit-codes.mjs";
import { formatDiagnosis, describeTools, step } from "../../skills/tools/optional-tools/lib/messages.mjs";

const up = (host) => ({ host, dns: true, tcp: true });
const noName = (host) => ({ host, dns: false, tcp: false });
const noConnect = (host) => ({ host, dns: true, tcp: false });
const REG = "registry.npmjs.org";
const controls = (make) => [make("example.com"), make("wikipedia.org")];

test("no name resolves anywhere: the computer is offline", () => {
  assert.equal(classifyNetwork({ registry: noName(REG), controls: controls(noName) }).verdict, VERDICTS.offline);
});

test("other names resolve but the registry's does not: DNS filtering", () => {
  assert.equal(classifyNetwork({ registry: noName(REG), controls: controls(up) }).verdict, VERDICTS.dnsBlocked);
});

test("other sites connect but the registry does not: a firewall blocks it", () => {
  assert.equal(classifyNetwork({ registry: noConnect(REG), controls: controls(up) }).verdict, VERDICTS.registryBlocked);
});

test("names resolve but nothing connects directly: the network wants a proxy", () => {
  assert.equal(classifyNetwork({ registry: noConnect(REG), controls: controls(noConnect) }).verdict, VERDICTS.proxyRequired);
});

test("a proxy is set but cannot be reached", () => {
  const result = classifyNetwork({ registry: noName(REG), controls: controls(noName), proxy: noConnect("proxy.corp") });
  assert.equal(result.verdict, VERDICTS.proxyUnreachable);
});

test("a proxy is set and reachable, so it is what refuses", () => {
  assert.equal(classifyNetwork({ registry: up(REG), controls: controls(up), proxy: up("proxy.corp") }).verdict, VERDICTS.proxyRefuses);
});

test("the registry connects: the network is not what failed", () => {
  const result = classifyNetwork({ registry: up(REG), controls: controls(up) });
  assert.equal(result.verdict, VERDICTS.reachable);
  assert.deepEqual(result.evidence, [`${REG}: name found, connected`, "example.com: name found, connected", "wikipedia.org: name found, connected"]);
});

test("the proxy comes from npm's config before the environment, without its password", () => {
  assert.deepEqual(proxyFrom({ env: { HTTPS_PROXY: "http://env:1" }, npmConfig: { "https-proxy": "http://user:secret@npm.corp:3128" } }),
    { host: "npm.corp", port: 3128, shown: "http://npm.corp:3128" });
  assert.equal(proxyFrom({ env: {}, npmConfig: { proxy: "null" } }), null);
  assert.equal(proxyFrom({ env: { https_proxy: "proxy.corp:8080" }, npmConfig: {} }).host, "proxy.corp");
});

test("a registry address gives the host and port to name", () => {
  assert.deepEqual(registryEndpoint("https://registry.npmjs.org"), { host: REG, port: 443 });
  assert.deepEqual(registryEndpoint("http://mirror.local:4873/"), { host: "mirror.local", port: 4873 });
});

const ctx = (network, extra = {}) => ({ registry: { host: REG, port: 443 }, root: "/home/a/.cache/iandcarroll-skills/tools", platform: "linux", network, proxy: null, ...extra });
const verdict = (v) => ({ verdict: v, evidence: ["e"] });
const fetchFailed = (code) => ({ code, status: null, url: "https://registry.npmjs.org/x.tgz", logPath: "/l.log", tail: [] });

test("offline points the person at their own connection, not the admins", () => {
  const d = diagnoseNpm(fetchFailed("ENOTFOUND"), ctx(verdict(VERDICTS.offline)));
  assert.equal(d.who, YOU);
  assert.equal(d.exitCode, EXIT.offline);
  assert.match(d.steps.join(" "), /Wi-Fi/);
  assert.match(d.steps.join(" "), /VPN/);
});

test("each kind of network block points at the admins and names the host and port to allow", () => {
  for (const v of [VERDICTS.dnsBlocked, VERDICTS.registryBlocked]) {
    const d = diagnoseNpm(fetchFailed("ECONNREFUSED"), ctx(verdict(v)));
    assert.equal(d.who, ADMIN, v);
    assert.equal(d.exitCode, EXIT.blocked, v);
    assert.match(d.steps.join(" "), /registry\.npmjs\.org on port 443/, v);
    assert.match(d.steps.join(" "), /IANDCARROLL_SKILLS_REGISTRY/, v);
  }
});

const PRIVATE = "https://artifacts.example.com/npm/repo/";
const blockedCases = [
  ["DNS filtering", fetchFailed("ENOTFOUND"), verdict(VERDICTS.dnsBlocked)],
  ["a firewall", fetchFailed("ECONNREFUSED"), verdict(VERDICTS.registryBlocked)],
  ["a proxy that refuses", fetchFailed("ECONNRESET"), verdict(VERDICTS.proxyRefuses)],
  ["an unchecked network", fetchFailed("ECONNRESET"), null],
  ["a 403", { code: "E403", status: 403, url: "https://registry.npmjs.org/x.tgz", logPath: "/l.log", tail: [] }, null],
  ["a 401", { code: "E401", status: 401, url: "https://registry.npmjs.org/x.tgz", logPath: "/l.log", tail: [] }, null],
];

test("a blocked public registry first suggests the private registry npm is already set to use", () => {
  for (const [name, failure, network] of blockedCases) {
    const d = diagnoseNpm(failure, ctx(network, { proxy: { shown: "proxy.example:8080" }, npmRegistry: PRIVATE }));
    assert.equal(d.steps[0], `npm on this computer is set to use the registry ${PRIVATE}, which may be the one you are meant to use. Set IANDCARROLL_SKILLS_REGISTRY to that address and retry.`, name);
  }
});

test("a blocked public registry with no private one set asks whether there is one to use", () => {
  for (const [name, failure, network] of blockedCases) {
    const d = diagnoseNpm(failure, ctx(network, { proxy: { shown: "proxy.example:8080" } }));
    assert.match(d.steps.join(" "), /[Aa]sk whoever manages this computer \(often an IT help desk or security team\) whether you are meant to use a private npm registry, such as a company mirror\. If so, set IANDCARROLL_SKILLS_REGISTRY to its https address and retry\./, name);
  }
});

test("the private-registry hint is left out once a mirror is chosen, when offline, or for an unusable address", () => {
  const blocked = verdict(VERDICTS.registryBlocked);
  const steps = (extra, network = blocked) => diagnoseNpm(fetchFailed("ECONNREFUSED"), ctx(network, extra)).steps.join(" ");
  assert.doesNotMatch(steps({ npmRegistry: PRIVATE, mirror: true }), /npm on this computer is set to use/);
  assert.doesNotMatch(steps({ npmRegistry: PRIVATE }, verdict(VERDICTS.offline)), /npm on this computer is set to use/);
  assert.doesNotMatch(steps({ npmRegistry: "http://artifacts.example.com/npm/" }), /npm on this computer is set to use/);
});

test("a network that wants a proxy asks the admins for its address", () => {
  const d = diagnoseNpm(fetchFailed("ETIMEDOUT"), ctx(verdict(VERDICTS.proxyRequired)));
  assert.equal(d.who, ADMIN);
  assert.match(d.steps.join(" "), /HTTPS_PROXY/);
});

test("an unreachable proxy names it and suggests the VPN", () => {
  const d = diagnoseNpm(fetchFailed("FETCH_ERROR"), ctx(verdict(VERDICTS.proxyUnreachable), { proxy: { shown: "http://proxy.corp:8080" } }));
  assert.match(d.cause, /http:\/\/proxy\.corp:8080/);
  assert.match(d.steps[0], /VPN/);
});

test("a reachable registry is not blamed on the network", () => {
  const d = diagnoseNpm(fetchFailed("ECONNRESET"), ctx(verdict(VERDICTS.reachable)));
  assert.equal(d.who, YOU);
  assert.equal(d.exitCode, EXIT.failed);
});

test("an untrusted certificate asks for the root certificate and warns off strict-ssl", () => {
  const d = diagnoseNpm(fetchFailed("SELF_SIGNED_CERT_IN_CHAIN"), ctx(null));
  assert.equal(d.who, ADMIN);
  assert.match(d.steps.join(" "), /NODE_EXTRA_CA_CERTS/);
  assert.match(d.steps.join(" "), /Do not turn off npm's strict-ssl/);
});

test("a 403 names the refused address and asks the admins to allow it", () => {
  const d = diagnoseNpm({ code: "E403", status: 403, url: "https://registry.npmjs.org/jscpd/-/jscpd-5.4.3.tgz", logPath: "/l.log", tail: [] }, ctx(null));
  assert.match(d.fact, /jscpd-5\.4\.3\.tgz was 403 Forbidden/);
  assert.equal(d.who, ADMIN);
  assert.equal(d.exitCode, EXIT.blocked);
});

test("a 401 asks you to sign in to the registry, not the admins to change a policy", () => {
  for (const failure of [{ code: "E401", status: 401 }, { code: "E401", status: null }]) {
    const d = diagnoseNpm({ ...failure, url: "https://artifacts.example.com/npm/repo/jscpd/-/jscpd-5.4.3.tgz", logPath: "/l.log", tail: [] }, ctx(null, { mirror: true }));
    assert.equal(d.title, "The registry wants a sign-in");
    assert.match(d.fact, /jscpd-5\.4\.3\.tgz was 401 Unauthorized/);
    assert.match(d.cause, /wants you to sign in, or your sign-in has expired/);
    assert.match(d.steps.join(" "), /Sign in to it with npm again, as its owners describe, then retry\./);
    assert.doesNotMatch(d.cause, /security policy/);
    assert.equal(d.who, YOU);
    assert.equal(d.exitCode, EXIT.blocked);
  }
});

test("a proxy sign-in, a checksum mismatch and a full disk each say so", () => {
  assert.equal(diagnoseNpm({ ...fetchFailed("E407"), status: 407 }, ctx(null)).title, "The proxy wants a sign-in");
  assert.match(diagnoseNpm(fetchFailed("EINTEGRITY"), ctx(null)).steps.join(" "), /Do not remove the checksums/);
  assert.equal(diagnoseNpm(fetchFailed("ENOSPC"), ctx(null)).exitCode, EXIT.folder);
});

test("a folder that cannot be written suggests one the person owns", () => {
  const d = diagnoseNpm({ ...fetchFailed("EACCES"), path: "/opt/tools" }, ctx(null));
  assert.match(d.fact, /\/opt\/tools/);
  assert.match(d.steps[0], /IANDCARROLL_SKILLS_TOOLS/);
  assert.match(cannotWrite({ path: "C:\\t", code: "EPERM", platform: "win32" }).cause, /antivirus/);
});

test("a long Windows path suggests a short tools folder", () => {
  const d = diagnoseNpm({ ...fetchFailed("ENAMETOOLONG"), path: "C:\\x" }, ctx(null, { platform: "win32" }));
  assert.match(d.steps[0], /C:\\tools\\skills/);
});

test("an old Node names both versions", () => {
  const d = nodeTooOld({ required: [20, 0, 0], actual: "18.20.4" });
  assert.equal(d.fact, "This computer has Node 18.20.4, and the tools need 20.0.0 or newer.");
  assert.equal(d.exitCode, EXIT.prerequisite);
  assert.match(diagnoseNpm({ ...fetchFailed("EBADENGINE"), nodeRequired: ">= 20.0.0", nodeActual: "v18.20.4" }, ctx(null)).fact, /v18\.20\.4.*>= 20\.0\.0/);
});

test("npm's own range in an engine error becomes the Node version to install", () => {
  const d = diagnoseNpm({ ...fetchFailed("EBADENGINE"), nodeRequired: ">=20", nodeActual: "v18.20.4" }, ctx(null));
  assert.equal(d.steps[0], "Install Node 20 or newer from https://nodejs.org or your usual package manager, then retry.");
});

test("missing npm says where it was looked for", () => {
  assert.equal(npmMissing().fact,
    "Node is installed, but npm was not found. The installer looks for npm's npm-cli.js in the folder this Node came with, then in each full-path folder on PATH; it skips relative ones such as ./node_modules/.bin.");
});

test("an error npm gives no reason for shows its last lines and the log", () => {
  const d = diagnoseNpm({ code: "EWEIRD", status: null, url: null, logPath: "/l.log", tail: ["npm error boom"] }, ctx(null));
  assert.match(d.fact, /npm error boom/);
  assert.equal(d.logPath, "/l.log");
});

const tool = { bin: "ast-grep", package: "@ast-grep/cli", version: "0.51.3", source: "https://github.com/ast-grep/ast-grep" };

test("a tool killed on start is blamed on security software, with the file to allow", () => {
  const d = toolBlocked({ tool, file: "/t/ast-grep", result: { signal: "SIGKILL", status: null }, platform: "darwin" });
  assert.equal(d.who, ADMIN);
  assert.equal(d.exitCode, EXIT.toolBlocked);
  assert.match(d.steps[0], /\/t\/ast-grep/);
});

test("a Windows policy block is recognized by its message", () => {
  const d = toolBlocked({ tool, file: "C:\\t\\ast-grep.cmd", result: { status: 1, stderr: "This program is blocked by group policy." }, platform: "win32" });
  assert.match(d.cause, /AppLocker or App Control/);
});

test("a tool that fails for another reason is not blamed on security software", () => {
  const d = toolBlocked({ tool, file: "/t/ast-grep", result: { status: 1, stderr: "panic" }, platform: "linux" });
  assert.equal(d.who, YOU);
  assert.match(d.fact, /panic/);
});

test("no build for this computer lists the builds that exist", () => {
  const d = noBuild({ missing: [{ name: "@ast-grep/cli", version: "0.51.3", builds: ["linux x64 (glibc)"] }], platformName: "freebsd x64" });
  assert.match(d.fact, /freebsd x64.*linux x64 \(glibc\)/);
});

test("a failure prints what happened, why, what next, who can help, and the log", () => {
  const text = formatDiagnosis(diagnoseNpm(fetchFailed("ENOTFOUND"), ctx(verdict(VERDICTS.dnsBlocked))), { skill: "find-reuse" });
  assert.match(text, /^optional-tools: Could not install find-reuse's tools: The network does not look up the registry\./);
  for (const part of ["What happened:", "Likely cause:", "Network checks:", "Next:", "  1. ", "Who can help: whoever manages this computer", "npm's full log (kept until the next install succeeds or the tools are removed): /l.log"]) {
    assert.ok(text.includes(part), part);
  }
});

test("announcements say what is happening and why", () => {
  assert.match(step.download({ skill: "find-reuse", tools: [tool], registryHost: REG }), /@ast-grep\/cli 0\.51\.3.*Install scripts are off/);
  assert.match(step.checkFolder("/r"), /never into your repo/);
  assert.match(step.checkTools(), /security software/);
});

test("the install question lists each tool, what it is for, and its source", () => {
  assert.equal(describeTools({ tools: [{ ...tool, purpose: "finds repeated code shapes" }], root: "/r/find-reuse" }),
    "This skill can use these tools to speed up the work. May I install them into /r/find-reuse?\n" +
    "- @ast-grep/cli finds repeated code shapes: https://github.com/ast-grep/ast-grep");
});

test("output quoted from npm or a tool cannot send control codes to the terminal", () => {
  const hostile = "1.0.0\x1b]52;c;ZWNobyBoaQ==\x07\x1b[2J\rfake line\u009b31m";
  const text = formatDiagnosis(toolBlocked({ tool: { bin: "demo", package: "demo", version: "1.0.0" }, file: "/t/demo",
    result: { status: 2, signal: null, errorCode: null, stdout: hostile, stderr: "" }, platform: "linux" }), { skill: "demo-skill" });
  assert.doesNotMatch(text, /[\x00-\x08\x0b-\x1f\x7f-\x9f]/);
  assert.match(text, /1\.0\.0\\x1b\]52;c;ZWNobyBoaQ==\\x07\\x1b\[2J\\x0dfake line\\x9b31m/);
});
