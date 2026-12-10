"""Keep acquired browser resources and the original failure under ownership."""

from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch
from urllib.parse import unquote, urlsplit
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import browser_env


class BrowserResourceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.patches = ExitStack()
        self.addCleanup(self.patches.close)
        self.events = []
        self.context = Mock()
        self.context.close.side_effect = self.close_action("context")
        self.browser = Mock()
        self.browser.new_context.return_value = self.context
        self.browser.close.side_effect = self.close_action("browser")
        self.runtime = SimpleNamespace(
            chromium=Mock(), webkit=Mock(), stop=Mock(side_effect=self.close_action("driver"))
        )
        self.runtime.chromium.launch.return_value = self.browser
        self.runtime.webkit.launch.return_value = self.browser
        self.manager = MagicMock()
        self.manager.__enter__.return_value = self.runtime
        self.manager.__exit__.side_effect = lambda *_: self.runtime.stop()
        self.manager.start.return_value = self.runtime
        self.patches.enter_context(patch.object(browser_env, "sync_playwright", return_value=self.manager))
        self.metadata = {
            "engine": "chromium",
            "chromium": browser_env.PIN["chromium"],
            "webkit": browser_env.PIN["webkit"],
            "playwrightPython": browser_env.PIN["playwrightPython"],
            "pillowPython": browser_env.PIN["pillowPython"],
            "fonts": {
                name: {"family": name, "sha256": digest, **browser_env.PIN["fontFaces"][name]}
                for name, digest in browser_env.PIN["fonts"].items()
            },
        }
        self.read_environment = self.patches.enter_context(
            patch.object(browser_env, "environment", return_value=self.metadata)
        )
        self.patches.enter_context(patch.dict(browser_env.os.environ, {}, clear=True))

    def close_action(self, name, error=None):
        def close():
            self.events.append(name)
            if error is not None:
                raise error
        return close

    def test_normal_session_closes_context_before_browser_and_driver(self):
        with browser_env.browser_session(strict=True) as (context, metadata, network):
            self.assertIs(context, self.context)
            self.assertIs(metadata, self.metadata)
            self.assertEqual(network, [])
        self.assertEqual(self.events, ["context", "browser", "driver"])

    def test_environment_inspection_failure_closes_browser(self):
        original = OSError("font inspection failed")
        self.read_environment.side_effect = original
        with self.assertRaises(OSError) as caught:
            with browser_env.browser_session(strict=True):
                self.fail("A failed environment must not yield a session")
        self.assertIs(caught.exception, original)
        self.browser.new_context.assert_not_called()
        self.assertEqual(self.events, ["browser", "driver"])

    def test_each_strict_identity_rejection_closes_browser_before_creating_context(self):
        font = next(iter(browser_env.PIN["fonts"]))
        for changed in ("browser", "playwright", "pillow", "family", "face", "font-bytes"):
            with self.subTest(changed=changed):
                self.events.clear()
                metadata = deepcopy(self.metadata)
                if changed == "browser": metadata["chromium"] = "unexpected"
                elif changed == "playwright": metadata["playwrightPython"] = "unexpected"
                elif changed == "pillow": metadata["pillowPython"] = "unexpected"
                elif changed == "family": metadata["fonts"][font]["family"] = "unexpected"
                elif changed == "face": metadata["fonts"][font]["index"] = -1
                else: metadata["fonts"][font]["sha256"] = "0" * 64
                self.read_environment.return_value = metadata
                with self.assertRaises(RuntimeError):
                    with browser_env.browser_session(strict=True):
                        self.fail("A different strict identity must be rejected")
                self.browser.new_context.assert_not_called()
                self.assertEqual(self.events, ["browser", "driver"])

    def test_context_creation_failure_closes_browser(self):
        original = RuntimeError("context creation failed")
        self.browser.new_context.side_effect = original
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.browser_session():
                self.fail("A failed context must not yield a session")
        self.assertIs(caught.exception, original)
        self.assertEqual(self.events, ["browser", "driver"])

    def test_context_configuration_failure_closes_every_acquired_resource(self):
        for method, engine, timeout in (
            ("set_default_timeout", "chromium", "300000"),
            ("set_default_navigation_timeout", "chromium", "300000"),
            ("on", "chromium", ""),
            ("set_offline", "chromium", ""),
            ("route", "webkit", ""),
        ):
            with self.subTest(method=method):
                self.events.clear()
                original = RuntimeError(method + " failed")
                with patch.object(self.context, method, side_effect=original), \
                     patch.dict(browser_env.os.environ, {"ZUGUMI_BROWSER_TIMEOUT_MS": timeout}):
                    with self.assertRaises(RuntimeError) as caught:
                        with browser_env.browser_session(engine=engine):
                            self.fail("An incomplete offline setup must not yield a session")
                self.assertIs(caught.exception, original)
                self.assertEqual(self.events, ["context", "browser", "driver"])

    def test_invalid_timeout_does_not_skip_context_cleanup(self):
        with patch.dict(browser_env.os.environ, {"ZUGUMI_BROWSER_TIMEOUT_MS": "invalid"}):
            with self.assertRaises(ValueError):
                with browser_env.browser_session():
                    self.fail("An invalid timeout must not yield a session")
        self.assertEqual(self.events, ["context", "browser", "driver"])

    def test_browser_launch_failure_stops_driver_without_retries(self):
        original = RuntimeError("launch failed")
        self.runtime.chromium.launch.side_effect = original
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.browser_session():
                self.fail("A failed launch must not yield a session")
        self.assertIs(caught.exception, original)
        self.runtime.chromium.launch.assert_called_once()
        self.assertEqual(self.events, ["driver"])

    def test_context_close_failure_still_closes_browser_and_is_not_silenced(self):
        original = RuntimeError("context close failed")
        self.context.close.side_effect = self.close_action("context", original)
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.browser_session():
                pass
        self.assertIs(caught.exception, original)
        self.assertEqual(self.events, ["context", "browser", "driver"])

    def test_operation_failure_survives_all_cleanup_failures(self):
        original = RuntimeError("Page.evaluate: Target crashed")
        self.context.close.side_effect = self.close_action("context", RuntimeError("context close failed"))
        self.browser.close.side_effect = self.close_action("browser", RuntimeError("browser close failed"))
        self.runtime.stop.side_effect = self.close_action("driver", RuntimeError("driver stop failed"))
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.browser_session():
                raise original
        self.assertIs(caught.exception, original)
        self.assertEqual(self.events, ["context", "browser", "driver"])
        notes = "\n".join(caught.exception.__notes__)
        for message in ("context close failed", "browser close failed", "driver stop failed"):
            self.assertIn(message, notes)

    def test_first_cleanup_failure_survives_later_cleanup_failures(self):
        original = RuntimeError("context close failed")
        self.context.close.side_effect = self.close_action("context", original)
        self.browser.close.side_effect = self.close_action("browser", RuntimeError("browser close failed"))
        self.runtime.stop.side_effect = self.close_action("driver", RuntimeError("driver stop failed"))
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.browser_session():
                pass
        self.assertIs(caught.exception, original)
        self.assertEqual(self.events, ["context", "browser", "driver"])
        notes = "\n".join(caught.exception.__notes__)
        self.assertIn("browser close failed", notes)
        self.assertIn("driver stop failed", notes)

    def test_cancellation_is_preserved_and_closes_all_resources(self):
        original = KeyboardInterrupt()
        self.context.close.side_effect = self.close_action("context", RuntimeError("context close failed"))
        with self.assertRaises(KeyboardInterrupt) as caught:
            with browser_env.browser_session():
                raise original
        self.assertIs(caught.exception, original)
        self.assertEqual(self.events, ["context", "browser", "driver"])
        self.assertIn("context close failed", caught.exception.__notes__[0])

    def test_offline_protocol_and_timeout_controls_are_preserved(self):
        for engine in ("chromium", "webkit"):
            with self.subTest(engine=engine):
                self.context.reset_mock()
                with patch.dict(browser_env.os.environ, {"ZUGUMI_BROWSER_TIMEOUT_MS": "1500"}):
                    with browser_env.browser_session(engine=engine, dpr=2, touch=True) as (_, _, network):
                        self.context.set_default_timeout.assert_called_once_with(1500)
                        self.context.set_default_navigation_timeout.assert_called_once_with(1500)
                        handler = self.context.on.call_args.args[1]
                        for url in ("file:///host.html", "https://outside.invalid/image", "ws://outside.invalid"):
                            handler(SimpleNamespace(url=url))
                        self.assertEqual(network, ["https://outside.invalid/image", "ws://outside.invalid"])
                        if engine == "webkit":
                            self.context.set_offline.assert_not_called()
                            pattern, abort = self.context.route.call_args.args
                            self.assertIsNone(pattern.search("file:///host.html"))
                            self.assertIsNotNone(pattern.search("https://outside.invalid/image"))
                            route = Mock()
                            abort(route)
                            route.abort.assert_called_once()
                        else:
                            self.context.set_offline.assert_called_once_with(True)
                            self.context.route.assert_not_called()
                self.assertEqual(self.browser.new_context.call_args.kwargs["device_scale_factor"], 2)
                self.assertTrue(self.browser.new_context.call_args.kwargs["is_mobile"])


class ConsumerResourceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        root = Path(self.resources.enter_context(tempfile.TemporaryDirectory(prefix="zugumi-lifecycle-test-")))
        (root / "dist").mkdir()
        (root / "comparison/vendor").mkdir(parents=True)
        for relative in ("dist/zugumi.js", "dist/beautiful-1.1.3.js", "comparison/vendor/mermaid-12.2.0.min.js"):
            (root / relative).write_text("/* local fixture */\n")
        self.resources.enter_context(patch.object(browser_env, "ROOT", root))
        self.context = Mock()
        self.page = Mock()
        self.context.new_page.return_value = self.page
        self.host = None
        self.page.goto.side_effect = self.navigate
        self.page.close.side_effect = self.closed_while_host_exists

    def navigate(self, uri):
        self.host = Path(unquote(urlsplit(uri).path))
        self.assertTrue(self.host.is_file())

    def closed_while_host_exists(self):
        self.assertTrue(self.host.is_file(), "Page must close before its host directory is removed")

    def test_successful_consumer_closes_page_before_removing_host(self):
        with browser_env.clean_consumer(self.context) as page:
            self.assertIs(page, self.page)
        self.page.close.assert_called_once()
        self.assertFalse(self.host.parent.exists())

    def test_initial_navigation_failure_closes_page_and_removes_host(self):
        original = RuntimeError("Page.goto: Target crashed")
        def failed_navigation(uri):
            self.navigate(uri)
            raise original
        self.page.goto.side_effect = failed_navigation
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.clean_consumer(self.context):
                self.fail("A failed navigation must not yield a page")
        self.assertIs(caught.exception, original)
        self.page.goto.assert_called_once()
        self.page.close.assert_called_once()
        self.assertFalse(self.host.parent.exists())

    def test_navigation_failure_is_not_overwritten_by_page_cleanup(self):
        original = RuntimeError("Page.goto: Target crashed")
        def failed_navigation(uri):
            self.navigate(uri)
            raise original
        self.page.goto.side_effect = failed_navigation
        self.page.close.side_effect = RuntimeError("page close failed")
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.clean_consumer(self.context):
                self.fail("A failed navigation must not yield a page")
        self.assertIs(caught.exception, original)
        self.page.close.assert_called_once()
        self.assertIn("page close failed", caught.exception.__notes__[0])
        self.assertFalse(self.host.parent.exists())

    def test_render_failure_is_not_overwritten_by_page_cleanup(self):
        original = RuntimeError("Page.evaluate: Target crashed")
        self.page.close.side_effect = RuntimeError("page close failed")
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.clean_consumer(self.context):
                raise original
        self.assertIs(caught.exception, original)
        self.page.close.assert_called_once()
        self.assertIn("page close failed", caught.exception.__notes__[0])
        self.assertFalse(self.host.parent.exists())

    def test_page_cleanup_failure_alone_is_not_silenced(self):
        original = RuntimeError("page close failed")
        self.page.close.side_effect = original
        with self.assertRaises(RuntimeError) as caught:
            with browser_env.clean_consumer(self.context):
                pass
        self.assertIs(caught.exception, original)
        self.assertFalse(self.host.parent.exists())

    def failing_directory_manager(self, error):
        directory = tempfile.TemporaryDirectory(prefix="zugumi-lifecycle-failing-cleanup-")
        self.addCleanup(directory.cleanup)
        manager = MagicMock()
        manager.name = directory.name
        manager.__enter__.return_value = directory.name
        def cleanup():
            directory.cleanup()
            raise error
        manager.cleanup.side_effect = cleanup
        manager.__exit__.side_effect = lambda *_: manager.cleanup()
        return manager

    def test_operation_failure_survives_page_and_directory_cleanup_failures(self):
        original = RuntimeError("Page.evaluate: Target crashed")
        self.page.close.side_effect = RuntimeError("page close failed")
        directory = self.failing_directory_manager(OSError("directory cleanup failed"))
        with patch.object(browser_env.tempfile, "TemporaryDirectory", return_value=directory):
            with self.assertRaises(RuntimeError) as caught:
                with browser_env.clean_consumer(self.context):
                    raise original
        self.assertIs(caught.exception, original)
        self.page.close.assert_called_once()
        directory.cleanup.assert_called_once()
        notes = "\n".join(caught.exception.__notes__)
        self.assertIn("page close failed", notes)
        self.assertIn("directory cleanup failed", notes)

    def test_directory_cleanup_failure_alone_is_not_silenced(self):
        original = OSError("directory cleanup failed")
        directory = self.failing_directory_manager(original)
        with patch.object(browser_env.tempfile, "TemporaryDirectory", return_value=directory):
            with self.assertRaises(OSError) as caught:
                with browser_env.clean_consumer(self.context):
                    pass
        self.assertIs(caught.exception, original)
        self.page.close.assert_called_once()
        directory.cleanup.assert_called_once()


if __name__ == "__main__":
    unittest.main()
