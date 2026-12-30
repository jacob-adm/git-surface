# Classes

The list is fixed. A path is in a class because of its name, its mode or the lines a branch
adds to it; nothing is guessed from what the code does. Path rules match the path relative to
the repository root; "anywhere" means the file name in any directory.

## ci: what a CI service runs

- Anything under `.github/workflows/`, `.github/actions/`, `.gitea/workflows/`,
  `.forgejo/workflows/`, `.gitlab/ci/`, `.circleci/`, `.buildkite/`, `.woodpecker/`,
  `.azure-pipelines/`.
- At the root: `.gitlab-ci.yml`, `.travis.yml`, `azure-pipelines.yml`, `azure-pipelines.yaml`,
  `bitbucket-pipelines.yml`, `.drone.yml`, `.woodpecker.yml`, `appveyor.yml`, `.appveyor.yml`,
  `cloudbuild.yaml`, `cloudbuild.yml`, `action.yml`, `action.yaml`.
- Anywhere: `Jenkinsfile`.

Detail: the status letter, then, for a GitHub, Gitea or Forgejo workflow (`.yml` or `.yaml` under
their `workflows/` directory) or an `action.yml` or `action.yaml`, one word for each kind of thing
the change adds, for example `M +secret +write`:

- `+action`: an action, reusable workflow or `docker://` image that is not pinned to a full commit
  id or digest, and that the old version did not already use unpinned. A path in the repository
  (`./`) and the platform's own `actions/` and `github/` actions are left out;
- `+indirect`: a value the line does not show, a YAML alias (`*name`) or an escape such as `\x5f`
  in a double-quoted string;
- `+secret`: a use of the `secrets` context, or `secrets: inherit`;
- `+token-default`: `permissions` removed, so that the token of a job falls back to the
  repository's default permissions;
- `+trigger`: `pull_request_target`, `workflow_run`, `issue_comment`, `discussion_comment`, `issues`
  or `discussion`, which run with the repository's token on something an outsider does;
- `+write`: a permission set to `write`, or `write-all`.

All but `+action` and `+token-default` are read from the added lines, so a line that already held a
secret and is edited or moved counts. The file is read line by line, not parsed as YAML; the text of
a block such as `run: |` is searched for secrets only. A symbolic
link, a change of type or a binary file is `unparsed`, for example `A unparsed`. No word means none
of these was found, not that the change is harmless: a changed `run:` command is not named.

## hook: what a git hook manager runs on a developer's machine

- Anything under `.githooks/` or `.husky/`.
- At the root: `.pre-commit-config.yaml`, `.pre-commit-hooks.yaml`, `lefthook.yml`,
  `lefthook.yaml`, `.lefthook.yml`, `.lefthook.yaml`, `lefthook-local.yml`.

Detail: the status letter.

## agent: what a coding agent or an editor runs, or reads as instructions

- Anything under `.claude/` (settings, hooks, commands, subagents, skills), `.cursor/` (rules and
  MCP servers), `.gemini/` (settings, hooks, commands, subagents, skills) or `.devcontainer/`
  (commands run when the container is created).
- Anything under `.github/hooks/`, `.github/agents/`, `.github/skills/`, `.github/instructions/` or
  `.github/copilot/` (GitHub Copilot).
- Anything in a folder named `.codex/` (Codex settings, hooks, subagents), `.agents/` (skills, read
  by several agents) or `.opencode/` (opencode plugins, commands, agents, skills), at any depth:
  these agents read the folder in each directory from the one they start in upwards.
- At the root: `.mcp.json`, `.cursorrules`, `.windsurfrules`, `.devcontainer.json`,
  `.vscode/tasks.json` (tasks can run when the folder is opened), `.vscode/mcp.json`,
  `.github/copilot-instructions.md`.
