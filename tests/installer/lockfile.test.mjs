import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { uncheckedPackages, PINNED_REGISTRY } from "../../skills/tools/optional-tools/lib/lockfile.mjs";
import { ROOT, readJson } from "./helpers.mjs";

const pinned = (name, version) => ({
  version,
  resolved: `${PINNED_REGISTRY}${name}/-/${name}-${version}.tgz`,
  integrity: "sha512-AAAA",
});

test("a lockfile whose every package comes from the public registry with a sha512 checksum passes", () => {
  const lock = { lockfileVersion: 3, packages: { "": { name: "x" }, "node_modules/a": pinned("a", "1.0.0") } };
  assert.deepEqual(uncheckedPackages(lock), []);
});

test("a package npm could not check against a checksum is named, with why", () => {
  const lock = { lockfileVersion: 3, packages: {
    "": {},
    "node_modules/no-sum": { ...pinned("no-sum", "1.0.0"), integrity: undefined },
    "node_modules/weak-sum": { ...pinned("weak-sum", "1.0.0"), integrity: "sha1-AAAA" },
    "node_modules/elsewhere": { ...pinned("elsewhere", "1.0.0"), resolved: "https://files.example.com/elsewhere-1.0.0.tgz" },
    "node_modules/plain-http": { ...pinned("plain-http", "1.0.0"), resolved: "http://registry.npmjs.org/plain-http/-/plain-http-1.0.0.tgz" },
    "node_modules/from-git": { version: "1.0.0", resolved: "git+ssh://git@example.com/from-git.git#abc" },
    "node_modules/local": { resolved: "../local", link: true },
  } };
  assert.deepEqual(uncheckedPackages(lock), [
    "node_modules/no-sum has no sha512 checksum",
    "node_modules/weak-sum has no sha512 checksum",
    "node_modules/elsewhere does not come from https://registry.npmjs.org/",
    "node_modules/plain-http does not come from https://registry.npmjs.org/",
    "node_modules/from-git does not come from https://registry.npmjs.org/",
    "node_modules/from-git has no sha512 checksum",
    "node_modules/local is a link to a folder on this computer",
  ]);
});

test("a lockfile older than version 2 has no per-package checksums to check", () => {
  assert.deepEqual(uncheckedPackages({ lockfileVersion: 1, dependencies: {} }), ["lockfileVersion 1 is too old; it needs 2 or newer"]);
});

test("every skill's lockfiles in this repo, older pins included, pin each package to a checksum", () => {
  const skills = path.join(ROOT, "skills");
  for (const bucket of fs.readdirSync(skills)) {
    for (const skill of fs.readdirSync(path.join(skills, bucket))) {
      const dir = path.join(skills, bucket, skill);
      const older = path.join(dir, "older-pins");
      const sets = [dir, ...(fs.existsSync(older) ? fs.readdirSync(older).map((name) => path.join(older, name)) : [])];
      for (const set of sets) {
        const file = path.join(set, "package-lock.json");
        if (fs.existsSync(file)) assert.deepEqual(uncheckedPackages(readJson(file)), [], file);
      }
    }
  }
});
