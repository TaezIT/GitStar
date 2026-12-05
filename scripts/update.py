"""Fetch GitHub weekly trending repos and write a weekly snapshot for the site.

Output:
  site/data/<YYYY-Www>.json  - top 10 overall + next top 10 AI/dev tools (no overlap)
  site/data/index.json       - list of available weeks (newest first)

Env: GITHUB_TOKEN (optional locally, recommended - raises API rate limit).
Stdlib only.
"""

import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "site" / "data"
TOP_N = 10
NEW_REPO_DAYS = 90

# Language-specific trending pages widen the candidate pool for the AI/dev table.
LANGUAGES = ["", "python", "typescript", "javascript", "go", "rust",
             "java", "c++", "shell", "jupyter-notebook", "swift", "kotlin"]

AI_DEV_TOPICS = {
    "ai", "llm", "llms", "agent", "agents", "ai-agent", "ai-agents", "agentic",
    "agentic-ai", "mcp", "mcp-server", "model-context-protocol", "claude",
    "claude-code", "anthropic", "openai", "chatgpt", "gpt", "gemini", "rag",
    "langchain", "llama", "ollama", "copilot", "prompt", "prompt-engineering",
    "skills", "agent-skills", "machine-learning", "deep-learning",
    "generative-ai", "genai", "cli", "developer-tools", "devtools", "terminal",
    "vscode-extension", "coding-assistant", "code-generation",
}
AI_DEV_REGEX = re.compile(
    r"\b(ai|llms?|agents?|agentic|mcp|claude|codex|gpt|gemini|openai|rag|copilot|"
    r"skills?|prompts?|cli|devtools?|developer tools?|coding assistant|"
    r"model context protocol|terminal)\b",
    re.IGNORECASE,
)


def http_get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "gitstar-weekly", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def to_int(s):
    return int(s.replace(",", "")) if s else 0


def parse_trending(html):
    repos = []
    for block in re.findall(r'<article class="Box-row">(.*?)</article>', html, re.S):
        name = re.search(r'<h2[^>]*>\s*<a[^>]*href="/([^"/]+/[^"/]+)"', block)
        if not name:
            continue
        full_name = name.group(1)
        desc = re.search(r'<p class="col-9[^"]*">(.*?)</p>', block, re.S)
        lang = re.search(r'itemprop="programmingLanguage">([^<]+)<', block)
        stars = re.search(r'href="/[^"]+/stargazers".*?</svg>\s*([\d,]+)', block, re.S)
        forks = re.search(r'href="/[^"]+/forks".*?</svg>\s*([\d,]+)', block, re.S)
        weekly = re.search(r'([\d,]+) stars this week', block)
        repos.append({
            "name": full_name,
            "url": f"https://github.com/{full_name}",
            "description": unescape(re.sub(r"<[^>]+>", "", desc.group(1))).strip() if desc else "",
            "language": lang.group(1).strip() if lang else None,
            "stars": to_int(stars.group(1) if stars else ""),
            "forks": to_int(forks.group(1) if forks else ""),
            "stars_this_week": to_int(weekly.group(1) if weekly else ""),
        })
    return repos


def fetch_candidates():
    by_name = {}
    for lang in LANGUAGES:
        path = f"/{urllib.request.quote(lang)}" if lang else ""
        url = f"https://github.com/trending{path}?since=weekly"
        try:
            repos = parse_trending(http_get(url))
        except Exception as e:  # one failing language page shouldn't kill the run
            print(f"warn: {url}: {e}", file=sys.stderr)
            continue
        print(f"{url}: {len(repos)} repos")
        for r in repos:
            by_name.setdefault(r["name"], r)
        time.sleep(1)
    return list(by_name.values())


def enrich(repo, token):
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        data = json.loads(http_get(f"https://api.github.com/repos/{repo['name']}", headers))
    except Exception as e:
        print(f"warn: enrich {repo['name']}: {e}", file=sys.stderr)
        repo.update(topics=[], created_at=None, homepage=None, license=None)
        return repo
    repo.update(
        topics=data.get("topics") or [],
        created_at=data.get("created_at"),
        homepage=data.get("homepage") or None,
        license=(data.get("license") or {}).get("spdx_id"),
        stars=data.get("stargazers_count", repo["stars"]),
    )
    return repo


def is_ai_dev(repo):
    if AI_DEV_TOPICS & set(repo.get("topics") or []):
        return True
    return bool(AI_DEV_REGEX.search(f"{repo['name']} {repo['description']}"))


def is_new(repo, now):
    if not repo.get("created_at"):
        return False
    created = datetime.fromisoformat(repo["created_at"].replace("Z", "+00:00"))
    return now - created <= timedelta(days=NEW_REPO_DAYS)


def main():
    token = os.environ.get("GITHUB_TOKEN")
    now = datetime.now(timezone.utc)
    iso = now.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"

    candidates = fetch_candidates()
    if not candidates:
        sys.exit("error: no trending repos parsed - GitHub page layout may have changed")
    candidates.sort(key=lambda r: r["stars_this_week"], reverse=True)

    for r in candidates:
        enrich(r, token)
        r["is_new"] = is_new(r, now)
        r["is_ai_dev"] = is_ai_dev(r)

    overall = candidates[:TOP_N]
    # Next AI/dev repos not already in the overall table, so the two tabs never duplicate.
    ai_dev = [r for r in candidates[TOP_N:] if r["is_ai_dev"]][:TOP_N]

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "week": week,
        "generated_at": now.isoformat(timespec="seconds"),
        "candidates": len(candidates),
        "overall": overall,
        "ai_dev": ai_dev,  # excludes repos already in overall
    }
    (DATA_DIR / f"{week}.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")

    index_path = DATA_DIR / "index.json"
    weeks = json.loads(index_path.read_text())["weeks"] if index_path.exists() else []
    weeks = sorted(set(weeks) | {week}, reverse=True)
    index_path.write_text(json.dumps({"weeks": weeks}, indent=2) + "\n")

    print(f"wrote {week}: {len(candidates)} candidates, overall={len(overall)}, ai_dev={len(ai_dev)}")


if __name__ == "__main__":
    main()