- Anywhere: `AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, `GEMINI.md`, `opencode.json`,
  `opencode.jsonc`.

The paths for Codex, Gemini CLI, opencode and GitHub Copilot come from each vendor's documentation,
read on 23 December 2026. In the 30 newest merged pull requests of each of 100 public repositories
(2,970 in all), the paths added on that date (`.gemini/`, the `.github/` folders, the folders at any
depth, `AGENTS.override.md` and the `opencode` files) give 17 pull requests an extra `agent` record;
12 of them had none before.

Detail: the status letter, then, for instruction text (`.md`, `.markdown`, `.mdx`, `.mdc`, `.txt`,
`.cursorrules`, `.windsurfrules`), one word for each kind of thing the change adds:

- `+command`: a shell command the agent runs when it loads the file (`` !`command` `` or a
  ```` ```! ```` block) that the old version did not have;
- `+tools`: a difference in what the header (between the first two `---` lines) sets for hooks,
  MCP servers or tool permissions (`hooks`, `tools`, `allowed-tools`, `disallowed-tools`,
  `mcpServers`, `permission`, `permissionMode`). Removing one counts: an agent without `tools` may use them all.

A symbolic link, a change of type or a binary file is `unparsed`.

## repo: what git fetches or runs, and who reviews

- At the root: `.gitmodules` (where each submodule is fetched from).
- `CODEOWNERS`, `.github/CODEOWNERS`, `docs/CODEOWNERS` (who must review), and
  `.github/dependabot.yml`, `.github/dependabot.yaml` (what is updated automatically).
  Detail: the status letter.
- `.gitattributes`, anywhere, when an added line sets a `diff`, `filter` or `merge` attribute to a
  driver (`*.py filter=x`): git runs the command configured for that driver on the matching
  files. Lines that start with `#` are not read. Drivers that run no command from the
  repository's configuration are left out: `lfs` (Git LFS) and git's own drivers (`python`,
  `golang`, `cpp` and the other built-in diff drivers, and `text`, `binary`, `union`). Detail: the status letter and each attribute
  set, for example `M filter`.

## install: what runs when the project is installed or built, or when Python starts

- Anywhere: `setup.py`, `sitecustomize.py`, `usercustomize.py`, `binding.gyp` (npm builds it on
  install), `build.rs` (Cargo runs it on build), and any `*.pth` or
  `*.start` file (Python 3.15 and later run the entry points a `.start` file names).
  Detail: the status letter.
- `pyproject.toml` when an added line is inside its `[build-system]` table (the build backend
  and its requirements). Detail: `M [build-system]` (or `A`).
- `package.json` when one of the npm scripts `preinstall`, `install`, `postinstall`, `preprepare`,
  `prepare`, `postprepare`, `prepack`, `postpack`, `prepublish` or `dependencies` (run after
  `npm install` changes `node_modules`) is added, changed or removed. Detail: the status letter
  and each such script, for example `M scripts.postinstall`.
- `package.json` when either version is not a JSON object (or is nested too deeply for Python's
  JSON parser), so its scripts cannot be compared. A submodule at a manifest path has no content
  to read and counts as an empty file.
  Detail: the status letter and `unparsed`, for example `M unparsed`.

## deps: dependency manifests and lockfiles

- Anywhere: `package.json`, `package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock`,
  `pnpm-lock.yaml`, `bun.lock`, `bun.lockb`, `Pipfile`, `Pipfile.lock`, `poetry.lock`,
  `uv.lock`, `pdm.lock`, `pyproject.toml`, `setup.cfg`, `constraints.txt`, `Cargo.toml`,
  `Cargo.lock`, `go.mod`, `go.sum`, `Gemfile`, `Gemfile.lock`, `composer.json`,
  `composer.lock`, `pom.xml`, `build.gradle`, `build.gradle.kts`, `gradle.lockfile`,
  `packages.lock.json`, any `*.gemspec`, and any `requirements*.txt`.

Detail: the status letter, then, where the file is cheap to read, one word for each added or
removed dependency and two for each version change:

- `+NAME`: a dependency the old version did not have (every one, for a new file);
- `-NAME`: a dependency the new version no longer has (every one, for a deleted file);
- `NAME OLD->NEW`: a dependency both versions have, whose version changed.

They come in that order, `+` words, then `-` words, then version changes, each group sorted by
name, for example `M +left-pad -lodash express 4.18.2->4.19.2`. Which files are read:

