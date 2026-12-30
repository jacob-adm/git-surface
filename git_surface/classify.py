# SPDX-License-Identifier: Apache-2.0
"""The classes git surface reports, as pure functions of paths, modes and content.

Nothing here runs git. docs/classes.md lists every rule below in prose; keep them together.
"""

import bisect
import collections
import json
import re

# --- Path rules -------------------------------------------------------------------------

# ci: files a CI service runs.
CI_PREFIXES = (b".github/workflows/", b".github/actions/", b".gitea/workflows/",
               b".forgejo/workflows/", b".gitlab/ci/", b".circleci/", b".buildkite/",
               b".woodpecker/", b".azure-pipelines/")
CI_ROOT_FILES = {b".gitlab-ci.yml", b".travis.yml", b"azure-pipelines.yml",
                 b"azure-pipelines.yaml", b"bitbucket-pipelines.yml", b".drone.yml",
                 b".woodpecker.yml", b"appveyor.yml", b".appveyor.yml", b"cloudbuild.yaml",
                 b"cloudbuild.yml", b"action.yml", b"action.yaml"}
CI_NAMES = {b"Jenkinsfile"}

# hook: files a git hook manager runs on a developer's machine.
HOOK_PREFIXES = (b".githooks/", b".husky/")
HOOK_ROOT_FILES = {b".pre-commit-config.yaml", b".pre-commit-hooks.yaml", b"lefthook.yml",
                   b"lefthook.yaml", b".lefthook.yml", b".lefthook.yaml",
                   b"lefthook-local.yml"}

# agent: files a coding agent or an editor runs, or reads as instructions.
AGENT_PREFIXES = (b".claude/", b".cursor/", b".devcontainer/", b".gemini/", b".github/agents/",
                  b".github/copilot/", b".github/hooks/", b".github/instructions/",
                  b".github/skills/")
# Codex and opencode read these folders in every directory from the one they start in upwards.
AGENT_DIRS = {b".agents", b".codex", b".opencode"}
AGENT_ROOT_FILES = {b".mcp.json", b".cursorrules", b".windsurfrules", b".devcontainer.json",
                    b".vscode/tasks.json", b".vscode/mcp.json",
                    b".github/copilot-instructions.md"}
AGENT_NAMES = {b"AGENTS.md", b"AGENTS.override.md", b"CLAUDE.md", b"GEMINI.md", b"opencode.json",
               b"opencode.jsonc"}

# repo: files that change what git fetches, or who must review and what is updated for you.
REPO_ROOT_FILES = {b".gitmodules", b"CODEOWNERS", b".github/CODEOWNERS", b"docs/CODEOWNERS",
                   b".github/dependabot.yml", b".github/dependabot.yaml"}
# A .gitattributes file anywhere is repo only when an added line names a driver: git runs the
# command configured for a filter, diff or merge driver on the matching files.
GITATTRIBUTES = b".gitattributes"
# Drivers that run no command from the repository's configuration: git's own diff and merge
# drivers, and Git LFS, which runs the git-lfs the user installed.
DRIVER_ATTRIBUTES = ("diff", "filter", "merge")
BUILTIN_DRIVERS = {"ada", "bash", "bibtex", "cpp", "csharp", "css", "dts", "elixir", "fortran",
                   "fountain", "golang", "html", "java", "kotlin", "markdown", "matlab", "objc",
                   "pascal", "perl", "php", "python", "ruby", "rust", "scheme", "tex", "text",
                   "binary", "union", "lfs"}
_DRIVER_RE = re.compile(rb"(?:^|\s)(diff|filter|merge)=(\S+)")

# install: code that runs when the project is installed or built as a dependency, or when
# Python starts.
INSTALL_NAMES = {b"setup.py", b"sitecustomize.py", b"usercustomize.py", b"binding.gyp",
                 b"build.rs"}
INSTALL_SUFFIXES = (b".pth", b".start")  # Python 3.15 and later run .start files (PEP 829)
# npm runs these scripts on install, or when a package is installed from git.
NPM_LIFECYCLE = ("preinstall", "install", "postinstall", "preprepare", "prepare", "postprepare",
                 "prepack", "postpack", "prepublish", "dependencies")

# deps: dependency manifests and lockfiles.
DEPS_NAMES = {b"package.json", b"package-lock.json", b"npm-shrinkwrap.json", b"yarn.lock",
              b"pnpm-lock.yaml", b"bun.lock", b"bun.lockb", b"Pipfile", b"Pipfile.lock",
              b"poetry.lock", b"uv.lock", b"pdm.lock", b"pyproject.toml", b"setup.cfg",
              b"constraints.txt", b"Cargo.toml", b"Cargo.lock", b"go.mod", b"go.sum",
              b"Gemfile", b"Gemfile.lock", b"composer.json", b"composer.lock", b"pom.xml",
              b"build.gradle", b"build.gradle.kts", b"gradle.lockfile",
              b"packages.lock.json"}
DEPS_SUFFIXES = (b".gemspec",)

# exec: build and shell files that run commands.
EXEC_NAMES = {b"Makefile", b"makefile", b"GNUmakefile", b"Dockerfile", b"Containerfile",
              b"justfile", b"Justfile", b".envrc", b"docker-compose.yml",
              b"docker-compose.yaml", b"compose.yml", b"compose.yaml"}
EXEC_SUFFIXES = (b".sh", b".bash", b".zsh", b".ps1", b".bat", b".cmd", b".mk", b".dockerfile")
EXEC_MODE = b"100755"

# hidden: Markdown files get the HTML check; every text file gets the character check.
MARKDOWN_SUFFIXES = (b".md", b".markdown", b".mdx")
HTML = re.compile(rb"<!--|<\s*/?\s*(img|picture|source|svg|script|style|iframe|object|embed"
                  rb"|link|meta|base|form|input|details)(?![A-Za-z0-9-])", re.I)

