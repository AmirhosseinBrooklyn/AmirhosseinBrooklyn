"""Fill the automatic README sections: featured projects and recent activity.

Only the text between a pair of markers is replaced, for example:
    <!-- auto:projects:start --> ... <!-- auto:projects:end -->
Everything outside the markers is written by hand and never touched.
To switch a section off, delete both of its markers.
"""
from datetime import datetime
from html import escape
from pathlib import Path
import re

from profile_charts import write_project_cards

# Settings
MAX_PROJECTS = 4        # Repositories pinned on the profile come first, then the most starred
MAX_ACTIVITY = 5
HIDDEN_REPOS = set()    # Repository names that should never be shown, e.g. {"old-test"}

QUERY = """
query($user: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $user) {
    pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository { nameWithOwner } } }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      nodes {
        name nameWithOwner url description isPrivate isFork isArchived isEmpty
        stargazerCount pushedAt
        primaryLanguage { name color }
        parent { nameWithOwner }
      }
    }
    contributionsCollection(from: $from, to: $to) {
      commitContributionsByRepository(maxRepositories: 25) {
        repository { ...repo }
        contributions(first: 1, orderBy: {field: OCCURRED_AT, direction: DESC}) {
          nodes { occurredAt commitCount }
        }
      }
      pullRequestContributions(first: 20, orderBy: {direction: DESC}) {
        nodes { occurredAt pullRequest { title url repository { ...repo } } }
      }
      issueContributions(first: 20, orderBy: {direction: DESC}) {
        nodes { occurredAt issue { title url repository { ...repo } } }
      }
      repositoryContributions(first: 20, orderBy: {direction: DESC}) {
        nodes { occurredAt repository { ...repo isFork } }
      }
    }
  }
}

fragment repo on Repository { nameWithOwner url isPrivate }
"""


def day(timestamp):
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).strftime("%d %b %Y")


def visible(repo, owner):
    """Public, not hidden, and not the profile repository itself."""
    login, name = repo["nameWithOwner"].split("/")
    is_profile = login.lower() == name.lower() == owner.lower()
    return not (repo["isPrivate"] or is_profile or name in HIDDEN_REPOS)


# Featured projects

def pick_projects(user, owner):
    repos = [repo for repo in user["repositories"]["nodes"] if visible(repo, owner)]
    by_name = {repo["nameWithOwner"]: repo for repo in repos}
    pinned = [by_name[item["nameWithOwner"]] for item in user["pinnedItems"]["nodes"]
              if item and item.get("nameWithOwner") in by_name]
    others = sorted(
        (repo for repo in repos if repo not in pinned
         and not (repo["isFork"] or repo["isArchived"] or repo["isEmpty"])),
        key=lambda repo: (repo["stargazerCount"], repo["pushedAt"] or ""), reverse=True)
    return (pinned + others)[:MAX_PROJECTS]


def projects_markdown(projects):
    cards = []
    for repo in projects:
        path = f"assets/metrics/project-{repo['name']}"
        alt = escape(f"{repo['name']}: {repo['description'] or 'public repository'}", quote=True)
        # Each card stays on one line: GitHub underlines any whitespace inside a link.
        cards.append(
            f'<a href="{escape(repo["url"], quote=True)}"><picture>'
            f'<source media="(prefers-color-scheme: dark)" srcset="{path}-dark.svg">'
            f'<img src="{path}-light.svg" alt="{alt}" width="400">'
            "</picture></a>")
    return '<p align="center">\n' + "\n".join(cards) + "\n</p>" if cards else ""


# Recent activity

def plain(text):
    """Make a title safe to place inside a Markdown link, without pinging anyone."""
    text = " ".join(text.split())
    text = text if len(text) <= 70 else text[:69].rstrip() + "…"
    text = re.sub(r"([\\`*_\[\]~|#])", r"\\\1", escape(text, quote=False))
    return text.replace("@", "@\u200b")


def activity_markdown(user, owner):
    collection = user["contributionsCollection"]
    entries = []

    def add(when, repo, text):
        if visible(repo, owner):
            entries.append((when, text))

    def link(repo):
        login, name = repo["nameWithOwner"].split("/")
        label = name if login.lower() == owner.lower() else repo["nameWithOwner"]
        return f"[{plain(label)}]({repo['url']})"

    for item in collection["commitContributionsByRepository"]:
        for commit in item["contributions"]["nodes"]:
            count = commit["commitCount"]
            add(commit["occurredAt"], item["repository"],
                f"Pushed {count} commit{'' if count == 1 else 's'} to {link(item['repository'])}")
    for kind, field, verb in (("pullRequestContributions", "pullRequest", "Opened pull request"),
                              ("issueContributions", "issue", "Opened issue")):
        for node in collection[kind]["nodes"]:
            subject = node[field]
            add(node["occurredAt"], subject["repository"],
                f"{verb} [{plain(subject['title'])}]({subject['url']}) in {link(subject['repository'])}")
    for node in collection["repositoryContributions"]["nodes"]:
        repo = node["repository"]
        add(node["occurredAt"], repo, f"{'Forked' if repo['isFork'] else 'Created'} {link(repo)}")

    entries.sort(reverse=True)
    lines = [f"- **{day(when)}** · {text}" for when, text in entries[:MAX_ACTIVITY]]
    return "\n".join(lines) or "- No public activity in the past year"


# README

def replace_section(readme, name, content):
    start, end = f"<!-- auto:{name}:start -->", f"<!-- auto:{name}:end -->"
    counts = readme.count(start), readme.count(end)
    if counts == (0, 0):
        print(f"::notice::README has no '{name}' markers, so that section was skipped")
        return readme
    if counts != (1, 1) or readme.index(start) > readme.index(end):
        raise ValueError(f"README needs exactly one start and one end marker for '{name}', in that order")
    before, rest = readme.split(start)
    after = rest.split(end)[1]
    return f"{before}{start}\n{content}\n{end}{after}"


def update_readme(path, directory, user, owner):
    projects = pick_projects(user, owner)
    readme = path.read_text(encoding="utf-8")
    updated = replace_section(readme, "projects", projects_markdown(projects))
    updated = replace_section(updated, "activity", activity_markdown(user, owner))
    write_project_cards(directory, projects)
    if updated != readme:
        path.write_text(updated, encoding="utf-8")
