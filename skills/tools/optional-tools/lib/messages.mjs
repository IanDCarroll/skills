// What the installer says. Announcements say what it is doing and why;
// a failure says what happened, the likely cause, what to try and who can help.
export const FALLBACK = "Tools not used to analyze; proceeding with manual alone.";

const NAME = "optional-tools";

export function announce(text) {
  return `${NAME}: ${text}`;
}

export const step = {
  checkNode: (required) => announce(`Checking Node and npm, because the tools need Node ${required} or newer.`),
  checkFolder: (root) => announce(`Checking that ${root} can be written, because the tools go there and never into your repo.`),
  cleanStale: (names) => announce(`Removing ${names.length} unfinished install folder(s) left by an install that stopped: ${names.join(", ")}.`),
  download: ({ skill, tools, registryHost }) =>
    announce(`Downloading ${skill}'s pinned tools (${tools.map((t) => `${t.package} ${t.version}`).join(", ")}) from ${registryHost}. ` +
      "Install scripts are off, and every file is checked against the checksums in the skill's lockfile."),
  checkTools: () => announce("Checking that each tool runs, because security software can stop downloaded programs."),
  checkNetwork: () => announce("The download failed. Checking the network to see why."),
  skipPins: ({ pins, why }) => announce(`Skipping ${pins}, which ${why}.`),
  tryOlderPins: ({ pins, code, next }) => announce(`The registry does not have ${pins}, or will not serve them (${code}). Trying ${next}.`),
  done: ({ skill, bin, pins }) => announce(`Done${pins ? `, using ${pins}` : ""}. ${skill}'s tools are in ${bin}`),
  removed: (paths) => announce(`Cleaned up: removed ${paths.join(", ")}`),
  stopped: (signal) => announce(`Stopped (${signal}). Cleaning up before exit; stop again to exit at once.`),
  leftover: ({ path, code }) => announce(`Could not delete the old tools at ${path} (${code}); the next install or remove clears them.`),
  stoppedAfterSwap: ({ signal, skill, bin }) =>
    announce(`Stopped (${signal}) after ${skill}'s tools were moved into place, so they are installed, in ${bin}`),
  stoppedAgain: (signal) => announce(`Stopped again (${signal}). Exiting now without cleaning up; the next install or remove clears what is left.`),
};

// Shows control characters as \xNN, so text quoted from npm or a tool cannot
// move the cursor, clear the screen or set the clipboard. Keeps line breaks and tabs.
export function printable(text) {
  return String(text).replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f]/g, (ch) => `\\x${ch.charCodeAt(0).toString(16).padStart(2, "0")}`);
}

export function formatDiagnosis(d, { skill }) {
  const lines = [
    announce(`Could not install ${skill}'s tools: ${d.title}.`),
    "",
    `What happened: ${d.fact}`,
    `Likely cause: ${d.cause}`,
  ];
  if (d.evidence?.length) lines.push("Network checks:", ...d.evidence.map((e) => `  - ${e}`));
  lines.push("Next:", ...d.steps.map((s, i) => `  ${i + 1}. ${s}`));
  lines.push(`Who can help: ${d.who}`);
  if (d.logPath) lines.push(`npm's full log (kept until the next install succeeds or the tools are removed): ${d.logPath}`);
  return printable(lines.join("\n"));
}

export function describeTools({ tools, root }) {
  return [
    `This skill can use these tools to speed up the work. May I install them into ${root}?`,
    ...tools.map((t) => `- ${t.package} ${t.purpose}: ${t.source}`),
  ].join("\n");
}