# Invisible and bidirectional characters, as (first, last, label). A range is reported once
# under its label; a single character under its own code point.
HIDDEN_CHARS = (
    (0x200B, 0x200F, None),  # zero-width space, ZWNJ, ZWJ, LRM, RLM
    (0x2060, 0x2064, None),  # word joiner and invisible operators
    (0xFEFF, 0xFEFF, None),  # zero-width no-break space (BOM) after the start of a file
    (0x061C, 0x061C, None),  # Arabic letter mark
    (0x202A, 0x202E, None),  # bidi embeddings and overrides
    (0x2066, 0x2069, None),  # bidi isolates
    (0xE0000, 0xE007F, "U+E0000..U+E007F"),  # tag characters
    (0xE0100, 0xE01EF, "U+E0100..U+E01EF"),  # supplementary variation selectors
    (0xFE00, 0xFE0F, "U+FE00..U+FE0F"),  # variation selectors; see _ordinary_selector
    (0x00AD, 0x00AD, None),  # soft hyphen
    (0x034F, 0x034F, None),  # combining grapheme joiner
    (0x115F, 0x1160, None),  # Hangul choseong and jungseong fillers
    (0x17B4, 0x17B5, None),  # Khmer inherent vowels
    (0x180B, 0x180F, None),  # Mongolian variation selectors and vowel separator
    (0x2028, 0x2029, None),  # line and paragraph separators
    (0x206A, 0x206F, None),  # deprecated format characters
    (0x2800, 0x2800, None),  # Braille pattern blank
    (0x3164, 0x3164, None),  # Hangul filler
    (0xFFA0, 0xFFA0, None),  # halfwidth Hangul filler
    (0xFFF9, 0xFFFB, None),  # interlinear annotation characters
    (0x1BCA0, 0x1BCA3, None),  # shorthand format controls
    (0x1D173, 0x1D17A, None),  # musical symbol formatting characters
)
_HIDDEN_RE = re.compile("[%s]" % "".join(
    "\\U%08x-\\U%08x" % (first, last) for first, last, _ in HIDDEN_CHARS))


def _basename(path):
    """Return the last component of a slash-separated path."""
    return path.rsplit(b"/", 1)[-1]


def path_classes(path):
    """Return the set of classes a changed path is in by its name alone.

    Args:
        path: The path relative to the repository root, bytes.

    Returns:
        A set drawn from "ci", "hook", "agent", "repo", "install", "deps", "exec".
    """
    name = _basename(path)
    lower = name.lower()
    found = set()
    if path.startswith(CI_PREFIXES) or path in CI_ROOT_FILES or name in CI_NAMES:
        found.add("ci")
    if path.startswith(HOOK_PREFIXES) or path in HOOK_ROOT_FILES:
        found.add("hook")
    if (path.startswith(AGENT_PREFIXES) or path in AGENT_ROOT_FILES or name in AGENT_NAMES
            or not AGENT_DIRS.isdisjoint(path.split(b"/")[:-1])):
        found.add("agent")
    if path in REPO_ROOT_FILES:
        found.add("repo")
    if name in INSTALL_NAMES or lower.endswith(INSTALL_SUFFIXES):
        found.add("install")
    if (name in DEPS_NAMES or lower.endswith(DEPS_SUFFIXES)
            or (lower.startswith(b"requirements") and lower.endswith(b".txt"))):
        found.add("deps")
    if (name in EXEC_NAMES or name.startswith(b"Dockerfile.")
            or lower.endswith(EXEC_SUFFIXES)):
        found.add("exec")
    return found


def attribute_drivers(added):
    """Return the sorted driver attributes (diff, filter, merge) set on added lines.

    Args:
        added: [(new line number, line bytes)] of a .gitattributes file.
    """
    found = set()
    for _, text in added:
        if not text.lstrip().startswith(b"#"):
            for attr, value in _DRIVER_RE.findall(text):
                if value.decode("ascii", "replace") not in BUILTIN_DRIVERS:
                    found.add(attr.decode("ascii"))
    return sorted(found)


_SAFE_PATH = re.compile(rb"\A[A-Za-z0-9._/@+-]+\Z")


def named_by(path, configs):
    """Return {class: sorted paths} of the CI and hook files whose text names PATH.

    A path is named when it appears as a whole word, optionally after "./", for example in
    `run: python scripts/helper.py`. Only paths with a "/" or a "." are looked for, so a
    one-word name such as "test" does not match ordinary words.

    Args:
        path: The changed path, bytes.
        configs: {CI or hook file path: its text}, bytes.
    """
    if b"/" not in path and b"." not in path:
        return {}
    pattern = re.compile(rb"(?<![\w./-])(?:\./)?" + re.escape(path) + rb"(?![\w/.-])")
    found = {}
    for config, text in configs.items():
        if config == path or not pattern.search(text):
            continue
        name = config.decode("ascii") if _SAFE_PATH.match(config) else "?"
        for cls in path_classes(config) & {"ci", "hook"}:
            found.setdefault(cls, set()).add(name)
    return {cls: sorted(names) for cls, names in found.items()}


# --- What a workflow or agent file change adds ------------------------------------------
#
# GitHub, Gitea and Forgejo workflow and action files are read line by line; this is not a YAML
# parser. A CI file in any other format is not read, and audit.py keeps it high.

WORKFLOW_DIRS = (b".github/workflows/", b".gitea/workflows/", b".forgejo/workflows/")
YAML_SUFFIXES = (b".yml", b".yaml")
# GitHub's own actions: whoever controls them controls the runner as well.
PLATFORM_ACTIONS = (b"actions/", b"github/")

