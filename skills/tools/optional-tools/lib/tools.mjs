// The tools a skill declares in its package.json "tools" list, with the
// versions its lockfile pins.

export function readTools(packageJson, lock) {
  const problems = [];
  const declared = Array.isArray(packageJson.tools) ? packageJson.tools : [];
  if (declared.length === 0) problems.push('package.json has no "tools" list');
  const tools = declared.map((tool, i) => {
    for (const field of ["package", "bin", "purpose", "source"]) {
      if (!tool[field]) problems.push(`tools[${i}] has no "${field}"`);
    }
    const pinned = lock.packages?.[`node_modules/${tool.package}`];
    if (tool.package && !pinned) problems.push(`${tool.package} is not in package-lock.json`);
    return { ...tool, version: pinned?.version ?? null };
  });
  return { tools, problems };
}

// The script a package runs for one of its commands, relative to the package.
export function binScript(packageJson, bin) {
  if (typeof packageJson.bin === "string") return packageJson.bin;
  return packageJson.bin?.[bin] ?? null;
}
