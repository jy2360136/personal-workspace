from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from phase0_agent.workbench_projection import (  # noqa: E402
    _descendant_ids,
    _most_specific_topic_ids,
    _topic_graph,
)


class TopicHierarchyProjectionTests(unittest.TestCase):
    def test_topic_graph_depth(self):
        topics = [
            {"Topic ID": "root"},
            {"Topic ID": "child", "Parent Topic ID": "root"},
            {"Topic ID": "grandchild", "Parent Topic ID": "child"},
        ]
        parents, depths = _topic_graph(topics)
        self.assertEqual("root", parents["child"])
        self.assertEqual(0, depths["root"])
        self.assertEqual(1, depths["child"])
        self.assertEqual(2, depths["grandchild"])

    def test_descendant_ids(self):
        children = {"root": ["a", "b"], "a": ["c"]}
        self.assertEqual(["a", "b", "c"], _descendant_ids("root", children))

    def test_most_specific_topic_removes_parent_duplicate(self):
        parents = {"parent": "", "child": "parent"}
        self.assertEqual(["child"], _most_specific_topic_ids(["parent", "child"], parents))

    def test_most_specific_keeps_distinct_topics_at_same_depth(self):
        parents = {"a": "root", "b": "root", "root": ""}
        self.assertEqual(["a", "b"], _most_specific_topic_ids(["a", "b"], parents))

    def test_cycle_is_rejected(self):
        topics = [
            {"Topic ID": "a", "Parent Topic ID": "b"},
            {"Topic ID": "b", "Parent Topic ID": "a"},
        ]
        with self.assertRaises(ValueError):
            _topic_graph(topics)


if __name__ == "__main__":
    unittest.main()
