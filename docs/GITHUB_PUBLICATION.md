# GitHub publication

Publish the current Platform source from a reviewed branch based on the latest `main`. Keep local runtime state and deployment archives outside the public repository. The exporter is a privacy check, not a replacement for Git history or a method of force-pushing a new repository root.

## Before publishing

1. Check the local branch, working tree, remote `main`, open pull requests and CI status. Do not assume `main` contains the latest release source.
2. Review the complete diff against `origin/main`, including untracked files. Confirm Platform, Studio and Windows versions independently.
3. Keep `artifacts/`, `releases/`, media, browser profiles, Docker images, deployment reports, WordPress installation data, secrets, databases, and backups out of Git. Root ignore rules exclude generated `artifacts/` and `releases/` from Git and Docker contexts.
4. Run the repository's checker against working files, index and history. Never print credential values into logs. A detected credential in a commit history must be rotated with its consumers; deleting the current file does not make history safe.

```sh
python scripts/check_repository_secrets.py --index --history
```

## Clean-source export

The export lets you inspect what a new public source snapshot would contain without modifying the current repository, its index or history. Use a new output directory outside the repository:

```sh
python scripts/export_github_source.py --output ../ABOODVIDEO-source-review
```

The exporter follows `.gitignore`, refuses symlinks, checks publishable files for credentials, and creates an empty Git repository. Review its file list and run clean-checkout build/tests there. Do not use this empty repository to replace public history.

## Branch, commit and pull request

Create an update branch from the verified local RC4 history, which must descend from the remote `main` being updated. Stage source and documentation deliberately; never use a blanket add before checking ignored/untracked content.

```sh
git switch -c release/1.1.8-final3-rc4
git diff --check
git status --short
git diff --cached --stat
```

After CI and the clean-source checks pass, create a structured commit, push the branch, and open a pull request to `main`. Preserve all existing commits. Do not force-push, rewrite public history or push directly to `main`. Merge only if branch rules and required checks permit it. Record the pull request, commit and Actions result in the release report.

## GitHub Release

Do not commit installers, Docker image archives, source/media acceptance bundles or private deployment reports. Publish only reviewed release notes and assets intentionally approved for public distribution, with SHA-256 checksums. State the exact tests run and known installer/signing limitations. Do not call a pull request merge a GitHub Release unless a tagged Release is separately created.
