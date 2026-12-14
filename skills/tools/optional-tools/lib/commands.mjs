// The installer's commands. Each one reads facts through `sys`, asks the pure
// modules what they mean, and reports through `say` (stderr) and `print` (stdout).
import path from "node:path";
import { readTools, binScript } from "./tools.mjs";
import { uncheckedPackages, PINNED_REGISTRY } from "./lockfile.mjs";
import { requiredNode, formatVersion } from "./versions.mjs";
import { platformLabel } from "./platform.mjs";
import { OLDER_PINS, olderPinNames, pinsLabel, misfits, misfitReason, notCarried } from "./pin-sets.mjs";
import { toolsRoot, staleStaging, stagingName, previousName, lastErrorLogName, sharedRoot, parentFolders } from "./paths.mjs";
import { detectState } from "./detect-state.mjs";
import { parseNpmFailure } from "./npm-failure.mjs";
import { classifyNetwork, isSecureRegistry, proxyFrom, registryEndpoint, sameRegistry, withoutSignIn } from "./network.mjs";
import { diagnoseNpm, nodeTooOld, nodeUnsupported, npmMissing, noBuild, cannotWrite, sharedFolder, toolBlocked, toolOutsidePackage } from "./diagnosis.mjs";
import { step, formatDiagnosis, describeTools, announce } from "./messages.mjs";
import { EXIT } from "./exit-codes.mjs";

export const PUBLIC_REGISTRY = "https://registry.npmjs.org/";
const DEFAULT_CONTROLS = ["example.com", "wikipedia.org"];
const NETWORK_CODES = /^(ENOTFOUND|EAI_AGAIN|ETIMEDOUT|ECONNREFUSED|ECONNRESET|ENETUNREACH|EHOSTUNREACH|EPIPE|ESOCKETTIMEDOUT|FETCH_ERROR|EXIT_HANDLER|ERR_SOCKET_TIMEOUT|UND_ERR_CONNECT_TIMEOUT)$/;

export function skillContext({ skillDir, sys, home, platformInfo }) {
  const skill = path.basename(skillDir);
  const root = toolsRoot({ platform: sys.platform, env: sys.env, home });
  const target = path.join(root, skill);
  const lockText = sys.readTextOrNull(path.join(skillDir, "package-lock.json"));
  const packageText = sys.readTextOrNull(path.join(skillDir, "package.json"));
  const olderPins = olderPinNames(parsedOrNull(packageText)).names.map((name) => {
    const dir = path.join(skillDir, OLDER_PINS, name);
    return { name, dir, packageText: sys.readTextOrNull(path.join(dir, "package.json")), lockText: sys.readTextOrNull(path.join(dir, "package-lock.json")) };
  });
  return { skill, skillDir, root, target, lockText, packageText, olderPins, bin: path.join(target, "node_modules", ".bin"), platformInfo };
}

function parsedOrNull(text) {
  try { return JSON.parse(text); } catch { return null; }
}

// Why another account could change the tools in c.root, or null.
function sharedTools(c, sys) {
  if (sys.platform === "win32") return null;
  const parents = parentFolders(c.root).map((dir) => ({ path: dir, ...sys.folderInfo(dir) }));
  return sharedRoot({ platform: sys.platform, folder: sys.folderInfo(c.root), uid: sys.uid(), parents });
}

function fail(d, c, say) {
  say(formatDiagnosis(d, { skill: c.skill }));
  return { exitCode: d.exitCode };
}