# An expression, over several lines or not closed, up to a "}}" that is not in a string (whose
# quotes are doubled inside a single-quoted YAML value); and the secrets context in one.
_EXPRESSION = re.compile(rb"\$\{\{(?:[^'}$]|''[^'\n]*''|'[^'\n]*'|'|\}(?!\})|\$(?!\{\{))*")
_STRING = re.compile(rb"'[^'\n]*'")
_SECRETS = re.compile(rb"(?<![\w.-])secrets(?![\w-])", re.I)
_INHERIT = re.compile(rb"(?:^|\bsecrets[\"']?\s*:)\s*[\"']?inherit[\"']?\s*(?:[,}#]|$)")
_WRITE = re.compile(rb"(?:^|:)\s*[\"']?write(?:-all)?[\"']?\s*(?:[,}#]|$)")
# Triggers that run with the repository's token or secrets on something an outsider does.
_TRIGGER = re.compile(rb"(?<![\w.-])(?:pull_request_target|workflow_run|issue_comment"
                      rb"|discussion_comment)(?![\w-])"
                      # Also the names of permissions (issues: read), so only as a list item or
                      # as a key with nothing or a mapping after it.
                      rb"|(?:^|[\[,{])\s*(?:-\s*)?[\"']?(?:issues|discussion)[\"']?\s*"
                      rb"(?:[,\]}]|:\s*\{|(?::\s*)?(?:#.*)?$)"
                      rb"|^[\"']?on[\"']?\s*:.*(?<![\w.-])(?:issues|discussion)(?![\w-])")
# Where an event's name is compared with, not listened to.
_CONDITION = re.compile(rb"^\s*(?:-\s+)*if\s*:.*|\$\{\{(?:(?!\}\}|\$\{\{).)*\}\}")
_USES = re.compile(rb"(?:^|[\s{,-])[\"']?uses[\"']?\s*:\s*[\"']?([^\s\"',}#]+)")
_PINNED = re.compile(rb"@(?:[0-9a-f]{40}|[0-9a-f]{64}|sha256:[0-9a-f]{64})\Z")
# A value this line does not show: a YAML alias, or an escape in a double-quoted string. In a
# value that starts with an ordinary character (run: printf "\x1b") a quote is ordinary text.
_ALIAS = re.compile(rb"(?:^|[:,\[{-])\s*\*[A-Za-z0-9_][\w-]*\s*(?:[,\]}#]|$)")
_ESCAPE = re.compile(rb"\\(?:x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8})")
_PLAIN_VALUE = re.compile(rb"^\s*(?:-\s+)*[\w.-]+\s*:\s+[^\s\"'\[{!&*|>]")
_PERMISSIONS = re.compile(rb"^[ \t]*[\"']?permissions[\"']?[ \t]*:")
_JOBS = re.compile(rb"^[\"']?jobs[\"']?[ \t]*:")
# "run: |" and the like: the deeper lines that follow are text, not YAML.
_BLOCK = re.compile(rb"^([ \t]*(?:-[ \t]+)*)((?:\"[^\"]*\"|'[^']*'|[\w.-]+)[ \t]*:[ \t]*)?"
                    rb"(?:[!&][^\s]*[ \t]+)*[|>][-+0-9]*[ \t]*(?:#.*)?$")


def is_workflow(path):
    """Return True for a workflow or action file whose changes workflow_risks can read."""
    if not path.endswith(YAML_SUFFIXES):
        return False
    return (path.startswith(WORKFLOW_DIRS)
            or _basename(path) in (b"action.yml", b"action.yaml"))


def _indent(line):
    return len(line) - len(line.lstrip(b" \t"))


def _yaml_lines(text):
    """Return [(line number, line)] for the lines of TEXT that are YAML.

    Comments and the text of block scalars (run: |) are left out. A CR ends a line, as in YAML;
    the numbers count LF only, as git does.
    """
    found, block = [], None
    for number, whole in enumerate((text or b"").split(b"\n"), 1):
        for line in whole.split(b"\r"):
            if not line.strip():
                continue
            if block is not None and _indent(line) > block:
                continue
            block = None
            if line.lstrip().startswith(b"#"):
                continue
            found.append((number, line))
            match = _BLOCK.match(line)
            if match:
                # With a key, the text is deeper than the key; without, than the last dash.
                prefix = match.group(1)
                block = len(prefix) if match.group(2) else len(prefix.rstrip()) - 1
    return found


def _unpinned_actions(lines):
    """Return the names of the actions and reusable workflows used at a tag, branch or nothing.

    Left out: a path in this repository (./) and the platform's own actions.
    """
    found = set()
    for _, line in lines:
        for ref in _USES.findall(line):
            if not (ref.startswith((b"./",) + PLATFORM_ACTIONS) or _PINNED.search(ref)):
                found.add(ref.split(b"@", 1)[0])
    return found


def _permissions(lines):
    """Return (True if permissions are set for the whole workflow, {job: True if it sets any})."""
    top, jobs, depth, job = False, {}, None, None
    in_jobs = False
    for _, line in lines:
        indent = _indent(line)
        sets = _PERMISSIONS.match(line) is not None
        if indent == 0:
            top = top or sets
            in_jobs = _JOBS.match(line) is not None
        elif in_jobs:
            depth = indent if depth is None else depth
            if indent <= depth:
                job = line.split(b":", 1)[0].strip(b" \t\"'")
                jobs[job] = False
            elif sets:
                jobs[job] = True
    return top, jobs


def _adds_secret(numbers, text):
    """Return True if an expression that uses the secrets context has a line in NUMBERS."""
    line, pos = 1, 0
    for match in _EXPRESSION.finditer(text):
        line += text.count(b"\n", pos, match.start())
        pos = match.start()
        text_of = match.group(0)
        # Text in a string ('secrets/**') is not the context. A string that is not closed on
        # its line cannot be told from what follows it, so then nothing is left out.
        if not any(part.count(b"'") % 2 for part in text_of.split(b"\n")):
            text_of = _STRING.sub(b"", text_of)
        if _SECRETS.search(text_of):
            last = line + match.group(0).count(b"\n")
            if any(number in numbers for number in range(line, last + 1)):
                return True
    return False


