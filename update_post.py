#!/usr/bin/env python3

import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path
from xml.etree.ElementTree import Element

SCRIPT_DIR = Path(__file__).resolve().parent
HTML_PATH = SCRIPT_DIR / "post.html"
MD_PATH = SCRIPT_DIR / "post.md"
CONVERTED_HTML_PATH = SCRIPT_DIR / "post.converted.html"
OUTPUT = SCRIPT_DIR / "curl.sh"

POST_LIST_URL = "https://gf2-bbs-api.exiliumgf.com/community/topic/list"
POST_UPDATE_URL = "https://gf2-bbs-api.exiliumgf.com/community/topic/update"

SECRETS_PATH = SCRIPT_DIR / "secrets.sh"


def _load_secrets() -> dict[str, str]:
    secrets: dict[str, str] = {}
    try:
        for line in SECRETS_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            secrets[key.strip()] = value.strip()
    except FileNotFoundError:
        print(f"Error: {SECRETS_PATH} not found. Copy secrets.example.sh and fill in values.")
        sys.exit(1)
    return secrets


def shell_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _api_get(url: str, auth_token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": auth_token})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        print(f"Error calling API: {e}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error parsing API response: {e}")
        sys.exit(1)


def fetch_posts(auth_token: str, query_type: int = 4) -> list[dict]:
    url = f"{POST_LIST_URL}?query_type={query_type}"
    body = _api_get(url, auth_token)
    if body.get("Code") != 0:
        print(f"Error: API returned Code={body.get('Code')}, Message={body.get('Message', '?')}")
        sys.exit(1)
    posts = body.get("data", {}).get("list", [])
    print(f"  Fetched {len(posts)} posts")
    return posts


def choose_post(posts: list[dict]) -> dict:
    print(f"\n{'':>4}{'ID':<10}{'Cat':<8}{'Title'}")
    print("-" * 80)
    for i, t in enumerate(posts, 1):
        tid = t.get("topic_id", "?")
        cat = t.get("category_name", "?")
        title = t.get("title", "?")
        if isinstance(title, str) and len(title) > 45:
            title = title[:42] + "..."
        print(f"{i:>3}. {str(tid):<10}{cat:<8}{title}")
    print("-" * 80)

    while True:
        choice = input("Choose a post id (or Ctrl-C to cancel): ").strip()
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(posts):
                return posts[idx]
            print(f"Invalid choice, pick 1-{len(posts)}")
        except ValueError:
            print("Enter a number.")


def main():

    parser = argparse.ArgumentParser(description="Generate curl.sh from post.html or post.md")
    parser.add_argument(
        "--md", "--from-md", action="store_true",
        help="Read post.md, convert to HTML (written to post.converted.html), then generate curl.sh.",
    )
    args = parser.parse_args()

    secrets = _load_secrets()
    auth_token = secrets.get("AUTH_TOKEN", "")
    if not auth_token:
        print("Error: AUTH_TOKEN not set in secrets.sh")
        sys.exit(1)

    if args.md:
        try:
            md_text = MD_PATH.read_text(encoding="utf-8")
        except FileNotFoundError:
            print(f"Error: {MD_PATH} not found.")
            sys.exit(1)

        import re

        import markdown
        from markdown.extensions import Extension
        from markdown.inlinepatterns import InlineProcessor
        from markdown.preprocessors import Preprocessor

        class StrikethroughProcessor(InlineProcessor):
            """Convert ~~text~~ to <s>text</s>."""

            def handleMatch(self, m, data):  # noqa: N802
                el = Element("s")
                el.text = m.group(1)
                return el, m.start(0), m.end(0)

        class UnderlineProcessor(InlineProcessor):
            """Convert ++text++ to <u>text</u>."""

            def handleMatch(self, m, data):  # noqa: N802
                el = Element("u")
                el.text = m.group(1)
                return el, m.start(0), m.end(0)

        class FontSizeProcessor(InlineProcessor):
            """Convert {size N text} to <font size="N">text</font>."""

            def handleMatch(self, m, data):  # noqa: N802
                el = Element("font")
                el.set("size", m.group(1))
                el.text = m.group(2)
                return el, m.start(0), m.end(0)

        class ColorProcessor(InlineProcessor):
            """Convert {color value text} to <font color="value">text</font>."""

            def handleMatch(self, m, data):  # noqa: N802
                el = Element("font")
                el.set("color", m.group(1))
                el.text = m.group(2)
                return el, m.start(0), m.end(0)

        class LineHeightProcessor(InlineProcessor):
            """Convert {lineheight N text} to <p style="line-height:N">text</p>."""

            def handleMatch(self, m, data):  # noqa: N802
                el = Element("p")
                el.set("style", f"line-height:{m.group(1)}")
                el.text = m.group(2)
                return el, m.start(0), m.end(0)

        class BgColorProcessor(InlineProcessor):
            """Convert {backgroundColor hex text} to <span style="background-color:hex">text</span>."""

            def handleMatch(self, m, data):  # noqa: N802
                el = Element("span")
                el.set("style", f"background-color:{m.group(1)}")
                el.text = m.group(2)
                return el, m.start(0), m.end(0)

        _TABLE_RE = re.compile(
            r"^\|(.+)\|\n\|[-:| ]+\|\n((?:\|.+\|(?:\n|$))*)",
            re.MULTILINE,
        )

        def _build_bbs_table(block: str) -> str:
            lines = block.strip().split("\n")
            header = lines[0]
            body = lines[2:]  # skip separator line

            def _cells(line: str) -> list[str]:
                return [c.strip() for c in line.strip().strip("|").split("|")]

            html = ['<table border="0" width="100%" cellpadding="0" cellspacing="0"><tbody>']
            html.append("<tr>")
            for cell in _cells(header):
                html.append(f"<th>{cell or '<br>'}</th>")
            html.append("</tr>")
            for line in body:
                html.append("<tr>")
                for cell in _cells(line):
                    html.append(f"<td>{cell or '<br>'}</td>")
                html.append("</tr>")
            html.append("</tbody></table>")
            return "".join(html)

        class BbsTablePreprocessor(Preprocessor):
            def run(self, lines):
                text = "\n".join(lines)
                while True:
                    m = _TABLE_RE.search(text)
                    if not m:
                        break
                    text = text[: m.start(0)] + _build_bbs_table(m.group(0)) + text[m.end(0) :]
                return text.split("\n")

        class BbsExtension(Extension):
            def extendMarkdown(self, md):
                md.preprocessors.register(BbsTablePreprocessor(md), "bbs_table", 25)
                md.inlinePatterns.register(
                    StrikethroughProcessor(r"~~(.+?)~~", md),
                    "strikethrough",
                    175,
                )
                md.inlinePatterns.register(
                    UnderlineProcessor(r"\+\+(.+?)\+\+", md),
                    "underline",
                    175,
                )
                md.inlinePatterns.register(
                    FontSizeProcessor(r"\{size ([1-7]) (.+?)\}", md),
                    "fontsize",
                    165,
                )
                md.inlinePatterns.register(
                    ColorProcessor(r"\{color ([A-Za-z0-9#]+) (.+?)\}", md),
                    "color",
                    165,
                )
                md.inlinePatterns.register(
                    LineHeightProcessor(r"\{lineheight ([0-9.]+) (.+?)\}", md),
                    "lineheight",
                    165,
                )
                md.inlinePatterns.register(
                    BgColorProcessor(r"\{backgroundColor ([#A-Za-z0-9]+) (.+?)\}", md),
                    "bgcolor",
                    165,
                )

        html = markdown.markdown(
            md_text,
            output_format="html5",
            extensions=[BbsExtension()],
        )
        CONVERTED_HTML_PATH.write_text(html, encoding="utf-8")
        print(f"Converted {MD_PATH} -> {CONVERTED_HTML_PATH} ({len(html)} chars)")
    else:
        try:
            html = HTML_PATH.read_text(encoding="utf-8")
        except FileNotFoundError:
            print(f"Error: {HTML_PATH} not found.")
            sys.exit(1)

    posts = fetch_posts(auth_token)
    if not posts:
        print("Error: no posts returned from API")
        sys.exit(1)
    post = choose_post(posts)

    payload = {
        "content": html,
        "topic_id": post["topic_id"],
        "title": post["title"],
        "category_id": post["category_id"],
        "theme_info": post.get("theme_info", []),
    }

    json_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    escaped = shell_escape(json_str)

    curl = f"""#!/bin/bash
curl '{POST_UPDATE_URL}' \\
  -X POST \\
  -H 'Authorization: {auth_token}' \\
  --data-raw $'{escaped}'
"""

    OUTPUT.write_text(curl, encoding="utf-8")
    OUTPUT.chmod(0o755)
    print(f"Done. Wrote {len(html)} chars to {OUTPUT}")

    answer = input("Run it now? [Y/n] ").strip().lower()
    if answer in ("", "y", "yes"):
        subprocess.run([str(OUTPUT)], check=False)


if __name__ == "__main__":
    main()
