# Security Policy

## Supported versions

AI Research Assistant is under active development. Security fixes target the default branch unless a maintained release branch is announced.

## Reporting a vulnerability

Please do not publish suspected vulnerabilities publicly before maintainers have had a chance to investigate.

If you find a vulnerability, open a GitHub security advisory if available for this repository. If advisories are not enabled, open a GitHub issue with a minimal description and avoid posting secrets, exploit payloads, private data, or full reproduction details in public.

Include:

- affected component or route,
- impact summary,
- reproduction outline using non-sensitive data,
- suggested mitigation if known.

This project does not currently run a paid bug bounty program.

## Handling secrets

Do not commit `.env`, API keys, workspace databases, uploaded private datasets, generated reports with sensitive data, or test artifacts. Use `.env.example` as the public configuration template.
