// The tools a skill declares in its package.json "tools" list, with the
// versions its lockfile pins.

const PACKAGE_NAME = /^(@[a-z0-9][a-z0-9._-]*\/)?[a-z0-9][a-z0-9._-]*$/;
const COMMAND_NAME = /^[A-Za-z0-9_-][A-Za-z0-9._-]*$/;

export function readTools(packageJson, lock) {
  const problems = [];
  const declared = Array.isArray(packageJson.tools) ? packageJson.tools : [];
  if (declared.length === 0) problems.push('package.json has no "tools" list');
  const tools = declared.map((tool, i) => {
    for (const field of ["package", "bin", "purpose", "source"]) {
      if (!tool[field]) problems.push(`tools[${i}] has no "${field}"`);
    }
    // Both become parts of file paths, so neither may climb out of node_modules.
    if (tool.package && !PACKAGE_NAME.test(tool.package)) problems.push(`tools[${i}] package "${tool.package}" is not an npm package name`);
    if (tool.bin && (!COMMAND_NAME.test(tool.bin) || tool.bin === "..")) problems.push(`tools[${i}] bin "${tool.bin}" is not a command name`);
    const pinned = lock.packages?.[`node_modules/${tool.package}`];
    if (tool.package && !pinned) problems.push(`${tool.package} is not in package-lock.json`);
    return { ...tool, version: pinned?.version ?? null };
  });
  return { tools, problems };
}

// The script a package runs for one of its commands, relative to the package,
// or null if it has none or it points outside the package.
export function binScript(packageJson, bin) {
  const script = typeof packageJson.bin === "string" ? packageJson.bin : packageJson.bin?.[bin];
  if (typeof script !== "string") return null;
  const parts = script.split(/[\\/]/);
  if (/^([A-Za-z]:|[\\/])/.test(script) || parts.includes("..")) return null;
  return script;
}
