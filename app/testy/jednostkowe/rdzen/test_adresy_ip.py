"""Normalizacja adresów IP w rdzeniu — ta sama treść co `odwiedziny_klasyfikacja.adres` do fali 3."""

import ipaddress
import unittest

from danaco_diagnostic import odwiedziny_klasyfikacja
from danaco_diagnostic.rdzen import adresy_ip


class TestAdresow(unittest.TestCase):
    def test_adres_ipv4_ipv6_i_odwzorowany(self) -> None:
        self.assertEqual(adresy_ip.znormalizuj_adres(" 10.0.0.1 "), ipaddress.IPv4Address("10.0.0.1"))
        self.assertEqual(adresy_ip.znormalizuj_adres("[2001:db8::1]"), ipaddress.IPv6Address("2001:db8::1"))
        self.assertEqual(adresy_ip.znormalizuj_adres("::ffff:10.0.0.1"), ipaddress.IPv4Address("10.0.0.1"))
        for zly in ("", "nie-adres", "10.0.0", "2001:db8::zz"):
            with self.subTest(zly=zly):
                self.assertIsNone(adresy_ip.znormalizuj_adres(zly))

    def test_kopia_w_domenie_odwiedzin_daje_te_same_wyniki(self) -> None:
        for tekst in ("10.0.0.1", "::ffff:192.168.1.5", "[2001:db8::1]", "zle"):
            with self.subTest(tekst=tekst):
                self.assertEqual(adresy_ip.znormalizuj_adres(tekst), odwiedziny_klasyfikacja.adres(tekst))


if __name__ == "__main__":
    unittest.main()
