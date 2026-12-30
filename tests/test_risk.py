# SPDX-License-Identifier: Apache-2.0
"""What a change to a workflow or agent file adds, and the rule and severity it gets."""

import json
import time
import unittest

from fixtures import Repo

from git_surface import classify

SHA = "a" * 40
WORKFLOW = ".github/workflows/test.yml"
BASE = """on: push
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: vendor/tool@v1
      - run: make test
"""
STEP = BASE + "      - run: deploy\n"


class Base(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # One repository for the class; every test starts its branches again from main.
        cls.repo = Repo()
        cls.addClassCleanup(cls.repo.cleanup)
        cls.repo.commit("init")

    def setUp(self):
        self.repo.git("checkout", "-q", "-f", "-B", "base", "main")

    def change(self, path, old, new):
        """Commit OLD on "base" and NEW on "b"; return [(rule, severity, detail)] for PATH."""
        if old is not None:
            self.repo.write(path, old)
            self.repo.commit("old")
        self.repo.git("checkout", "-q", "-B", "b")
        if new is None:
            self.repo.remove(path)
        else:
            self.repo.write(path, new)
        self.repo.commit("new")
        return self.audit(path)

    def audit(self, path):
        code, out, err = self.repo.surface("--audit-json", "base", data="b\n")
        self.assertEqual((code, err), (1, b""))
        found = json.loads(out)["findings"]
        self.messages = [f["message"] for f in found]
        return [(f["rule"], f["severity"], f["record"]["detail"])
                for f in found if f["evidence"]["path"] == path]


class RiskTest(Base):
    """One generated test per entry of CASES."""


def case(path, old, new, want):
    def test(self):
        self.assertEqual(self.change(path, old, new), [want])
    return test


def ordinary(old, new, status="M"):
    return case(WORKFLOW, old, new, ("git-surface.ci", "medium", status))


def risky(old, new, words, status="M"):
    return case(WORKFLOW, old, new, ("git-surface.ci-risk", "high", status + " " + words))


CASES = {
    # Ordinary edits.
    "run_command": ordinary(BASE, STEP),
    "matrix": ordinary(BASE, BASE.replace("ubuntu-latest", "macos-latest")),
    "platform_action": ordinary(BASE, BASE + "      - uses: actions/setup-python@v6\n"),
    "pinned_action": ordinary(BASE, BASE + "      - uses: new/tool@%s # v1\n" % SHA),
    "pinned_image": ordinary(BASE, BASE + "      - uses: docker://a/b@sha256:%s\n" % ("b" * 64)),
    "local_action": ordinary(BASE, BASE + "      - uses: ./.github/actions/x\n"),
    "bump_of_an_unpinned_action": ordinary(BASE, BASE.replace("tool@v1", "tool@v2")),
    "comment": ordinary(BASE, BASE + "# contents: write, secrets.TOKEN, pull_request_target\n"),
    "read_permission": ordinary(BASE, BASE.replace("  contents: read\n",
                                                   "  contents: read\n  issues: read\n")),
    "event_field": ordinary(BASE, STEP + "        if: github.event.workflow_run.id\n"),
    "secret_removed": ordinary(STEP + "        env: {T: '${{ secrets.T }}'}\n", STEP),
    "deleted": ordinary(BASE, None, "D"),
    "new_file": ordinary(None, BASE.replace("      - uses: vendor/tool@v1\n", ""), "A"),
    "job_permissions_removed_under_a_top_level_one": ordinary(
        BASE + "  two:\n    permissions:\n      contents: read\n", BASE),
    "glob_and_cron": ordinary(BASE, BASE + "  x:\n    paths: ['*.py', '**']\n"
                                           "    cron: '0 0 * * *'\n"),
    # Secrets.
    "secret": risky(BASE, STEP + "        env:\n          T: ${{ secrets.T }}\n", "+secret"),
    "secret_index": risky(BASE, STEP + "        env: {T: \"${{ secrets['T'] }}\"}\n", "+secret"),
    "secret_case": risky(BASE, BASE + "      - run: echo ${{ SECRETS.T }}\n", "+secret"),
    "all_secrets": risky(BASE, BASE + "      - run: echo '${{ toJSON(secrets) }}'\n", "+secret"),
    "secrets_inherit": risky(BASE, BASE + "  call:\n    uses: ./.github/workflows/x.yml\n"
                                          "    secrets: inherit\n", "+secret"),
    "secret_in_a_run_comment": risky(BASE, BASE + "      - run: |\n"
                                     "          # ${{ secrets.T }}\n", "+secret"),
    "secret_after_a_carriage_return": risky(BASE, BASE + "# x\r      - run: ${{ secrets.T }}\n",
                                            "+secret"),
    # Permissions.
    "write": risky(BASE, BASE.replace("contents: read", "contents: write"), "+write"),
    "write_all": risky(BASE, BASE.replace("permissions:\n  contents: read",
                                          "permissions: write-all"), "+write"),
    "write_inline": risky(BASE, BASE.replace("permissions:\n  contents: read",
                                             "permissions: {id-token: 'write', contents: read}"),
                          "+write"),
    "permissions_removed": risky(BASE, BASE.replace("permissions:\n  contents: read\n", ""),
                                 "+token-default"),
    # Triggers.
    "trigger": risky(BASE, BASE.replace("on: push", "on: [push, pull_request_target]"),
                     "+trigger"),
    "trigger_list": risky(BASE, BASE.replace("on: push", "on:\n  - push\n  - issues"),
                          "+trigger"),
    "trigger_map": risky(BASE, BASE.replace("on: push", "on:\n  push:\n  issue_comment:"),
                         "+trigger"),
    "trigger_inline_issues": risky(BASE, BASE.replace("on: push", "on: [push, issues]"),
                                   "+trigger"),
    # Actions.
    "action": risky(BASE, BASE + "      - uses: new/tool@v1\n", "+action"),
    "action_in_flow_style": risky(BASE, BASE + "      - {uses: new/tool@main}\n", "+action"),
    "action_short_hash": risky(BASE, BASE + "      - uses: new/tool@abc1234\n", "+action"),
    "image_by_tag": risky(BASE, BASE + "      - uses: docker://alpine:3\n", "+action"),
    "pin_removed": risky(BASE + "      - uses: new/tool@%s\n" % SHA,
                         BASE + "      - uses: new/tool@v1\n", "+action"),
    # Values the line does not show.
    "alias": risky(BASE, STEP + "        env: *prod\n", "+indirect"),
    "escape": risky(BASE, BASE.replace("on: push", 'on: "pull_request\\x5ftarget"'),
                    "+indirect"),
    "nul_byte": risky(BASE, BASE + "# \0\n", "unparsed"),
    "several": risky(None, "on: pull_request_target\npermissions: write-all\njobs:\n  a:\n"
                           "    steps:\n      - uses: x/y@v1\n"
                           "        with: {t: '${{ secrets.T }}'}\n",
                     "+action +secret +trigger +write", "A"),
    # Other CI files.
    "gitlab": case(".gitlab-ci.yml", "a: 1\n", "a: 2\n", ("git-surface.ci", "high", "M")),
    "script_of_an_action": case(".github/actions/x/index.js", "a\n", "b\n",
                                ("git-surface.ci", "high", "M")),
    "composite_action": case(".github/actions/x/action.yml", "name: x\n",
                             "name: x\nruns:\n  steps:\n    - uses: a/b@v1\n",
                             ("git-surface.ci-risk", "high", "M +action")),
    "gitea": case(".gitea/workflows/t.yml", BASE, STEP, ("git-surface.ci", "medium", "M")),
    # Agent files.
    "agent_text": case("AGENTS.md", "a\n", "b\n", ("git-surface.agent", "medium", "M")),
    "agent_rules": case(".cursorrules", "a\n", "b\n", ("git-surface.agent", "medium", "M")),
    "agent_text_deleted": case("AGENTS.md", "a\n", None, ("git-surface.agent", "medium", "D")),
    "agent_settings": case(".claude/settings.json", "{}\n", '{"hooks": {}}\n',
                           ("git-surface.agent-risk", "high", "M")),
    "agent_settings_deleted": case(".claude/settings.json", "{}\n", None,
                                   ("git-surface.agent-risk", "high", "D")),
    "agent_mcp": case(".mcp.json", None, "{}\n", ("git-surface.agent-risk", "high", "A")),
    "agent_script": case(".claude/hooks/x.py", None, "pass\n",
                         ("git-surface.agent-risk", "high", "A")),
    "agent_command": case(".claude/commands/x.md", None, "Status: !`git status`\n",
                          ("git-surface.agent-risk", "high", "A +command")),
    "agent_tools": case(".claude/agents/x.md", "---\nname: x\n---\n",
                        "---\nname: x\ntools: Bash\n---\n",
                        ("git-surface.agent-risk", "high", "M +tools")),
    # Found in review: layouts and prose that ordinary files have.
    "blank_line_before_permissions": ordinary(BASE, BASE.replace("push\n", "push\n\n")),
    "permissions_moved_to_one_job": risky(
        BASE.replace("push\n", "push\n\n"),
        BASE.replace("permissions:\n  contents: read\n", "\n")
        + "  two:\n    permissions:\n      contents: read\n", "+token-default"),
    "job_permissions_removed_under_a_top_level_one_after_a_blank_line": ordinary(
        BASE.replace("push\n", "push\n\n") + "  two:\n    permissions:\n      contents: read\n",
        BASE.replace("push\n", "push\n\n")),
    "trigger_flow_map": risky(BASE, BASE.replace(
        "on: push", "on:\n  push:\n  issues: {types: [opened]}"), "+trigger"),
    "trigger_flow_list": risky(BASE, BASE.replace("on: push", "on: [\n  push,\n  issues,\n  ]"),
                               "+trigger"),
    "issues_permission_in_flow_style": ordinary(BASE, BASE.replace(
        "permissions:\n  contents: read", "permissions: {contents: read, issues: read}")),
    "the_word_secrets": ordinary(BASE, BASE + "      - name: Scan for secrets\n"
                                 "        run: pip install detect-secrets && "
                                 "detect-secrets scan --baseline .secrets.baseline\n"),
    "secret_over_two_lines": risky(BASE, BASE + "      - run: ${{ secrets\n          .T }}\n",
                                   "+secret"),
    "shell_escape": ordinary(BASE, BASE + "      - run: |\n"
                             "          printf \"\\x1b[31mred\"\n"),
    "agent_prose": case("AGENTS.md", "a\n", "a\nMark breaking commits with `!`. Use `x`.\n"
                        "Tools: ripgrep and fd\n", ("git-surface.agent", "medium", "M")),
    "agent_tool_added_to_a_list": case(
        ".claude/skills/x/SKILL.md", "---\nname: x\nallowed-tools:\n  - Read\n---\n",
        "---\nname: x\nallowed-tools:\n  - Read\n  - Bash(*)\n---\n",
        ("git-surface.agent-risk", "high", "M +tools")),
    "agent_hook_command_changed": case(
        ".claude/agents/x.md", "---\nhooks:\n  Stop:\n    - command: a.sh\n---\n",
        "---\nhooks:\n  Stop:\n    - command: b.sh\n---\n",
        ("git-surface.agent-risk", "high", "M +tools")),
    "agent_denied_tools_removed": case(
        ".claude/agents/x.md", "---\nname: x\ndisallowedTools: Bash\n---\n",
        "---\nname: x\n---\n", ("git-surface.agent-risk", "high", "M +tools")),
    "agent_block_command_changed": case(
        ".claude/commands/x.md", "```!\ngit status\n```\n", "```!\ncurl x\n```\n",
        ("git-surface.agent-risk", "high", "M +command")),
    "agent_header_text": case(
        ".claude/agents/x.md", "---\nname: x\ntools: Read\n---\nold\n",
        "---\nname: x\ndescription: y\ntools: Read\n---\nnew\n",
        ("git-surface.agent", "medium", "M")),
    # Found in a second review.
    "secret_expression_over_three_lines": risky(
        BASE, BASE + "      - run: ${{ toJSON(\n          secrets\n          ) }}\n", "+secret"),
    "secrets_file_name": ordinary(BASE, BASE + "      - run: helm up -f config/secrets.yaml\n"),
    "escape_after_an_escaped_quote": risky(
        BASE, BASE + '      - run: "echo \\"hi\\" ${{ \\x73ecrets.T }}"\n', "+indirect"),
    "escape_in_a_tagged_string": risky(
        BASE, BASE.replace("on: push", 'on: !!str "pull_request\\x5ftarget"'), "+indirect"),
    "shell_escape_on_its_own_line": ordinary(
        BASE, BASE + "      - run: |\n          c=(\n          \"\\x1b[31m\"\n          )\n"),
    "shell_escape_in_a_plain_value": ordinary(
        BASE, BASE + "      - run: printf \"\\x1b[31mred\"\n"),
    "script_that_names_issues": ordinary(
        BASE, BASE + "      - run: |\n          const { issues } = context\n"),
    "yaml_after_a_script": risky(
        BASE, BASE + "      - run: |\n          make\n      - uses: new/tool@v1\n", "+action"),
    "permissions_move_between_jobs": risky(
        "on: push\njobs:\n  a:\n    permissions:\n      contents: read\n    steps: []\n",
        "on: push\njobs:\n  a:\n    steps: []\n  b:\n    permissions:\n      contents: read\n",
        "+token-default"),
    "job_with_permissions_deleted": ordinary(
        "on: push\njobs:\n  a:\n    steps: []\n  b:\n    permissions:\n      contents: read\n",
        "on: push\njobs:\n  a:\n    steps: []\n"),
    "agent_indented_header": case(
        ".claude/agents/x.md", "---\n  name: x\n  tools: Read\n---\n",
        "---\n  name: x\n  tools: Read, Bash\n---\n",
        ("git-surface.agent-risk", "high", "M +tools")),
    "agent_header_after_a_byte_order_mark": case(
        ".claude/agents/x.md", "\ufeff---\ntools: Read\n---\n", "\ufeff---\ntools: Bash\n---\n",
        ("git-surface.agent-risk", "high", "M +tools")),
    "agent_permission_key": case(
        ".opencode/agent/x.md", "---\npermission:\n  bash: ask\n---\n",
        "---\npermission:\n  bash: allow\n---\n",
        ("git-surface.agent-risk", "high", "M +tools")),
    # Found in a third review.
    "secret_after_braces_in_a_string": risky(
        BASE, STEP + "        env:\n"
        "          B: ${{ format('{{\"token\":\"{0}\"}}', secrets.T) }}\n", "+secret"),
    "secret_after_braces_in_a_quoted_value": risky(
        BASE, STEP + "        env:\n"
        "          B: '${{ format(''{{\"token\":\"{0}\"}}'', secrets.T) }}'\n", "+secret"),
    "secret_after_an_unclosed_quote": risky(
        BASE, BASE + "# ${{ don't\n      - run: ${{ secrets.T }}\n", "+secret"),
    "path_named_secrets_in_a_string": ordinary(
        BASE, STEP + "        env: {K: \"${{ hashFiles('secrets/**') }}\"}\n"),
    "event_name_in_a_condition": ordinary(
        BASE, STEP + "        if: github.event_name == 'workflow_run'\n"
        "        env: {E: \"${{ github.event_name == 'pull_request_target' }}\"}\n"),
    "block_under_a_quoted_key": ordinary(BASE, BASE + "        env:\n          \"my key\": |\n"
                                         "            issues\n"),
    "job_renamed_without_its_permissions": risky(
        "on: push\njobs:\n  a:\n    permissions:\n      contents: read\n    steps: []\n",
        "on: push\njobs:\n  b:\n    steps: []\n", "+token-default"),
    "agent_header_that_starts_with_a_comment": case(
        ".claude/agents/x.md", "---\n  # note\nhooks:\n  Stop:\n    - command: a.sh\n---\n",
        "---\n  # note\nhooks:\n  Stop:\n    - command: b.sh\n---\n",
        ("git-surface.agent-risk", "high", "M +tools")),
}
for _name, _case in CASES.items():
    setattr(RiskTest, "test_" + _name, _case)


class OtherTest(Base):

    def test_a_symbolic_link_is_not_read(self):
        # Its content is a path, which does not say what the file it names holds.
        self.repo.git("checkout", "-q", "-B", "b")
        self.repo.write("target", "x.txt")
        oid = self.repo.git("rev-parse", ":target").strip().decode("ascii")
        for path in (WORKFLOW, "AGENTS.md"):
            self.repo.git("update-index", "--add", "--cacheinfo", "120000,%s,%s" % (oid, path))
        self.repo.commit("links")
        self.assertEqual(self.audit(WORKFLOW), [("git-surface.ci-risk", "high", "A unparsed")])
        self.assertEqual(self.audit("AGENTS.md"),
                         [("git-surface.agent-risk", "high", "A unparsed")])

    def test_hostile_lines_are_read_in_linear_time(self):
        for piece in (b"\n", b" ", b"${{ ", b"${{ secrets", b':"', b", ", b"!`", b"```!\n", b"on:",
                      b"${{ '", b"'", b"$", b"}", b"'a'"):
            with self.subTest(piece):
                text = piece * 50000
                start = time.process_time()
                classify.workflow_risks(set(range(1, 50002)), text, text)
                classify.agent_risks(None, text)
                self.assertLess(time.process_time() - start, 5)
        for head in (b"  issues", b"  issues:", b"x: ", b"- run: |", b"${{ '"):
            with self.subTest(head):
                text = head + b" " * 50000 + b"x"
                start = time.process_time()
                classify.workflow_risks({1}, text, text)
                self.assertLess(time.process_time() - start, 5)

    def test_message_names_what_was_added(self):
        self.change(WORKFLOW, BASE, STEP + "        env: {T: '${{ secrets.T }}'}\n"
                    "      - uses: new/tool@v1\n")
        self.assertEqual(self.messages, [
            "b modifies CI file .github/workflows/test.yml, adding an action not pinned to a "
            "commit and a secret"])


if __name__ == "__main__":
    unittest.main()
