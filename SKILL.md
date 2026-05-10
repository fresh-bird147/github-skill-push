---
name: github-skill-push
description: Push OpenClaw skills to GitHub repositories automatically. Creates repos via GitHub API, commits skill files, and pushes. Use when the user wants to publish/backup/share a skill to GitHub, "upload this skill to GitHub", "push my skill to a repo", "backup skills to GitHub", or "sync skill to GitHub". Works with any local skill directory.
---

# GitHub Skill Push

Push any OpenClaw skill directory to a GitHub repository in one command. Creates the repo if needed, commits all skill files, and pushes.

## Quick Start

```bash
python {baseDir}/scripts/push_skill.py /path/to/skill-dir
```

Result: a GitHub repo named after the skill directory, containing SKILL.md, scripts/, references/, and assets/.

## Prerequisites

- **git** — must be installed and on PATH
- **GitHub token** — set `GITHUB_TOKEN` env var, or pass `--token`

Token needs `repo` scope for private repos, or `public_repo` for public only. Create at: https://github.com/settings/tokens

## Usage

### Basic — push a skill (repo name = skill directory name)

```bash
python {baseDir}/scripts/push_skill.py ~/.openclaw/skills/my-skill
```

### Custom repo name

```bash
python {baseDir}/scripts/push_skill.py ~/.openclaw/skills/my-skill --repo-name openclaw-skill-collection
```

### Private repo

```bash
python {baseDir}/scripts/push_skill.py ~/.openclaw/skills/my-skill --private
```

### With description and custom commit

```bash
python {baseDir}/scripts/push_skill.py ~/.openclaw/skills/my-skill \
  --description "Image recognition skill for OpenClaw" \
  --commit-msg "v1.2.0: Add multi-image support"
```

### JSON output (for programmatic use)

```bash
python {baseDir}/scripts/push_skill.py ~/.openclaw/skills/my-skill --json
```

## What Gets Pushed

| File | Source | Notes |
|------|--------|-------|
| SKILL.md | skill dir root | Required |
| scripts/ | skill dir | All files recursively |
| references/ | skill dir | All files recursively |
| assets/ | skill dir | All files recursively |
| \<name>.skill | skill dir parent | If the packaged .skill file exists |
| README.md | skill dir root | If present |
| .gitignore | Auto-generated | Ignores .skill files, __pycache__ |

## Token Setup

```bash
# Persist in shell profile
export GITHUB_TOKEN="github_pat_..."

# Or set per-skill in openclaw.json:
# "skills": {
#   "github-skill-push": {
#     "env": { "GITHUB_TOKEN": "github_pat_..." }
#   }
# }
```

## Common Scenarios

### Push all installed skills

```bash
for d in ~/.openclaw/skills/*/; do
  python {baseDir}/scripts/push_skill.py "$d"
done
```

### Update an existing skill repo

Just run the same command — the script detects the existing repo, pulls the latest, and pushes new changes.

### Push to a specific GitHub org

Create the repo under a different owner:

```bash
# First create the repo manually, then push to it
python {baseDir}/scripts/push_skill.py ~/.openclaw/skills/my-skill --repo-name my-org/my-skill
```

## Error Handling

| Error | Cause | Fix |
|-------|-------|-----|
| `No SKILL.md found` | Not a valid skill directory | Point to a dir containing SKILL.md |
| `GitHub auth failed` | Bad or expired token | Check GITHUB_TOKEN, verify token scope |
| `Failed to create repo` | Name conflict or rate limit | Try a different repo name, wait for rate limit reset |
| `git push rejected` | Remote has conflicting history | Delete the remote repo and retry |
