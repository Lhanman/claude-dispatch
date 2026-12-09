"""dispatch-pages 的发布前敏感检查：本机绝对路径、邮箱、疑似密钥、Artifact 专属能力，以及配置的敏感词。

CFG 由 bin/dispatch-pages 读完配置后注入。
"""
import re

CFG = {}

BLOCK = [
    ("本机绝对路径", r"/(?:Users|home)/[A-Za-z0-9._-]+/"),
    ("邮箱", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    ("疑似密钥", r"sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
                r"|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("Artifact 专属能力（站点上无法运行）", r"claude\.use\("),
]
WARN = [
    ("私有 Artifact 链接（访客打不开）", r"claude\.ai/(?:code/)?artifact/[A-Za-z0-9-]+"),
    # 只提醒不拦截：个人项目文档里多半是 your-password 这类占位或本地默认值，真假由人判断
    # DB_PASSWORD=、JWT_SECRET= 这类带前缀的写法也要认出来，所以不能用 \b 卡开头
    ("疑似口令赋值", r"(?i)[a-z_]{0,20}(?:password|passwd|secret|api[_-]?key|access[_-]?token)"
                r"[\"']?\s*[:=]\s*[\"']?[^\s\"'<>,;]{4,}"),
]
EMAIL_OK = re.compile(r"^(git|noreply|no-reply)@|@(example\.(com|org)|users\.noreply\.github\.com)$", re.I)


def split_list(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def scan(text, allow):
    allow = {a.lower() for a in allow}
    rules = [(name, re.compile(p)) for name, p in BLOCK]
    for term in split_list(CFG.get("pages_deny")):
        if re.fullmatch(r"[A-Za-z0-9_.-]+", term):
            p = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
        else:
            p = re.escape(term)
        rules.append((f"敏感词「{term}」", re.compile(p, re.I)))
    blocks, warns = [], []
    lines = text.splitlines()
    for no, line in enumerate(lines, 1):
        for kind, target, pats in (("block", blocks, rules), ("warn", warns, [(n, re.compile(p)) for n, p in WARN])):
            for name, rx in pats:
                for m in rx.finditer(line):
                    hit = m.group(0)
                    if hit.lower() in allow or (name == "邮箱" and EMAIL_OK.search(hit)):
                        continue
                    s = max(0, m.start() - 20)
                    ctx = re.sub(r"\s+", " ", line[s:m.end() + 20]).strip()
                    target.append(f"{no:>5} │ {name} │ {hit} │ …{ctx}…")
    return blocks, warns


def report(blocks, warns):
    for title, items in (("未通过", blocks), ("提醒", warns)):
        if items:
            print(f"── {title}（{len(items)} 处，最多列 20 处）──")
            for x in items[:20]:
                print(x[:220])