def workflow_risks(numbers, old_text, new_text):
    """Return the detail words for what a change to a workflow or action file adds.

    "+action": an action or reusable workflow not pinned to a commit, that was not used
    unpinned before. "+indirect": a value the line does not show. "+secret": a secret.
    "+token-default": a job's token falls back to the repository's default permissions.
    "+trigger": a trigger outsiders can set off. "+write": a write permission.

    Args:
        numbers: The set of added line numbers in NEW_TEXT.
        old_text: The old content (bytes), or None if the file is new.
        new_text: The new content, bytes.
    """
    found = set()
    old, new = _yaml_lines(old_text), _yaml_lines(new_text)
    # Expressions are expanded everywhere, also in the text and comments of a run: block.
    if _adds_secret(numbers, new_text):
        found.add("+secret")
    for number, line in new:
        if number not in numbers:
            continue
        for word, pattern in (("+secret", _INHERIT), ("+write", _WRITE), ("+indirect", _ALIAS)):
            if pattern.search(line):
                found.add(word)
        if _TRIGGER.search(_CONDITION.sub(b"", line)):
            found.add("+trigger")
        if b'"' in line and _ESCAPE.search(line) and not _PLAIN_VALUE.match(line):
            found.add("+indirect")
    if _unpinned_actions(new) - _unpinned_actions(old):
        found.add("+action")
    (was_top, was), (top, now) = _permissions(old), _permissions(new)
    # A new job without permissions may be an old one renamed, if one that had them is gone.
    gone = any(sets and job not in now for job, sets in was.items())
    if not top and any(not sets and (was_top or was.get(job, gone)) for job, sets in now.items()):
        found.add("+token-default")
    return sorted(found)


# Agent files that are only read as instructions. Any other agent file can run something.
AGENT_TEXT_SUFFIXES = MARKDOWN_SUFFIXES + (b".mdc", b".txt")
AGENT_TEXT_NAMES = {b".cursorrules", b".windsurfrules"}
# In a command, skill or subagent file: a shell command run when it is loaded, inline or as a
# block, and the header keys that set hooks, MCP servers or what the agent may do.
_AGENT_INLINE = re.compile(rb"(?:^|(?<=\s))!`[^`\n]+`", re.M)
_AGENT_BLOCK = re.compile(rb"^[ \t]*```![^\n]*\n(.*?)(?:^[ \t]*```|\Z)", re.M | re.S)
_AGENT_KEY = re.compile(rb"\s*[\"']?(?:hooks|(?:dis)?allowed-?tools|tools|mcp-?servers"
                        rb"|permissions?(?:-?mode)?)[\"']?\s*:", re.I)


def is_agent_text(path):
    """Return True for an agent file that holds instructions, not settings or code."""
    return path.lower().endswith(AGENT_TEXT_SUFFIXES) or _basename(path) in AGENT_TEXT_NAMES


def _agent_commands(text):
    """Return the shell commands an agent runs when it loads the file."""
    return set(_AGENT_INLINE.findall(text)) | set(_AGENT_BLOCK.findall(text))


def _agent_tools(text):
    """Return the header lines (between the first two "---") under a key _AGENT_KEY names."""
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != b"---":
        return []
    found, inside, depth = [], False, None
    for line in lines[1:]:
        if line.rstrip() == b"---":
            break
        if not line.strip() or line.lstrip().startswith(b"#"):
            continue
        depth = _indent(line) if depth is None else depth
        # A deeper line or a list item belongs to the key above it. A header written as one
        # {...} mapping is compared whole.
        if _indent(line) <= depth and not line.lstrip().startswith(b"-"):
            inside = line.lstrip().startswith(b"{") or _AGENT_KEY.match(line) is not None
        if inside:
            found.append(line.rstrip())
    return found


def agent_risks(old_text, new_text):
    """Return the detail words for what a change to an agent instruction file adds.

    "+command": a command run on loading that the old version did not have. "+tools": a header
    key for hooks, MCP servers or tools that differs, removed ones included, as an agent
    without a tools key may use every tool.

    Args:
        old_text: The old content (bytes), or None if the file is new.
        new_text: The new content, bytes.
    """
    old_text, new_text = (re.sub(rb"\A\xef\xbb\xbf", b"", text or b"").replace(b"\r\n", b"\n")
                          for text in (old_text, new_text))
    found = []
    if _agent_commands(new_text) - _agent_commands(old_text):
        found.append("+command")
    if _agent_tools(new_text) != _agent_tools(old_text):
        found.append("+tools")
    return found


def became_executable(old_mode, new_mode):
    """Return True if a file's mode is executable now and was not before (or is new)."""
    return new_mode == EXEC_MODE and old_mode != EXEC_MODE


def is_markdown(path):
    """Return True if the path names a Markdown file, by extension, case-insensitively."""
    return path.lower().endswith(MARKDOWN_SUFFIXES)


# --- Content rules ----------------------------------------------------------------------

def hidden_findings(path, added, new_text=None):
    """Return {kind: first line number} for hidden content on added lines.

    Args:
        path: The path, bytes; Markdown files also get the HTML check.
        added: [(new line number, line bytes)] in line order.
        new_text: A function returning the whole new file, bytes or None. It is called only
            when a Markdown file has a tag, to tell a tag shown as code from a live one.

    Returns:
        A dict from a kind ("<script", "html", "<!--", "U+202E", or a range label) to the line
        number of its first occurrence.
    """
    found = {}
    markdown = is_markdown(path)
    shown = None  # the parts of the file shown as code, once a tag needs them
    for number, line in added:
        if markdown:
            read = 0  # the end of the last visible tag: a tag inside it was read with it
            for match in HTML.finditer(line):
                tag = match.group(1)
                kind = "<" + tag.decode("ascii").lower() if tag else "<!--"
                if tag:
                    if shown is None:
                        shown = _markdown_code((new_text() if new_text else None) or b"")
                    if _covered(shown.get(number, ()), match.start(), len(line)):
                        kind = ORDINARY
                    elif b"/" in match.group(0):
                        kind = ORDINARY if kind in _SHOWN or kind == "<img" else kind
                    elif kind == "<img":
                        kind = _img_kind(line[match.end():])
                    elif kind in _SHOWN:
                        if kind in found or match.start() < read:
                            continue
                        rest = line[match.end():match.end() + _TAG_LIMIT]
                        kind = _shown_kind(kind, rest)
                        if kind == ORDINARY:
                            read = match.end() + _TAG_END.match(rest).end()
                found.setdefault(kind, number)
        text = line.decode("utf-8", "replace")
        for match in _HIDDEN_RE.finditer(text):
            code = ord(match.group(0))
            # A byte-order mark as the very first character of a file is ordinary.
            if code == 0xFEFF and number == 1 and match.start() == 0:
                continue
            if _ordinary_selector(text, match.start()) or _emoji_joiner(text, match.start()):
                continue
            found.setdefault(_char_kind(code), number)
    return found


