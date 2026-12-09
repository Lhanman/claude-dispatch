"""dispatch-pages 的站点文件：页面落位和补全、catalog.json、首页、部署文件和 README 的生成。

CFG 由 bin/dispatch-pages 读完配置后注入。
"""
import html
import json
import os
import re
from urllib.parse import quote

import kbsite

CFG = {}


def site_url():
    return CFG.get("pages_url", "").rstrip("/")


# ---------- 页面 ----------

HEAD_TAG = re.compile(r"\s*(<title>.*?</title>|<meta\b[^>]*>|<link\b[^>]*>)", re.S | re.I)

BASE_STYLE = (":root{color-scheme:light;padding-top:env(safe-area-inset-top,0px);"
              "padding-bottom:env(safe-area-inset-bottom,0px)}"
              "body{margin:0;font:14px/1.5 system-ui,-apple-system,\"Segoe UI\",Roboto,sans-serif;background:#fafaf9}"
              "img{max-width:100%}[hidden]{display:none!important}")


INDEX_LINK = re.compile(r'<link rel="index" href="[^"]*">')
BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def safe_name(s):
    s = re.sub(r"\s+", " ", BAD_CHARS.sub("-", s)).strip().strip(".")
    return s[:80] or "未命名"


def docs_root():
    return CFG.get("pages_docs_dir", "文档").strip("/") or "文档"


def folder_of(entry):
    return safe_name(entry["project"]) if entry.get("project") else CFG.get("pages_misc", "其他")


def target_path(entry, others):
    """文档/<项目>/<标题>.html；同目录下已有同名的其他文档时，在文件名后加 slug 区分。"""
    base = f"{docs_root()}/{folder_of(entry)}/{safe_name(entry['title'])}"
    rel = base + ".html"
    if any(p.get("path") == rel for p in others):
        rel = f"{base}（{entry['slug']}）.html"
    return rel


def index_href(rel):
    return "../" * rel.count("/") + "index.html"


def legacy_path(slug):
    return f"p/{slug}/index.html"


def page_url(slug):
    """线上网址用英文 slug，和仓库里的中文存放路径无关。"""
    return f"{site_url()}/p/{slug}/" if site_url() else f"p/{slug}/"


def prune_empty(repo, rel_file):
    d = os.path.dirname(os.path.join(repo, rel_file))
    while os.path.abspath(d) != os.path.abspath(repo) and os.path.isdir(d) and not os.listdir(d):
        os.rmdir(d)
        d = os.path.dirname(d)


def place(repo, entry, others):
    """把文档移到它该在的位置（标题、项目变了，或从旧的 p/<slug>/ 结构迁移），返回新路径。"""
    rel = target_path(entry, others)
    cur = entry.get("path") or legacy_path(entry["slug"])
    src, dst = os.path.join(repo, cur), os.path.join(repo, rel)
    if cur != rel and os.path.exists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(src, encoding="utf-8") as f:
            text = f.read()
        with open(dst, "w", encoding="utf-8") as f:
            f.write(INDEX_LINK.sub(f'<link rel="index" href="{index_href(rel)}">', text, count=1))
        os.remove(src)
        prune_empty(repo, cur)
    entry["path"] = rel
    return rel


def wrap(src, desc, rel):
    """Artifact 页面只有正文片段（外壳由平台补），这里补成完整文档。已经是完整文档的原样返回。"""
    if re.match(r"\s*(<!doctype|<html)", src, re.I):
        return INDEX_LINK.sub(f'<link rel="index" href="{index_href(rel)}">', src, count=1)
    head, rest = [], src
    while True:
        m = HEAD_TAG.match(rest)
        if not m:
            break
        head.append(m.group(1))
        rest = rest[m.end():]
    meta = f'<meta name="description" content="{html.escape(desc)}">\n' if desc else ""
    return (
        "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
        f"{meta}<link rel=\"index\" href=\"{index_href(rel)}\">\n" + "\n".join(head) +
        f"\n<style>{BASE_STYLE}</style>\n</head>\n<body>\n{rest.strip()}\n</body>\n</html>\n"
    )


