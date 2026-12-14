#!/usr/bin/env node
// Finds, describes, installs and removes the pinned tools a skill uses.
// Run with --help for the commands. Needs Node 20 or newer, and nothing else.
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { makeSystem } from "./lib/system.mjs";
import { skillContext, detect, describe, install, remove, skillsWithTools } from "./lib/commands.mjs";
import { EXIT } from "./lib/exit-codes.mjs";
import { FALLBACK, announce } from "./lib/messages.mjs";

const USAGE = `usage: node optional-tools.mjs <command> <skill-folder>

  detect SKILL     print the skill's tools folder if they are installed from its current pins; exit 1 if not
  describe SKILL   print the question to ask before installing: each tool, what it is for, its source
  install SKILL    download the skill's pinned tools into the user's tools folder, check they run, print the folder
  remove SKILL     delete the skill's tools
  install-all [SKILLS]  install the tools of every skill in this repo (or under the SKILLS folder); stops at the first failure
  remove-all [SKILLS]   delete the tools of every skill in this repo (or under the SKILLS folder)

stdout carries only the tools folder or the question; everything else goes to stderr.
Exit codes: 0 ok, 1 not detected, 2 usage, 3 Node, npm or platform, 4 offline,
5 blocked by the network or a policy, 6 tools folder not writable, 7 a tool was stopped from running,
8 npm failed otherwise, 130 stopped.
Settings: IANDCARROLL_SKILLS_TOOLS (tools folder), IANDCARROLL_SKILLS_REGISTRY (an approved npm mirror),
IANDCARROLL_SKILLS_PROBE_HOSTS (comma-separated hosts used to tell a blocked registry from no network).`;

const say = (text) => process.stderr.write(`${text}\n`);
const print = (text) => process.stdout.write(`${text}\n`);

function platformInfo() {
  const libc = process.platform === "linux"
    ? (process.report?.getReport?.().header?.glibcVersionRuntime ? "glibc" : "musl")
    : null;
  return { os: process.platform, cpu: process.arch, libc };
}

async function main([command, skillArg]) {
  const sys = makeSystem();
  const repoSkills = skillArg && command.endsWith("-all")
    ? path.resolve(skillArg)
    : path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
  const context = (dir) => skillContext({ skillDir: path.resolve(dir), sys, home: os.homedir(), platformInfo: platformInfo() });
  const needsSkill = ["detect", "describe", "install", "remove"].includes(command);
  if (!command || command === "--help" || command === "-h" || (needsSkill && !skillArg)) {
    (command === "--help" || command === "-h" ? print : say)(USAGE);
    return command === "--help" || command === "-h" ? EXIT.ok : EXIT.usage;
  }
  switch (command) {
    case "detect": return detect(context(skillArg), sys, say, print).exitCode;
    case "describe": return describe(context(skillArg), sys, say, print).exitCode;
    case "install": {
      const { exitCode } = await install(context(skillArg), sys, say, print);
      if (exitCode !== EXIT.ok) say(`\nIf the skill carries on without them, it says: ${FALLBACK}`);
      return exitCode;
    }
    case "remove": return (await remove(context(skillArg), sys, say)).exitCode;
    case "install-all":
    case "remove-all": {
      const dirs = skillsWithTools(repoSkills, sys);
      if (!dirs.length) {
        say(announce(`No skills with tools found in ${repoSkills}. ${command} expects the skills repo's skills folder, laid out as <bucket>/<skill>/package-lock.json.`));
        return EXIT.usage;
      }
      for (const dir of dirs) {
        const { exitCode } = command === "install-all"
          ? await install(context(dir), sys, say, () => {})
          : await remove(context(dir), sys, say);
        if (exitCode !== EXIT.ok) return exitCode;
      }
      return EXIT.ok;
    }
    default:
      say(`Unknown command: ${command}\n\n${USAGE}`);
      return EXIT.usage;
  }
}

main(process.argv.slice(2)).then((code) => { process.exitCode = code; }, (error) => {
  say(`optional-tools: unexpected error, please report it on the skills repo:\n${error.stack ?? error}`);
  process.exitCode = EXIT.failed;
});
