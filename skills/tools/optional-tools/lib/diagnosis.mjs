// Turns each way an install can fail into what happened, the likely cause,
// what to try next, and who can help. Every function here takes facts and
// returns a diagnosis; none of them reads the computer.
import { EXIT } from "./exit-codes.mjs";
import { VERDICTS, isSecureRegistry, sameRegistry } from "./network.mjs";
import { PINNED_REGISTRY } from "./lockfile.mjs";
import { formatVersion, lowerBound } from "./versions.mjs";

export const ADMIN = "whoever manages this computer (often an IT help desk or security team)";
export const YOU = "you";

const TLS_CODES = new Set([
  "SELF_SIGNED_CERT_IN_CHAIN", "DEPTH_ZERO_SELF_SIGNED_CERT", "UNABLE_TO_GET_ISSUER_CERT_LOCALLY",
  "UNABLE_TO_GET_ISSUER_CERT", "UNABLE_TO_VERIFY_LEAF_SIGNATURE", "CERT_UNTRUSTED", "ERR_TLS_CERT_ALTNAME_INVALID",
]);
const CLOCK_CODES = new Set(["CERT_HAS_EXPIRED", "CERT_NOT_YET_VALID"]);
const NETWORK_CODES = new Set([
  "ENOTFOUND", "EAI_AGAIN", "ETIMEDOUT", "ECONNREFUSED", "ECONNRESET", "ENETUNREACH", "EHOSTUNREACH",
  "EPIPE", "ESOCKETTIMEDOUT", "FETCH_ERROR", "EXIT_HANDLER", "ERR_SOCKET_TIMEOUT", "UND_ERR_CONNECT_TIMEOUT",
]);

const where = (ctx) => `${ctx.registry.host} on port ${ctx.registry.port}`;
const askPrivate = `Ask ${ADMIN} whether you are meant to use a private npm registry, such as a company mirror. ` +
  "If so, set IANDCARROLL_SKILLS_REGISTRY to its https address and retry.";
const askForAccess = (ctx) => ctx.mirror
  ? `Ask ${ADMIN} to allow downloads from ${where(ctx)}, then retry.`
  : `${askPrivate} If not, ask them to allow downloads from ${where(ctx)}.`;

// A computer that blocks the public registry often has npm set to the
// registry it is meant to use instead, as a private registry's login does.
function npmRegistryStep(ctx) {
  const registry = ctx.npmRegistry;
  if (ctx.mirror || !registry || sameRegistry(registry, PINNED_REGISTRY) || !isSecureRegistry(registry)) return null;
  return `npm on this computer is set to use the registry ${registry}, which may be the one you are meant to use. ` +
    "Set IANDCARROLL_SKILLS_REGISTRY to that address and retry.";
}
const blockedSteps = (ctx, ...steps) => [npmRegistryStep(ctx), ...steps].filter(Boolean);
const retry = "Retry the install.";

function network(failure, ctx) {
  const code = failure.code;
  const seen = `npm could not download the tools from ${where(ctx)} (${code}${failure.url ? `, at ${failure.url}` : ""}).`;
  const base = { fact: seen, evidence: ctx.network?.evidence ?? [] };
  switch (ctx.network?.verdict) {
    case VERDICTS.offline:
      return { ...base, title: "This computer is offline", exitCode: EXIT.offline, who: YOU,
        cause: "No host name could be looked up, including well-known sites, so there is no working network connection.",
        steps: ["Check Wi-Fi or the network cable.", "If you use a VPN, check that it is connected.", "On a guest or hotel network, open a browser and sign in to it.", retry] };
    case VERDICTS.dnsBlocked:
      return { ...base, title: "The network does not look up the registry", exitCode: EXIT.blocked, who: ADMIN,
        cause: `Other sites' names were found, but ${ctx.registry.host} was not, so the network's name service (DNS) is filtering it.`,
        steps: blockedSteps(ctx, askForAccess(ctx)) };
    case VERDICTS.registryBlocked:
      return { ...base, title: "The network blocks the registry", exitCode: EXIT.blocked, who: ADMIN,
        cause: `Other sites could be reached, but ${where(ctx)} could not, so a firewall is blocking it.`,
        steps: blockedSteps(ctx, askForAccess(ctx)) };
    case VERDICTS.proxyRequired:
      return { ...base, title: "The network needs a proxy", exitCode: EXIT.blocked, who: ADMIN,
        cause: "Names were found, but no site could be reached directly, which is what a network does when it only lets traffic out through a proxy.",
        steps: [`Ask ${ADMIN} for the proxy's address.`, "Set HTTPS_PROXY to it (for example http://proxy.example:8080), then retry.",
          "If you are on a guest or hotel network instead, open a browser and sign in to it."] };
    case VERDICTS.proxyUnreachable:
      return { ...base, title: "The proxy cannot be reached", exitCode: EXIT.blocked, who: ADMIN,
        cause: `npm is set to use the proxy ${ctx.proxy.shown}, and it could not be reached.`,
        steps: ["If the proxy is only reachable on a VPN or the office network, connect to it and retry.",
          `Otherwise ask ${ADMIN} whether the proxy address is still right. npm reads it from HTTPS_PROXY or HTTP_PROXY, or from \`npm config get proxy\`.`] };
    case VERDICTS.proxyRefuses:
      return { ...base, title: "The proxy did not pass the download through", exitCode: EXIT.blocked, who: ADMIN,
        cause: `The proxy ${ctx.proxy.shown} could be reached, but downloads through it failed, so it is blocking the registry or wants a sign-in.`,
        steps: blockedSteps(ctx, askForAccess(ctx), "If the proxy needs a sign-in, ask how npm should provide it. Never put a password in a repo.") };
    case VERDICTS.reachable:
      return { ...base, title: "The registry is reachable, but the download failed", exitCode: EXIT.failed, who: YOU,
        cause: `${where(ctx)} answered a direct connection, so the network is not blocking it. The registry may have failed for a moment.`,
        steps: [retry, `If it keeps failing, read npm's log, and if the log points at the network, show it to ${ADMIN}.`] };
    default:
      return { ...base, title: "The download failed", exitCode: EXIT.failed, who: YOU,
        cause: "npm reported a network error, and the network could not be checked.",
        steps: blockedSteps(ctx, "Check the connection, and any VPN, then retry.", `If it keeps failing, ${askForAccess(ctx).replace(/^Ask/, "ask")}`) };
  }
}

