#!/usr/bin/env python3
"""Build the blog from Markdown with pandoc.

Usage:  python3 source/build.py        (run from the repository root)

Needs: Python 3 and pandoc (https://pandoc.org/installing.html).
You only need this when you edit or add posts; the generated HTML is already in the repo.
"""
import json, math, pathlib, re, shutil, subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "source"
CONFIG = json.loads((SRC / "site.json").read_text(encoding="utf-8"))

def front_matter(md):
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    meta = {}
    for line in m.group(1).splitlines():
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip().strip('"')
    return meta, md[m.end():]

def figures(md):
    """![alt](src) followed by an *italic caption* line  ->  <figure> with <figcaption>."""
    pat = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\n\*(.+?)\*\s*$", re.M)
    return pat.sub(lambda m: (f'<figure>\n<img src="{m.group(2)}" alt="{m.group(1)}" loading="lazy">\n'
                              f'<figcaption>{m.group(3)}</figcaption>\n</figure>'), md)

def medium_variant(md):
    """Medium has no tables, LaTeX or checkboxes: swap them for images and plain bullets."""
    # a pipe table immediately followed by <!--table:file.png-->
    tbl = re.compile(r"((?:^\|.*\|\s*\n)+)\s*<!--table:([^>]+)-->", re.M)
    md = tbl.sub(lambda m: f'<figure>\n<img src="images/{m.group(2).strip()}" alt="Table">\n</figure>\n', md)
    # display formula followed by <!--formula:file.png-->
    frm = re.compile(r"\$\$.*?\$\$\s*\n\s*<!--formula:([^>]+)-->", re.S)
    md = frm.sub(lambda m: f'<img src="images/{m.group(1).strip()}" alt="Speed-up and efficiency formulas">', md)
    md = md.replace("- [ ] ", "- ")
    md = re.sub(r"~(\S+?)~", r"\1", md)          # subscripts like T~1~
    return md

def pandoc(md, meta, out, toc, noindex=False):
    words = len(re.findall(r"\w+", md))
    args = ["pandoc", "-f", "markdown+task_lists+subscript", "-t", "html5", "--mathjax",
            "--highlight-style=pygments", "--template", str(SRC / "post-template.html"),
            "-M", f"title={meta['title']}", "-M", f"subtitle={meta['subtitle']}", "-M", f"date={meta['date']}",
            "-V", f"slug={meta['slug']}", "-V", f"site-name={CONFIG['site_name']}",
            "-V", f"site-url={CONFIG['site_url'].rstrip('/')}", "-V", f"author={CONFIG['author']}",
            "-V", f"reading-time={max(1, math.ceil(words / 230))}", "-o", str(out)]
    if toc:
        args += ["--toc", "--toc-depth=2"]
    if noindex:
        args += ["-V", "noindex=true"]
    subprocess.run(args, input=md, text=True, check=True)
    html = out.read_text(encoding="utf-8")
    html = re.sub(r"<table\b", '<div class="table-wrap"><table', html).replace("</table>", "</table></div>")
    out.write_text(html, encoding="utf-8")

def build_post(md_path):
    meta, body = front_matter(md_path.read_text(encoding="utf-8"))
    post_dir = ROOT / "posts" / meta["slug"]
    post_dir.mkdir(parents=True, exist_ok=True)
    img_src = SRC / "images" / meta["slug"]
    if img_src.exists():
        shutil.copytree(img_src, post_dir / "images", dirs_exist_ok=True)
    pandoc(figures(body), meta, post_dir / "index.html", toc=True)
    pandoc(figures(medium_variant(body)), meta, post_dir / "medium-import.html", toc=False, noindex=True)
    return meta

def build_home(posts):
    url = CONFIG["site_url"].rstrip("/")
    cards = "\n".join(
        f'''  <a class="card" href="posts/{p['slug']}/">
    <img src="posts/{p['slug']}/images/fig01-workflow.png" alt="">
    <div class="card-body">
      <h2>{p['title']}</h2>
      <p>{p['subtitle']}</p>
      <p class="meta-line">{p['date']}</p>
    </div>
  </a>''' for p in posts)
    (ROOT / "index.html").write_text(f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{CONFIG['site_name']}</title>
<meta name="description" content="{CONFIG['tagline']}">
<link rel="canonical" href="{url}/">
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<header class="site-header"><a class="site-name" href="./">{CONFIG['site_name']}</a></header>
<main class="home">
  <h1>{CONFIG['site_name']}</h1>
  <p class="tagline">{CONFIG['tagline']}</p>
{cards}
</main>
</body>
</html>
''', encoding="utf-8")
    locs = "\n".join(f"  <url><loc>{url}/posts/{p['slug']}/</loc></url>" for p in posts)
    (ROOT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n  <url><loc>{url}/</loc></url>\n{locs}\n</urlset>\n',
        encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {url}/sitemap.xml\n", encoding="utf-8")

if __name__ == "__main__":
    (ROOT / "assets").mkdir(exist_ok=True)
    shutil.copy(SRC / "style.css", ROOT / "assets" / "style.css")
    (ROOT / ".nojekyll").write_text("")
    posts = [build_post(p) for p in sorted(SRC.glob("*.md"), reverse=True)]
    build_home(posts)
    print("Built", len(posts), "post(s):", ", ".join(p["slug"] for p in posts))
