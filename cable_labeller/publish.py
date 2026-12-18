# SPDX-License-Identifier: GPL-3.0-only
"""Publish cable pages to a site repository and wait until they are live.

Nothing about one person's setup is in the code. It all comes from a config file:
which folder holds the records, which git repository serves the pages, and which
Bluetooth address the label printer has. See README.md.
"""
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("CABLE_LABELLER_CONFIG")
                   or Path.home() / ".config" / "cable-labeller" / "config.json")

EXAMPLE = """{
  "printer": {"bluetooth": "AA:BB:CC:DD:EE:FF/2"},
  "default_site": "main",
  "sites": {
    "main": {
      "data": "~/cable-data/main",
      "repo": "~/projects/my-site",
      "dir": "cables/web",
      "deploy_workflow": "deploy.yml"
    }
  }
}"""


class PublishError(Exception):
    pass


def load_config(required=True):
    try:
        return json.loads(CONFIG_PATH.read_text())
    except FileNotFoundError:
        if not required:
            return {}
        raise PublishError(f"no config file at {CONFIG_PATH}. Create it like this:\n{EXAMPLE}") from None
    except json.JSONDecodeError as err:
        raise PublishError(f"{CONFIG_PATH} is not valid JSON: {err}") from None


def printer_bluetooth():
    """The Bluetooth address[/channel] to fall back on when no USB printer is found."""
    return (load_config(required=False).get("printer") or {}).get("bluetooth")


def site_config(config, name=None):
    """One site's settings, with paths expanded. `deploy_workflow` is optional."""
    sites = config.get("sites") or {}
    name = name or config.get("default_site") or (next(iter(sites)) if len(sites) == 1 else None)
    if name not in sites:
        raise PublishError(f"unknown site {name!r}; the config has: {', '.join(sites) or 'none'}")
    raw = sites[name]
    for key in ("data", "repo", "dir"):
        if not raw.get(key):
            raise PublishError(f"site {name!r} needs a '{key}' setting in {CONFIG_PATH}")
    return {"name": name, "data": Path(raw["data"]).expanduser(), "repo": Path(raw["repo"]).expanduser(),
            "dir": raw["dir"].strip("/"), "workflow": raw.get("deploy_workflow") or None}


def run(command, cwd=None):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode:
        raise PublishError(f"{' '.join(command[:3])} failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def check_site(site):
    """Fail early, before anything is saved, if the site cannot be published to."""
    repo = site["repo"]
    if not (repo / ".git").exists():
        raise PublishError(f"{repo} is not a git checkout")
    run(["git", "-C", str(repo), "remote", "get-url", "origin"])
    if site["workflow"]:
        if not shutil.which("gh"):
            raise PublishError("the GitHub CLI (gh) is needed to wait for the deploy")
        run(["gh", "auth", "status"], cwd=repo)


def copy_pages(site, built):
    shutil.copytree(built, site["repo"] / site["dir"], dirs_exist_ok=True)


def commit_and_push(site, number):
    """Commit and push the pages. Returns the commit id, or None when nothing changed."""
    repo, folder = str(site["repo"]), site["dir"]
    run(["git", "-C", repo, "add", "--", folder])
    if subprocess.run(["git", "-C", repo, "diff", "--cached", "--quiet", "--", folder],
                      check=False).returncode == 0:
        return None
    print("==> Files changing:", run(["git", "-C", repo, "diff", "--cached", "--stat", "--", folder]).splitlines()[-1])
    run(["git", "-C", repo, "commit", "-q", "-m", f"Add cable #{number} to the cable pages", "--", folder])
    run(["git", "-C", repo, "push", "-q", "origin", "HEAD"])
    return run(["git", "-C", repo, "rev-parse", "HEAD"])


def wait_for_deploy(site, sha, tries=30, delay=2):
    run_id = ""
    for _ in range(tries):
        run_id = run(["gh", "run", "list", "--workflow", site["workflow"], "--commit", sha, "--limit", "1",
                      "--json", "databaseId", "-q", ".[0].databaseId"], cwd=site["repo"])
        if run_id:
            break
        time.sleep(delay)
    if not run_id:
        raise PublishError("the deploy did not start; check GitHub Actions")
    watched = subprocess.run(["gh", "run", "watch", run_id, "--exit-status"], cwd=site["repo"],
                             capture_output=True, check=False)
    if watched.returncode:
        raise PublishError(f"the deploy failed; see: gh run view {run_id} --log-failed")


def fetch_status(url):
    try:
        # Some hosts refuse Python's default client name, so say who is asking.
        request = urllib.request.Request(url, headers={"User-Agent": "cable-labeller page check"})
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code
    except OSError:
        return 0


def wait_until_live(url, tries=15, delay=3):
    status = 0
    for _ in range(tries):
        status = fetch_status(url)
        if status == 200:
            return
        time.sleep(delay)
    raise PublishError(f"the page is not live yet (status {status}): {url}")
