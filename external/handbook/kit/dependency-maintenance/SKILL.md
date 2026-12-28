---
name: dependency-maintenance
description: Works through the open Renovate pull requests of a repository, fixes red checks and takes over major versions, releases of the organisation and lockfile maintenance. Use when asked for the Renovate run, for dependency maintenance or to go through update pull requests.
---

# Dependency maintenance run

Renovate merges routine updates by itself once the check gate is green; this run takes care of the
rest. The rules are in `external/handbook/agents/dependencies.md` (DEP-2) and
`external/handbook/agents/git.md` (GIT-3). Push and merge only as far as the handbook and the task
allow you to; otherwise prepare the change and hand it over.

## 1. Take stock

```sh
gh pr list --search "head:renovate/" \
  --json number,title,headRefName,author,isCrossRepository,statusCheckRollup
gh issue list --search "Dependency Dashboard in:title"
```

Only a pull request that the organisation's own update service opened from a branch of this
repository (`isCrossRepository` is false) belongs to this run. Anyone can name a branch of a fork
`renovate/…`: leave such a one for an ordinary review.

Sort the pull requests by kind: routine (minor, patch, digest, pin), major, security fix, release of
the organisation, lockfile maintenance. Read the whole Dependency Dashboard: a release of the
organisation (`own-releases`) under "Rate-Limited", "Pending Status Checks" or "Awaiting Schedule"
has no pull request yet; tick its box only when the task asks for it.

## 2. Work through them, one at a time

| Kind | What to do |
| --- | --- |
| Routine, green | nothing, Renovate merges it on its next run in the schedule; take it over if the repository has automatic merging off or someone committed on the branch |
| Routine, red | read the log (`gh run view <id> --log-failed`); if the main branch already has the fix, tick the rebase box in the pull request, otherwise fix the cause on the branch or report it |
| Major | only when someone asked for it; read the release notes, adapt the code, run the whole gate |
| Security fix | first of all, and like its kind; report a major at once instead of waiting |
| Release of the organisation | read its changelog, do what the section Migration asks, run the whole gate |
| Lockfile maintenance | run the whole gate; if it fails, find the package that causes it |

- A red or missing check is never a reason to merge, and no check is weakened to turn green. When CI
  is down, the whole gate runs locally on the branch instead (REL-3).
- In a repository that steers live systems, every update gets an independent review first (WORK-3).
- Once someone committed on a branch, Renovate neither updates nor merges it any more.

## 3. Take over

Squash, and name the commit that you checked, so that GitHub refuses the merge when the branch has moved
since. For an unchanged branch, that is enough:

```sh
gh pr view <number> --json headRefOid --jq .headRefOid   # before the check
gh pr merge <number> --squash --match-head-commit <sha>
```

A fix of your own goes into the message, or it is lost with the branch:

```sh
gh pr merge <number> --squash --match-head-commit <sha> \
  --subject "fix(deps): update <package> to <version> and <fix>" \
  --body "<what the fix changes and why>"
```

## 4. Hand over

Name for every pull request its kind, the result and what is open, such as "#13, lockfile
maintenance: red, `bar` 2.1 breaks two tests, waits for a decision".