// The skill's pin sets, newest first, each with its lockfile and the tools it pins; or null.
function loadTools(c, say) {
  if (c.lockText === null || c.packageText === null) {
    const missing = [c.packageText === null && "package.json", c.lockText === null && "package-lock.json"].filter(Boolean);
    say(announce(`${c.skillDir} has no ${missing.join(" or ")}, so it has no tools to install. Check the path is a skill's folder.`));
    return null;
  }
  let packageJson;
  try {
    packageJson = JSON.parse(c.packageText);
  } catch (error) {
    say(announce(`${c.skill}'s package.json is not valid JSON (${error.message}). Restore it from the skills repo.`));
    return null;
  }
  const { problems } = olderPinNames(packageJson);
  if (problems.length) {
    say(announce(`${c.skill}'s package.json does not describe its older pins: ${problems.join("; ")}.`));
    return null;
  }
  const missing = c.olderPins.find((set) => set.packageText === null || set.lockText === null);
  if (missing) {
    say(announce(`${c.skill}'s package.json lists "${missing.name}" in "olderPins", but ${OLDER_PINS}/${missing.name} has no package.json and package-lock.json. Restore them from the skills repo.`));
    return null;
  }
  const sets = [];
  for (const set of [{ name: null, dir: c.skillDir, lockText: c.lockText }, ...c.olderPins]) {
    const loaded = loadSet(c, set, packageJson, say);
    if (!loaded) return null;
    sets.push(loaded);
  }
  return { sets, tools: sets[0].tools };
}

function loadSet(c, set, packageJson, say) {
  const file = set.name ? `${OLDER_PINS}/${set.name}/package-lock.json` : "package-lock.json";
  let lock;
  try {
    lock = JSON.parse(set.lockText);
  } catch (error) {
    say(announce(`${c.skill}'s ${file} is not valid JSON (${error.message}). Restore it from the skills repo.`));
    return null;
  }
  const unchecked = uncheckedPackages(lock);
  if (unchecked.length) {
    say(announce(`${c.skill}'s ${file} pins packages npm cannot check: ${unchecked.join("; ")}. ` +
      `Every package must come from ${PINNED_REGISTRY} with a sha512 checksum, so what is downloaded is what was reviewed. Restore the lockfile from the skills repo.`));
    return null;
  }
  const { tools, problems } = readTools(packageJson, lock);
  if (problems.length) {
    say(announce(`${c.skill}'s package.json does not describe the tools in ${file}: ${problems.join("; ")}.`));
    return null;
  }
  return { ...set, lock, tools };
}

export function detect(c, sys, say, print) {
  const state = detectState({
    skillLock: c.lockText,
    olderLocks: c.olderPins.map((set) => set.lockText).filter((text) => text !== null),
    installedLock: sys.readTextOrNull(path.join(c.target, "installed-lock.json")),
    binFolderExists: sys.exists(c.bin),
  });
  say(announce(state.reason));
  if (!state.usable) return { exitCode: 1 };
  const shared = sharedTools(c, sys);
  if (shared) {
    say(announce(`The tools in ${c.root} are not used: ${shared}, so another account could have replaced them. Set IANDCARROLL_SKILLS_TOOLS to a folder only you can write, and install again.`));
    return { exitCode: 1 };
  }
  print(c.bin);
  return { exitCode: EXIT.ok };
}

export function describe(c, sys, say, print) {
  const loaded = loadTools(c, say);
  if (!loaded) return { exitCode: EXIT.usage };
  const installed = sys.readTextOrNull(path.join(c.target, "installed-lock.json"));
  const current = [c.lockText, ...c.olderPins.map((set) => set.lockText)];
  if (installed !== null && !current.includes(installed)) print("These tools were installed before from older pins and need updating.");
  print(describeTools({ tools: loaded.tools, root: c.target }));
  return { exitCode: EXIT.ok };
}

// A folder in the tools folder is the installer's only if it holds the lockfile an install leaves.
const notOurs = (c, sys) => sys.exists(c.target) && !sys.exists(path.join(c.target, "installed-lock.json"));
const leftAlone = (c) => `${c.target} was not made by this installer, so it was left alone.`;

