"""dispatch:doc 的模板文件检查：骨架齐全、类型表与模板文件一一对应、起手页可用。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "skills" / "doc"
SKELETON = ["> **一句话结论**", "| 类型 | 阶段 | 负责人 | 读者 | 状态 | 更新 | 上游 → 下游 |", "![图：", "| 谁 | 何时 | 做什么 |"]


class DocTemplateTest(unittest.TestCase):
    def templates(self):
        return sorted((DOC / "templates").glob("*.md"))

    def test_sixteen_templates_with_full_skeleton(self):
        files = self.templates()
        self.assertEqual(len(files), 16, [f.name for f in files])
        for f in files:
            text = f.read_text(encoding="utf-8")
            for part in SKELETON:
                self.assertIn(part, text, f"{f.name} 缺少骨架：{part}")
            # 正文至少 3 节，加上风险、下一步两节
            self.assertGreaterEqual(len(re.findall(r"^## ", text, re.M)), 5, f.name)

    def test_skill_table_matches_template_files(self):
        skill = (DOC / "SKILL.md").read_text(encoding="utf-8")
        listed = set(re.findall(r"`templates/([a-z]+\.md)`", skill))
        on_disk = {f.name for f in self.templates()}
        self.assertEqual(listed, on_disk)

    def test_kit_page_is_usable(self):
        kit = (DOC / "kit.html").read_text(encoding="utf-8")
        self.assertIn("const DOC=", kit)
        self.assertRegex(kit, r"roughjs@\d+\.\d+\.\d+/")  # 版本钉死
        self.assertIn("if(!window.rough)", kit)  # 离线时降级，不白屏
        self.assertIn("ZCOOL+KuaiLe", kit)
        self.assertNotIn("window.claude", kit)  # 不用 Artifact 专属能力，能发文档站

    def test_router_points_to_doc_skill(self):
        router = (ROOT / "router" / "ROUTER.md").read_text(encoding="utf-8")
        self.assertIn("dispatch:doc", router)


if __name__ == "__main__":
    unittest.main()
