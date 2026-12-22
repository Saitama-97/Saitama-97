# Saitama-97 GitHub Profile Activity

This bundle builds a dark GitHub profile README and updates a recent-coding-activity
section daily using GitHub's REST API. It uses GitHub commit file changes, not editor
telemetry, so it reflects committed work rather than every local edit.

## Files

- `README.md` — profile page.
- `.github/workflows/update-profile-activity.yml` — daily and manual workflow.
- `scripts/update_activity.py` — aggregates recent commit changes.
- `data/recent-activity.json` — generated machine-readable statistics.

## Install

1. Open your profile repository: `https://github.com/Saitama-97/Saitama-97`.
   The repository name must exactly match your username and must be public for its
   README to appear on your profile.
2. Copy these files into the repository, preserving the directory structure.
3. Create a token for reading the repositories you want counted:
   - Recommended: fine-grained personal access token.
   - Resource owner: your account (and any organizations whose repositories should count).
   - Repository access: select the repositories to include, or all repositories.
   - Repository permissions: **Contents: Read-only** and **Metadata: Read-only**.
   - If using a classic PAT instead, the `repo` scope is required to read private repositories.
4. In the profile repository, open **Settings → Secrets and variables → Actions → New repository secret**.
   Name it `GH_PRIVATE_READ_TOKEN`, and paste the token as its value.
5. Open **Settings → Actions → General → Workflow permissions**. The workflow declares
   `contents: write`; ensure repository policy permits that permission.
6. Go to **Actions → Update Profile Activity → Run workflow** for the first run.
   It will also run daily at 02:17 UTC.

## Privacy

The script reads private repository commit metadata and changed-file statistics, but the
public README only receives aggregate language percentages and aggregate counts. It does
not publish private repository names, descriptions, commit messages, branch names, or paths.
Review the generated README and JSON before enabling the workflow if your work patterns
are sensitive. The generated JSON is committed to this public profile repository, so it
contains aggregate statistics only.

## Scope and limitations

- The script scans up to 30 most recently pushed, accessible, non-archived, non-fork repositories.
  Change `MAX_REPOSITORIES` in the workflow to adjust this limit.
- It analyzes up to 5 recent commits per repository within the last 30 days.
  Change `LOOKBACK_DAYS` and `COMMITS_PER_REPOSITORY` in the workflow if desired.
- Languages are inferred from changed file extensions and weighted by additions + deletions.
  This is not GitHub Linguist's full language detection and does not measure uncommitted work.
- The GitHub REST API's commit file list is limited for very large commits. A run can also
  encounter rate limits or repositories the token cannot access.
- If you want organization repositories included, grant the token access to them and
  authorize the token for the organization if required by its SSO policy.

## Local test

Set `GH_TOKEN` to the same token, then run:

```bash
python scripts/update_activity.py
```

Never commit the token or paste it into source files.
