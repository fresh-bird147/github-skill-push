#!/usr/bin/env python3
"""
github-skill-push — Push an OpenClaw skill to a GitHub repository.

Creates or updates a GitHub repo and pushes the full skill directory
(including SKILL.md, scripts/, references/, assets/) as a clean commit.

Usage:
    python push_skill.py <skill-dir> [--repo-name <name>] [--description <desc>] [--private]

Requires GITHUB_TOKEN env var (or pass via --token).
Uses git + GitHub REST API. gh CLI is NOT required.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def api(method: str, endpoint: str, token: str, data: dict | None = None) -> dict:
    """Call GitHub REST API via curl (handles system proxy)."""
    url = f"https://api.github.com{endpoint}"
    cmd = [
        "curl.exe", "-k", "-s", "-X", method, url,
        "-H", f"Authorization: Bearer {token}",
        "-H", "Accept: application/vnd.github+json",
        "-H", "User-Agent: github-skill-push/1.0",
        "--connect-timeout", "30",
        "-w", "\n%{http_code}",
    ]
    if data is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(data)]

    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=35,
        encoding="utf-8", errors="replace",
    )
    stdout = (result.stdout or "").strip()

    if not stdout:
        return {"error": True, "status": 0, "body": "curl returned empty response"}

    # Split response body and HTTP status code (last line)
    lines = stdout.rsplit("\n", 1)
    if len(lines) == 2 and lines[1].strip().isdigit():
        body_text, status_str = lines
        status = int(status_str)
    else:
        body_text, status = stdout, 0

    if 200 <= status < 300:
        try:
            return json.loads(body_text)
        except json.JSONDecodeError:
            return {"raw": body_text, "status": status}
    else:
        return {"error": True, "status": status, "body": body_text[:500]}


def run(cmd: list[str], cwd: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """Run a shell command."""
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, check=check,
        encoding="utf-8", errors="replace",
    )


def get_default_branch(owner: str, repo: str, token: str) -> str:
    """Get the default branch of a GitHub repo."""
    result = api("GET", f"/repos/{owner}/{repo}", token)
    return result.get("default_branch", "main")


def find_readme(skill_dir: Path) -> str | None:
    """Find a README-like file in the skill directory (not SKILL.md itself)."""
    for name in ["README.md", "README", "readme.md"]:
        p = skill_dir / name
        if p.exists():
            return str(p)
    return None


def push_skill(
    skill_dir: str,
    token: str,
    repo_name: str | None = None,
    description: str = "",
    private: bool = False,
    commit_msg: str = "",
    skip_repo_check: bool = False,
) -> dict:
    """Push a skill directory to GitHub. Returns metadata dict."""
    skill_path = Path(skill_dir).resolve()
    if not skill_path.is_dir():
        return {"success": False, "error": f"Directory not found: {skill_path}"}

    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        return {"success": False, "error": f"No SKILL.md found in {skill_path}"}

    # Extract skill name from directory name
    skill_name = repo_name or skill_path.name

    # Get GitHub username
    user = api("GET", "/user", token)
    if "error" in user:
        return {"success": False, "error": f"GitHub auth failed: {user}"}
    owner = user["login"]

    # Check if repo exists; create if not
    existing = api("GET", f"/repos/{owner}/{skill_name}", token)
    repo_created = False

    if "error" in existing and existing.get("status") == 404:
        # Create repo
        repo_data = {
            "name": skill_name,
            "description": description or f"OpenClaw skill: {skill_name}",
            "private": private,
            "auto_init": False,
        }
        result = api("POST", "/user/repos", token, repo_data)
        if "error" in result:
            return {"success": False, "error": f"Failed to create repo: {result}"}
        repo_created = True
        default_branch = "main"
        clone_url = result["clone_url"]
        html_url = result["html_url"]
    elif "error" in existing:
        return {"success": False, "error": f"GitHub API error: {existing}"}
    else:
        default_branch = existing.get("default_branch", "main")
        clone_url = existing["clone_url"]
        html_url = existing["html_url"]

    # Work in a temp directory for git operations
    with tempfile.TemporaryDirectory(prefix="skill_push_") as tmp:
        tmp_path = Path(tmp)

        # Copy skill files to temp dir (flat, no nested skill folder)
        dest = tmp_path
        _copy_dir(skill_path, dest)

        # Check for .skill package file and include it
        skill_pkg = skill_path.parent / f"{skill_name}.skill"
        if skill_pkg.exists():
            import shutil
            shutil.copy2(str(skill_pkg), str(dest / f"{skill_name}.skill"))

        # Also copy README if present at skill level
        readme = find_readme(skill_path)
        if readme:
            import shutil
            shutil.copy2(readme, str(dest / "README.md"))

        # Git init and push
        run(["git", "init"], cwd=str(dest))
        run(["git", "checkout", "-b", default_branch], cwd=str(dest), check=False)

        # Configure git user for the commit
        git_name = os.environ.get("GIT_USER_NAME", "OpenClaw")
        git_email = os.environ.get("GIT_USER_EMAIL", "openclaw@agent.local")
        run(["git", "config", "user.name", git_name], cwd=str(dest))
        run(["git", "config", "user.email", git_email], cwd=str(dest))

        # Create .gitignore
        gitignore = dest / ".gitignore"
        gitignore.write_text("# Skill package\n*.skill\n# Python\n__pycache__/\n*.pyc\n")

        run(["git", "add", "-A"], cwd=str(dest))

        # Check if there are changes to commit
        status = run(["git", "status", "--porcelain"], cwd=str(dest))
        if not status.stdout.strip():
            return {
                "success": True,
                "repo": html_url,
                "message": "No changes to push — repository is up to date.",
                "repo_created": repo_created,
                "clone_url": clone_url,
                "html_url": html_url,
            }

        msg = commit_msg or f"Update {skill_name} skill"
        run(["git", "commit", "-m", msg], cwd=str(dest))

        # Configure remote with token auth
        remote_url = clone_url.replace(
            "https://", f"https://x-access-token:{token}@"
        )
        run(["git", "remote", "add", "origin", remote_url], cwd=str(dest), check=False)
        run(["git", "remote", "set-url", "origin", remote_url], cwd=str(dest))

        # Push (force if repo already existed to overwrite auto-init)
        push_cmd = ["git", "push"]
        if not repo_created:
            push_cmd.append("--force")
        push_cmd += ["-u", "origin", default_branch]
        try:
            run(push_cmd, cwd=str(dest))
        except subprocess.CalledProcessError as e:
            err = (e.stderr or e.stdout or str(e))[:500]
            return {"success": False, "error": f"git push failed: {err}", "html_url": html_url}

    return {
        "success": True,
        "repo": html_url,
        "message": "Skill pushed successfully." if not repo_created else "Repository created and skill pushed.",
        "repo_created": repo_created,
        "clone_url": clone_url,
        "html_url": html_url,
        "owner": owner,
        "skill_name": skill_name,
    }


def _copy_dir(src: Path, dst: Path):
    """Copy directory contents from src to dst."""
    import shutil
    for item in src.iterdir():
        s = src / item.name
        d = dst / item.name
        if s.is_dir():
            shutil.copytree(str(s), str(d), dirs_exist_ok=True)
        else:
            shutil.copy2(str(s), str(d))


def main():
    parser = argparse.ArgumentParser(
        description="Push an OpenClaw skill to GitHub"
    )
    parser.add_argument("skill_dir", help="Path to the skill directory")
    parser.add_argument("--repo-name", "-n", help="GitHub repo name (defaults to skill directory name)")
    parser.add_argument("--description", "-d", default="", help="Repository description")
    parser.add_argument("--private", "-p", action="store_true", help="Make repository private")
    parser.add_argument("--token", "-t", help="GitHub personal access token (or set GITHUB_TOKEN env)")
    parser.add_argument("--commit-msg", "-m", default="", help="Custom commit message")
    parser.add_argument("--json", "-j", action="store_true", help="Output as JSON")

    args = parser.parse_args()

    token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print(json.dumps({"success": False, "error": "No GitHub token found. Set GITHUB_TOKEN env var or pass --token."}))
        sys.exit(1)

    result = push_skill(
        skill_dir=args.skill_dir,
        token=token,
        repo_name=args.repo_name,
        description=args.description,
        private=args.private,
        commit_msg=args.commit_msg,
    )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif result.get("success"):
        print(f"✅ {result.get('message')}")
        print(f"🔗 {result.get('html_url')}")
    else:
        print(f"❌ {result.get('error')}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
