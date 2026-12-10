"""No-browser ownership controls for the one-shot deadline observer."""
import importlib.util
import os
from pathlib import Path
import signal
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location("deadline_observer", Path(__file__).with_name("observe_density_deadline.py"))
observer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(observer)


class OwnershipControls(unittest.TestCase):
    def tracker(self, row):
        value = observer.OwnershipTracker.__new__(observer.OwnershipTracker)
        value.records = {observer.token(row): row}
        value.event = Mock()
        return value

    def test_current_process_identity_has_real_starttime_and_group(self):
        row = observer.proc_stat(os.getpid())
        self.assertEqual(row["pid"], os.getpid())
        self.assertEqual(row["pgrp"], os.getpgrp())
        self.assertGreater(row["starttime"], 0)

    def test_unowned_pid_is_never_signaled(self):
        row = {"pid": 41, "starttime": 100, "state": "S"}
        tracker = self.tracker(row)
        with patch.object(observer.os, "pidfd_open") as opened, self.assertRaises(ValueError):
            tracker.signal_owned({**row, "pid": 42}, signal.SIGTERM)
        opened.assert_not_called()

    def test_reused_pid_is_not_opened(self):
        row = {"pid": 41, "starttime": 100, "state": "S"}
        tracker = self.tracker(row)
        with patch.object(observer, "proc_stat", return_value={**row, "starttime": 101}), patch.object(observer.os, "pidfd_open") as opened:
            tracker.signal_owned(row, signal.SIGTERM)
        opened.assert_not_called()

    def test_identity_is_rechecked_after_pidfd_open(self):
        row = {"pid": 41, "starttime": 100, "state": "S"}
        tracker = self.tracker(row)
        with patch.object(observer, "proc_stat", side_effect=[row, {**row, "starttime": 101}]), patch.object(observer.os, "pidfd_open", return_value=99), patch.object(observer.os, "close") as closed, patch.object(observer.signal, "pidfd_send_signal") as sent:
            tracker.signal_owned(row, signal.SIGTERM)
        sent.assert_not_called()
        closed.assert_called_once_with(99)

    def test_owned_matching_identity_uses_bound_pidfd(self):
        row = {"pid": 41, "starttime": 100, "state": "S"}
        tracker = self.tracker(row)
        with patch.object(observer, "proc_stat", return_value=row), patch.object(observer.os, "pidfd_open", return_value=99) as opened, patch.object(observer.os, "close") as closed, patch.object(observer.signal, "pidfd_send_signal") as sent:
            tracker.signal_owned(row, signal.SIGKILL)
        opened.assert_called_once_with(41)
        sent.assert_called_once_with(99, signal.SIGKILL, None, 0)
        closed.assert_called_once_with(99)


if __name__ == "__main__":
    unittest.main()