# One kind for all HTML a reader can see: a file has one such record, whatever it adds.
ORDINARY = "html"

# Tags that show something and run nothing; the other tags of HTML are always reported.
_SHOWN = {"<picture", "<source", "<svg", "<input", "<details"}
_TAG_LIMIT = 2000
_TAG_END = re.compile(rb"""(?:[^"'>]|"[^"]*"|'[^']*')*>""")
# Hidden by its style or size, in HTML or in the style object of an MDX tag.
_HIDING = re.compile(
    rb"""display['"]?\s*:\s*['"]?none|visibility['"]?\s*:\s*['"]?hidden"""
    rb"""|(?<![-\w])(?:max-)?(?:opacity|width|height)['"]?\s*[:=]\s*[{'"]*\s*0+(?:\.0*)?(?![.\d])"""
    # A style or type that cannot be read here: a variable, an entity, an escape, a comment.
    rb"""|(?<![-\w:])(?:style\s*=\s*\{\s*[^{\s]|type\s*=\s*\{)|\{\s*\.\.\."""
    rb"""|(?<![-\w:])(?:style|type)\s*=\s*(?:"[^"]*(?:[&\\]|/\*)|'[^']*(?:[&\\]|/\*)|[^\s"'>]*[&\\])""", re.I)
# An address on another server, or one written so that it cannot be read here.
_REMOTE = re.compile(rb"""(?:\A|[\s"'=,{`(])(?:[a-z][a-z0-9+.-]*:)?//"""
                     rb"""|\\|&(?:#|sol|bsol|colon|tab|newline)""", re.I)


_XMLNS = re.compile(rb"""xmlns(?::\w+)?\s*=\s*(?:"[^"]*"|'[^']*')""", re.I)


def _shown_kind(kind, rest):
    """Return the hidden kind for a tag in _SHOWN, from REST, the bytes after its name.

    KIND itself (reported high) when the tag is hidden, runs a script (an on... attribute), has
    attributes that cannot be read here or does not end on its line; KIND + " external" for one
    that names another server, from which the reader's viewer fetches; otherwise ORDINARY.
    """
    end = _TAG_END.match(rest)
    # In MDX a ">" may stand inside {braces}, so the tag goes on after it.
    if not end or end.group(0).count(b"{") != end.group(0).count(b"}"):
        return kind
    attrs = [(name.lower(), value.strip(b"\"'").strip().lower())
             for name, value in _ATTR.findall(end.group(0))]
    if _HIDING.search(end.group(0)) or any(
            name == b"hidden" or name.startswith(b"on") or (name, value) == (b"type", b"hidden")
            for name, value in attrs):
        return kind
    if any(_REMOTE.search(value) for name, value in attrs
           if name in (b"src", b"srcset", b"href", b"xlink:href", b"style")) or (
               # The value of an MDX expression is not split into attributes.
               b"{" in end.group(0) and _REMOTE.search(_XMLNS.sub(b"", end.group(0)))):
        return kind + " external"
    return ORDINARY


def uncovered_findings(old, new, added):
    """Return {kind + " uncovered": line} for tags on unchanged lines that were code and are now live.

    A change to the lines around a tag, such as removing a fence, can do that. OLD and NEW are
    the whole file before and after, bytes; ADDED is the set of new line numbers. Where the new
    file cannot be read with certainty, a tag is reported only if the change removed a fence line
    or added an odd number of them: adding a whole block above old code is ordinary.
    """
    if not HTML.search(new):
        return {}

    def tags(text, shown):
        for number, line in enumerate(text.split(b"\n"), 1):
            starts = [m.start() for m in HTML.finditer(line) if m.group(1)]
            if starts:
                spans = shown.get(number, ())
                yield number, line, tuple(_covered(spans, at, len(line)) for at in starts)

    def fences(text):
        return collections.Counter(line.strip() for line in text.split(b"\n")
                                   if _FENCE_LIKE.match(line))

    before = {}
    for _, line, covered in tags(old, _markdown_code(old)):
        before.setdefault(line, set()).add(covered)
    live = set()
    lines = [(number, line) for number, line, covered in tags(new, _markdown_code(new, live))
             if number not in added and line in before and covered not in before[line]
             and not all(covered)]
    if any(number not in live for number, _ in lines):
        was, now = fences(old), fences(new)
        if not was - now and (sum(now.values()) - sum(was.values())) % 2 == 0:
            lines = [(number, line) for number, line in lines if number in live]
    return {kind + " uncovered": number
            for kind, number in hidden_findings(b"x.md", lines, lambda: new).items()
            if kind.startswith("<") and kind != "<!--"}


def _covered(spans, start, length):
    """Return True if START is in one of the sorted SPANS of a line of LENGTH bytes."""
    at = bisect.bisect_right(spans, (start, length))
    return bool(at) and start < spans[at - 1][1]


_FENCE = re.compile(rb"\A( {0,3})(`{3,}|~{3,})(.*)\Z", re.S)
# Anything that may open or close a fence, also in a list or a quote.
_FENCE_LIKE = re.compile(rb"\A(?:[\s>*+-]|[0-9]+[.)])*(?:~~~|`{3,}[^`]*\Z)")
_BLOCK_START = re.compile(rb"```|~~~|<")
_HTML_START = re.compile(rb"\A\s*<[A-Za-z/!?]")
# HTML blocks that a blank line ends: these tags, or any tag alone on its line. A line that only
# begins with another tag is a paragraph.
_HTML_BLOCK = re.compile(
    rb"\A\s*</?(?:(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup"
    rb"|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]"
    rb"|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option"
    rb"|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?=[\s/>]|\Z)"
    rb"|[a-z][^<>]*>\s*\Z)", re.I)
