import subprocess
import sys
import unittest
from unittest import mock

from danaco_diagnostic.rdzen import pamiec_procesu


SZUM_ZASOBU_KB = 256
ODDANA_PAMIEC_KB = 1024


class TestPamieciProcesu(unittest.TestCase):
    def test_brak_biblioteki_nie_psuje_uslugi(self) -> None:
        with mock.patch.object(pamiec_procesu, "_biblioteka", return_value=None):
            self.assertFalse(pamiec_procesu.ogranicz_areny())
            self.assertFalse(pamiec_procesu.zwolnij_nieuzywana())

    def test_wywolania_trafiaja_do_malloc(self) -> None:
        libc = mock.Mock()
        libc.mallopt.return_value = 1
        libc.malloc_trim.return_value = 1
        with mock.patch.object(pamiec_procesu, "_biblioteka", return_value=libc):
            self.assertTrue(pamiec_procesu.ogranicz_areny())
            self.assertTrue(pamiec_procesu.zwolnij_nieuzywana())
        libc.mallopt.assert_called_once_with(pamiec_procesu.M_ARENA_MAX, pamiec_procesu.LICZBA_AREN)
        libc.malloc_trim.assert_called_once_with(0)

    def test_prawdziwa_glibc_przyjmuje_ustawienie_i_oddaje_pamiec(self) -> None:
        """W osobnym procesie (ustawienie dotyczy całego procesu): wątki zajmują ok. 50 MB małych bloków i je zwalniają, a po `malloc_trim` zasób procesu spada.

        Zasób mierzy się w KB z `/proc/self/status`; między dwoma odczytami potrafi zmienić się o kilka stron, więc porównanie `po <= przed` byłoby
        niestabilne — dlatego dopuszczalny jest szum 256 KB, a właściwy efekt sprawdza duża różnica względem szczytu (co najmniej 1 MB).
        """
        skrypt = (
            "import threading\n"
            "from danaco_diagnostic.rdzen import pamiec_procesu as p\n"
            "assert p.ogranicz_areny()\n"
            "def zasob():\n"
            "    return int([l for l in open('/proc/self/status') if l.startswith('VmRSS')][0].split()[1])\n"
            "szczyt = []\n"
            "def praca():\n"
            "    bufory = [bytearray(1000) for _ in range(50000)]\n"
            "    szczyt.append(zasob())\n"
            "    del bufory\n"
            "for _ in range(4):\n"
            "    w = threading.Thread(target=praca); w.start(); w.join()\n"
            "przed = zasob()\n"
            "p.zwolnij_nieuzywana()\n"
            "print(max(szczyt), przed, zasob())\n"
        )
        wynik = subprocess.run([sys.executable, "-c", skrypt], capture_output=True, text=True, check=False, timeout=60)
        if wynik.returncode != 0 and "AssertionError" in wynik.stderr:
            self.skipTest("biblioteka C bez mallopt (inna niż glibc)")
        self.assertEqual(wynik.returncode, 0, wynik.stderr)
        szczyt, przed, po = (int(x) for x in wynik.stdout.split())
        self.assertLessEqual(po, przed + SZUM_ZASOBU_KB, f"po trim zasób wzrósł: przed {przed} KB, po {po} KB")
        self.assertGreaterEqual(szczyt - po, ODDANA_PAMIEC_KB, f"pamięć nie wróciła do systemu: szczyt {szczyt} KB, po {po} KB")

if __name__ == "__main__":
    unittest.main()
