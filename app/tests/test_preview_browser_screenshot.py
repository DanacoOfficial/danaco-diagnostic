# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zrzut strony na nexusie: stałe polecenie zdalne (tylko dozwolone szerokości i adres proxy), obsługa wyników i błędów SSH bez prawdziwego połączenia."""

import shlex
import subprocess
import unittest
from types import SimpleNamespace

from danaco_diagnostic import preview_browser_screenshot as z
from danaco_diagnostic.settings import Sasiad

from .test_preview_browser_routes import png

TICKET = "A" * 30 + "." + "B" * 43
ADDRESS = f"http://10.77.0.1:9180/api/preview-browser/frame/{TICKET}/strona?x=1"
PEER = Sasiad("danaco-nexus", ("http://10.77.0.2:9180",), "danaco-nexus", "danaco-diagnostic-remote")


class TestCommand(unittest.TestCase):
    def test_command_is_fixed_and_width_and_address_are_validated(self) -> None:
        command = z.remote_command(ADDRESS, 1366)
        parts = shlex.split(command)
        self.assertEqual(parts[:5], ["flock", "-w", "20", "-E", str(z.EXIT_LOCK_TIMEOUT)])
        inner = parts[-1]
        self.assertIn("--window-size=1366,900", inner)
        self.assertIn("--no-sandbox", inner)
        self.assertIn(shlex.quote(ADDRESS), inner)
        self.assertIn("--window-size=400,800", z.remote_command(ADDRESS, 400))

    def test_result_file_is_unique_per_run_and_removed(self) -> None:
        inner = shlex.split(z.remote_command(ADDRESS, 1366))[-1]
        self.assertIn("mktemp -p /dev/shm danaco-diagnostic-preview-browser-XXXXXX.png", inner)
        self.assertIn("""trap 'rm -f "$f"' EXIT""", inner)
        self.assertIn('"--screenshot=$f"', inner)
        self.assertNotIn(": >", inner)  # nie zerujemy stałego pliku wspólnego dla wszystkich uruchomień
        self.assertNotIn("preview-browser-1366.png", inner)

    def test_command_reports_failure_reasons_with_distinct_exit_codes(self) -> None:
        inner = shlex.split(z.remote_command(ADDRESS, 400))[-1]
        for code in (z.EXIT_NO_FILE_CREATED, z.EXIT_CHROME_TIMEOUT, z.EXIT_NO_OUTPUT):
            self.assertIn(f"exit {code}", inner)
        self.assertIn('echo "chrome=$rc" >&2', inner)
        self.assertEqual(len({z.EXIT_LOCK_TIMEOUT, z.EXIT_NO_FILE_CREATED, z.EXIT_CHROME_TIMEOUT, z.EXIT_NO_OUTPUT}), 4)

    def test_refuses_bad_widths_and_addresses(self) -> None:
        for width in (0, 399, 500, 1920, -1):
            with self.subTest(width=width), self.assertRaises(z.ScreenshotError):
                z.remote_command(ADDRESS, width)
        base = f"http://10.77.0.1:9180/api/preview-browser/frame/{TICKET}/"
        for bad in ("https://test.example.pl/", "http://10.77.0.1:9180/api/stan", base + "a;rm -rf /", base + "a'b", base + "a\nb", base + "a`id`",
                    "http://10.77.0.1:9180/api/preview-browser/frame/zly/x", "file:///etc/passwd", f"http://x$(id):9180/api/preview-browser/frame/{TICKET}/"):
            with self.subTest(bad=bad[:50]), self.assertRaises(z.ScreenshotError):
                z.remote_command(bad, 400)

    def test_base_address_prefers_the_tunnel_then_the_public_address(self) -> None:
        settings = SimpleNamespace(nasluch=("127.0.0.1", "10.77.0.1"), port=9180, adres_publiczny="https://diagnostyka.example.pl/")
        self.assertEqual(z.diagnostic_base_url(settings), "http://10.77.0.1:9180")
        settings = SimpleNamespace(nasluch=("127.0.0.1",), port=9180, adres_publiczny="https://diagnostyka.example.pl/")
        self.assertEqual(z.diagnostic_base_url(settings), "https://diagnostyka.example.pl")
        self.assertIsNone(z.diagnostic_base_url(SimpleNamespace(nasluch=("127.0.0.1",), port=9180, adres_publiczny=None)))

    def test_disabled_peer_or_peer_without_ssh_is_unusable(self) -> None:
        self.assertIsNone(z.peer_with_browser(SimpleNamespace(sasiad=lambda name: Sasiad("danaco-nexus", (), None, "x"))))
        self.assertIsNone(z.peer_with_browser(SimpleNamespace(sasiad=lambda name: Sasiad("danaco-nexus", (), "danaco-nexus", "x", wylaczony=True))))
        self.assertIsNone(z.peer_with_browser(SimpleNamespace(sasiad=lambda name: None)))


