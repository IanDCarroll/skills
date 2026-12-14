// What the network allows, from a few probes made after a download fails:
// a DNS lookup and a TCP connect on port 443 to the registry, to well-known
// control hosts, and to the proxy if one is set. Comparing them tells a
// computer that is offline apart from one whose network blocks the registry.

export const VERDICTS = {
  offline: "offline",
  dnsBlocked: "dns-blocked",
  registryBlocked: "registry-blocked",
  proxyRequired: "proxy-required",
  proxyUnreachable: "proxy-unreachable",
  proxyRefuses: "proxy-refuses",
  reachable: "reachable",
};

const describe = (probe) =>
  `${probe.host}: ${probe.dns ? "name found" : "name not found"}, ${probe.dns ? (probe.tcp ? "connected" : "could not connect") : "not tried"}`;

export function classifyNetwork({ registry, controls, proxy = null }) {
  const evidence = [registry, ...controls, ...(proxy ? [proxy] : [])].map(describe);
  const verdict = (name) => ({ verdict: name, evidence });

  if (proxy) {
    if (!proxy.dns || !proxy.tcp) return verdict(VERDICTS.proxyUnreachable);
    return verdict(VERDICTS.proxyRefuses);
  }
  const anyControlDns = controls.some((c) => c.dns);
  const anyControlTcp = controls.some((c) => c.dns && c.tcp);
  if (!registry.dns && !anyControlDns) return verdict(VERDICTS.offline);
  if (!registry.dns) return verdict(VERDICTS.dnsBlocked);
  if (registry.tcp) return verdict(VERDICTS.reachable);
  if (anyControlTcp) return verdict(VERDICTS.registryBlocked);
  return verdict(VERDICTS.proxyRequired);
}

// The proxy npm will use: npm's own setting first, then the environment.
export function proxyFrom({ env, npmConfig }) {
  const candidates = [npmConfig["https-proxy"], npmConfig.proxy, env.HTTPS_PROXY, env.https_proxy, env.HTTP_PROXY, env.http_proxy];
  const raw = candidates.find((value) => value && value !== "null" && value !== "undefined");
  if (!raw) return null;
  try {
    const url = new URL(raw.includes("://") ? raw : `http://${raw}`);
    return { host: url.hostname, port: Number(url.port) || (url.protocol === "https:" ? 443 : 80), shown: `${url.protocol}//${url.host}` };
  } catch {
    return null;
  }
}

// Whether two registry addresses are the same, with or without a last slash.
export const sameRegistry = (a, b) => a.replace(/\/+$/, "") === b.replace(/\/+$/, "");

// The address without the user name or password written into it, or null if it has none.
export function withoutSignIn(text) {
  let url;
  try { url = new URL(text); } catch { return null; }
  if (!url.username && !url.password) return null;
  url.username = "";
  url.password = "";
  return url.href;
}

// An https address, or plain http to this computer for a local test mirror.
// Plain http elsewhere would send any token the mirror needs in the clear.
export function isSecureRegistry(text) {
  try {
    const url = new URL(text);
    return url.protocol === "https:" || (url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));
  } catch {
    return false;
  }
}

export function registryEndpoint(registryUrl) {
  const url = new URL(registryUrl);
  return { host: url.hostname, port: Number(url.port) || (url.protocol === "http:" ? 80 : 443) };
}