- `package.json`: names in `dependencies`, `devDependencies`, `optionalDependencies` and
  `peerDependencies`. A name in several of them takes its version from the first in that
  order. Any change of the version string is a version change, so a range shows as written
  (`^1.0.0->^1.2.0`).
- `requirements*.txt`: project names, normalised (lower case, runs of `-_.` as `-`). A version
  change is reported only when both versions pin the project with a single `==` (an
  environment marker, a trailing `\` or options such as `--hash` may follow the pin); a change
  to or from a range shows no version words. The first line naming a project counts. Option
  lines (`-r`, `-e`, ...) and URL lines are skipped.
- `pyproject.toml`: `dependencies` in `[project]` and every list in
  `[project.optional-dependencies]` and `[dependency-groups]`, read as requirements are (an
  `include-group` entry is not a name); and Poetry's `[tool.poetry.dependencies]`,
  `[tool.poetry.dev-dependencies]` and `[tool.poetry.group.NAME.dependencies]`, where any change
  of a version string is a version change and the `python` key is not a dependency.

A name must start with a letter, a digit or `@` and contain only `A-Z a-z 0-9 @ / . _ ~ -`; a
version may contain only those and `^ < > = * + : !`, and not `->`. Other names, and version
changes with other versions (a range with spaces, a version that is not a string), are left out
of the detail, so every word is printable ASCII without spaces. Other manifests and every
lockfile report the status letter only.

To list the version changes as `NAME TAB OLD TAB NEW`, one per line, for a tool that fetches a
package by name and version (such as `release-drift fetch`):

```sh
git surface main < refs | awk -F'\t' '$2 == "deps" {
    n = split($3, w, " ")
    for (i = 2; i < n; i++) if (w[i] !~ /^[+-]/ && w[i+1] ~ /->/) {
        split(w[i+1], v, "->"); print w[i] "\t" v[1] "\t" v[2]; i++
    }
}'
```

A pinned requirement gives exact versions; a `package.json` range must be resolved to a version
first.

## exec: build and shell files, and files that become executable

- Anywhere: `Makefile`, `makefile`, `GNUmakefile`, `Dockerfile`, `Dockerfile.*`,
  `Containerfile`, `justfile`, `Justfile`, `.envrc`, `docker-compose.yml`,
  `docker-compose.yaml`, `compose.yml`, `compose.yaml`, and files ending in `.sh`, `.bash`,
  `.zsh`, `.ps1`, `.bat`, `.cmd`, `.mk` or `.dockerfile` (case-insensitive).
- Any file whose mode becomes `100755` (executable): a new executable file, or a mode change.

Detail: the status letter, then ` +x` if the file became executable, for example `A +x` or
`M +x`.

## hidden: content a human reader may not see

Only lines the branch adds are checked; a removed line is never reported. There is one exception: a
tag on an unchanged line of a Markdown file that was shown as code and is now live, because the
branch changed the lines around it, for example by removing a fence. Its detail says `uncovered`, as
in `<script uncovered line 3`. Where the new file cannot be read with certainty (see below), this is
reported only when the branch removes a fence line or adds an odd number of them. A file is treated as
binary and not checked when, as git decides, the first 8000 bytes of its new version hold a NUL
byte; a NUL byte further on does not stop the checks.

- In Markdown files (`*.md`, `*.markdown`, `*.mdx`, case-insensitive): an HTML comment `<!--`,
  or an opening or closing tag `img`, `picture`, `source`, `svg`, `script`, `style`, `iframe`,
  `object`, `embed`, `link`, `meta`, `base`, `form`, `input` or `details`, in any case. HTML a
  reader can see is reported once per file, as `html`; see below.
- In every text file, these characters:
  - zero-width and directional marks: U+200B to U+200F, U+2060 to U+2064, U+FEFF (except as
    the first character of a file), U+061C. A zero-width joiner U+200D between two emoji, as in
    U+1F468 U+200D U+1F373 (one "cook" glyph), is ordinary text and is not reported;
  - bidirectional embeddings, overrides and isolates: U+202A to U+202E, U+2066 to U+2069;
  - tag characters U+E0000 to U+E007F, reported as one kind, `U+E0000..U+E007F`;
  - supplementary variation selectors U+E0100 to U+E01EF, reported as one kind,
    `U+E0100..U+E01EF`;
  - variation selectors U+FE00 to U+FE0F, reported as one kind, `U+FE00..U+FE0F`, when one
    follows an ASCII character or the start of a line, or when two or more stand together. A
    single selector after any other character, as in an emoji such as U+2764 U+FE0F, is
    ordinary text and is not reported;
  - other characters that show nothing: U+00AD soft hyphen, U+034F combining grapheme joiner,
    U+115F to U+1160 and U+3164 and U+FFA0 Hangul fillers, U+17B4 to U+17B5 Khmer inherent
    vowels, U+180B to U+180F Mongolian variation selectors and vowel separator, U+2028 to U+2029
    line and paragraph separators, U+206A to U+206F deprecated format characters, U+2800
    Braille pattern blank, U+FFF9 to U+FFFB interlinear annotation, U+1BCA0 to U+1BCA3
    shorthand format controls, U+1D173 to U+1D17A musical formatting characters.

An `<img>` tag is reported by where its image is and whether a reader can see it. An image a
reader cannot see can track who opens the page; an image on another server makes the reader's
viewer fetch from that server. A URL committed to the repository is fixed text anyone can read,
so a query string in it is not treated as data leaving (status badges use them):

- `html`: a relative path (an image in the repository) or an inline `data:` image;
- `<img external`: an image on another server, with or without a query string;
- `<img`: anything else: an image sized zero (`width` or `height` 0) or hidden (`hidden`, or a
  style with `display: none`, `visibility: hidden`, `opacity: 0` or a zero width or height),
  another URL scheme, no `src`, or a tag not closed on its line.

A file has one `html` record for all the HTML it adds that a reader can see, at the first line
that has any:

- an image in the repository, as above;
- `picture`, `source`, `svg`, `input` and `details`, and their closing tags. Such a tag keeps its
  own record, for example `<svg`, when it is hidden (as an `<img>` can be, or `type="hidden"`),
  has an `on...` attribute, has a style, type or attributes that cannot be read there (an entity, a
  variable, `{...props}` or a `>` inside braces), or is not closed on its line within 2,000 bytes.
  One whose `src`, `srcset`, `href` or `style` names another server is reported as `external`, for
  example `<source external`;
- any listed tag shown as code: in a fenced block, or in a code span that begins and ends on one
  line. When it is not certain that text is code, its tags are reported as live: in a paragraph
  where backticks do not pair up on a line, after a tag, a backslash, an unusual link or a URL that
  runs into a backtick, and in the rest of the file after a fence whose opening or closing mark is
  not plain, such as one that is indented by more than three spaces, has a `|` after it, stands in a list item's first
  line or a quote, or follows such a paragraph without a blank line.

A comment is always reported as `<!--`, also in code. `script`, `style`, `iframe`, `object`,
`embed`, `link`, `meta`, `base` and `form` outside code are always reported by name.

Detail: what was found and the line, in the new file, of its first occurrence, for example
`<img line 12`, `html line 5`, `<!-- line 3` or `U+202E line 40`. A file has one line per
kind found.

U+200D (zero-width joiner) is part of many emoji, so an added emoji can be reported. That is
expected: the report says what is there, not whether it is harmful.

## Files a CI or hook file names

A changed file that is not itself a CI or hook file is also reported as `ci` or `hook` when a
CI or hook file, at the merge base or on the ref, names its path: as a whole word, optionally
after `./`, as in `run: python scripts/helper.py` or `entry: ./tools/check.py`. Only paths that
contain a `/` or a `.` are looked for. Detail: the status letter, `named-in` and the files that
name it, for example `M named-in .github/workflows/test.yml`. With `--audit-json`, its severity
follows what the named file is (see [Commands](commands.md)): a dependency file is `medium`, a
documentation or image file `low`, anything else `high`.
