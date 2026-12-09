"""dispatch-pages 的 Orca 产物出口：用一个假的 orca 可执行文件代替真的，不联网、不上传。

假 orca 把每次调用记进日志；按文件路径记住「分享过没有」，行为和真的一致：
没分享过的文件 update 会失败，share 每次都新建一个产物。
"""
import os
import stat
import subprocess
import sys
import tempfile
import unittest

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "dispatch-pages")
PAGE = "<title>演示文档</title>\n<p>正文</p>\n"
FAKE = r'''#!/usr/bin/env python3
import hashlib, json, os, sys
state = os.environ["FAKE_ORCA_STATE"]
with open(os.path.join(state, "calls.log"), "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
if os.environ.get("FAKE_ORCA_BROKEN"):
    print("boom", file=sys.stderr); sys.exit(1)
verb, path = sys.argv[2], sys.argv[3]
mark = os.path.join(state, hashlib.sha1(path.encode()).hexdigest())
def ok():
    print(json.dumps({"ok": True, "result": {"artifact": {"expiresAt": "2027-01-08T00:00:00.000Z"},
                                             "shareUrl": "https://share.test/a/" + os.path.basename(mark)[:6]}}))
def no():
    print(json.dumps({"ok": False, "error": {"message": "This file has not been shared from the active Orca profile."}}))
    sys.exit(1)
if verb == "share":
    assert os.path.isfile(path), path
    open(mark, "w").close(); ok()
elif verb == "update":
    ok() if os.path.exists(mark) else no()
elif verb == "unshare":
    if os.path.exists(mark):
        os.remove(mark); ok()
    else:
        no()
'''


class OrcaOutletTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.repo = os.path.join(t, "site")
        os.makedirs(self.repo)
        for cmd in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"]):
            subprocess.run(["git", "-C", self.repo, *cmd], check=True)
        self.config = os.path.join(t, "config")
        self.write_config("")
        self.src = os.path.join(t, "demo.html")
        with open(self.src, "w", encoding="utf-8") as f:
            f.write(PAGE)
        self.state = os.path.join(t, "orca-state")
        os.makedirs(self.state)
        self.fake = os.path.join(t, "orca")
        with open(self.fake, "w", encoding="utf-8") as f:
            f.write(FAKE)
        os.chmod(self.fake, os.stat(self.fake).st_mode | stat.S_IXUSR)

    def write_config(self, extra):
        with open(self.config, "w", encoding="utf-8") as f:
            f.write(f"pages_repo={self.repo}\npages_url=https://example.test\npages_title=测试站\n{extra}")

    def run_tool(self, *args, orca=True, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ORCA_", "DISPATCH_"))}
        env.update(DISPATCH_CONFIG=self.config, FAKE_ORCA_STATE=self.state)
        if orca:
            env["ORCA_CLI_COMMAND"] = self.fake
        env.update(extra)
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, encoding="utf-8", env=env)

    def publish(self, *more, **kw):
        return self.run_tool("publish", self.src, "--slug", "demo-page", "--desc", "一句话", "--no-push", *more, **kw)

    def calls(self):
        p = os.path.join(self.state, "calls.log")
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return [line.split() for line in f.read().splitlines()]

    def verbs(self):
        return [c[1] for c in self.calls()]

    def test_first_publish_shares_the_placed_file(self):
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.verbs(), ["update", "share"])
        placed = os.path.realpath(os.path.join(self.repo, "文档", "其他", "演示文档.html"))
        self.assertEqual(os.path.realpath(self.calls()[1][2]), placed)
        self.assertIn("网址：https://example.test/p/demo-page/", r.stdout)
        self.assertIn("Orca 产物：https://share.test/a/", r.stdout)
        self.assertIn("2027-01-08", r.stdout)

    def test_republish_updates_instead_of_sharing_again(self):
        self.publish()
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.verbs(), ["update", "share", "update"])
        self.assertIn("Orca 产物：https://share.test/a/", r.stdout)

    def test_moved_file_unshares_the_old_path(self):
        self.publish()
        r = self.publish("--project", "演示项目")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.verbs(), ["update", "share", "unshare", "update", "share"])
        self.assertIn(os.path.join("文档", "其他", "演示文档.html"), self.calls()[2][2])
        self.assertIn(os.path.join("文档", "演示项目", "演示文档.html"), self.calls()[4][2])

    def test_outside_orca_nothing_is_called(self):
        r = self.publish(orca=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Orca", r.stdout)

    def test_switches_turn_the_outlet_off(self):
        r = self.publish(DISPATCH_ORCA="off")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.write_config("orca_artifacts=off\n")
        r = self.publish()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), [])
        self.assertNotIn("Orca", r.stdout)

    def test_orca_failure_does_not_fail_the_publish(self):
        r = self.publish(FAKE_ORCA_BROKEN="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("网址：https://example.test/p/demo-page/", r.stdout)
        self.assertIn("Orca 产物未更新", r.stdout)

    def test_blocked_page_is_not_shared(self):
        with open(self.src, "w", encoding="utf-8") as f:
            f.write("<title>演示文档</title><p>/Users/someone/secret/path.txt</p>")
        r = self.publish()
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.calls(), [])

    def test_remove_unshares(self):
        self.publish()
        r = self.run_tool("remove", "demo-page", "--no-push")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.verbs(), ["update", "share", "unshare"])
        self.assertIn("Orca 产物已删除", r.stdout)


if __name__ == "__main__":
    unittest.main()
