# Limitations and security

## What it does not do

- **It does not enforce.** Exit 1 means "something was reported", not "something is wrong". A
  script may stop on it; that is the caller's choice.
- **It does not judge.** There is no score and no model. A reported workflow change may be a
  routine version bump; an unreported change may still be harmful.
- **Rules are by name.** A script under an unlisted name (say `tools/deploy` without the
  executable bit), a CI system not in the list, or a build step defined inside an unlisted file
  is not reported. A file that a CI or hook file calls is
  reported when that file names its path (see [Classes](classes.md)); a path the call builds
  (from a variable, a `working-directory`, or relative to another directory) is not followed.
- **Workflow and agent files are read line by line.** Only the kinds of change listed in
  [Classes](classes.md) raise a workflow edit to `git-surface.ci-risk`. A changed `run:` command, a
  new version of an action already used unpinned, a removed `if:` condition or a self-hosted runner
  does not, and a file written to hide what it uses can avoid the patterns. Such an edit is
  still reported, as `git-surface.ci` or `git-surface.agent`, `medium`: a gate that only warns on `medium` lets it through.
- **Dependencies are named for `package.json`, `requirements*.txt` and `pyproject.toml`
  only.** Other manifests report that they changed, not what was added, removed or
  re-versioned. In `requirements*.txt` and the PEP 621 lists of `pyproject.toml` only `==` pins
  give a version change. `pyproject.toml` is read with a small scanner, not a full TOML parser
  (Python 3.9 has none): dependencies given as dotted keys (`project.dependencies = [...]` at
  the top) or inside an inline `project = {...}` table are not read. Lockfiles are never read.
- **HTML counts as visible by its own tag.** A tag hidden by a class, by a style sheet or by the
  element around it is reported as `html`, `low`, and so are text inside a closed `<details>` and what an `<svg>`
  holds, such as an `<image>` from another server. Which
  tags are code is judged by the rules of CommonMark; a site that shows Markdown by other rules, or
  runs the code in a fenced block, can differ.
- **Hidden HTML is checked in Markdown only**, and only for the tags listed in
  [Classes](classes.md). HTML entities, Markdown link titles, white-on-white styling and
  homoglyphs (look-alike letters) are not checked.
- **Added lines only**, but for a tag that was code and is now live ([Classes](classes.md)). A
  branch that does that with whole code blocks in an unusual layout, or below a backtick without
  its pair in the same paragraph, can go unreported.
  Content that was already on BASE is not reported, even if a branch
  moves it. A deleted file has no added lines, but its path rules still apply (a deleted
  workflow is reported).
- **Renames are not detected.** A renamed file is a deletion and an addition, so its every line
  counts as added.
- **Binary files are skipped** for the content checks. As git does, a file is binary when the
  first 8000 bytes of its new version hold a NUL byte. UTF-16 text has NUL bytes, so it is
  skipped too. A file that is binary but has no NUL byte there is checked as text.
- **Case.** Path rules are case-sensitive except where [Classes](classes.md) says otherwise.

## What it reads and runs

- It runs only `git` (`rev-parse`, `merge-base`, `diff`, `cat-file`), without a shell, with
  `LC_ALL=C`, in the current repository. It never writes to the repository and never runs code
  from it: no hooks, no build, no install. git may not fetch, because that can run commands the
  repository's config names. In a partial clone (`git clone --filter`) with a needed object
  missing, it exits 2; run `git fetch --refetch --no-filter` there first.
- It reads blobs only for `package.json`, `pyproject.toml` and `requirements*.txt`, and for a
  file with a NUL byte on an added line, to see whether it is binary. It parses `package.json`
  with Python's `json` module.
- Repository content reaches the output only as paths and as the ASCII detail field; dependency
  names in the detail are limited to a safe character set. On a terminal, control bytes in a
  ref or path are escaped so a crafted name cannot move the cursor or recolour the screen, and
  so are bidirectional controls, so it cannot reorder what the line shows.
- Git configuration that could change which lines count as added (diff algorithm, prefixes,
  colour, submodule format, inter-hunk context, `.gitattributes` diff settings) is overridden on the command line.
