# SPDX-License-Identifier: Apache-2.0
"""HTML in Markdown: what a reader can see is one low record per file, the rest stays high."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

from git_surface import classify

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def kinds(text, path=b"a.md"):
    """Return {kind: line} for a file whose every line is added."""
    text = text.encode("utf-8")
    lines = list(enumerate(text.split(b"\n"), 1))
    return classify.hidden_findings(path, lines, lambda: text)


class Visible(unittest.TestCase):
    def test_visible_tags_are_one_record(self):
        self.assertEqual(kinds('a\n<details>\n<summary>x</summary>\n</details>\n<img src="a.png">\n'
                               '<picture><source srcset="b.png"></picture>\n'
                               '<svg viewBox="0 0 1 1" stroke-width="0"></svg>\n<input type="checkbox">'),
                         {"html": 2})

    def test_tags_that_hide_or_run_keep_their_name(self):
        for tag in ("<details hidden>", '<svg style="display:none">', "<svg style={{display: 'none'}}>",
                    '<svg style="display&#58;none">', "<svg style={s}>", "<details {...p}>",
                    '<svg width="0">', "<svg height={0}>", '<svg opacity="0">', '<svg style="max-height:0">',
                    '<input type="hidden" value="x">', "<input TYPE=text type=hidden>",
                    '<svg onload="x()">', '<details ontoggle="x()">', '<svg title=">" hidden>',
                    '<svg height="0.0">', '<svg style="opacity: 0.0">', '<input type="hid&#100;en">',
                    '<svg style="display:/**/none">', '<input type={"hidden"}>', "<input type={`hidden`}>",
                    '<input value={a => b} type="hidden">', "<svg a={()=>1} onClick={x}>",
                    '<svg/style="display&#58;none">', '<svg class="a"style="display&#58;none">',
                    "<svg", '<svg title="', "<svg " + "a " * 1100 + ">"):
            with self.subTest(tag=tag[:60]):
                name = "<" + tag[1:].split()[0].split("/")[0]
                self.assertEqual(kinds(tag), {name: 1})

    def test_hidden_tag_inside_a_visible_one(self):
        self.assertEqual(kinds("<svg><svg hidden></svg></svg>"), {"html": 1, "<svg": 1})
        self.assertEqual(kinds('<svg title="<script>">'), {"html": 1, "<script": 1})

    def test_source_from_another_server(self):
        for url in ("https://e.example/x.png", "//e.example/x.png", "a.png, https://e.example/x 2x"):
            with self.subTest(url=url):
                self.assertEqual(kinds('<source srcset="%s">' % url), {"<source external": 1})

    def test_other_tags_from_another_server(self):
        for tag in ('<input type="image" src="https://e.example/p.gif">', '<source srcset="&#47;&#47;e.example/p">',
                    '<svg style="background:url(https://e.example/p)">', '<source srcset="/\\e.example/p">'):
            with self.subTest(tag=tag):
                self.assertEqual(kinds(tag), {tag.split()[0] + " external": 1})
        for tag in ('<source srcSet={dark ? "https://e.example/a" : "b"}>', '<source srcSet={ "https://e.example/p" }>',
                    "<svg style={{ backgroundImage: 'url(https://e.example/p)' }}>"):
            with self.subTest(tag=tag):
                self.assertEqual(kinds(tag), {tag.split()[0] + " external": 1})
        self.assertEqual(kinds('<svg xmlns="http://www.w3.org/2000/svg" a={b}>'), {"html": 1})
        self.assertEqual(kinds('<svg xmlns="http://www.w3.org/2000/svg" opacity="0.5">'), {"html": 1})

    def test_active_tags_and_comments_keep_their_name(self):
        for name in ("script", "style", "iframe", "object", "embed", "link", "meta", "base", "form"):
            with self.subTest(name=name):
                self.assertEqual(kinds("x <%s>" % name), {"<" + name: 1})
                self.assertEqual(kinds("x </%s>" % name), {"<" + name: 1})
        self.assertEqual(kinds("<!-- x -->"), {"<!--": 1})


class Code(unittest.TestCase):
    def test_code_is_ordinary(self):
        for text in ("`<script>`", "a `<base URL>/x` b `<style>`", "``a ` <script>``",
                     "[a](b.md) and `<script>`", "```html\n<script>\n```", "~~~\n<script>\n\n<form>\n~~~",
                     "1. a\n\n   ```\n   <script>\n   ```", "````\n```\n<script>\n````",
                     "```\r\n<script>\r\n```\r\n", "| `<script>` | b |"):
            with self.subTest(text=text):
                self.assertEqual(set(kinds(text)), {"html"})

    def test_live_tags_that_look_like_code(self):
        """Each is live HTML in a CommonMark or GitHub Markdown parser."""
        for text in ("a ` b\n` <script> `", "\\`<script>`", "<div>\n`<script>`",
                     '<a title="`"><script>`', "| a | b |\n|---|---|\n| ` | <script> ` |", "[x](`) <script>`",
                     "```\na\n```\n<script>", "``` a`b\n<script>",
                     "- a\n\n  ```\n<script>", "- ```\n\n  x\n  ```\n  <script>",
                     "> ```\n> a\n> ```\n<script>", "a `b\n```\nx\n\ny\n```\n<script>",
                     "- a\n\n    ```\n  ```\n  <script>\n", "- a\n\n  ```\n```\n```\n<script>",
                     "<pre>\n\n```\n</pre>\n<script>", "    <pre>\n\n<!--</pre>\n\n```\n1. a\n\n<script>",
                     "- <!--\n\n  ```<script>```", "<?\n\n```\n?>\n<script>", "<?-->\n\n```\n<script>",
                     "`\r\r<script> `", "1. a\n\n   ```\n   x\n    ```\n\n   <script>",
                     "- a\n\n  ~~~\n  x\n     ~~~\n\n  <script>", "https://a.example/`<script>`",
                     "www.a.example/`<script>`", "```\nx\n```\f\ny\n```\n<script>",
                     "<div>\n\f\n```\n<script>\n```", "\ufeff```\nx\n\ny\n```\n<script>",
                     "\ufeff- ```\n\n  x\n\n  ```\n  <script>", "  ```\ncode\n\n```\n<script>"):
            with self.subTest(text=text):
                self.assertIn("<script", kinds(text))

    def test_code_made_live_by_a_change_around_it(self):
        old = b"a\n\n```\n<script>\n<details>\n<!-- x -->\n```\n"
        for new, added in ((b"a\n\n<script>\n<details>\n<!-- x -->\n", set()),
                           (b"a\n\n```\n```\n<script>\n<details>\n<!-- x -->\n```\n", {4}),
                           (b"<b>\n```\n<script>\n<details>\n<!-- x -->\n```\n", {1})):
            with self.subTest(new=new):
                found = classify.uncovered_findings(old, new, added)
                self.assertEqual(list(found), ["<script uncovered"])
        self.assertEqual(classify.uncovered_findings(old, b"b\n\n" + old, {1, 2}), {})
        self.assertEqual(classify.uncovered_findings(b"<script>\n", b"x\n<script>\n", {1}), {})

    def test_code_block_split_around_a_tag(self):
        """Plain fences on both sides of the line: none removed, an even number added."""
        for line in (b"Paste <script>alert(1)</script> here\n", b"- <script>x</script>\n",
                     b"a <b>b</b> <script>\n", b"<script>\n", b"see <form> or `x\n"):
            with self.subTest(line=line):
                old = b"```html\na\n" + line + b"b\n```\n"
                new = b"```html\na\n```\n\n" + line + b"\n```html\nb\n```\n"
                found = classify.uncovered_findings(old, new, {3, 4, 6, 7})
                self.assertEqual(list(found.values()), [5])
        old = b"```\na\n<script>\nb\n```\n"
        new = b"```\na\n```\ntext <i>x</i>\n<script>\n```\nb\n```\n"
        self.assertEqual(classify.uncovered_findings(old, new, {3, 4, 6}), {"<script uncovered": 5})

    def test_code_made_live_by_html_above_or_a_moved_fence(self):
        for old, new, added in ((b"```\n\n<script>\n", b"<div>\n```\n\n<script>\n", {1}),
                                (b"```\n- <script>\nx\n", b"- <script>\nx\n```\n", {3})):
            with self.subTest(new=new):
                self.assertEqual(list(classify.uncovered_findings(old, new, added)), ["<script uncovered"])

    def test_ordinary_additions_above_old_code_report_nothing(self):
        old = "# t\n\n```html\n<script>\n```\n\nUse `<iframe>` too.\n"
        for above in ("1. a\n\n    ```\n    x\n    ```\n\n", "> ```sh\n> x\n> ```\n\n", "- ```sh\n  x\n  ```\n\n",
                      "```a|b\nx\n```\n\n", "<!DOCTYPE html>\n\n", "    <!-- x -->\n\n", "a ` b\n\n", "text\n\n",
                      "<details>\n\n```\nx\n```\n\n</details>\n\n"):
            with self.subTest(above=above):
                added = set(range(1, above.count("\n") + 1))
                self.assertEqual(classify.uncovered_findings(
                    old.encode(), (above + old).encode(), added), {})
        for line in ("Run it:<br>\n", "In C:\\tmp run:\n", "a <!-- x -->\n", "<b>Example</b>:\n",
                     '<a href="x">Example</a>\n', "<kbd>x</kbd> then `y`\n"):
            with self.subTest(line=line):
                self.assertEqual(classify.uncovered_findings(
                    old.encode(), old.replace("```html", line + "```html").encode(), {3}), {})

    def test_unclear_layout_with_a_fence_removed(self):
        old = b"- ```\n  x\n  ```\n\n`<script>`\n\n~~~\n<form>\n~~~\n"
        self.assertEqual(classify.uncovered_findings(old, old, set()), {})
        old = b"```\n<form>\n```\n\n- ```\n  x\n  ```\n"
        new = b"- ```\n<form>\n```\n\n- ```\n  x\n  ```\n"
        self.assertEqual(list(classify.uncovered_findings(old, new, {1})), ["<form uncovered"])

    def test_comment_in_code_is_still_reported(self):
        self.assertEqual(kinds("```\n<!-- x -->\n```"), {"<!--": 2})

    def test_without_the_file_nothing_is_code(self):
        self.assertEqual(classify.hidden_findings(b"a.md", [(1, b"`<script>`")]), {"<script": 1})

    def test_long_input_is_read_in_linear_time(self):
        for text in ("<svg " * 100000, "<svg " * 100000 + ">", "`<svg>` " * 50000, "`" * 300000,
                     "](" * 100000 + "<svg>", "1." * 100000, "<svg " + "{ " * 100000, "`x\n\n" * 50000 + "<svg>"):
            with self.subTest(text=text[:12]):
                start = time.time()
                kinds(text)
                self.assertLess(time.time() - start, 8)


class AuditJson(unittest.TestCase):
    """Through the command, on a real repository."""

    def test_severities(self):
        with tempfile.TemporaryDirectory() as repo:
            env = dict(os.environ, PYTHONPATH=ROOT, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            for who in ("AUTHOR", "COMMITTER"):
                env["GIT_%s_NAME" % who], env["GIT_%s_EMAIL" % who] = "t", "t@example.invalid"

            def git(*args):
                subprocess.run(("git",) + args, cwd=repo, env=env, check=True, stdout=subprocess.PIPE)

            def write(name, text):
                with open(os.path.join(repo, name), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
            git("init", "-q", "-b", "main")
            # The fence opens on a line the branch does not add.
            write("fence.md", "```\nold\n```\n")
            write("open.md", "```\n<script>\n```\n")
            git("add", "fence.md", "open.md")
            git("commit", "-q", "-m", "base")
            git("checkout", "-q", "-b", "b")
            write("fence.md", "```\nold\n<script>\n```\n")
            write("guide.md", '<details>\n</details>\n<img src="a.png">\n\n`<script>`\n')
            write("bad.md", "<!-- x -->\n<script>\n\u200b\n<details hidden>\n")
            write("open.md", "<script>\n")
            git("add", "fence.md", "guide.md", "bad.md", "open.md")
            git("commit", "-q", "-m", "change")
            out = subprocess.run([sys.executable, "-m", "git_surface", "--audit-json", "main"], cwd=repo,
                                 env=env, input=b"b\n", stdout=subprocess.PIPE).stdout
            found = [(f["evidence"]["path"], f["record"]["detail"], f["severity"])
                     for f in json.loads(out.decode("utf-8"))["findings"]]
        self.assertEqual(found, [
            ("bad.md", "<!-- line 1", "high"), ("bad.md", "<details line 4", "high"),
            ("bad.md", "<script line 2", "high"), ("bad.md", "U+200B line 3", "high"),
            ("fence.md", "html line 3", "low"), ("guide.md", "html line 1", "low"),
            ("open.md", "<script uncovered line 1", "high")])


if __name__ == "__main__":
    unittest.main()
