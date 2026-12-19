# Turn on Dependabot alerts and security updates

The `skills` CLI is pinned in `package.json` and `package-lock.json`, and `.github/dependabot.yml` watches them. CI's uv is pinned by version and hash in `ci/requirements.txt`, which it watches too. Dependabot reads manifests only, so this is how it learns which versions are in use. These two repository settings let it tell you about an advisory and open a pull request that fixes it.

A Dependabot pull request that bumps the CLI repeats the `skill-vetting` provenance and dependency checks on the new version before it merges.

Checked against GitHub's docs on 2026-12-19, which move these settings from time to time:

- [Configuring Dependabot alerts](https://docs.github.com/en/code-security/dependabot/dependabot-alerts/configuring-dependabot-alerts)
- [Configuring Dependabot security updates](https://docs.github.com/en/code-security/dependabot/dependabot-security-updates/configuring-dependabot-security-updates)
- [The REST endpoints](https://docs.github.com/en/rest/repos/repos#check-if-vulnerability-alerts-are-enabled-for-a-repository)

## Steps

1. Open the repository's main page on GitHub. You need admin access to it.
2. Click **Settings**. If it isn't shown, open the **More** menu, then **Settings**.
3. In the sidebar's "Security and quality" section, click **Advanced Security**.
4. Next to **Dependabot alerts**, click **Enable**.
5. Next to **Dependabot security updates**, click **Enable**. This lets Dependabot open pull requests for advisories. The repository's `.github/dependabot.yml` adds the npm and pip version updates.
6. Check both from a terminal. These are read-only:
   - `gh api -i repos/<owner>/<repo>/vulnerability-alerts`: `204` means alerts are on, `404` means off.
   - `gh api repos/<owner>/<repo>/automated-security-fixes`: `"enabled": true` means security updates are on, and `"paused": true` means they are on but paused. A `404` means off.
