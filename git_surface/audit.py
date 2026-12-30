# SPDX-License-Identifier: Apache-2.0
"""--audit-json: one audit result object (format audit-result/1) for a git surface run.

Each finding keeps the --json record unchanged under "record" and adds a rule id, a severity
that follows its class and detail, a one-sentence message and the evidence a reader needs to check it.
"""

import re

from . import __version__
from .classify import ORDINARY, is_agent_text, is_workflow, path_classes

FORMAT = "audit-result/1"

# Per class; see docs/commands.md. Two exceptions: a file named in a CI or hook file (see
# named_severity) and a change to a workflow or agent file (see risk).
SEVERITY = {
    "agent": "high", "ci": "high", "hidden": "high", "hook": "high", "install": "high",
    "deps": "medium", "exec": "medium", "repo": "medium",
}

NOUN = {
    "agent": "agent file", "ci": "CI file", "deps": "dependency file",
    "exec": "build or shell file", "hook": "git hook file", "install": "install file",
    "repo": "repository file",
}

VERB = {"A": "adds", "M": "modifies", "D": "deletes", "T": "changes the type of"}

# What the detail words of a workflow or agent file say was added.
ADDS = {
    "+action": "an action not pinned to a commit",
    "+command": "a command that runs when the file is loaded",
    "+indirect": "a YAML alias or escape that hides a value",
    "+secret": "a secret",
    "+token-default": "a fallback to the default token permissions",
    "+tools": "a change of hooks, MCP servers or tool permissions",
    "+trigger": "a trigger outsiders can set off",
    "+write": "a write permission",
}

_HIDDEN = re.compile(r"\A(.+) line ([1-9][0-9]*)\Z")


# Hidden kinds with their own severity; every other hidden kind is high.
HIDDEN_SEVERITY = {ORDINARY: "low"}
UNCOVERED = " uncovered"  # after a kind: code that is live now, not an added tag
HIDDEN_SEVERITY.update((tag + " external", "medium") for tag in (
    "<details", "<img", "<input", "<picture", "<source", "<svg"))


def _what(found):
    """Name a hidden-content kind as reported in the detail, e.g. "<img" or "U+202E"."""
    if found == "<img external":
        return "an <img> tag showing an image from another server"
    if found.endswith(" external"):
        return "an <%s> tag showing something from another server" % found[1:-9]
    if found == ORDINARY:
        return "HTML a reader can see, or HTML shown as code,"
    if found == "<!--":
        return "an HTML comment"
    if found.startswith("</"):
        return "a closing <%s> tag" % found[2:]
    if found.startswith("<"):
        return "an <%s> tag" % found[1:]
    return "the invisible character %s" % found if ".." not in found else \
        "invisible characters in %s" % found


def message(ref, cls, detail, path):
    """Return one sentence that says what the record means."""
    if cls == "hidden":
        match = _HIDDEN.match(detail)
        if match and match.group(1).endswith(UNCOVERED):
            return "%s may make %s in %s at line %s live: it was shown as code, and the lines " \
                "around it changed" % (ref, _what(match.group(1)[:-len(UNCOVERED)]), path,
                                       match.group(2))
        if match:
            return "%s adds %s to %s at line %s" % (ref, _what(match.group(1)), path,
                                                    match.group(2))
        return "%s adds hidden content to %s: %s" % (ref, path, detail)
    letter, _, rest = detail.partition(" ")
    verb = VERB.get(letter, "changes")
    if rest.startswith("named-in "):
        return "%s %s %s, named in %s %s" % (ref, verb, path, NOUN[cls],
                                             ", ".join(rest.split(" ")[1:]))
    text = "%s %s %s %s" % (ref, verb, NOUN.get(cls, cls + " file"), path)
    if rest == "+x":
        return text + " and makes it executable"
    words = rest.split(" ")
    if cls in ("ci", "agent") and all(word in ADDS for word in words):
        return text + ", adding " + " and ".join(ADDS[word] for word in words)
    if rest:
        return text + (": " if cls == "deps" else " (") + rest + ("" if cls == "deps" else ")")
    return text


# Documentation and image files: a CI or hook file may read them, but they do not run.
DATA_SUFFIXES = (".md", ".markdown", ".mdx", ".rst", ".txt", ".adoc", ".png", ".jpg", ".jpeg",
                 ".gif", ".svg", ".webp", ".ico")


def named_severity(path):
    """Return the severity of a ci or hook record for PATH, a file named in a CI or hook file.

    The file runs only if it is code. A dependency file is medium: the parts of it that run
    when installed (npm install scripts, a pyproject [build-system]) are reported separately
    as install, high. A documentation or image file is low. Anything else is high.
    """
    classes = path_classes(path.encode("utf-8", "surrogateescape"))
    if classes & {"install", "exec"}:
        return "high"
    if "deps" in classes:
        return "medium"
    if path.lower().endswith(DATA_SUFFIXES):
        return "low"
    return "high"


def risk(row):
    """Return (rule suffix, severity) for a ci or agent record, or None for any other.

    A workflow or instruction file that was read and adds nothing listed in ADDS is medium.
    One that adds something, an agent file that is not instruction text, and a file that could
    not be read are high under a rule of their own, so a gate can warn on the first kind only.
    A CI file in a format that is not read stays high under the class's own rule.
    """
    cls, words = row["class"], row["detail"].split(" ")[1:]
    if cls not in ("ci", "agent") or words[:1] == ["named-in"]:
        return None
    path = row["path"].encode("utf-8", "surrogateescape")
    if words or (cls == "agent" and not is_agent_text(path)):
        return "-risk", "high"
    return "", "medium" if cls == "agent" or is_workflow(path) else "high"


def finding(row, commit):
    """Return the audit finding for one --json record; COMMIT is the ref's tip commit id."""
    evidence = {"path": row["path"], "ref": row["ref"], "commit": commit}
    severity = None
    if row["class"] == "hidden":
        match = _HIDDEN.match(row["detail"])
        if match:
            evidence["line"] = int(match.group(2))
            kind = match.group(1)
            severity = HIDDEN_SEVERITY.get(kind[:-len(UNCOVERED)] if kind.endswith(UNCOVERED)
                                           else kind)
    suffix = ""
    judged = risk(row)
    if judged:
        suffix, severity = judged
    return {
        "rule": "git-surface." + row["class"] + suffix,
        "severity": severity or (named_severity(row["path"]) if row["detail"].partition(" ")[2]
                                 .startswith("named-in ") else SEVERITY.get(row["class"], "high")),
        "message": message(row["ref"], row["class"], row["detail"], row["path"]),
        "evidence": evidence,
        "record": row,
    }


def result(name, base, refs, findings, errors):
    """Return the audit result object.

    Args:
        name: The repository's name (its top-level directory).
        base: BASE as given, or None if it was never read.
        refs: The refs given, in order; the target names the ref when there is exactly one.
        findings: Audit findings, in the order of the records.
        errors: Error messages, in the order they were written to stderr.
    """
    target = {"kind": "repository", "name": name}
    if base is not None:
        target["base"] = base
    if len(refs) == 1:
        target["ref"] = refs[0]
    code = 2 if errors else (1 if findings else 0)
    return {
        "format": FORMAT,
        "tool": {"name": "git-surface", "version": __version__},
        "target": target,
        "exit": code,
        "findings": findings,
        "errors": [{"message": m} for m in errors],
    }
