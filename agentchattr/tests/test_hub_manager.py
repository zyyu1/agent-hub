"""agent-hub：Manager 派活规则（router.py 的 manager_checker）。

规则：
  - 没有指定 Manager：与上游完全一致（任何 agent 的 @ 都能叫醒人，靠 max_hops 防循环）
  - 指定了 Manager：人的 @ 照常；Manager 的 @ 能叫醒其他 agent；其他 agent 的 @ 不叫醒任何人
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from router import Router

AGENTS = ["deepseek", "claude", "codex"]


def make(managers=None, max_hops=4):
    return Router(AGENTS, default_mention="none", max_hops=max_hops,
                  manager_checker=(lambda: set(managers)) if managers is not None else None)


class NoManagerKeepsUpstreamBehavior(unittest.TestCase):
    def test_agent_mention_routes_without_manager(self):
        r = make()
        self.assertEqual(r.get_targets("claude", "@codex 帮我看下"), ["codex"])

    def test_empty_manager_set_is_upstream_behavior(self):
        r = make(managers=[])
        self.assertEqual(r.get_targets("claude", "@codex 帮我看下"), ["codex"])


class ManagerMode(unittest.TestCase):
    def test_human_without_mention_wakes_nobody(self):
        r = make(["deepseek"])
        self.assertEqual(r.get_targets("ben", "大家好，今天先不开工"), [])

    def test_human_mention_wakes_only_that_agent(self):
        r = make(["deepseek"])
        self.assertEqual(r.get_targets("ben", "@claude 这个页面怎么设计？"), ["claude"])

    def test_manager_mention_dispatches(self):
        r = make(["deepseek"])
        self.assertEqual(sorted(r.get_targets("deepseek", "@claude 出设计稿；@codex 实现 list.html")),
                         ["claude", "codex"])

    def test_worker_mention_does_not_wake_anyone(self):
        r = make(["deepseek"])
        self.assertEqual(r.get_targets("codex", "@deepseek 我做完了，请验收"), [])
        self.assertEqual(r.get_targets("claude", "@codex 你来实现吧"), [])

    def test_manager_name_is_case_insensitive(self):
        r = make(["DeepSeek"])
        self.assertEqual(r.get_targets("deepseek", "@codex 开工"), ["codex"])

    def test_manager_does_not_wake_itself(self):
        r = make(["deepseek"])
        self.assertEqual(r.get_targets("deepseek", "@deepseek 自言自语"), [])

    def test_loop_guard_still_applies_to_manager(self):
        r = make(["deepseek"], max_hops=2)
        self.assertEqual(r.get_targets("deepseek", "@codex 1"), ["codex"])
        self.assertEqual(r.get_targets("deepseek", "@codex 2"), ["codex"])
        self.assertEqual(r.get_targets("deepseek", "@codex 3"), [])
        self.assertTrue(r.is_paused("general"))
        # 人发言会解除暂停
        self.assertEqual(r.get_targets("ben", "@deepseek 继续"), ["deepseek"])
        self.assertEqual(r.get_targets("deepseek", "@codex 4"), ["codex"])

    def test_role_change_takes_effect_immediately(self):
        current = {"deepseek"}
        r = Router(AGENTS, default_mention="none", manager_checker=lambda: current)
        self.assertEqual(r.get_targets("claude", "@codex 你来"), [])
        current.clear()
        current.add("claude")
        self.assertEqual(r.get_targets("claude", "@codex 你来"), ["codex"])

    def test_broken_checker_falls_back_to_upstream(self):
        def boom():
            raise RuntimeError("roles file unreadable")
        r = Router(AGENTS, default_mention="none", manager_checker=boom)
        self.assertEqual(r.get_targets("claude", "@codex 你来"), ["codex"])


class AppWiring(unittest.TestCase):
    """app.py 依赖 fastapi，这里只检查接线的源码契约"""
    SRC = (ROOT / "app.py").read_text("utf-8")

    def test_router_gets_manager_checker(self):
        self.assertIn("manager_checker=lambda: _hub_managers(cfg)", self.SRC)

    def test_managers_from_config_and_roles(self):
        body = self.SRC[self.SRC.index("def _hub_managers"):]
        body = body[:body.index("\n# --- broadcasting ---")]
        self.assertIn('get("manager")', body)
        self.assertIn("get_all_roles()", body)

    def test_config_sets_deepseek_manager(self):
        import tomllib
        cfg = tomllib.loads((ROOT / "config.toml").read_text("utf-8"))
        self.assertEqual(cfg["routing"]["manager"], "deepseek")
        self.assertEqual(cfg["agents"]["deepseek"]["type"], "api")
        self.assertEqual(cfg["agents"]["deepseek"]["api_key_env"], "DEEPSEEK_API_KEY")


if __name__ == "__main__":
    unittest.main()