export async function remove(c, sys, say) {
  if (!c.skill || c.lockText === null) {
    say(announce(`${c.skillDir} has no package-lock.json, so it is not a skill with tools. Nothing was removed.`));
    return { exitCode: EXIT.usage };
  }
  const removed = [];
  const kept = notOurs(c, sys);
  if (kept) say(announce(leftAlone(c)));
  for (const name of [...(kept ? [] : [c.skill]), ...staleStaging(sys.list(c.root), (p) => sys.isAlive(p), c.skill), lastErrorLogName(c.skill)]) {
    const full = path.join(c.root, name);
    if (sys.exists(full)) { await sys.remove(full); removed.push(full); }
  }
  if (sys.exists(c.root) && sys.list(c.root).length === 0) { await sys.remove(c.root); removed.push(c.root); }
  if (removed.length) say(step.removed(removed));
  else if (!kept) say(announce(`Nothing to remove: ${c.skill}'s tools are not installed.`));
  return { exitCode: EXIT.ok };
}

// Well-known hosts to compare the registry with. "host" or "host:port"; port 443 if none.
export function controlHosts(env) {
  return (env.IANDCARROLL_SKILLS_PROBE_HOSTS || DEFAULT_CONTROLS.join(","))
    .split(",").map((entry) => entry.trim()).filter(Boolean)
    .map((entry) => {
      const match = /^(.*):(\d+)$/.exec(entry);
      return match ? { host: match[1], port: Number(match[2]) } : { host: entry, port: 443 };
    });
}

async function networkDiagnosis(failure, c, sys, npm, registryUrl, cwd, say) {
  const registry = registryEndpoint(registryUrl);
  const mirror = !sameRegistry(registryUrl, PUBLIC_REGISTRY);
  const network = NETWORK_CODES.test(failure.code ?? "");
  // Only a refusal or a network failure could mean npm is meant to use another registry.
  const refused = [401, 403].includes(failure.status) || /^E40[13]$/.test(failure.code ?? "");
  const npmRegistry = mirror || !(network || refused) ? null : sys.npmConfig(npm, "registry", cwd);
  const ctx = { registry, root: c.root, platform: sys.platform, network: null, proxy: null, mirror, npmRegistry };
  if (!network) return diagnoseNpm(failure, ctx);
  say(step.checkNetwork());
  const proxy = proxyFrom({ env: sys.env, npmConfig: { "https-proxy": sys.npmConfig(npm, "https-proxy", cwd), proxy: sys.npmConfig(npm, "proxy", cwd) } });
  const [registryProbe, proxyProbe, ...controlProbes] = await Promise.all([
    sys.probe(registry.host, registry.port),
    proxy ? sys.probe(proxy.host, proxy.port) : null,
    ...controlHosts(sys.env).map(({ host, port }) => sys.probe(host, port)),
  ]);
  return diagnoseNpm(failure, { ...ctx, proxy, network: classifyNetwork({ registry: registryProbe, controls: controlProbes, proxy: proxyProbe }) });
}

