import { test } from "node:test";
import assert from "node:assert/strict";
import { locateNpm } from "../../skills/tools/optional-tools/lib/npm-locate.mjs";

const only = (...files) => (file) => files.includes(file);

test("on macOS and Linux, npm's script beside this Node is run with this Node", () => {
  const npm = locateNpm({ env: { PATH: "/usr/bin" }, platform: "darwin", execPath: "/opt/node/bin/node",
    exists: only("/opt/node/lib/node_modules/npm/bin/npm-cli.js") });
  assert.deepEqual(npm, { command: "/opt/node/bin/node", prefix: ["/opt/node/lib/node_modules/npm/bin/npm-cli.js"], shown: "/opt/node/lib/node_modules/npm/bin/npm-cli.js" });
});

test("on Windows, npm's script sits in node_modules beside node.exe", () => {
  const exe = "C:\\Program Files\\nodejs\\node.exe";
  const cli = "C:\\Program Files\\nodejs\\node_modules\\npm\\bin\\npm-cli.js";
  assert.deepEqual(locateNpm({ env: { Path: "C:\\Windows" }, platform: "win32", execPath: exe, exists: only(cli) }).prefix, [cli]);
});

test("npm installed apart from Node is found through PATH", () => {
  const npm = locateNpm({ env: { PATH: "/usr/local/bin:/usr/bin" }, platform: "linux", execPath: "/usr/bin/node", exists: only("/usr/bin/npm") });
  assert.deepEqual(npm, { command: "/usr/bin/npm", prefix: [], shown: "/usr/bin/npm" });
});

test("the npm that is running this installer comes first", () => {
  const npm = locateNpm({ env: { npm_execpath: "/x/npm-cli.js", PATH: "" }, platform: "linux", execPath: "/n", exists: () => true });
  assert.deepEqual(npm.prefix, ["/x/npm-cli.js"]);
});

test("no npm anywhere is reported as missing", () => {
  assert.equal(locateNpm({ env: { Path: "C:\\x" }, platform: "win32", execPath: "C:\\n\\node.exe", exists: () => false }), null);
});

test("a relative PATH folder is skipped, so a repo being worked on cannot supply its own npm", () => {
  const planted = ["node_modules/.bin/npm", "node_modules/lib/node_modules/npm/bin/npm-cli.js", "lib/node_modules/npm/bin/npm-cli.js"];
  const exists = (file) => planted.includes(file) || file === "/usr/bin/npm";
  const npm = locateNpm({ env: { PATH: "node_modules/.bin:.:/usr/bin" }, platform: "linux", execPath: "/opt/node/bin/node", exists });
  assert.deepEqual(npm, { command: "/usr/bin/npm", prefix: [], shown: "/usr/bin/npm" });
  const win = locateNpm({ env: { Path: "node_modules\\.bin;.;C:\\Windows" }, platform: "win32", execPath: "C:\\n\\node.exe",
    exists: (file) => !/^[A-Za-z]:\\/.test(file) });
  assert.equal(win, null);
});

test("a relative npm_execpath is skipped for the same reason", () => {
  const npm = locateNpm({ env: { npm_execpath: "tools/npm-cli.js", PATH: "" }, platform: "linux", execPath: "/n", exists: (f) => f === "tools/npm-cli.js" });
  assert.equal(npm, null);
});