class TestRun(unittest.TestCase):
    def runner(self, code: int = 0, output: bytes = b"", error: Exception | None = None):
        calls = []

        def run(argv, **named):
            calls.append((argv, named))
            if error is not None:
                raise error
            return SimpleNamespace(returncode=code, stdout=output, stderr=b"")
        run.calls = calls
        return run

    def test_successful_screenshot(self) -> None:
        run = self.runner(0, png(1366, 900))
        result = z.take_screenshot(PEER, ADDRESS, 1366, run)
        self.assertEqual((result.width, result.height), (1366, 900))
        argv, named = run.calls[0]
        self.assertIn("ssh", argv)
        self.assertEqual(argv[-2], "danaco-nexus")
        self.assertIn("flock", argv[-1])
        self.assertEqual(named["timeout"], z.TOTAL_TIMEOUT_S)
        self.assertEqual(result.as_data()["image"][:22], "data:image/png;base64,")

    def test_ssh_and_tool_errors(self) -> None:
        for code, expected in ((255, "serwer-niedostepny"), (127, "narzedzie-niedostepne")):
            with self.subTest(code=code), self.assertRaises(z.ScreenshotError) as error:
                z.take_screenshot(PEER, ADDRESS, 400, self.runner(code))
            self.assertEqual(error.exception.code, expected)
        with self.assertRaises(z.ScreenshotError) as error:
            z.take_screenshot(PEER, ADDRESS, 400, self.runner(0, b""))
        self.assertEqual(error.exception.code, "blad-wykonania")
        with self.assertRaises(z.ScreenshotError) as error:
            z.take_screenshot(PEER, ADDRESS, 400, self.runner(0, b"to nie jest obraz, tylko tekst bledu"))
        self.assertEqual(error.exception.code, "blad-wykonania")
        with self.assertRaises(z.ScreenshotError) as error:
            z.take_screenshot(PEER, ADDRESS, 400, self.runner(error=subprocess.TimeoutExpired("ssh", 60)))
        self.assertEqual(error.exception.code, "limit-czasu")
        with self.assertRaises(z.ScreenshotError) as error:
            z.take_screenshot(PEER, ADDRESS, 400, self.runner(error=FileNotFoundError("ssh")))
        self.assertEqual(error.exception.code, "serwer-niedostepny")

    def test_failure_exit_codes_are_mapped_to_distinct_errors(self) -> None:
        def failing(code: int, stderr: bytes = b""):
            return lambda argv, **named: SimpleNamespace(returncode=code, stdout=b"", stderr=stderr)
        cases = (
            (z.EXIT_LOCK_TIMEOUT, b"", "terminal-limit", "inne zrzuty"),
            (z.EXIT_CHROME_TIMEOUT, b"chrome=124\n", "limit-czasu", "limit czasu"),
            (z.EXIT_NO_FILE_CREATED, b"", "blad-wykonania", "pliku wynikowego"),
            (z.EXIT_NO_OUTPUT, b"chrome=139\n", "blad-wykonania", "kod wyjścia przeglądarki: 139"),
            (z.EXIT_NO_OUTPUT, b"", "blad-wykonania", "nie wykonała zrzutu"),
        )
        for code, stderr, expected_code, text in cases:
            with self.subTest(code=code, stderr=stderr), self.assertRaises(z.ScreenshotError) as error:
                z.take_screenshot(PEER, ADDRESS, 400, failing(code, stderr))
            self.assertEqual(error.exception.code, expected_code)
            self.assertIn(text, error.exception.message)
            self.assertNotIn(TICKET, error.exception.message)

    def test_too_large_image(self) -> None:
        with self.assertRaises(z.ScreenshotError) as error:
            z.take_screenshot(PEER, ADDRESS, 400, self.runner(0, png() + b"\x00" * z.MAX_IMAGE_B))
        self.assertEqual(error.exception.code, "za-duzy")

    def test_limit_of_parallel_screenshots(self) -> None:
        for _ in range(2):
            self.assertTrue(z._concurrency.acquire(blocking=False))
        try:
            with self.assertRaises(z.ScreenshotError) as error:
                z.take_screenshot(PEER, ADDRESS, 400, self.runner(0, png()))
            self.assertEqual(error.exception.code, "terminal-limit")
        finally:
            z._concurrency.release()
            z._concurrency.release()


if __name__ == "__main__":
    unittest.main()
