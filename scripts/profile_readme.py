"""Fill the automatic README section with the most starred public repositories.

Only the text between this pair of markers is replaced:
    <!-- auto:projects:start --> ... <!-- auto:projects:end -->
Everything outside the markers is written by hand and never touched.
To switch the section off, delete both markers.
"""
from html import escape

from profile_charts import write_project_cards

# Settings
MAX_PROJECTS = 4        # The most starred public repositories, forks included
HIDDEN_REPOS = set()    # Repository names that should never be shown, e.g. {"old-test"}

QUERY = """
query($user: String!) {
  user(login: $user) {
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      nodes {
        name nameWithOwner url description isPrivate isFork
        stargazerCount pushedAt
        primaryLanguage { name color }
        parent { nameWithOwner }
      }
    }
  }
}
"""


def visible(repo, owner):
    """Public, not hidden, and not the profile repository itself."""
    login, name = repo["nameWithOwner"].split("/")
    is_profile = login.lower() == name.lower() == owner.lower()
    return not (repo["isPrivate"] or is_profile or name in HIDDEN_REPOS)


# Featured projects

def pick_projects(user, owner):
    """Most stars first. On a tie, original work comes before forks, then the latest push."""
    repos = [repo for repo in user["repositories"]["nodes"] if visible(repo, owner)]
    repos.sort(key=lambda repo: (repo["stargazerCount"], not repo["isFork"], repo["pushedAt"] or ""),
               reverse=True)
    return repos[:MAX_PROJECTS]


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
    write_project_cards(directory, projects)
    if updated != readme:
        path.write_text(updated, encoding="utf-8")
