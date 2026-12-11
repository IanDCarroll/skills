// Stands in for npm in the installer's end-to-end tests. FAKE_NPM says how it behaves:
// "ok" installs a working tool, "refused" fails like a blocked download, "hang" waits to be stopped.
const fs = require("node:fs");
const path = require("node:path");

const args = process.argv.slice(2);
if (args[0] === "config") { console.log("null"); process.exit(0); }
const logsDir = args.find((a) => a.startsWith("--logs-dir=")).slice("--logs-dir=".length);
const mode = process.env.FAKE_NPM;

if (mode === "ok") {
  const pkg = path.join(process.cwd(), "node_modules", "demo");
  const bin = path.join(process.cwd(), "node_modules", ".bin");
  fs.mkdirSync(pkg, { recursive: true });
  fs.mkdirSync(bin, { recursive: true });
  fs.writeFileSync(path.join(pkg, "package.json"), JSON.stringify({ name: "demo", bin: { demo: "cli.js" } }));
  fs.writeFileSync(path.join(pkg, "cli.js"), "#!/usr/bin/env node\nconsole.log('1.0.0');\n", { mode: 0o755 });
  if (process.platform !== "win32") fs.symlinkSync(path.join("..", "demo", "cli.js"), path.join(bin, "demo"));
  process.exit(0);
}
if (mode === "refused") {
  fs.mkdirSync(logsDir, { recursive: true });
  fs.writeFileSync(path.join(logsDir, "debug-0.log"), "171 http fetch GET http://127.0.0.1:1/demo/-/demo-1.0.0.tgz attempt 1 failed with ECONNREFUSED\n");
  process.stderr.write("npm error Exit handler never called!\n");
  process.exit(1);
}
if (mode === "hang") {
  fs.writeFileSync(process.env.FAKE_NPM_STARTED, "started");
  setTimeout(() => {}, 60000);
}
