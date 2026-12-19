"""Scans the commit provenance approved with SkillSpector, after the provenance checks pass."""

LEFT_OUT = ("SKILLSPECTOR_PROVIDER", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING")


def scan_command(executable, tree, second_opinion, environment):
    environment = {name: value for name, value in environment.items() if name not in LEFT_OUT}
    if second_opinion:
        return [executable, "scan", "--format", "json", "--", str(tree)], environment | {"SKILLSPECTOR_PROVIDER": "claude_cli"}
    return [executable, "scan", "--format", "json", "--no-llm", "--", str(tree)], environment


def finding_lines(report):
    return [f"{issue['severity']} {issue['location']['file']}:{issue['location']['start_line']} {issue['id']}: {issue['finding']}" for issue in report["issues"]]
