// Which of a lockfile's packages install on this computer. A package with
// os, cpu or libc lists installs only where every list allows it, as in npm.

function allows(list, value) {
  if (!list || list.length === 0) return true;
  if (list.includes(`!${value}`)) return false;
  const positives = list.filter((item) => !item.startsWith("!"));
  return positives.length === 0 || positives.includes(value);
}

export function appliesToPlatform(pkg, { os, cpu, libc }) {
  return allows(pkg.os, os) && allows(pkg.cpu, cpu) && (os !== "linux" || !pkg.libc || allows(pkg.libc, libc));
}

export function platformLabel({ os, cpu, libc }) {
  return os === "linux" && libc ? `${os} ${cpu} (${libc})` : `${os} ${cpu}`;
}

function packageName(key) {
  return key.replace(/^.*node_modules\//, "");
}

// Lockfiles often leave out libc, but the build's name usually says it.
function libcFromName(name) {
  if (/-musl\b/.test(name)) return "musl";
  if (/-gnu\b/.test(name)) return "glibc";
  return undefined;
}

// Packages that ship their program as per-platform builds, none of which fits here.
export function missingBuilds(lock, platform) {
  const packages = lock.packages ?? {};
  const missing = [];
  for (const [key, pkg] of Object.entries(packages)) {
    const builds = Object.keys(pkg.optionalDependencies ?? {})
      .map((name) => [name, packages[`node_modules/${name}`]])
      .filter(([, build]) => build && (build.os || build.cpu));
    if (builds.length === 0 || builds.some(([, build]) => appliesToPlatform(build, platform))) continue;
    missing.push({
      name: packageName(key),
      version: pkg.version,
      builds: [...new Set(builds.map(([buildKey, build]) => platformLabel({
        os: build.os?.[0],
        cpu: build.cpu?.[0],
        libc: build.libc?.[0] ?? libcFromName(buildKey),
      })))],
    });
  }
  return missing;
}
