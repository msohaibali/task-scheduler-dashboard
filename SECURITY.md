# Security Policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Please do not open a public issue for security problems.

Report privately through GitHub: open the repository's **Security** tab and select **Report a vulnerability**. Include:

- the affected version and Windows/Python versions
- the steps to reproduce, using sanitized task names, paths and logs
- the impact you observed

Never include real passwords, `auth.json`, `config.json`, audit databases or production log content.

You should receive an acknowledgement within 7 days. Once a fix is available, the issue will be disclosed in the release notes.

## Scope

In scope: authentication, session and CSRF handling, the task allowlist, log path restrictions and the PowerShell bridge.

Out of scope: problems that require an attacker who can already write to the installation directory, the configuration or the log folders (see "Security and operational behavior" in the README), and issues in Cloudflare or other third-party services.