export function diagnoseNpm(failure, ctx) {
  const code = failure.code ?? "";
  const withLog = (d) => ({ ...d, logPath: failure.logPath, evidence: d.evidence ?? [] });

  if (TLS_CODES.has(code)) {
    return withLog({ title: "This computer does not trust the network's certificate", exitCode: EXIT.blocked, who: ADMIN,
      fact: `npm refused the secure connection to ${where(ctx)} (${code}).`,
      cause: "Something on the network, usually a security proxy that inspects HTTPS, presented its own certificate, and Node does not trust it.",
      steps: [`Ask ${ADMIN} for the network's root certificate as a .pem file.`,
        "Set NODE_EXTRA_CA_CERTS to that file's path, then retry.",
        "Do not turn off npm's strict-ssl: that accepts any certificate, including an attacker's."] });
  }
  if (CLOCK_CODES.has(code)) {
    return withLog({ title: "A certificate was not valid at this computer's time", exitCode: EXIT.failed, who: YOU,
      fact: `npm refused the secure connection to ${where(ctx)} (${code}).`,
      cause: "Either this computer's clock is wrong, or something on the network presented an out-of-date certificate.",
      steps: ["Check the date and time on this computer, then retry.", `If the clock is right, show this to ${ADMIN}.`] });
  }
  if (code === "E407" || failure.status === 407) {
    return withLog({ title: "The proxy wants a sign-in", exitCode: EXIT.blocked, who: ADMIN,
      fact: "The proxy answered 407 Proxy Authentication Required.",
      cause: "The network's proxy only passes traffic for signed-in users, and npm did not sign in.",
      steps: [`Ask ${ADMIN} how npm should sign in to the proxy, or to allow ${where(ctx)} without it.`, "Never put a password in a repo."] });
  }
  if (code === "E401" || failure.status === 401) {
    return withLog({ title: "The registry wants a sign-in", exitCode: EXIT.blocked, who: ctx.mirror ? YOU : ADMIN,
      fact: `The answer to ${failure.url ?? "a download"} was 401 Unauthorized.`,
      cause: `The registry at ${ctx.registry.host} wants you to sign in, or your sign-in has expired.`,
      steps: blockedSteps(ctx, ...(ctx.mirror ? [] : [askPrivate]),
        "Sign in to it with npm again, as its owners describe, then retry.", `If you have no sign-in for it, ask ${ADMIN} for one.`) });
  }
  if (code === "E403" || failure.status === 403) {
    return withLog({ title: "A server refused the download", exitCode: EXIT.blocked, who: ADMIN,
      fact: `The answer to ${failure.url ?? "a download"} was 403 Forbidden.`,
      cause: "A security policy on the registry, a proxy or a mirror does not allow this package, or this registry.",
      steps: blockedSteps(ctx, ...(ctx.mirror ? [] : [askPrivate]),
        `${ctx.mirror ? "Show" : "If not, show"} ${ADMIN} this address and the package versions the skill pins, and ask them to allow them.`) });
  }
  if (code === "E404" || failure.status === 404) {
    return withLog({ title: "A pinned package was not found", exitCode: EXIT.failed, who: ctx.mirror ? ADMIN : YOU,
      fact: `${failure.url ?? "A download"} answered 404 Not Found.`,
      cause: ctx.mirror ? "The mirror set in IANDCARROLL_SKILLS_REGISTRY does not have this version." : "The registry no longer has this version.",
      steps: ctx.mirror ? [`Ask ${ADMIN} to add it to the mirror, or unset IANDCARROLL_SKILLS_REGISTRY to use the public registry.`]
        : ["Report it on the skills repo, so the pins can be updated."] });
  }
  if (code === "EINTEGRITY") {
    return withLog({ title: "A download did not match its pinned checksum", exitCode: EXIT.blocked, who: ADMIN,
      fact: "npm downloaded a package whose contents differ from the checksum in the skill's package-lock.json, and refused it.",
      cause: "Something between this computer and the registry changed the file, often a proxy or mirror, or the download was cut short.",
      steps: [retry, `If it fails again, show this to ${ADMIN}. Do not remove the checksums: they are what caught it.`] });
  }
  if (code === "EBADENGINE") {
    return withLog(nodeTooOld({ required: failure.nodeRequired, actual: failure.nodeActual }));
  }
  if (code === "EACCES" || code === "EPERM" || code === "EROFS") {
    return withLog(cannotWrite({ path: failure.path ?? ctx.root, code, platform: ctx.platform }));
  }
  if (code === "ENOSPC" || code === "EDQUOT") {
    return withLog({ title: "The disk is full", exitCode: EXIT.folder, who: YOU,
      fact: `npm could not write ${failure.path ?? "the tools"} (${code}).`,
      cause: "There is no space left on the disk, or your quota on it is used up.",
      steps: ["Free some space, or set IANDCARROLL_SKILLS_TOOLS to a folder on a disk with room, then retry."] });
  }
  if (code === "ENAMETOOLONG" || (ctx.platform === "win32" && /ENOENT/.test(code) && (failure.path ?? "").length > 200)) {
    return withLog({ title: "A file path is too long", exitCode: EXIT.folder, who: YOU,
      fact: `npm could not create ${failure.path ?? "a file"} (${code}).`,
      cause: "Windows limits paths to 260 characters unless long paths are turned on.",
      steps: ["Set IANDCARROLL_SKILLS_TOOLS to a short folder, such as C:\\tools\\skills, and retry.",
        `Or ask ${ADMIN} to turn on long paths.`] });
  }
  if (NETWORK_CODES.has(code)) return withLog(network(failure, ctx));
  return withLog({ title: "npm failed", exitCode: EXIT.failed, who: YOU,
    fact: `npm exited with an error${code ? ` (${code})` : ""}. Its last lines were:\n${failure.tail.map((l) => `    ${l}`).join("\n")}`,
    cause: "npm did not say why in a way this installer recognizes.",
    steps: ["Read npm's log for the first error.", retry, "If it keeps failing, report it on the skills repo with the log's error lines."] });
}

