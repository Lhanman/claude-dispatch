"""hook 脚本和 dispatch-verify 的行为测试：都当成黑盒，用子进程跑。"""
import json
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSION_START = os.path.join(ROOT, "hooks", "session-start.sh")
PROMPT_SUBMIT = os.path.join(ROOT, "hooks", "prompt-submit.sh")
VERIFY = os.path.join(ROOT, "bin", "dispatch-verify")


class HookCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = self.tmp.name

    def env(self, **extra):
        """干净的环境：HOME 指到空目录（没有 dispatch 配置），去掉外层会话带进来的 ORCA_* 和 DISPATCH_*。"""
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ORCA_", "DISPATCH_", "CLAUDE_PLUGIN_ROOT"))}
        env.update(HOME=self.home, TMPDIR=self.home)
        env.update(extra)
        return env

    def run_script(self, argv, stdin="", **extra):
        return subprocess.run(argv, input=stdin, capture_output=True, text=True,
                              encoding="utf-8", env=self.env(**extra), cwd=self.home)


class SessionStartTest(HookCase):
    def test_outside_orca_only_router_is_injected(self):
        r = self.run_script(["bash", SESSION_START])
        self.assertEqual(r.returncode, 0)
        self.assertTrue(r.stdout.startswith("# dispatch · 分级调度"))
        self.assertNotIn("## Orca 编排", r.stdout)
        self.assertNotIn("## 知识库", r.stdout)

    def test_router_stays_small_and_points_to_l3_flow(self):
        """ROUTER.md 每个会话都加载：L3/L4 的细则放在 skill 里，这里只留骨架。"""
        with open(os.path.join(ROOT, "router", "ROUTER.md"), encoding="utf-8") as f:
            router = f.read()
        self.assertLessEqual(len(router.encode("utf-8")), 4500)
        self.assertIn("dispatch:l3-flow", router)
        self.assertIn("tasks.md", router)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "skills", "l3-flow", "SKILL.md")))

    def test_inside_orca_orchestration_rules_are_appended(self):
        for var in ("ORCA_CLI_COMMAND", "ORCA_AGENT_SESSION_ID", "ORCA_TERMINAL_HANDLE"):
            with self.subTest(var=var):
                r = self.run_script(["bash", SESSION_START], **{var: "x"})
                self.assertEqual(r.returncode, 0)
                self.assertTrue(r.stdout.startswith("# dispatch · 分级调度"))
                self.assertIn("## Orca 编排", r.stdout)
                self.assertIn("dispatch:parallel", r.stdout)
                self.assertIn("dispatched worker", r.stdout)

    def test_orca_rules_can_be_switched_off(self):
        r = self.run_script(["bash", SESSION_START], ORCA_CLI_COMMAND="x", DISPATCH_ORCA="off")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("## Orca 编排", r.stdout)

    def test_no_placeholder_is_left_unrendered(self):
        r = self.run_script(["bash", SESSION_START], ORCA_CLI_COMMAND="x",
                            DISPATCH_KB_DIR=self.home, DISPATCH_PERSONAL_DIR=self.home)
        self.assertIn("## 知识库", r.stdout)
        self.assertIn("## 个人笔记库", r.stdout)
        self.assertNotIn("{{", r.stdout)


class PromptSubmitTest(HookCase):
    def submit(self, prompt, session="s1"):
        return self.run_script(["bash", PROMPT_SUBMIT],
                               stdin=json.dumps({"session_id": session, "prompt": prompt}, ensure_ascii=False))

    def test_no_marker_prints_nothing(self):
        for prompt in ("修一下分页越界", "见 issue#L2 的讨论", "#L5 不存在的级别", "##L2"):
            with self.subTest(prompt=prompt):
                r = self.submit(prompt)
                self.assertEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")

    def test_marker_sets_level_and_logs_it(self):
        r = self.submit("#L1 修一下分页越界")
        self.assertIn("〔L1 · 用户指定〕", r.stdout)
        log = os.path.join(self.home, ".claude", "dispatch", "overrides.log")
        with open(log, encoding="utf-8") as f:
            cols = f.read().rstrip("\n").split("\t")
        self.assertEqual(cols[1], "L1")
        self.assertEqual(cols[3], "")

    def test_second_marker_in_same_session_is_reported_as_change(self):
        self.submit("#L1 修一下分页越界")
        r = self.submit("确认升级 #L3")
        self.assertIn("〔L1→L3 · 用户确认〕", r.stdout)

    def test_other_session_does_not_see_previous_level(self):
        self.submit("#L1 修一下分页越界", session="a")
        r = self.submit("#L3 做个新功能", session="b")
        self.assertIn("〔L3 · 用户指定〕", r.stdout)
        self.assertNotIn("→", r.stdout)


class VerifyTest(HookCase):
    def test_single_string_is_run_by_shell(self):
        r = self.run_script([VERIFY, "echo one && echo two"])
        self.assertEqual(r.returncode, 0)
        self.assertIn("✔ 通过", r.stdout)
        self.assertIn("two", r.stdout)

    def test_separate_arguments_keep_their_boundaries(self):
        r = self.run_script([VERIFY, "python3", "-c", "print('a  b' + str(1 + 1))"])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("a  b2", r.stdout)

    def test_failure_propagates_exit_code_and_shows_errors(self):
        r = self.run_script([VERIFY, "echo 'Error: boom'; exit 7"])
        self.assertEqual(r.returncode, 7)
        self.assertIn("✘ 失败 · 退出码 7", r.stdout)
        self.assertIn("Error: boom", r.stdout)

    def test_no_command_is_a_usage_error(self):
        r = self.run_script([VERIFY])
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
