"""The environment a third-party child of our scripts and hooks gets: only these variables, copied by name, so no token in
the caller's environment reaches it. skill-vetting keeps its own copy, since that skill stands alone."""
KEPT = ("PATH", "HOME", "TMPDIR", "LANG", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "no_proxy", "all_proxy")


def short_environment(environment):
    return {name: environment[name] for name in KEPT if name in environment} | {"DO_NOT_TRACK": "1"}