export function nodeTooOld({ required, actual }) {
  const need = Array.isArray(required) ? formatVersion(required) : String(required ?? "a newer version");
  return { title: "Node is too old for these tools", exitCode: EXIT.prerequisite, who: YOU,
    fact: `This computer has Node ${actual}, and the tools need ${need}${Array.isArray(required) ? " or newer" : ""}.`,
    cause: "One of the pinned tools does not run on this Node version.",
    steps: [`Install Node ${(Array.isArray(required) ? required : lowerBound(String(required ?? "")))?.[0] ?? need} or newer from https://nodejs.org or your usual package manager, then retry.`,
      `If you cannot install software on this computer, ask ${ADMIN}.`],
    evidence: [] };
}

// Node is new enough, but falls in a gap a package's range leaves, such as 23 in ^22||>=24.
export function nodeUnsupported({ unsupported, actual }) {
  return { title: "These tools do not support this Node version", exitCode: EXIT.prerequisite, who: YOU,
    fact: `This computer has Node ${actual}, and ${unsupported.map((u) => `${u.package} supports Node ${u.range}`).join(", ")}.`,
    cause: "Some tools support only certain Node release lines, often the long-term ones.",
    steps: ["Install a Node version in that range, such as the current long-term release from https://nodejs.org or your usual package manager, then retry.",
      `If you cannot install software on this computer, ask ${ADMIN}.`],
    evidence: [] };
}

