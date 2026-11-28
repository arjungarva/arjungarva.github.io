#!/usr/bin/env python3
"""Put your GitHub username into the site's links.

Usage:   python3 set_username.py your-github-username
(Windows: py set_username.py your-github-username)

Replaces the placeholder USERNAME in every page, the sitemap and source/site.json.
Needs only Python, no other software.
"""
import pathlib, re, sys

if len(sys.argv) != 2 or not re.fullmatch(r"[A-Za-z0-9-]+", sys.argv[1]):
    sys.exit("Usage: python3 set_username.py your-github-username")
name = sys.argv[1]
root = pathlib.Path(__file__).resolve().parent
changed = 0
for path in root.rglob("*"):
    if path.suffix in {".html", ".xml", ".txt", ".json"} and path.is_file():
        text = path.read_text(encoding="utf-8")
        if "USERNAME.github.io" in text:
            path.write_text(text.replace("USERNAME.github.io", f"{name.lower()}.github.io"), encoding="utf-8")
            changed += 1
print(f"Updated {changed} files. Your site will live at https://{name.lower()}.github.io/")
