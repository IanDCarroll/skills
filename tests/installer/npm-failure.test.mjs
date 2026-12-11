import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { parseNpmFailure } from "../../skills/tools/optional-tools/lib/npm-failure.mjs";
import { ROOT } from "./helpers.mjs";

// Scrubbed from real npm 10 runs against a refused port, an unknown host, a
// server answering 403, and a server with a self-signed certificate.
const fixture = (name) => fs.readFileSync(path.join(ROOT, "tests", "installer", "fixtures", name), "utf8");
const hidden = (logPath) => [
  "npm error Exit handler never called!",
  "npm error This is an error with npm itself. Please report this error at:",
  "npm error   <https://github.com/npm/cli/issues>",
  `npm error A complete log of this run can be found in: ${logPath}`,
].join("\n");

test("a refused connection hidden behind 'Exit handler never called' is read from the log", () => {
  const failure = parseNpmFailure(hidden("/l/a.log"), fixture("refused.log"));
  assert.equal(failure.code, "ECONNREFUSED");
  assert.equal(failure.url, "http://127.0.0.1:1/rechoir/-/rechoir-0.8.0.tgz");
  assert.equal(failure.logPath, "/l/a.log");
});

test("an unknown host is read from the log", () => {
  assert.equal(parseNpmFailure(hidden("/l/b.log"), fixture("dns.log")).code, "ENOTFOUND");
});

test("a certificate the computer does not trust is read from the log", () => {
  assert.equal(parseNpmFailure(hidden("/l/c.log"), fixture("self-signed.log")).code, "DEPTH_ZERO_SELF_SIGNED_CERT");
});

test("a refusal by the server keeps its status and the address refused", () => {
  const stderr = [
    "npm error code E403",
    "npm error 403 403 Forbidden - GET http://127.0.0.1:48403/watskeburt/-/watskeburt-4.2.3.tgz",
    "npm error 403 In most cases, you or one of your dependencies are requesting",
  ].join("\n");
  const failure = parseNpmFailure(stderr, fixture("forbidden.log"));
  assert.equal(failure.code, "E403");
  assert.equal(failure.status, 403);
  assert.equal(failure.url, "http://127.0.0.1:48403/watskeburt/-/watskeburt-4.2.3.tgz");
  assert.match(failure.logPath, /debug-0\.log$/);
});

test("older npm's 'npm ERR!' prefix reads the same", () => {
  const failure = parseNpmFailure("npm ERR! code EACCES\nnpm ERR! path /opt/tools/x\nnpm ERR! errno -13\n", "");
  assert.equal(failure.code, "EACCES");
  assert.equal(failure.path, "/opt/tools/x");
});

test("a Node too old for a tool names both versions", () => {
  const stderr = [
    "npm error code EBADENGINE",
    "npm error engine Unsupported engine",
    'npm error notsup Required: {"node":">= 20.0.0"}',
    'npm error notsup Actual:   {"npm":"10.8.2","node":"v18.20.4"}',
  ].join("\n");
  const failure = parseNpmFailure(stderr, "");
  assert.equal(failure.code, "EBADENGINE");
  assert.equal(failure.nodeRequired, ">= 20.0.0");
  assert.equal(failure.nodeActual, "v18.20.4");
});

test("an error npm gives no reason for keeps its last lines to show", () => {
  const failure = parseNpmFailure("something odd\nnpm error Exit handler never called!\n", "");
  assert.equal(failure.code, "EXIT_HANDLER");
  assert.deepEqual(failure.tail, ["something odd", "npm error Exit handler never called!"]);
});