export function npmMissing() {
  return { title: "npm was not found", exitCode: EXIT.prerequisite, who: YOU,
    fact: "Node is installed, but npm was not found. The installer looks for npm's npm-cli.js in the folder this Node came with, then in each full-path folder on PATH; it skips relative ones such as ./node_modules/.bin.",
    cause: "npm comes with Node from https://nodejs.org, but some package managers install it separately.",
    steps: ["Install npm, or reinstall Node from https://nodejs.org, then retry.", `If you cannot install software on this computer, ask ${ADMIN}.`],
    evidence: [] };
}

export function noBuild({ missing, platformName }) {
  const lines = missing.map((m) => `${m.name} ${m.version} has builds for: ${m.builds.join(", ")}.`);
  return { title: "A tool has no build for this computer", exitCode: EXIT.prerequisite, who: YOU,
    fact: `This computer is ${platformName}. ${lines.join(" ")}`,
    cause: "The tool ships its program per operating system and processor, and none fits this one.",
    steps: ["Carry on without the tools; the skill's manual procedure still works."],
    evidence: [] };
}

export function cannotWrite({ path, code, platform }) {
  return { title: "The tools folder cannot be written", exitCode: EXIT.folder, who: YOU,
    fact: `Writing ${path} failed (${code}).`,
    cause: platform === "win32" && code === "EPERM"
      ? "The folder belongs to someone else, or antivirus software is holding a file in it open."
      : "The folder belongs to someone else, is read-only, or security software protects it.",
    steps: ["Set IANDCARROLL_SKILLS_TOOLS to a folder you own, such as one in your home folder, and retry.",
      ...(platform === "win32" ? ["If antivirus may be scanning the folder, wait a minute and retry."] : []),
      `If writing to your own home folder is refused too, ask ${ADMIN}.`],
    evidence: [] };
}

export function sharedFolder({ path, reason }) {
  return { title: "The tools folder is shared with other accounts", exitCode: EXIT.folder, who: YOU,
    fact: `${path} is not safe for tools: ${reason}, so they could replace the tools between installs.`,
    cause: "IANDCARROLL_SKILLS_TOOLS points at a shared folder, such as /tmp.",
    steps: ["Set IANDCARROLL_SKILLS_TOOLS to a folder only you can write, such as one in your home folder, or unset it to use the default, and retry."],
    evidence: [] };
}

const WINDOWS_POLICY = /group policy|Application Control|Device Guard|software restriction|blocked by your (organization|administrator)/i;

export function toolOutsidePackage({ tool }) {
  return { title: "A tool's command is not inside its package", exitCode: EXIT.failed, who: YOU,
    fact: `${tool.package} ${tool.version} names no command "${tool.bin}" inside its own folder, so it was not run.`,
    cause: "The package changed how it names its commands, or its package.json points at a file outside the package.",
    steps: [`Report it on the skills repo, naming ${tool.package} ${tool.version}; the pin may need to change.`,
      "Carry on without the tools; the skill's manual procedure still works."],
    evidence: [] };
}

export function toolBlocked({ tool, file, result, platform }) {
  const output = `${result.stdout ?? ""}\n${result.stderr ?? ""}`;
  const killed = result.signal === "SIGKILL";
  const policy = platform === "win32" && (WINDOWS_POLICY.test(output) || result.status === 1260 || result.status === 4551);
  const denied = result.errorCode === "EACCES" || result.errorCode === "EPERM";
  if (killed || policy || denied) {
    const how = policy ? "A Windows policy (AppLocker or App Control) refused to start it."
      : killed ? "Something stopped it the moment it started, which is what endpoint security software does to programs it has not approved."
      : "The system refused to run it. The folder may be mounted so that programs cannot run from it, or security software blocks it.";
    return { title: "Security software stopped a tool from running", exitCode: EXIT.toolBlocked, who: ADMIN,
      fact: `${tool.bin} (${tool.package} ${tool.version}) was downloaded, but running \`${tool.bin} --version\` failed${result.signal ? ` (stopped by ${result.signal})` : result.errorCode ? ` (${result.errorCode})` : ` (exit ${result.status})`}.`,
      cause: how,
      steps: [`Ask ${ADMIN} to allow ${file}, or to name a folder where approved developer tools may run. ${tool.package} comes from ${tool.source}.`,
        "If they name a folder, set IANDCARROLL_SKILLS_TOOLS to it and retry."],
      evidence: [] };
  }
  return { title: "A tool did not start", exitCode: EXIT.failed, who: YOU,
    fact: `Running \`${tool.bin} --version\` (${tool.package} ${tool.version}) failed${result.errorCode ? ` (${result.errorCode})` : ` with exit ${result.status}`}.${output.trim() ? ` It printed:\n${output.trim().split(/\r?\n/).slice(-6).map((l) => `    ${l}`).join("\n")}` : ""}`,
    cause: "The tool installed, but does not run here.",
    steps: [retry, "If it keeps failing, report it on the skills repo with the output above."],
    evidence: [] };
}
