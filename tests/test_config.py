"""lib/config.py 和两个脚本的配置读取。

不碰用户真实的配置：每个用例都在临时目录里，HOME 和 DISPATCH_CONFIG 都指向临时目录。
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(ROOT, "bin", "dispatch-kb")
PAGES = os.path.join(ROOT, "bin", "dispatch-pages")

# 把配置读出来打印成 JSON，在子进程里跑，环境变量只影响这个子进程
DUMP = ("import json, sys; sys.path.insert(0, sys.argv[1]); import config; "
        "print(json.dumps(config.load_config(env_overrides=sys.argv[2] == '1'), sort_keys=True))")

CONFIG_TEXT = """# 注释行
   # 前面带空白的注释行

kb_dir = ~/kb
personal_dir=~/personal
pages_url=https://example.com/?a=1&b=2
pages_deny = a=b, c
not a config line
UPPER=ignored
#kb_exclude=commented
kb_exclude=  归档 , 草稿   \n"""

EXPECTED = {
    "kb_dir": "~/kb",
    "personal_dir": "~/personal",
    "pages_url": "https://example.com/?a=1&b=2",
    "pages_deny": "a=b, c",
    "kb_exclude": "归档 , 草稿",
}


class ConfigBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        os.makedirs(self.home)
        self.config = os.path.join(self.tmp.name, "config")

    def tearDown(self):
        self.tmp.cleanup()

    def write_config(self, text, path=None):
        path = path or self.config
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def env(self, config=True, **extra):
        env = {k: v for k, v in os.environ.items()
               if k not in ("DISPATCH_CONFIG", "DISPATCH_KB_DIR", "DISPATCH_PERSONAL_DIR")}
        env["HOME"] = self.home
        env["DISPATCH_ORCA"] = "off"
        if config:
            env["DISPATCH_CONFIG"] = self.config
        env.update(extra)
        return env

    def run_script(self, script, *args, **env_kw):
        return subprocess.run([sys.executable, script, *args], capture_output=True, text=True,
                              env=self.env(**env_kw))

    def dump(self, env_overrides=True, **env_kw):
        import json
        r = subprocess.run([sys.executable, "-c", DUMP, os.path.join(ROOT, "lib"),
                            "1" if env_overrides else "0"],
                           capture_output=True, text=True, env=self.env(**env_kw))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)


class LoadConfigTest(ConfigBase):
    def test_parses_comments_blank_lines_equals_and_tilde(self):
        self.write_config(CONFIG_TEXT)
        self.assertEqual(self.dump(), EXPECTED)

    def test_default_path_under_home_when_no_dispatch_config(self):
        self.write_config("kb_dir=/x\n", os.path.join(self.home, ".claude", "dispatch", "config"))
        self.assertEqual(self.dump(config=False), {"kb_dir": "/x"})

    def test_dispatch_config_wins_over_home(self):
        self.write_config("kb_dir=/home-config\n", os.path.join(self.home, ".claude", "dispatch", "config"))
        self.write_config("kb_dir=/env-config\n")
        self.assertEqual(self.dump(), {"kb_dir": "/env-config"})

    def test_missing_file_gives_empty(self):
        self.assertEqual(self.dump(), {})

    def test_env_overrides_kb_and_personal(self):
        self.write_config(CONFIG_TEXT)
        cfg = self.dump(DISPATCH_KB_DIR="/env/kb", DISPATCH_PERSONAL_DIR="/env/p")
        self.assertEqual(cfg["kb_dir"], "/env/kb")
        self.assertEqual(cfg["personal_dir"], "/env/p")
        self.assertEqual(cfg["pages_url"], EXPECTED["pages_url"])

    def test_empty_env_does_not_override(self):
        self.write_config(CONFIG_TEXT)
        self.assertEqual(self.dump(DISPATCH_KB_DIR="", DISPATCH_PERSONAL_DIR=""), EXPECTED)

    def test_env_overrides_off(self):
        self.write_config(CONFIG_TEXT)
        self.assertEqual(self.dump(env_overrides=False, DISPATCH_KB_DIR="/env/kb"), EXPECTED)


class DispatchKbConfigTest(ConfigBase):
    def make_dirs(self):
        for d in ("kb", "personal"):
            os.makedirs(os.path.join(self.home, d))

    def test_tilde_paths_expand_against_home(self):
        self.make_dirs()
        self.write_config(CONFIG_TEXT)
        r = self.run_script(KB, "path")
        self.assertEqual((r.returncode, r.stdout), (0, os.path.join(self.home, "kb") + "\n"))
        r = self.run_script(KB, "personal-path")
        self.assertEqual((r.returncode, r.stdout), (0, os.path.join(self.home, "personal") + "\n"))

    def test_reads_default_config_under_home(self):
        self.make_dirs()
        self.write_config(CONFIG_TEXT, os.path.join(self.home, ".claude", "dispatch", "config"))
        r = self.run_script(KB, "path", config=False)
        self.assertEqual((r.returncode, r.stdout), (0, os.path.join(self.home, "kb") + "\n"))

    def test_env_kb_dir_overrides_config(self):
        self.make_dirs()
        self.write_config(CONFIG_TEXT)
        other = os.path.join(self.tmp.name, "other")
        os.makedirs(other)
        r = self.run_script(KB, "path", DISPATCH_KB_DIR=other)
        self.assertEqual(r.stdout, other + "\n")

    def test_no_config_exit_code_and_message(self):
        r = self.run_script(KB, "path")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertEqual(r.stderr, "未配置知识库：在 ~/.claude/dispatch/config 写入 kb_dir=<目录>，"
                                   "或设置环境变量 DISPATCH_KB_DIR。\n")
        r = self.run_script(KB, "personal-path", config=False)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertEqual(r.stderr, "未配置个人笔记库：在 ~/.claude/dispatch/config 写入 personal_dir=<目录>，"
                                   "或设置环境变量 DISPATCH_PERSONAL_DIR。\n")


class DispatchPagesConfigTest(ConfigBase):
    def test_url_reads_value_with_equals_and_tilde_repo(self):
        os.makedirs(os.path.join(self.home, "site", ".git"))
        self.write_config(CONFIG_TEXT + "pages_repo=~/site\n")
        r = self.run_script(PAGES, "url")
        self.assertEqual((r.returncode, r.stdout), (0, "https://example.com/?a=1&b=2\n"), r.stderr)

    def test_no_config_exit_code_and_message(self):
        for config in (True, False):
            r = self.run_script(PAGES, "url", config=config)
            self.assertEqual((r.returncode, r.stdout), (1, ""))
            self.assertEqual(r.stderr, "未配置文档站：在 ~/.claude/dispatch/config 写入 "
                                       "pages_repo=<站点仓库目录> 和 pages_url=<网址>。\n")

    def test_ignores_kb_env_override(self):
        # 文档站原本不认 DISPATCH_KB_DIR：没配 kb_dir 时，设了环境变量也照样报未配置
        self.write_config("kb_public=公开\n")
        kb = os.path.join(self.tmp.name, "kb")
        os.makedirs(kb)
        r = self.run_script(PAGES, "kb-sync", "--dry-run", DISPATCH_KB_DIR=kb)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "未配置知识库：在 ~/.claude/dispatch/config 写入 kb_dir=<目录>。\n")


if __name__ == "__main__":
    unittest.main()