# HTML blocks that a blank line does not end; the second also in a list or a quote.
_RAW_START = re.compile(rb"\A {0,3}<(?:(script|pre|style|textarea)(?![A-Za-z0-9-])|!--)", re.I)
_OTHER_RAW = re.compile(rb"\A(?:[\s>*+-]|[0-9]+[.)])*<(?:\?|!|(?:script|pre|style|textarea)"
                        rb"(?![A-Za-z0-9-]))", re.I)
# Backticks, and what can make a later backtick mean something else: a backslash, a tag or
# autolink, a link whose address does not plainly end before the next backtick, and a bare URL
# that runs into one.
# From the "<" of such a block, when it also ends on its line.
_CLOSED = re.compile(rb"<(?:!--.*-->|[a-z].*</(?:script|pre|style|textarea)>)", re.I | re.S)
_TICKS_OR_TAG = re.compile(rb"""`+|\\|<(?=[A-Za-z/!?])|\]:|\]\((?![^`()<"'\\]{0,500}\))"""
                           rb"""|(?:://|www\.)(?=[^\s<`]{0,300}`|[^\s<`]{301})""", re.I)
_BOM = b"\xef\xbb\xbf"


def _markdown_code(text, live=None):
    """Return {line number: [(start, end)]}, the parts of a Markdown file shown as code.

    Fenced blocks, and code spans that begin and end on one line. When it is not certain that a
    part is code, it is left out, so that a tag in it is still reported:

    - until the next blank line, after backticks that do not pair up on their line, a tag, a
      backslash, an unusual link, or a span with "|", which may be two table cells;
    - to the end of the file, once it is not certain which mark opens a fence and which closes
      it: a missed opening mark would make the text after the closing one look like code.

    The numbers of the lines that are certainly not in a fence, and whose first tag is certainly
    not in a code span, are added to the set LIVE, if given.
    """
    live = set() if live is None else live
    html = False  # in a block of HTML that a blank line ends
    known = None  # the code found before it was no longer certain what is code
    ticks = False  # after a backtick in this paragraph that may open a code span
    code = {}
    fence = None  # (indent, character, length) of the open fence
    raw = None    # what ends the open block of raw HTML
    unsure = False
    if text.startswith(_BOM) and _BLOCK_START.search(text.split(b"\n", 1)[0]):
        return code  # parsers differ on whether the first line opens a block
    for number, line in enumerate(text.split(b"\n"), 1):
        if b"\r" in line[:-1] or b"\f" in line or b"\v" in line:
            break  # a line end in Markdown, or a space here and not in Markdown
        blank = not line.strip()
        if fence:
            indent, char, length = fence
            mark = _FENCE.match(line)
            if not blank and not line.startswith(b" " * indent):
                break  # the end of the list the fence is in, or a line of the fence
            if (mark and mark.group(2)[:1] == char and len(mark.group(2)) >= length
                    and not mark.group(3).strip()):
                fence = None
            elif line.strip()[:length] == char * length and not line.strip().strip(char):
                break  # in a list a closing mark may be indented further
            else:
                code[number] = [(0, len(line))]
            continue
        if blank and not raw:
            unsure = html = ticks = False
            continue
        mark = _FENCE.match(line)
        if (raw or html) and _FENCE_LIKE.match(line):
            # Text in a block of HTML, but a fence in MDX: read on only for LIVE.
            if known is None:
                known, code = code, {}
        elif _FENCE_LIKE.match(line):
            if unsure or not mark or b"|" in line:
                break
            fence = (len(mark.group(1)), mark.group(2)[:1], len(mark.group(2)))
            continue
        if raw or html:
            live.add(number)
        if raw:
            if raw in line.lower():
                raw, unsure = None, True
            continue
        start = _RAW_START.match(line)
        other = None if start else _OTHER_RAW.match(line)
        if other and not _CLOSED.match(line, line.index(b"<")):
            if not ticks:
                live.add(number)
            break
        if start:
            live.add(number)
            raw = b"</" + start.group(1).lower() if start.group(1) else b"-->"
            if raw in line.lower():
                raw = None
            unsure = True
            continue
        if not unsure and _HTML_BLOCK.match(line):
            html = True
            live.add(number)
        if unsure or _HTML_START.match(line):
            spans, unsure = [], True
        else:
            spans, unsure = _code_spans(line)
        if not ticks:
            tag, tick = HTML.search(line), line.find(b"`")
            if not unsure or tick < 0 or (tag and tag.start() < tick):
                live.add(number)
            ticks = unsure and tick >= 0
        if spans:
            code[number] = spans
    return code if known is None else known


def _code_spans(line):
    """Return ([(start, end)] of the code spans in LINE, True if the rest is not certain)."""
    spans = []
    marks = list(_TICKS_OR_TAG.finditer(line))
    ends = {}  # run length -> positions in MARKS, last first
    for i in range(len(marks) - 1, -1, -1):
        if marks[i].group(0)[:1] == b"`":
            ends.setdefault(len(marks[i].group(0)), []).append(i)
    i = 0
    while i < len(marks):
        run = marks[i].group(0)
        if run[:1] != b"`":
            return spans, True
        later = ends[len(run)]
        while later and later[-1] <= i:
            later.pop()
        if not later:
            return spans, True
        start, end = marks[i].end(), marks[later[-1]].start()
        if b"|" in line[start:end]:
            return spans, True
        spans.append((start, end))
        i = later[-1] + 1
    return spans, False


_ATTR = re.compile(rb"""([A-Za-z_:][-A-Za-z0-9_:.]*)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?""")
_ZERO = re.compile(rb"\A\s*0+(?:\.0*)?\s*(?:px)?\s*\Z")
_HIDING_STYLE = re.compile(rb"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.\d])"
                           rb"|(?:width|height)\s*:\s*0(?![.\d])", re.I)


