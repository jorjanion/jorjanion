#!/usr/bin/env python3
"""
Automatically sorts:
1. Featured Projects table by GitHub stars (descending)
2. Open Source Contributions table by merged Pull Requests or authored commits count (descending),
   updating static commit-count badges in place.
"""

import os
import re
import json
import urllib.request

README_PATH = "README.md"
PROJECTS_START = "<!-- PROJECTS:START -->"
PROJECTS_END = "<!-- PROJECTS:END -->"
CONTRIBUTIONS_START = "<!-- CONTRIBUTIONS:START -->"
CONTRIBUTIONS_END = "<!-- CONTRIBUTIONS:END -->"
AUTHOR = "jorjanion"

def get_stars(repo: str, token: str | None = None) -> int:
    url = f"https://api.github.com/repos/{repo}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GitHub-Profile-AutoSorter",
            "Accept": "application/vnd.github.v3+json",
        }
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("stargazers_count", 0)
    except Exception as e:
        print(f"[!] Warning: could not fetch stars for {repo}: {e}")
        return 0

def get_merged_prs(repo: str, token: str | None = None) -> int:
    query = f"repo:{repo}+is:pr+is:merged+author:{AUTHOR}"
    url = f"https://api.github.com/search/issues?q={query}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GitHub-Profile-AutoSorter",
            "Accept": "application/vnd.github.v3+json",
        }
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("total_count", 0)
    except Exception as e:
        print(f"[!] Warning: could not fetch merged PRs for {repo}: {e}")
        return 0

def get_authored_commits(repo: str, token: str | None = None) -> int | None:
    url = f"https://api.github.com/repos/{repo}/commits?author={AUTHOR}&per_page=1"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GitHub-Profile-AutoSorter",
            "Accept": "application/vnd.github.v3+json",
        }
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            link_header = resp.headers.get("Link", "")
            match = re.search(r'[?&]page=(\d+)>;\s*rel="last"', link_header)
            if match:
                return int(match.group(1))
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list):
                return len(data)
            return 0
    except Exception as e:
        print(f"[!] Warning: could not fetch authored commits for {repo}: {e}")
        return None

def score_project_row(repo: str, row: str, token: str | None) -> tuple[int, str, str]:
    return get_stars(repo, token), row, "stars"

def score_contribution_row(repo: str, row: str, token: str | None) -> tuple[int, str, str]:
    commit_badge = re.search(r"(https://img\.shields\.io/badge/Commits-)(\d+)(-)", row)
    if commit_badge:
        count = get_authored_commits(repo, token)
        if count is not None:
            updated_row = f"{row[:commit_badge.start(2)]}{count}{row[commit_badge.end(2):]}"
            return count, updated_row, "commits"
        return int(commit_badge.group(2)), row, "commits (cached)"
    return get_merged_prs(repo, token), row, "merged PRs"

def sort_table_section(content: str, start_marker: str, end_marker: str, row_metric_fn, token: str | None) -> str:
    pattern = re.compile(
        rf"({re.escape(start_marker)}\s*\n)(.*?)(\n\s*{re.escape(end_marker)})",
        re.DOTALL
    )
    match = pattern.search(content)
    if not match:
        print(f"Markers {start_marker} and {end_marker} not found.")
        return content

    pre_marker = match.group(1)
    table_block = match.group(2).strip().splitlines()
    post_marker = match.group(3)

    if len(table_block) < 3:
        print("Table does not have enough lines to parse.")
        return content

    header = table_block[0]
    separator = table_block[1]
    rows = [r.strip() for r in table_block[2:] if r.strip().startswith("|")]

    data = []
    for idx, row in enumerate(rows):
        m = re.search(r"https://github\.com/([a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+)", row)
        if m:
            repo = m.group(1)
            score, updated_row, label = row_metric_fn(repo, row, token)
            print(f"-> {repo}: {score} {label}")
            data.append((score, idx, updated_row))
        else:
            data.append((0, idx, row))

    # Sort descending by metric (higher score first, preserving order if tied)
    data.sort(key=lambda x: (x[0], -x[1]), reverse=True)
    sorted_rows = [item[2] for item in data]

    new_table_content = f"{header}\n{separator}\n" + "\n".join(sorted_rows)
    return (
        content[:match.start()]
        + pre_marker
        + new_table_content
        + post_marker
        + content[match.end():]
    )

def main():
    if not os.path.exists(README_PATH):
        print(f"Error: {README_PATH} not found.")
        return

    with open(README_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    token = os.environ.get("GITHUB_TOKEN")

    print("\n--- Sorting Featured Projects by Stars ---")
    content_after_projects = sort_table_section(
        content,
        PROJECTS_START,
        PROJECTS_END,
        score_project_row,
        token
    )

    print("\n--- Sorting Open Source Contributions by Merged PRs / Commits ---")
    content_after_all = sort_table_section(
        content_after_projects,
        CONTRIBUTIONS_START,
        CONTRIBUTIONS_END,
        score_contribution_row,
        token
    )

    if content_after_all != content:
        with open(README_PATH, "w", encoding="utf-8", newline="\n") as f:
            f.write(content_after_all)
        print("\n[+] README.md successfully updated with sorted tables.")
    else:
        print("\n[=] No changes needed. All tables are already in correct order.")

if __name__ == "__main__":
    main()
