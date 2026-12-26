import unittest
from unittest.mock import patch

import sync_discussions as s


class SyncTest(unittest.TestCase):
    def test_rename_and_move(self):
        for dest in ("a", "b"):
            self.assertEqual(list(s.changes({"a": "原"}, {dest: "新"}, {"a": dest})), [("原", "新")])

    def test_no_change_or_ambiguous(self):
        for old, new in [({}, {"a": "新"}), ({"a": "原"}, {}),
                         ({"a": "原"}, {"a": "原"}),
                         ({"a": "原", "b": "原"}, {"a": "新"}),
                         ({"a": "原"}, {"a": "新", "b": "新"}),
                         ({"a": "原", "b": "新"}, {"a": "新", "b": "原"})]:
            self.assertEqual(list(s.changes(old, new, {})), [])

    @patch("sync_discussions.graphql")
    def test_only_title_updated(self, api):
        d = dict(id="123", title="原", number=7, author=dict(login="giscus"),
                 category=dict(id=s.CATEGORY), viewerCanUpdate=True)
        for threads in [[], [dict(d, title="新")], [d, dict(d, title="新")],
                        [dict(d, author=None)], [dict(d, category=dict(id="other"))]]:
            s.sync([("原", "新")], threads)
        api.assert_not_called()
        api.return_value = {"updateDiscussion": {"discussion": {"id": "123", "title": "新"}}}
        s.sync([("原", "新")], [d])
        self.assertEqual(api.call_args.kwargs, {"id": "123", "title": "新"})
        self.assertNotIn("body", api.call_args.args[0])
        self.assertEqual(api.call_count, 1)

    def test_decode_body(self):
        encoded = (
            "# p/%E7%9C%8B%E9%80%8F/\n\n"
            "正文摘要。\n\n"
            "https://ranch007.github.io/p/%E7%9C%8B%E9%80%8F/\n\n"
            "<!-- sha1: 91c03981a10fc1ebf878a0c3c9eefc729f1e3d2b -->"
        )
        expected = (
            "# p/看透/\n\n"
            "正文摘要。\n\n"
            "[https://ranch007.github.io/p/看透/](https://ranch007.github.io/p/%E7%9C%8B%E9%80%8F/)\n\n"
            "<!-- sha1: 91c03981a10fc1ebf878a0c3c9eefc729f1e3d2b -->"
        )
        self.assertEqual(s.decode_body(encoded), expected)
        self.assertEqual(s.decode_body(expected), expected)
        ascii_body = "# talk/\n\nhttps://ranch007.github.io/talk/\n"
        self.assertEqual(s.decode_body(ascii_body), ascii_body)
        unsafe = "# p/%FF%0A/\n\nhttps://ranch007.github.io/p/%0A/"
        self.assertEqual(s.decode_body(unsafe), unsafe)

    @patch("sync_discussions.graphql")
    def test_decode_discussions_only_body_updated(self, api):
        body = "# p/%E7%9C%8B/\n\nhttps://ranch007.github.io/p/%E7%9C%8B/\n\n<!-- sha1: abc -->"
        expected = "# p/看/\n\n[https://ranch007.github.io/p/看/](https://ranch007.github.io/p/%E7%9C%8B/)\n\n<!-- sha1: abc -->"
        d = dict(id="123", number=2, title="看", body=body, author=dict(login="giscus"),
                 category=dict(id=s.CATEGORY), viewerCanUpdate=True)
        for threads in [[dict(d, author=dict(login="Ranch007"))],
                        [dict(d, category=dict(id="other"))],
                        [dict(d, body=expected)]]:
            s.decode_discussions(threads)
        s.decode_discussions([d], number=99)
        api.assert_not_called()
        api.return_value = {"updateDiscussion": {"discussion": {"id": "123", "body": expected}}}
        s.decode_discussions([d], number=2)
        self.assertEqual(api.call_args.kwargs, {"id": "123", "body": expected})
        self.assertNotIn("title", api.call_args.args[0])
        self.assertEqual(api.call_count, 1)


import contextlib
import tempfile
from pathlib import Path


class HistoryTest(unittest.TestCase):
    def test_cms_move(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            s.git("init", "-q")
            path = Path("content/post/原名/index.md")
            path.parent.mkdir(parents=True)
            path.write_text("---\ntitle: 原名\ndate: 2026-12-22\n---\n正文保持原样，不应该影响评论。\n", encoding="utf-8")
            def commit():
                s.git("add", "content")
                s.git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "test")
            commit()
            new = Path("content/post/新名/index.md")
            new.parent.mkdir()
            path.rename(new)
            new.write_text(new.read_text(encoding="utf-8").replace("原名", "新名"), encoding="utf-8")
            commit()
            self.assertEqual(s.plan("HEAD^", "HEAD"), [("原名", "新名")])

if __name__ == "__main__":
    unittest.main()
