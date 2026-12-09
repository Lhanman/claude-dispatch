"""dispatch-kb 的行为测试：用子进程把 bin/dispatch-kb 当黑盒跑。

每个用例都在临时目录里建知识库和个人笔记库，配置写在临时 HOME 的 .claude/dispatch/config，
并把 HOME 和 DISPATCH_CONFIG 都指过去；外层环境里的 DISPATCH_* / ORCA_* 变量全部清掉，
不会读到或写到用户真实的知识库和配置。

运行：python3 -m unittest discover -s tests
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "dispatch-kb")
SEP = " │ "


def note(meta=None, body=""):
    """拼一篇笔记：meta 为 None 时不写 frontmatter。"""
    head = ""
    if meta is not None:
        head = "---\n" + "".join(f"{k}: {v}\n" for k, v in meta.items()) + "---\n"
    return head + body


class KbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = os.path.realpath(self.tmp.name)
        self.home = os.path.join(base, "home")
        self.kb = os.path.join(base, "kb")
        self.personal = os.path.join(base, "personal")
        for d in (self.home, self.kb, self.personal):
            os.makedirs(d)
        self.config = os.path.join(self.home, ".claude", "dispatch", "config")
        os.makedirs(os.path.dirname(self.config))
        self.write_config(kb_dir=self.kb, personal_dir=self.personal)

    def tearDown(self):
        self.tmp.cleanup()

    # ---- 工具 ----

    def write_config(self, **items):
        with open(self.config, "w", encoding="utf-8") as f:
            f.write("# 测试用配置\n")
            for k, v in items.items():
                f.write(f"{k}={v}\n")

    def add(self, root, rel, content, mtime=None):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DISPATCH_", "ORCA_"))}
        env["HOME"] = self.home
        env["DISPATCH_CONFIG"] = self.config
        return env

    def run_kb(self, *args, ok=True):
        r = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True,
                           encoding="utf-8", env=self.env(), cwd=self.tmp.name)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def out(self, *args):
        return self.run_kb(*args).stdout

    def lines(self, *args):
        return [l for l in self.out(*args).splitlines() if l.strip()]

    def paths(self, output_lines):
        """取每行结果的第一栏（相对路径），跳过 search 的标题行和 list 的截断提示。"""
        return [l.split(SEP)[0] for l in output_lines if SEP in l and not l.startswith("找到 ")]

    # ---- path / personal-path ----

    def test_path_prints_kb_dir(self):
        self.assertEqual(self.out("path").strip(), self.kb)

    def test_path_personal_prints_personal_dir(self):
        self.assertEqual(self.out("path", "--personal").strip(), self.personal)

    def test_personal_path_prints_personal_dir(self):
        self.assertEqual(self.out("personal-path").strip(), self.personal)

    def test_personal_path_without_config_exits_nonzero(self):
        self.write_config(kb_dir=self.kb)
        r = self.run_kb("personal-path", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")
        self.assertIn("personal_dir", r.stderr)

    def test_path_without_kb_dir_exits_nonzero(self):
        self.write_config(personal_dir=self.personal)
        r = self.run_kb("path", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("kb_dir", r.stderr)

    def test_missing_kb_directory_exits_nonzero(self):
        self.write_config(kb_dir=os.path.join(self.kb, "不存在"))
        r = self.run_kb("path", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("目录不存在", r.stderr)

    def test_config_comment_line_is_ignored(self):
        with open(self.config, "w", encoding="utf-8") as f:
            f.write(f"# kb_dir=/should/not/be/used\nkb_dir={self.kb}\n")
        self.assertEqual(self.out("path").strip(), self.kb)

    # ---- dirs ----

    def test_dirs_counts_top_level_and_root(self):
        self.add(self.kb, "项目A/a1.md", "# a1\n")
        self.add(self.kb, "项目A/子/a2.md", "# a2\n")
        self.add(self.kb, "项目B/b1.md", "# b1\n")
        self.add(self.kb, "根笔记.md", "# 根\n")
        self.add(self.kb, "项目B/不是笔记.txt", "x")
        self.add(self.kb, ".obsidian/隐藏.md", "# 隐藏\n")
        out = self.lines("dirs")
        self.assertIn("项目A/ │ 2 篇", out)
        self.assertIn("项目B/ │ 1 篇", out)
        self.assertIn("（根目录） │ 1 篇", out)
        self.assertFalse(any(".obsidian" in l for l in out), out)

    def test_dirs_respects_kb_exclude(self):
        self.write_config(kb_dir=self.kb, kb_exclude="归档, 私密/")
        self.add(self.kb, "项目A/a.md", "# a\n")
        self.add(self.kb, "归档/old.md", "# old\n")
        self.add(self.kb, "私密/s.md", "# s\n")
        out = self.lines("dirs")
        self.assertIn("项目A/ │ 1 篇", out)
        self.assertFalse(any(l.startswith(("归档/", "私密/")) for l in out), out)
        self.assertIn("（已排除：归档, 私密）", out)

    def test_dirs_personal(self):
        self.add(self.kb, "工程/x.md", "# x\n")
        self.add(self.personal, "生活/体检.md", "# 体检\n")
        out = self.lines("dirs", "--personal")
        self.assertEqual(out, ["生活/ │ 1 篇"])

    # ---- list ----

    def test_list_rows_and_subdir(self):
        self.add(self.kb, "项目A/a.md", note({"type": "decision", "updated": "2026-03-04T10:00", "summary": "选型结论"}))
        self.add(self.kb, "项目B/b.md", note({"type": "guide", "created": "2026-01-02"}, "# B\n\n正文第一段\n"))
        out = self.lines("list")
        self.assertEqual(out, [
            "项目A/a.md │ decision │ 2026-03-04 │ 选型结论",
            "项目B/b.md │ guide │ 2026-01-02 │ 正文第一段",
        ])
        self.assertEqual(self.paths(self.lines("list", "项目B")), ["项目B/b.md"])

    def test_list_limit(self):
        for i in range(5):
            self.add(self.kb, f"p/n{i}.md", note({"summary": f"第{i}篇"}))
        out = self.lines("list", "-n", "2")
        self.assertEqual(self.paths(out), ["p/n0.md", "p/n1.md"])
        self.assertEqual(out[-1], "……共 5 篇，只列出前 2 篇（用 -n 调整）")
        self.assertFalse(any("……" in l for l in self.lines("list", "-n", "5")))

    def test_list_default_limit_is_20(self):
        for i in range(25):
            self.add(self.kb, f"p/n{i:02d}.md", note({"summary": "x"}))
        out = self.lines("list")
        self.assertEqual(len(self.paths(out)), 20)
        self.assertIn("……共 25 篇", out[-1])

    def test_list_summary_truncated(self):
        self.add(self.kb, "p/long.md", note({"summary": "字" * 100}))
        summary = self.lines("list")[0].split(SEP)[3]
        self.assertEqual(summary, "字" * 70 + "…")

    def test_list_skips_excluded(self):
        self.write_config(kb_dir=self.kb, kb_exclude="归档")
        self.add(self.kb, "项目A/a.md", "# a\n")
        self.add(self.kb, "归档/old.md", "# old\n")
        self.assertEqual(self.paths(self.lines("list")), ["项目A/a.md"])

    def test_list_personal(self):
        self.add(self.kb, "工程/x.md", "# x\n")
        self.add(self.personal, "生活/体检.md", note({"type": "log", "created": "2026-05-01", "summary": "年度体检"}))
        self.assertEqual(self.lines("list", "--personal"), ["生活/体检.md │ log │ 2026-05-01 │ 年度体检"])

    def test_list_missing_subdir_exits_nonzero(self):
        r = self.run_kb("list", "没有这个目录", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("目录不存在", r.stderr)

    # ---- 没有 frontmatter 的老笔记 ----

    def test_note_without_frontmatter(self):
        mtime = time.mktime(datetime(2025, 6, 15, 12, 0).timetuple())
        self.add(self.kb, "老/旧笔记.md",
                 "# 部署手册\n\n```\n# 代码块里的不是标题\n```\n\n> **注意**：先备份数据库再升级\n\n## 步骤\n",
                 mtime=mtime)
        self.assertEqual(self.lines("list"), ["老/旧笔记.md │ - │ 2025-06-15 │ 注意：先备份数据库再升级"])
        # 标题从一级标题取，参与检索
        self.assertEqual(self.paths(self.lines("search", "部署手册")), ["老/旧笔记.md"])

    # ---- search ----

    def test_search_requires_terms(self):
        r = self.run_kb("search", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("用法", r.stderr)

    def test_search_no_hit(self):
        self.add(self.kb, "p/a.md", note({"summary": "苹果"}))
        self.assertEqual(self.out("search", "香蕉").strip(), "没有找到相关笔记。")

    def test_search_multiple_terms_keeps_top_tier(self):
        self.add(self.kb, "p/both.md", note({"summary": "缓存 和 并发"}))
        self.add(self.kb, "p/one.md", note({"summary": "只讲缓存"}))
        out = self.lines("search", "缓存", "并发")
        self.assertTrue(out[0].startswith("找到 1 篇，命中全部 2 个词"), out[0])
        self.assertEqual(self.paths(out), ["p/both.md"])

    def test_search_partial_match_header(self):
        self.add(self.kb, "p/one.md", note({"summary": "只讲缓存"}))
        out = self.lines("search", "缓存", "并发")
        self.assertTrue(out[0].startswith("找到 1 篇，最多命中 1/2 个词"), out[0])

    def test_search_synonyms_with_pipe(self):
        self.add(self.kb, "p/a.md", note({"summary": "线上报错排查"}))
        self.add(self.kb, "p/b.md", note({"summary": "数据库故障复盘"}))
        self.add(self.kb, "p/c.md", note({"summary": "无关内容"}))
        out = self.lines("search", "报错|故障|异常")
        self.assertTrue(out[0].startswith("找到 2 篇，命中全部 1 个词"), out[0])
        self.assertEqual(sorted(self.paths(out)), ["p/a.md", "p/b.md"])

    def test_search_is_case_insensitive(self):
        self.add(self.kb, "p/a.md", note({"summary": "Panorama 全景图"}))
        self.assertEqual(self.paths(self.lines("search", "PANORAMA")), ["p/a.md"])

    def test_search_matches_path_and_tags(self):
        self.add(self.kb, "redis/x.md", note({"summary": "无关"}))
        self.add(self.kb, "p/y.md", note({"tags": "[kafka, mq]", "summary": "无关"}))
        self.assertEqual(self.paths(self.lines("search", "redis")), ["redis/x.md"])
        self.assertEqual(self.paths(self.lines("search", "kafka")), ["p/y.md"])

    def test_search_subdir(self):
        self.add(self.kb, "项目A/a.md", note({"summary": "缓存设计"}))
        self.add(self.kb, "项目B/b.md", note({"summary": "缓存设计"}))
        self.assertEqual(self.paths(self.lines("search", "缓存", "-d", "项目B")), ["项目B/b.md"])

    def test_search_limit(self):
        for i in range(4):
            self.add(self.kb, f"p/n{i}.md", note({"summary": "缓存"}))
        out = self.lines("search", "缓存", "-n", "2")
        self.assertEqual(out[0], "找到 4 篇，命中全部 1 个词，显示前 2 篇（路径 │ 类型 │ 日期 │ 摘要）：")
        self.assertEqual(len(self.paths(out)), 2)

    def test_search_drops_scores_far_below_top(self):
        # 命中摘要的得 10 分以上；只在长正文里出现一次的不到 1 分，低于第一名的 1/4，被截掉
        self.add(self.kb, "p/head.md", note({"summary": "缓存方案"}))
        self.add(self.kb, "p/body.md", note({"summary": "别的事"}, "填充\n" * 2000 + "这里提到一次缓存\n"))
        out = self.lines("search", "缓存")
        self.assertEqual(self.paths(out), ["p/head.md"])
        self.assertTrue(out[0].startswith("找到 1 篇"), out[0])

    def test_search_keeps_close_scores_ranked(self):
        # 两篇都命中摘要，正文次数不同：都保留，次数多的排前面
        self.add(self.kb, "p/a.md", note({"summary": "缓存"}, "缓存\n"))
        self.add(self.kb, "p/b.md", note({"summary": "缓存"}, "缓存\n" * 4))
        self.assertEqual(self.paths(self.lines("search", "缓存")), ["p/b.md", "p/a.md"])

    def test_search_folds_versions_to_latest(self):
        self.add(self.kb, "p/架构方案-简版.md", note({"summary": "缓存 简版"}))
        self.add(self.kb, "p/架构方案.md", note({"summary": "缓存"}))
        self.add(self.kb, "p/架构方案-终版.md", note({"summary": "缓存 终版"}))
        self.add(self.kb, "p/别的.md", note({"summary": "缓存"}))
        out = self.lines("search", "缓存")
        self.assertTrue(out[0].startswith("找到 2 篇"), out[0])
        rows = [l for l in out if SEP in l and not l.startswith("找到")]
        folded = [l for l in rows if l.startswith("p/架构方案")]
        self.assertEqual(len(folded), 1, rows)
        self.assertTrue(folded[0].startswith("p/架构方案-终版.md │"), folded[0])
        self.assertTrue(folded[0].endswith("（另有 2 个版本，加 --all 查看）"), folded[0])
        self.assertFalse(any(l.startswith("p/别的.md") and "另有" in l for l in rows))

    def test_search_version_ranking_vn_and_revision(self):
        self.add(self.kb, "p/方案 v2.md", note({"summary": "缓存"}))
        self.add(self.kb, "p/方案 v10.md", note({"summary": "缓存"}))
        self.add(self.kb, "p/方案（修订版）.md", note({"summary": "缓存"}))
        out = self.lines("search", "缓存")
        self.assertEqual(self.paths(out), ["p/方案 v10.md"])
        self.assertIn("（另有 2 个版本", out[1])

    def test_search_does_not_fold_across_directories(self):
        self.add(self.kb, "a/方案.md", note({"summary": "缓存"}))
        self.add(self.kb, "b/方案-终版.md", note({"summary": "缓存"}))
        self.assertEqual(sorted(self.paths(self.lines("search", "缓存"))), ["a/方案.md", "b/方案-终版.md"])

    def test_search_all_shows_every_version(self):
        self.add(self.kb, "p/架构方案-简版.md", note({"summary": "缓存"}))
        self.add(self.kb, "p/架构方案.md", note({"summary": "缓存"}))
        self.add(self.kb, "p/架构方案-终版.md", note({"summary": "缓存"}))
        out = self.lines("search", "缓存", "--all")
        self.assertTrue(out[0].startswith("找到 3 篇"), out[0])
        self.assertEqual(sorted(self.paths(out)), ["p/架构方案-简版.md", "p/架构方案-终版.md", "p/架构方案.md"])
        self.assertFalse(any("另有" in l for l in out))

    def test_search_skips_excluded(self):
        self.write_config(kb_dir=self.kb, kb_exclude="归档,模板")
        self.add(self.kb, "项目A/a.md", note({"summary": "缓存"}))
        self.add(self.kb, "归档/old.md", note({"summary": "缓存"}))
        self.add(self.kb, "模板/t.md", note({"summary": "缓存"}))
        self.assertEqual(self.paths(self.lines("search", "缓存")), ["项目A/a.md"])

    def test_search_personal(self):
        self.add(self.kb, "工程/x.md", note({"summary": "体检"}))
        self.add(self.personal, "生活/体检.md", note({"summary": "年度体检"}))
        self.assertEqual(self.paths(self.lines("search", "体检", "--personal")), ["生活/体检.md"])
        self.assertEqual(self.paths(self.lines("--personal", "search", "体检")), ["生活/体检.md"])
        self.assertEqual(self.paths(self.lines("search", "体检")), ["工程/x.md"])

    # ---- outline ----

    OUTLINE_NOTE = note(
        {"type": "decision", "updated": "2026-02-03", "tags": "[缓存, redis]", "summary": "选 Redis 做缓存"},
        "# 缓存选型\n\n正文\n\n## 背景\n\n```bash\n# 注释不是标题\n```\n\n### 细节\n\n#### 四级不列\n\n## 结论\n",
    )

    def test_outline_prints_summary_and_numbered_headings(self):
        self.add(self.kb, "项目A/缓存.md", self.OUTLINE_NOTE)
        out = self.out("outline", "项目A/缓存.md").splitlines()
        total = len(self.OUTLINE_NOTE.splitlines())
        self.assertEqual(out[0], f"项目A/缓存.md │ decision │ 2026-02-03 │ 选 Redis 做缓存 │ 共 {total} 行")
        self.assertEqual(out[1], "tags: [缓存, redis]")
        self.assertEqual(out[2:], [
            "    7  缓存选型",
            "   11    背景",
            "   17      细节",
            "   21    结论",
        ])

    def test_outline_accepts_absolute_path(self):
        path = self.add(self.kb, "项目A/缓存.md", self.OUTLINE_NOTE)
        self.assertTrue(self.out("outline", path).startswith("项目A/缓存.md │ decision │"))

    def test_outline_note_without_frontmatter(self):
        self.add(self.kb, "老/旧.md", "# 旧标题\n\n第一段正文\n\n## 小节\n")
        out = self.out("outline", "老/旧.md").splitlines()
        self.assertTrue(out[0].startswith("老/旧.md │ - │ "), out[0])
        self.assertTrue(out[0].endswith(" │ 第一段正文 │ 共 5 行"), out[0])
        self.assertEqual(out[1:], ["    1  旧标题", "    5    小节"])

    def test_outline_personal(self):
        self.add(self.personal, "生活/体检.md", "# 体检\n\n记录\n")
        out = self.out("outline", "生活/体检.md", "--personal").splitlines()
        self.assertTrue(out[0].startswith("生活/体检.md │"), out[0])
        self.assertEqual(out[1:], ["    1  体检"])

    def test_outline_missing_note_exits_nonzero(self):
        r = self.run_kb("outline", "没有.md", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("读不到笔记", r.stderr)

    # ---- 其他 ----

    def test_unknown_command_exits_nonzero(self):
        r = self.run_kb("frobnicate", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("未知子命令", r.stderr)

    def test_help(self):
        self.assertIn("用法", self.out("--help"))


if __name__ == "__main__":
    unittest.main()