export async function install(c, sys, say, print, { pid = process.pid, nodeVersion = process.versions.node } = {}) {
  const loaded = loadTools(c, say);
  if (!loaded) return { exitCode: EXIT.usage };
  const registryUrl = sys.env.IANDCARROLL_SKILLS_REGISTRY || PUBLIC_REGISTRY;
  const bare = withoutSignIn(registryUrl);
  if (bare) {
    // Shown on screen and passed to npm on its command line, so a sign-in here would leak.
    say(announce(`IANDCARROLL_SKILLS_REGISTRY has a user name or password in it. Set it to the address alone, such as ${bare}, and sign in to the registry with npm instead.`));
    return { exitCode: EXIT.usage };
  }
  if (!isSecureRegistry(registryUrl)) {
    say(announce(`IANDCARROLL_SKILLS_REGISTRY is "${registryUrl}", which is not an https address. Set it to the mirror's https address, such as https://mirror.example.com/npm/, or unset it to use the public registry.`));
    return { exitCode: EXIT.usage };
  }

  // The newest pin set this Node and platform can use comes first; older ones follow, in case the registry lacks it.
  say(step.checkNode(formatVersion(requiredNode(loaded.sets[0].lock, c.platformInfo) ?? [0, 0, 0])));
  const why = misfits(loaded.sets, { nodeVersion, platformInfo: c.platformInfo });
  const sets = loaded.sets.filter((_, i) => why[i] === null);
  if (!sets.length) {
    const last = why.at(-1);
    const report = { node: () => nodeTooOld({ required: last.required, actual: nodeVersion }),
      nodeGap: () => nodeUnsupported({ unsupported: last.unsupported, actual: nodeVersion }),
      build: () => noBuild({ missing: last.missing, platformName: platformLabel(c.platformInfo) }) };
    return fail(report[last.kind](), c, say);
  }
  for (let i = 0; why[i] !== null; i++) {
    say(step.skipPins({ pins: pinsLabel(loaded.sets[i]), why: misfitReason(why[i], { nodeVersion, platformName: platformLabel(c.platformInfo) }) }));
  }
  const npm = sys.npm();
  if (!npm) return fail(npmMissing(), c, say);

  say(step.checkFolder(c.root));
  const staging = path.join(c.root, stagingName(c.skill, pid));
  // Once the swap into place starts, a stop waits for it, so the tools are never left half moved.
  let swapping = false;
  let stopped = null;
  const cleanUp = async () => {
    const removed = [];
    if (sys.exists(staging)) { await sys.remove(staging); removed.push(staging); }
    if (sys.exists(c.root) && sys.list(c.root).length === 0) { await sys.remove(c.root); removed.push(c.root); }
    if (removed.length) say(step.removed(removed));
  };
  const stage = (set) => {
    sys.mkdir(staging);
    sys.copy(path.join(set.dir, "package.json"), path.join(staging, "package.json"));
    sys.copy(path.join(set.dir, "package-lock.json"), path.join(staging, "package-lock.json"));
  };
  const offStop = sys.onStop((signal) => {
    // A second stop is for when npm or the cleanup hangs: end now, and let the next run sweep up.
    if (stopped) {
      say(step.stoppedAgain(signal));
      sys.stopChild("SIGKILL");
      sys.exitNow(EXIT.interrupted);
      return;
    }
    stopped = signal;
    if (swapping) return;
    say(step.stopped(signal));
    sys.stopChild();
  });
  try {
    sys.mkdir(c.root);
    const shared = sharedTools(c, sys);
    if (shared) { offStop(); return fail(sharedFolder({ path: c.root, reason: shared }), c, say); }
    if (notOurs(c, sys)) {
      offStop();
      say(announce(`${leftAlone(c)} Move it, or set IANDCARROLL_SKILLS_TOOLS to another folder.`));
      return { exitCode: EXIT.folder };
    }
    const stale = staleStaging(sys.list(c.root), (p) => p !== pid && sys.isAlive(p));
    if (stale.length) {
      say(step.cleanStale(stale));
      for (const name of stale) await sys.remove(path.join(c.root, name));
    }
    stage(sets[0]);
  } catch (error) {
    await sys.remove(staging).catch(() => {});
    offStop();
    return fail(cannotWrite({ path: error.path ?? c.root, code: error.code ?? String(error), platform: sys.platform }), c, say);
  }

  try {
    if (stopped) { await cleanUp(); return { exitCode: EXIT.interrupted }; }
    let set;
    for (let i = 0; i < sets.length; i++) {
      set = sets[i];
      if (i > 0) {
        try {
          await sys.remove(staging);
          stage(set);
        } catch (error) {
          await cleanUp();
          return fail(cannotWrite({ path: error.path ?? staging, code: error.code ?? String(error), platform: sys.platform }), c, say);
        }
      }
      say(step.download({ skill: c.skill, tools: set.tools, registryHost: registryEndpoint(registryUrl).host }));
      const logsDir = path.join(staging, ".npm-logs");
      const result = await sys.runNpm(npm, ["ci", "--ignore-scripts", "--no-audit", "--no-fund", "--engine-strict",
        `--registry=${registryUrl}`, `--logs-dir=${logsDir}`, "--loglevel=warn"], staging);
      if (stopped) { await cleanUp(); return { exitCode: EXIT.interrupted }; }
      if (result.status === 0) break;
      const log = sys.newestFile(logsDir);
      const kept = path.join(c.root, lastErrorLogName(c.skill));
      if (log) sys.copy(log, kept);
      const failure = { ...parseNpmFailure(result.errorCode ? `npm error code ${result.errorCode}\n${result.stderr}` : result.stderr, log ? sys.readText(log) : ""), logPath: log ? kept : null };
      if (i + 1 < sets.length && notCarried(failure)) {
        say(step.tryOlderPins({ pins: pinsLabel(set), code: failure.code ?? failure.status, next: pinsLabel(sets[i + 1]) }));
        continue;
      }
      const d = await networkDiagnosis(failure, c, sys, npm, registryUrl, staging, say);
      await cleanUp();
      return stopped ? { exitCode: EXIT.interrupted } : fail(d, c, say);
    }

    say(step.checkTools());
    for (const tool of set.tools) {
      const packageDir = path.join(staging, "node_modules", ...tool.package.split("/"));
      const relative = binScript(JSON.parse(sys.readText(path.join(packageDir, "package.json"))), tool.bin);
      if (relative === null) {
        await cleanUp();
        return fail(toolOutsidePackage({ tool }), c, say);
      }
      const script = path.join(packageDir, relative);
      const run = sys.runTool(path.join(staging, "node_modules", ".bin", tool.bin), script, staging);
      if (run.status !== 0 || run.signal || run.errorCode) {
        const file = path.join(c.target, "node_modules", ".bin", tool.bin);
        await cleanUp();
        // Ctrl+C reaches the tool too, and is handled only once the blocking check returns.
        if (stopped || run.signal === "SIGINT") return { exitCode: EXIT.interrupted };
        return fail(toolBlocked({ tool, file, result: run, platform: sys.platform }), c, say);
      }
    }
    if (stopped) { await cleanUp(); return { exitCode: EXIT.interrupted }; }

    swapping = true;
    await sys.remove(path.join(staging, ".npm-logs"));
    sys.copy(path.join(set.dir, "package-lock.json"), path.join(staging, "installed-lock.json"));
    // The old tools step aside rather than being deleted, so a failed move can put them back.
    const previous = path.join(c.root, previousName(c.skill, pid));
    const hadTools = sys.exists(c.target);
    try {
      if (hadTools) await sys.rename(c.target, previous);
      await sys.rename(staging, c.target);
    } catch (error) {
      if (hadTools && !sys.exists(c.target)) await sys.rename(previous, c.target).catch(() => {});
      await cleanUp();
      return fail(cannotWrite({ path: c.target, code: error.code ?? String(error), platform: sys.platform }), c, say);
    }
    // The new tools are in place, so a leftover here is untidy, not a failure.
    for (const leftover of [...(hadTools ? [previous] : []), path.join(c.root, lastErrorLogName(c.skill))]) {
      await sys.remove(leftover).catch((error) => say(step.leftover({ path: leftover, code: error.code ?? String(error) })));
    }
    if (stopped) {
      say(step.stoppedAfterSwap({ signal: stopped, skill: c.skill, bin: c.bin }));
      return { exitCode: EXIT.interrupted };
    }
    say(step.done({ skill: c.skill, bin: c.bin, pins: set.name ? pinsLabel(set) : null }));
    print(c.bin);
    return { exitCode: EXIT.ok };
  } catch (error) {
    await cleanUp();
    throw error;
  } finally {
    offStop();
  }
}

export function skillsWithTools(repoSkills, sys) {
  const found = [];
  for (const bucket of sys.list(repoSkills).sort()) {
    for (const skill of sys.list(path.join(repoSkills, bucket)).sort()) {
      const dir = path.join(repoSkills, bucket, skill);
      if (sys.exists(path.join(dir, "package-lock.json"))) found.push(dir);
    }
  }
  return found;
}