def page_title(src, fallback):
    m = re.search(r"<title>(.*?)</title>", src, re.S | re.I)
    return html.unescape(m.group(1)).strip() if m else fallback


def page_desc(src):
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', src, re.I)
    return html.unescape(m.group(1)).strip() if m else ""


# ---------- 目录 ----------

def load_catalog(repo):
    p = os.path.join(repo, "catalog.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {"pages": []}


def save_catalog(repo, cat):
    cat["pages"].sort(key=lambda x: (x.get("updated", ""), x["slug"]), reverse=True)
    with open(os.path.join(repo, "catalog.json"), "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, indent=2)
        f.write("\n")


INDEX_CSS = kbsite.TOKENS + """
main{max-width:820px;margin:0 auto}
header.site{padding-block:56px 24px;border-bottom:1px solid var(--rule)}
h1{font:900 clamp(30px,5vw,42px)/1.2 var(--serif);margin:12px 0 10px;text-wrap:balance}
.lede{color:var(--muted);margin:0 0 6px}
.ramp{display:flex;gap:3px;margin-top:20px;height:6px;max-width:260px}
.ramp i{flex:1;border-radius:1px}
.controls{display:grid;gap:12px;padding-block:22px 6px}
#q{width:100%;font:15px var(--sans);padding:10px 12px;border:1px solid var(--rule);border-radius:6px;background:var(--paper);color:var(--ink)}
#q:focus-visible,button:focus-visible,.item a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.row .sep{flex:1}
button.pill{font:500 12px/1 var(--mono);padding:6px 9px;border-radius:999px;border:1px solid var(--rule);background:var(--paper);color:var(--muted);cursor:pointer}
button.pill[aria-pressed="true"]{background:var(--chip-ink);border-color:var(--chip-ink);color:var(--paper)}
button.view{border-radius:6px}
.hint{font:500 12px/1.4 var(--mono);color:var(--muted)}
ol.items{list-style:none;margin:10px 0 0;padding:0}
.item{border-top:1px solid var(--rule);padding:18px 0}
.item a.t{font:700 18px/1.45 var(--serif);color:var(--ink);text-decoration:none}
.item a.t:hover{color:var(--accent)}
.item p{margin:4px 0 8px;color:var(--muted);font-size:14.5px}
.meta{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;font:500 12px/1.4 var(--mono);color:var(--muted)}
.meta .chip{padding:2px 7px}
.meta .kind{border:1px solid var(--rule);padding:2px 7px;border-radius:999px}
.group{margin-top:26px}
.group h2{font:700 15px/1.5 var(--sans);margin:0;color:var(--muted)}
.empty{color:var(--muted);padding:24px 0}
.graph-card{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;margin-top:26px;padding:16px 18px;background:var(--paper);border:1px solid var(--rule);border-radius:10px}
.graph-card a{font:700 16px/1.5 var(--serif);text-decoration:none}
.graph-card span{color:var(--muted);font-size:14px}
footer{margin-top:32px;font-size:12.5px;color:var(--muted)}
"""

INDEX_JS = """
const q=document.getElementById('q'),items=[...document.querySelectorAll('.item')],empty=document.getElementById('empty'),count=document.getElementById('count');
let kind='',tags=new Set();
function apply(){const s=q.value.trim().toLowerCase();let n=0;
for(const el of items){const ok=(!s||el.dataset.text.includes(s))&&(!kind||el.dataset.kind===kind)&&[...tags].every(t=>el.dataset.tags.split('|').includes(t));
el.hidden=!ok;if(ok&&el.dataset.view==='time')n++}
for(const g of document.querySelectorAll('.group'))g.hidden=![...g.querySelectorAll('.item')].some(x=>!x.hidden);
count.textContent=n;empty.hidden=n>0}
q.addEventListener('input',apply);
for(const b of document.querySelectorAll('button.kind'))b.addEventListener('click',()=>{
const v=b.dataset.kind;kind=kind===v?'':v;
for(const o of document.querySelectorAll('button.kind'))o.setAttribute('aria-pressed',o.dataset.kind===kind);apply()});
for(const b of document.querySelectorAll('button.tag'))b.addEventListener('click',()=>{
const t=b.dataset.tag;tags.has(t)?tags.delete(t):tags.add(t);b.setAttribute('aria-pressed',tags.has(t));apply()});
for(const b of document.querySelectorAll('button.view'))b.addEventListener('click',()=>{
const v=b.dataset.view;
for(const o of document.querySelectorAll('button.view'))o.setAttribute('aria-pressed',o.dataset.view===v);
document.getElementById('by-time').hidden=v!=='time';document.getElementById('by-project').hidden=v!=='project';apply()});
"""


def hub_items(repo, cat):
    """首页的条目：HTML 文档和知识库笔记合在一起，按更新时间倒序。"""
    items = []
    for p in cat["pages"]:
        items.append({
            "kind": "文档", "url": f'p/{quote(p["slug"])}/', "title": p["title"],
            "desc": p.get("description", ""), "type": "", "project": p.get("project", ""),
            "tags": p.get("tags", []), "updated": p.get("updated", ""),
            "text": " ".join([p["title"], p.get("description", ""), p.get("project", ""),
                              " ".join(p.get("tags", [])), p["slug"]]),
        })
    for n in kbsite.load_kb(repo):
        items.append({
            "kind": "笔记", "url": f'kb/{quote(n["slug"])}/', "title": n["title"],
            "desc": n.get("summary", ""), "type": n.get("type", ""), "project": n.get("project", ""),
            "tags": n.get("tags", []), "updated": n.get("updated", ""),
            "text": " ".join([n["title"], n.get("summary", ""), n.get("project", ""), n.get("type", ""),
                              " ".join(n.get("tags", [])), n.get("text", "")]),
        })
    items.sort(key=lambda x: (x["updated"], x["title"]), reverse=True)
    return items


def item_html(it, view):
    e = html.escape
    meta = [f'<span class="kind">{e(it["kind"])}</span>']
    if it.get("type"):
        meta.append(f'<span class="chip">{e(it["type"])}</span>')
    if it.get("project"):
        meta.append(f'<span>{e(it["project"])}</span>')
    meta.append(f'<span>{e(it["updated"])}</span>')
    meta += [f'<span class="chip">{e(t)}</span>' for t in it["tags"]]
    return (
        f'<li class="item" data-view="{view}" data-kind="{e(it["kind"])}" '
        f'data-tags="{e("|".join(it["tags"]))}" data-text="{e(it["text"].lower())}">'
        f'<a class="t" href="{it["url"]}">{e(it["title"])}</a>'
        + (f'<p>{e(it["desc"])}</p>' if it.get("desc") else "")
        + f'<div class="meta">{"".join(meta)}</div></li>'
    )


def build_index(repo, cat):
    title = CFG.get("pages_title", "文档")
    pages = cat["pages"]
    notes = kbsite.load_kb(repo)
    items = hub_items(repo, cat)
    e = html.escape
    all_tags = sorted({t for it in items for t in it["tags"]},
                      key=lambda t: (-sum(t in it["tags"] for it in items), t))[:24]
    by_time = "".join(item_html(it, "time") for it in items)
    groups = {}
    for it in items:
        groups.setdefault(it["project"] or CFG.get("pages_misc", "其他"), []).append(it)
    by_project = "".join(
        f'<section class="group"><h2>{e(name)}</h2><ol class="items">'
        + "".join(item_html(it, "project") for it in groups[name]) + "</ol></section>"
        for name in sorted(groups, key=lambda g: (-len(groups[g]), g))
    )
    tag_buttons = "".join(
        f'<button class="pill tag" type="button" data-tag="{e(t)}" aria-pressed="false">{e(t)}</button>'
        for t in all_tags)
    latest = items[0]["updated"] if items else ""
    counts = f"{len(notes)} 篇笔记 · {len(pages)} 篇文档" if notes else f"{len(pages)} 篇文档"
    graph_card = (
        '<div class="graph-card"><a href="graph/">知识图谱 →</a>'
        f'<span>{len(notes)} 篇笔记之间的链接和共同标签</span></div>' if notes else "")
    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(title)}：{e(counts)}">
{kbsite.FONTS}
<style>{INDEX_CSS}</style>
</head>
<body>
<main>
<header class="site">
<span class="eyebrow">知识库中心 · {e(counts)}</span>
<h1>{e(title)}</h1>
<p class="lede">和 Claude Code 一起写下的方案、手册和调研，以及从个人知识库同步来的笔记。</p>
<div class="ramp" aria-hidden="true"><i style="background:#8E97AA"></i><i style="background:#6680B3"></i><i style="background:#4865AA"></i><i style="background:#2E4893"></i><i style="background:#1B2D6A"></i></div>
</header>
<div class="controls">
<input id="q" type="search" placeholder="搜索标题、摘要、标签和正文" aria-label="搜索">
<div class="row">
<button class="pill kind" type="button" data-kind="笔记" aria-pressed="false">笔记</button>
<button class="pill kind" type="button" data-kind="文档" aria-pressed="false">文档</button>
<span class="sep"></span>
<button class="pill view" type="button" data-view="time" aria-pressed="true">按时间</button>
<button class="pill view" type="button" data-view="project" aria-pressed="false">按项目</button>
</div>
<div class="row">{tag_buttons}</div>
<p class="hint"><span id="count">{len(items)}</span> 条</p>
</div>
<ol class="items" id="by-time">{by_time}</ol>
<div id="by-project" hidden>{by_project}</div>
<p class="empty" id="empty" hidden>没有匹配的内容。</p>
{graph_card}
<footer>最近更新 {e(latest)}</footer>
</main>
<script>{INDEX_JS}</script>
</body>
</html>
"""
    with open(os.path.join(repo, "index.html"), "w", encoding="utf-8") as f:
        f.write(doc)
    nojekyll = os.path.join(repo, ".nojekyll")
    if not os.path.exists(nojekyll):
        open(nojekyll, "w").close()
    gitignore = os.path.join(repo, ".gitignore")
    ignored = open(gitignore).read().split() if os.path.exists(gitignore) else []
    missing = [x for x in (".DS_Store", "_site/") if x not in ignored]
    if missing:
        with open(gitignore, "a") as f:
            f.write("".join(x + "\n" for x in missing))
    write_deploy_files(repo)
    build_readme(repo, pages, notes, title)


# 部署：仓库里存中文路径，上线时按 catalog.json 复制成英文网址 p/<slug>/。
BUILD_SCRIPT = '''#!/usr/bin/env python3
"""由 dispatch-pages 生成，不要手改。

仓库里的页面按中文路径存放（文档/<项目>/<标题>.html、知识库/<目录>/<笔记>.html），
线上网址用英文：按 catalog.json 和 kb.json 复制成 p/<slug>/、kb/<slug>/，
再放上目录页 index.html 和图谱页 graph/index.html。
用法：python3 .github/build-site.py <输出目录>
"""
import json
import os
import re
import shutil
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "_site")
shutil.rmtree(out, ignore_errors=True)
os.makedirs(out)


def load(name, key):
    try:
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return json.load(f)[key]
    except (OSError, ValueError, KeyError):
        return []


def copy(rel, parts, index_href):
    """把一个中文路径的页面复制到英文网址下；单篇出错只跳过这一篇，不拖垮整站部署。"""
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            text = f.read()
    except OSError as err:
        print(f"跳过 {'/'.join(parts)}：读不到 {rel}（{err.strerror}）", file=sys.stderr)
        return 0
    text = re.sub(r'<link rel="index" href="[^"]*">', f'<link rel="index" href="{index_href}">', text, count=1)
    dst = os.path.join(out, *parts)
    os.makedirs(dst, exist_ok=True)
    with open(os.path.join(dst, "index.html"), "w", encoding="utf-8") as f:
        f.write(text)
    return 1


pages = load("catalog.json", "pages")
notes = load("kb.json", "notes")
done = sum(copy(p.get("path") or f"p/{p['slug']}/index.html", ("p", p["slug"]), "../../index.html") for p in pages)
done += sum(copy(n["path"], ("kb", n["slug"]), "../../index.html") for n in notes)
if notes and os.path.exists(os.path.join(root, "知识图谱.html")):
    done += copy("知识图谱.html", ("graph",), "../index.html")
shutil.copy(os.path.join(root, "index.html"), os.path.join(out, "index.html"))
# 站点根目录下的 .well-known（如 Tesla Fleet API 公钥）原样带上
wk = os.path.join(root, ".well-known")
if os.path.isdir(wk):
    shutil.copytree(wk, os.path.join(out, ".well-known"))
print(f"已生成 {done} 个页面（文档 {len(pages)} · 笔记 {len(notes)}）→ {out}")
'''

WORKFLOW = """# 由 dispatch-pages 生成，不要手改。
# 仓库里的文档用中文路径存放，部署时按 catalog.json 复制成英文网址 p/<slug>/ 再上线。
# 需要在仓库 Settings → Pages → Source 选 GitHub Actions。
name: 部署文档站
on:
  push:
    branches: [main, master]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: true
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v7
      - run: python3 .github/build-site.py _site
      # upload-pages-artifact 会丢掉以点开头的目录（如 /.well-known/），所以手动打包并上传
      - run: tar --dereference --hard-dereference --directory _site -cvf "$RUNNER_TEMP/artifact.tar" .
      - uses: actions/upload-artifact@v4
        with:
          name: github-pages
          path: ${{ runner.temp }}/artifact.tar
          retention-days: 1
          if-no-files-found: error
      - id: deployment
        uses: actions/deploy-pages@v5
"""


def write_deploy_files(repo):
    for rel, text in ((".github/build-site.py", BUILD_SCRIPT), (".github/workflows/pages.yml", WORKFLOW)):
        path = os.path.join(repo, rel)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def build_readme(repo, pages, notes, title):
    """仓库首页的 README：说明目录结构，按项目列出全部文档，再列出同步来的笔记。"""
    root, misc = docs_root(), CFG.get("pages_misc", "其他")
    url = site_url()
    lines = [f"# {title}", "",
             "和 Claude Code 一起写下的方案、手册和调研，以及从个人知识库同步来的笔记，自动发布"
             + (f"在 {url}/ 。" if url else "。"), "",
             "## 目录结构", "",
             f"- `{root}/<项目>/<标题>.html`：每篇文档，按项目分目录，文件名就是标题；不属于任何项目的放在 `{root}/{misc}/`。",
             f"- `{kbsite.KB_DIR_NAME}/<目录>/<笔记>.html`：从知识库同步来的笔记，目录结构和知识库一致。",
             "- `index.html`：网站首页，可以搜索、按标签和类别筛选。",
             f"- `{kbsite.GRAPH_FILE}`：知识图谱页，线上在 `graph/`。",
             "- `catalog.json`、`kb.json`：文档和笔记的清单数据。",
             "- `.github/`：部署流程。上线时按清单把页面复制到英文网址 `p/<slug>/`、`kb/<slug>/`，线上不出现中文路径。",
             "", "这些文件全部由 `dispatch-pages` 自动生成，不要手动修改；笔记的正文请在知识库里改，"
             "下一次同步会覆盖这里的副本。", "",
             f"## 文档清单（{len(pages)} 篇）"]
    groups = {}
    for p in pages:
        groups.setdefault(p.get("project") or misc, []).append(p)
    for name in sorted(groups, key=lambda g: (g == misc, g)):
        lines += ["", f"### {name}", ""]
        for p in groups[name]:
            desc = f" — {p['description']}" if p.get("description") else ""
            lines.append(f"- [{p['title']}]({quote(p['path'])}) · [线上]({page_url(p['slug'])}) · {p.get('updated', '')}{desc}")
    if notes:
        lines += ["", f"## 知识库笔记（{len(notes)} 篇）"]
        note_groups = {}
        for n in notes:
            note_groups.setdefault(n.get("project") or misc, []).append(n)
        for name in sorted(note_groups, key=lambda g: (g == misc, g)):
            lines += ["", f"### {name}", ""]
            for n in note_groups[name]:
                desc = f" — {n['summary']}" if n.get("summary") else ""
                online = f"{site_url()}/kb/{n['slug']}/" if site_url() else f"kb/{n['slug']}/"
                lines.append(f"- [{n['title']}]({quote(n['path'])}) · [线上]({online}) · {n.get('updated', '')}{desc}")
    with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
