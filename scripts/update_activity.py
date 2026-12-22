#!/usr/bin/env python3
"""Aggregate recent GitHub coding activity without publishing private repo details."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
DATA_FILE = ROOT / "data" / "recent-activity.json"
API = "https://api.github.com"
USERNAME = os.getenv("GH_USERNAME", "Saitama-97")
TOKEN = os.getenv("GH_TOKEN", "")
LOOKBACK_DAYS = int(os.getenv("LOOKBACK_DAYS", "30"))
MAX_REPOSITORIES = int(os.getenv("MAX_REPOSITORIES", "30"))
COMMITS_PER_REPOSITORY = int(os.getenv("COMMITS_PER_REPOSITORY", "5"))
START = datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)

EXTENSIONS = {
    ".c": "C", ".h": "C/C++", ".cc": "C++", ".cpp": "C++", ".cxx": "C++",
    ".hpp": "C++", ".hh": "C++", ".hxx": "C++",
    ".py": "Python", ".java": "Java", ".go": "Go", ".js": "JavaScript",
    ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".cs": "C#", ".rs": "Rust", ".php": "PHP", ".rb": "Ruby",
    ".swift": "Swift", ".kt": "Kotlin", ".kts": "Kotlin",
    ".m": "Objective-C", ".mm": "Objective-C++",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS",
    ".sql": "SQL", ".r": "R", ".scala": "Scala",
    ".vue": "Vue", ".dart": "Dart", ".lua": "Lua",
    ".pl": "Perl", ".ex": "Elixir", ".exs": "Elixir",
    ".erl": "Erlang", ".hs": "Haskell", ".fs": "F#",
    ".fsx": "F#", ".vb": "Visual Basic",
}
LANGUAGE_URLS = {
    "C++": "https://img.shields.io/badge/C%2B%2B-00599C?style=flat-square&logo=cplusplus&logoColor=white",
    "Python": "https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white",
    "Java": "https://img.shields.io/badge/Java-ED8B00?style=flat-square&logo=openjdk&logoColor=white",
    "Go": "https://img.shields.io/badge/Go-00ADD8?style=flat-square&logo=go&logoColor=white",
    "JavaScript": "https://img.shields.io/badge/JavaScript-F7DF1E?style=flat-square&logo=javascript&logoColor=black",
    "TypeScript": "https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white",
}

def api_get(path: str, params: dict | None = None):
    url = API + path
    if params:
        url += "?" + urlencode(params)
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Saitama-97-profile-activity",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = Request(url, headers=headers)
    for attempt in range(4):
        try:
            with urlopen(req, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (403, 429) and attempt < 3:
                wait = int(exc.headers.get("Retry-After", "0") or 0)
                remaining = exc.headers.get("X-RateLimit-Remaining")
                reset = exc.headers.get("X-RateLimit-Reset")
                if wait <= 0 and remaining == "0" and reset:
                    wait = max(1, int(reset) - int(time.time()) + 2)
                time.sleep(min(wait or (2 ** attempt * 5), 90))
                continue
            raise RuntimeError(f"GitHub API {exc.code}: {path}") from exc
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Unable to fetch {path}")

def get_repositories():
    repos = []
    for page in range(1, 11):
        batch = api_get("/user/repos", {
            "visibility": "all",
            "affiliation": "owner,collaborator,organization_member",
            "sort": "pushed",
            "direction": "desc",
            "per_page": 100,
            "page": page,
        })
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
    # Skip archived repos and forks by default; do not publish names.
    repos = [r for r in repos if not r.get("archived") and not r.get("fork")]
    return repos[:MAX_REPOSITORIES]

def collect():
    if not TOKEN:
        raise RuntimeError(
            "GH_TOKEN is missing. Add a secret named GH_PRIVATE_READ_TOKEN "
            "with access to the repositories you want included."
        )

    repos = get_repositories()
    language_lines = defaultdict(int)
    active_repo_count = 0
    commit_count = 0
    changed_file_count = 0
    errors = 0

    for repo in repos:
        owner, name = repo["full_name"].split("/", 1)
        since = START.isoformat(timespec="seconds").replace("+00:00", "Z")
        try:
            commits = api_get(
                f"/repos/{owner}/{name}/commits",
                {"since": since, "per_page": COMMITS_PER_REPOSITORY},
            )
        except RuntimeError:
            errors += 1
            continue

        repo_had_activity = False
        for commit in commits:
            sha = commit.get("sha")
            if not sha:
                continue
            try:
                detail = api_get(f"/repos/{owner}/{name}/commits/{sha}")
            except RuntimeError:
                errors += 1
                continue

            commit_count += 1
            files = detail.get("files") or []
            for file_info in files:
                filename = file_info.get("filename", "")
                extension = Path(filename).suffix.lower()
                language = EXTENSIONS.get(extension)
                if not language:
                    continue
                # Count changed lines; fallback to one unit for binary/unknown stats.
                changed = int(file_info.get("additions", 0)) + int(file_info.get("deletions", 0))
                language_lines[language] += max(changed, 1)
                changed_file_count += 1
                repo_had_activity = True

        if repo_had_activity:
            active_repo_count += 1

    total = sum(language_lines.values())
    sorted_languages = sorted(language_lines.items(), key=lambda item: item[1], reverse=True)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="minutes")

    payload = {
        "generated_at": generated_at,
        "window_days": LOOKBACK_DAYS,
        "repositories_scanned": len(repos),
        "active_repositories": active_repo_count,
        "commits_analyzed": commit_count,
        "changed_source_files": changed_file_count,
        "api_errors": errors,
        "languages": [
            {"name": name, "changed_lines": lines,
             "share_percent": round(lines / total * 100, 1) if total else 0}
            for name, lines in sorted_languages
        ],
    }
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    update_readme(payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))

def update_readme(data: dict):
    start_marker = "<!-- RECENT_ACTIVITY:START -->"
    end_marker = "<!-- RECENT_ACTIVITY:END -->"
    content = README.read_text(encoding="utf-8")
    if start_marker not in content or end_marker not in content:
        raise RuntimeError("README activity markers are missing.")

    langs = data["languages"][:8]
    if langs:
        rows = []
        for item in langs:
            name = item["name"]
            percent = item["share_percent"]
            bar_len = max(1, round(percent / 5))
            bar = "▰" * bar_len + "▱" * (20 - bar_len)
            badge = LANGUAGE_URLS.get(name)
            label = f"![{name}]({badge})" if badge else f"**{name}**"
            rows.append(f"| {label} | `{bar}` | **{percent:.1f}%** |")
        language_table = (
            "| Language | Recent changes | Share |\n"
            "|:--|:--|--:|\n" + "\n".join(rows)
        )
    else:
        language_table = (
            "_No source-code changes were detected in the selected time window. "
            "This can happen when repositories are inactive or commits contain only unsupported file types._"
        )

    generated = datetime.fromisoformat(data["generated_at"]).strftime("%Y-%m-%d %H:%M UTC")
    body = f"""### Last {data['window_days']} days

| Metric | Activity |
|:--|--:|
| Active repositories | **{data['active_repositories']}** |
| Commits analyzed | **{data['commits_analyzed']}** |
| Changed source files | **{data['changed_source_files']}** |

#### Languages in recent commits

{language_table}

<sub>Updated: {generated} · Scanned {data['repositories_scanned']} accessible repositories. Statistics are based on changed lines in recent commits, not editor keystrokes. Private repository names and file paths are not published.</sub>"""

    pattern = re.escape(start_marker) + r".*?" + re.escape(end_marker)
    replacement = start_marker + "\n" + body + "\n" + end_marker
    updated = re.sub(pattern, lambda _: replacement, content, flags=re.S)
    README.write_text(updated, encoding="utf-8")

if __name__ == "__main__":
    try:
        collect()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