def _img_kind(rest):
    """Return the hidden kind for an <img> tag, from REST, the bytes after "<img" on its line.

    "<img" (reported high): the image is sized zero or styled hidden, its URL has a scheme
    other than http(s) or data, it has no src, or the tag cannot be read on this line.
    "<img external": an image on another server. A query string does not raise it: a URL
    committed to the repository is fixed text anyone can read, so it carries no secret, and
    status badges use query strings.
    ORDINARY: an image in the repository (a relative path) or inline (data:).
    """
    end = rest.find(b">")
    if end < 0:
        return "<img"
    attrs = {}
    for name, value in _ATTR.findall(rest[:end]):
        value = value[1:-1] if value[:1] in (b'"', b"'") else value
        attrs.setdefault(name.lower(), value)
    if (b"hidden" in attrs or _HIDING_STYLE.search(attrs.get(b"style", b""))
            or any(_ZERO.match(attrs[k]) for k in (b"width", b"height") if k in attrs)):
        return "<img"
    src = attrs.get(b"src")
    if src is None:
        return "<img"
    src = src.strip()
    if re.match(rb"(?i)\A(?:[a-z][a-z0-9+.-]*:)?//", src):
        return "<img external"
    if re.match(rb"(?i)\A[a-z][a-z0-9+.-]*:", src) and not src.lower().startswith(b"data:"):
        return "<img"
    return ORDINARY


def _ordinary_selector(text, index):
    """Return True for a lone variation selector U+FE00..U+FE0F that follows a character
    other than ASCII or another selector, as in an emoji (U+2764 U+FE0F) or a CJK variant.

    A selector after ASCII, or a run of two or more, has no visible effect: that is how text
    is hidden in an otherwise ordinary line, so it is reported.
    """
    code = ord(text[index])
    if not 0xFE00 <= code <= 0xFE0F:
        return False
    before = text[index - 1] if index else ""
    after = text[index + 1] if index + 1 < len(text) else ""

    def selector(ch):
        # Either block of variation selectors counts as part of a run.
        return bool(ch) and (0xFE00 <= ord(ch) <= 0xFE0F or 0xE0100 <= ord(ch) <= 0xE01EF)

    if not before or ord(before) < 0x80 or selector(before) or selector(after):
        return False
    return True


# Code points that start an emoji: pictographs, symbols and the few older characters that
# have an emoji form. Used only to tell a joiner inside an emoji from one in ordinary text.
_EMOJI = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x2300, 0x23FF), (0x2B00, 0x2BFF),
          (0x2190, 0x21FF), (0x2934, 0x2935), (0x3030, 0x3030), (0x303D, 0x303D),
          (0x3297, 0x3297), (0x3299, 0x3299), (0x00A9, 0x00A9), (0x00AE, 0x00AE),
          (0x203C, 0x203C), (0x2049, 0x2049), (0x2122, 0x2122), (0x2139, 0x2139))


def _emoji_joiner(text, index):
    """Return True for a zero-width joiner U+200D between two emoji, as in U+1F468 U+200D
    U+1F373 (one "cook" glyph). An emoji presentation selector U+FE0F may stand before it.

    A joiner next to ordinary text, or at either end of a line, has no visible effect, so it
    is reported.
    """
    if ord(text[index]) != 0x200D:
        return False
    before = index - 1
    if before >= 0 and ord(text[before]) == 0xFE0F:
        before -= 1
    after = index + 1

    def emoji(i):
        return 0 <= i < len(text) and any(a <= ord(text[i]) <= b for a, b in _EMOJI)

    return emoji(before) and emoji(after)


def _char_kind(code):
    """Return the report label for a hidden character: its code point or its range."""
    for first, last, label in HIDDEN_CHARS:
        if first <= code <= last and label:
            return label
    return "U+%04X" % code


def build_system_touched(new_text, added_numbers):
    """Return True if an added line of pyproject.toml lies in its [build-system] table.

    Tables are tracked line by line from their `[name]` headers; this is not a TOML parser.

    Args:
        new_text: The new file content, bytes.
        added_numbers: The set of added line numbers.
    """
    table = b""
    for number, line in enumerate(new_text.split(b"\n"), 1):
        header = re.match(rb"\s*\[\[?\s*([^\]\s]+)\s*\]", line)
        if header:
            table = header.group(1)
        if number in added_numbers and (table == b"build-system"
                                        or table.startswith(b"build-system.")):
            return True
    return False


# Names and versions printed in a detail field: printable, no spaces, so each stays one word.
# A name starts with a letter, digit or @, so "-name" (removed) cannot be misread; a version
# may not contain "->", which separates the old version from the new.
_SAFE_NAME = re.compile(r"\A[A-Za-z0-9@][A-Za-z0-9@/._~-]*\Z")
_SAFE_VERSION = re.compile(r"\A(?!.*->)[A-Za-z0-9@/._~^<>=*+:!-]+\Z")
# One == pin, optionally followed by an environment marker, a line continuation or options
# such as --hash.
_PIN = re.compile(r"\A==\s*([^\s,;=\\]+)\s*(?:[;\\].*|--.*)?\Z")


def dependency_changes(old, new):
    """Return the detail words for two {name: version or None} maps.

    "+name" for each added name, "-name" for each removed one, then "name old->new" for each
    name whose version changed while both versions are known. Each group is sorted. A name or
    version with characters outside the safe sets is left out.
    """
    names = sorted(name for name in set(old) | set(new) if _SAFE_NAME.match(name))
    words = ["+" + name for name in names if name not in old]
    words += ["-" + name for name in names if name not in new]
    for name in names:
        before, after = old.get(name), new.get(name)
        if (name in old and name in new and before != after
                and all(isinstance(v, str) and _SAFE_VERSION.match(v) for v in (before, after))):
            words.append("%s %s->%s" % (name, before, after))
    return words


