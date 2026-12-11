// What a failed npm run says about why it failed. npm often hides the cause:
// when downloads fail it can print only "Exit handler never called!", and the
// real error is in its debug log as "attempt 1 failed with <CODE>".

const PREFIX = String.raw`npm (?:error|ERR!)`;

function lastMatch(text, pattern) {
  let found = null;
  for (const match of String(text ?? "").matchAll(pattern)) found = match;
  return found;
}

export function parseNpmFailure(stderr, logText = "") {
  const out = String(stderr ?? "");
  const log = String(logText ?? "");
  const stated = lastMatch(out, new RegExp(String.raw`${PREFIX} code (\S+)`, "g"))
    ?? lastMatch(log, /\berror code (\S+)/g);
  const fetchFailure = lastMatch(log, /http fetch \w+ (\S+) attempt \d+ failed with (\S+)/g);
  const statusLine = lastMatch(out, new RegExp(String.raw`${PREFIX} (\d{3}) \d{3}[^\n]*? - \w+ (\S+)`, "g"))
    ?? lastMatch(log, /\berror (\d{3}) \d{3}[^\n]*? - \w+ (\S+)/g);
  const logPath = lastMatch(out, /complete log of this run can be found in:\s*(\S+)/g)
    ?? lastMatch(log, /complete log of this run can be found in:\s*(\S+)/g);
  const path = lastMatch(out, new RegExp(String.raw`${PREFIX} path (\S+)`, "g"));
  const required = lastMatch(out, new RegExp(String.raw`${PREFIX} notsup Required: \{"node":"([^"]+)"`, "g"));
  const actual = lastMatch(out, new RegExp(String.raw`${PREFIX} notsup Actual:[^\n]*"node":"([^"]+)"`, "g"));
  const tail = out.split(/\r?\n/).map((line) => line.trimEnd()).filter(Boolean).slice(-6);

  let code = stated?.[1] ?? null;
  if (code === null && fetchFailure) code = fetchFailure[2];
  if (code === null && /Exit handler never called/.test(out)) code = "EXIT_HANDLER";

  return {
    code,
    status: statusLine ? Number(statusLine[1]) : null,
    url: statusLine?.[2] ?? fetchFailure?.[1] ?? null,
    path: path?.[1] ?? null,
    nodeRequired: required?.[1] ?? null,
    nodeActual: actual?.[1] ?? null,
    logPath: logPath?.[1] ?? null,
    tail,
  };
}
