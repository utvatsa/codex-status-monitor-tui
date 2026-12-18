"""Release launching never accepts paths, arbitrary revisions or mutable tags."""
import unittest
from unittest.mock import Mock, patch

import helpers
from cust_codex_status import releases


class ReleaseChecks(unittest.TestCase):
    def test_unknown_or_malformed(self):
        with patch.object(releases.subprocess, "Popen") as spawn:
            for value in ("HEAD", "../main", "--help", None, {}, []):
                with self.assertRaises(ValueError):
                    releases.launch(value)
            spawn.assert_not_called()

    def test_moved_tag(self):
        with patch.object(releases.Path, "exists", return_value=True), \
                patch.object(releases.subprocess, "check_output", return_value=b"0"*40) as read:
            with self.assertRaises(ValueError):
                releases.run(next(iter(releases.RELEASES)), ["--version"])
            self.assertEqual(read.call_count, 1)

    def test_missing_origin_and_missing_header(self):
        for headers in ({"Host":"localhost:8000","X-Monitor-Release":"1"},
                        {"Host":"localhost:8000","Origin":"http://localhost:8000"}):
            handler = Mock(headers=headers)
            with patch.object(releases, "launch") as launch:
                releases.handle(handler, {})
                launch.assert_not_called()
                self.assertEqual(handler._send.call_args.args[0], 403)