def _load_json(text):
    """Return the JSON object in TEXT, {} for an absent file, or None if it is not one."""
    if text is None:
        return {}
    try:
        data = json.loads(text.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def package_json_changes(old_text, new_text):
    """Compare two versions of a package.json.

    Args:
        old_text: The old content (bytes), or None if the file is new.
        new_text: The new content (bytes), or None if the file was deleted.

    Returns:
        (dependency detail words, changed lifecycle script keys), both sorted lists; or
        (None, None) if either side is not a JSON object.
    """
    old, new = _load_json(old_text), _load_json(new_text)
    if old is None or new is None:
        return None, None

    def deps(data):
        # A name in several sections takes its version from the first section listing it.
        found = {}
        for key in ("dependencies", "devDependencies", "optionalDependencies",
                    "peerDependencies"):
            section = data.get(key)
            if isinstance(section, dict):
                for name, version in section.items():
                    found.setdefault(name, version)
        return found

    def scripts(data):
        section = data.get("scripts")
        return section if isinstance(section, dict) else {}

    old_scripts, new_scripts = scripts(old), scripts(new)
    changed = [key for key in NPM_LIFECYCLE if old_scripts.get(key) != new_scripts.get(key)]
    return dependency_changes(deps(old), deps(new)), sorted(changed)


def _normalise(name):
    """PEP 503 normalisation, so "Foo_Bar" and "foo-bar" are the same project."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement(line):
    """Return (normalised name, == pin or None) for one requirement, or None if it names none."""
    line = line.strip()
    # Options (-r, -e, --hash, ...) and URLs are not names.
    match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*", line)
    if not match or line.startswith("-") or re.match(r"[A-Za-z0-9+.-]+://", line):
        return None
    pin = _PIN.match(line[match.end():])
    return _normalise(match.group(1)), pin.group(1) if pin else None


def _requirements(text):
    """Return {normalised project name: == pin or None} for a requirements file.

    The first line naming a project wins.
    """
    found = {}
    if text is None:
        return found
    for line in text.decode("utf-8", "replace").splitlines():
        req = _requirement(line.split("#", 1)[0])
        if req:
            found.setdefault(*req)
    return found


# --- pyproject.toml ---------------------------------------------------------------------
#
# Python 3.9 has no TOML parser, so the tables that list dependencies are read with a small
# scanner: table headers line by line, and each value as TOML strings, arrays and inline tables.

_TOML_TABLE = re.compile(r"\s*\[(\[?)\s*([^\]]*?)\s*\]\]?\s*(?:#.*)?\Z")
_TOML_KEY = re.compile(r"\s*(\"[^\"]*\"|'[^']*'|[A-Za-z0-9_.-]+)\s*=\s*")
_TOML_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'')


def _table_name(raw):
    """Return a table header's dotted name with quotes and spaces around its parts removed."""
    parts = re.findall(r'"([^"]*)"|\'([^\']*)\'|([^.\s"\']+)', raw)
    return ".".join(next((p for p in part if p), "") for part in parts)


def _toml_value(lines, i, start):
    """Return (value text, index of the line after it) for the value starting at lines[i][start:].

    An array may span lines; brackets inside strings and comments are not counted.
    """
    text, depth, quote = "", 0, None
    while i < len(lines):
        line = lines[i][start:]
        start = 0
        j = 0
        while j < len(line):
            ch = line[j]
            if quote:
                if ch == "\\" and quote == '"':
                    j += 1
                elif ch == quote:
                    quote = None
            elif ch in "\"'":
                quote = ch
            elif ch == "#":
                line = line[:j]
                break
            elif ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            j += 1
        text += line + "\n"
        i += 1
        if depth <= 0:
            break
    return text, i


def _array_strings(value):
    """Return the strings directly in a TOML array, skipping those inside inline tables."""
    found, depth, pos = [], 0, 0
    for match in _TOML_STRING.finditer(value):
        depth += value.count("{", pos, match.start()) - value.count("}", pos, match.start())
        pos = match.end()
        if depth == 0:
            found.append(match.group(1) if match.group(1) is not None else match.group(2))
    return found


def _poetry_version(value):
    """Return the version of a Poetry dependency: a string, or the version key of a table."""
    value = value.strip()
    match = (re.match(r"\{.*?\bversion\s*=\s*(\"[^\"]*\"|'[^']*')", value)
             or re.match(r"(\"[^\"]*\"|'[^']*')", value))
    return match.group(1)[1:-1] if match else None


def _is_poetry_table(name):
    """Return True for a Poetry table that lists dependencies."""
    return (name in ("tool.poetry.dependencies", "tool.poetry.dev-dependencies")
            or re.match(r"tool\.poetry\.group\.[^.]+\.dependencies\Z", name) is not None)


def pyproject_dependencies(text):
    """Return {normalised name: == pin, Poetry version or None} from a pyproject.toml.

    Read: `dependencies` in [project], every list in [project.optional-dependencies] and
    [dependency-groups] (PEP 621 and PEP 735; `include-group` entries are not names), and
    Poetry's [tool.poetry.dependencies], [tool.poetry.dev-dependencies] and
    [tool.poetry.group.NAME.dependencies] (the `python` key is not a dependency). The first
    entry naming a project wins.
    """
    found = {}
    if text is None:
        return found
    lines = text.decode("utf-8", "replace").split("\n")
    table, i = "", 0
    while i < len(lines):
        header = _TOML_TABLE.match(lines[i])
        if header:
            # An array of tables ([[x]]) lists no dependencies here.
            table = "" if header.group(1) else _table_name(header.group(2))
            i += 1
            continue
        key = _TOML_KEY.match(lines[i])
        if not key or not table:
            i += 1
            continue
        name = key.group(1).strip("\"'")
        value, i = _toml_value(lines, i, key.end())
        if ((table == "project" and name == "dependencies")
                or table in ("project.optional-dependencies", "dependency-groups")):
            for item in _array_strings(value):
                req = _requirement(item)
                if req:
                    found.setdefault(*req)
        elif _is_poetry_table(table) and name.lower() != "python":
            found.setdefault(_normalise(name), _poetry_version(value))
    return found


def pyproject_changes(old_text, new_text):
    """Return the dependency detail words for two versions of a pyproject.toml."""
    return dependency_changes(pyproject_dependencies(old_text), pyproject_dependencies(new_text))


def requirements_changes(old_text, new_text):
    """Return the dependency detail words for two versions of a requirements file.

    A version change is reported only when both versions pin the project with one `==`.
    """
    return dependency_changes(_requirements(old_text), _requirements(new_text))
