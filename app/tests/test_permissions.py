# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import grp
import io
import os
import pwd
import socket
import stat
from pathlib import Path
from unittest import mock

from danaco_diagnostic import acl_posix, permissions as u
from danaco_diagnostic.acl_posix import Acl
from danaco_diagnostic.explorer import BladPliku

from .base import PrzypadekZKatalogiem

JA = pwd.getpwuid(os.getuid()).pw_name
MOJA_GRUPA = grp.getgrgid(os.getgid()).gr_name
ZASADY = u.Zasady()
KATALOG_SERWERA = socket.gethostname().split(".")[0].removeprefix("danaco-")
# Wiersze z danaco-users-config/accounts.tsv (podział kont 19.10.2026); `{s}` to katalog serwera (server, nexus).
WIERSZE_KONT_NEXUSA = (
    "# Kolumny rozdzielone tabulatorem: serwer, nazwa, uid, gid, grupy dodatkowe, opis, rodzaj, opcje.",
    "{s}\tdanaco-nexus\t1075\t1075\t\tkonto techniczne Nexus 1.0 - baza, uslugi i dane etapow (bez sudo i SSH)\tprogram\tdom=/nonexistent,bez-ssh,mechaniczny",
    "{s}\tdanaco-nexus-agent\t999\t986\tdanaco-code-cli,danaco-nexus\tkonto agenta Nexus 1.0 (grupa konta technicznego danaco-nexus)\tczlonkostwo",
    "{s}\tdanaco-nexus-agent\t-\t-\t\tasystent klienta Nexus\tasystent\tklient",
)


def dozwolone_drzewo(prefiks: str):
    """Katalog próbny uchodzi za drzewo /srv (reguły ukrytych wpisów, kluczy SSH itd. dalej działają); reszta ścieżek jest oceniana prawdziwymi zasadami."""
    oryginal = u.ostrzezenie_skladnikow
    przedrostek = [c for c in prefiks.split("/") if c]

    def ocena(czesci: list[str]) -> str | None:
        if czesci[:len(przedrostek)] == przedrostek and len(czesci) > len(przedrostek):
            return oryginal(["srv", *czesci[len(przedrostek):]])
        return oryginal(czesci)

    return mock.patch.object(u, "ostrzezenie_skladnikow", ocena)


class TestPolityki(PrzypadekZKatalogiem):
    def ostrzezenia(self, sciezka: str, zasady: u.Zasady = ZASADY) -> list[str]:
        return u.ostrzezenia_polityki(sciezka, zasady)

    def test_systemowe_sciezki_dostaja_ostrzezenie_zamiast_odmowy(self) -> None:
        for sciezka in ("/", "/etc", "/etc/passwd", "/usr/bin/ls", "/bin", "/sbin", "/lib/x", "/boot/grub", "/proc/1", "/sys", "/dev/null", "/run/x",
                        "/var/lib/x", "/var/log/syslog", "/var", "/var/www", "/root", "/root/x", "/snap/x", "/opt/x", "/danaco-nexus/danaco-services/x/y",
                        "/danaco-nexus/danaco-programs/x", "/danaco-nexus/danaco-trash/a", "/danaco-nexus/danaco-cache/x", "/danaco-server/danaco-config/x",
                        "/danaco-server/danaco-mail/x", "/danaco-nexus", "/danaco-nexus/danaco-projects", "/danaco-nexus/danaco-cloud", "/home",
                        "/srv", "/tmp"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(len(self.ostrzezenia(sciezka)), 1)

    def test_katalogi_kont_klucze_ssh_i_instrukcja_dostaja_ostrzezenie(self) -> None:
        for sciezka in ("/danaco-nexus/danaco-users", "/danaco-nexus/danaco-users/admin", "/danaco-nexus/danaco-users/sessions",
                        "/danaco-nexus/danaco-users/admin/.ssh", "/danaco-nexus/danaco-users/admin/.ssh/id_ed25519",
                        "/danaco-nexus/danaco-users/admin/CLAUDE.md", "/home/agent", "/home/agent/.ssh", "/home/agent/.ssh/authorized_keys",
                        "/home/agent/projekt/authorized_keys", "/home/agent/projekt/authorized_keys2", "/srv/dane/.danaco-kosz", "/tmp/systemd-private-abc",
                        "/tmp/.X11-unix", "/tmp/.ICE-unix", "/tmp/a/systemd-private-x/y", "/danaco-server/danaco-users/admin",
                        "/danaco-nexus/danaco-users/admin/.claude", "/danaco-nexus/danaco-users/admin/.claude/x", "/danaco-nexus/danaco-users/admin/.config/a",
                        "/danaco-nexus/danaco-users/admin/.erlang.cookie", "/danaco-nexus/danaco-users/admin/.sekrety/x", "/danaco-nexus/danaco-users/admin/klucze",
                        "/danaco-nexus/danaco-users/admin/klucze/id", "/danaco-nexus/danaco-users/admin/projekt/.env", "/danaco-nexus/danaco-users/admin/.bashrc",
                        "/danaco-nexus/danaco-users/admin/.profile", "/home/agent/.bashrc", "/home/agent/projekt/.git/config", "/home/agent/sekrety",
                        "/var/www/acme", "/var/www/acme/.well-known/x"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(len(self.ostrzezenia(sciezka)), 1)

    def test_drzewa_danych_nie_maja_ostrzezenia(self) -> None:
        for sciezka in ("/danaco-nexus/danaco-projects/x", "/danaco-nexus/danaco-projects/x/kod/a.py", "/danaco-nexus/danaco-cloud/a/b",
                        "/danaco-nexus/danaco-users/admin/projekt", "/danaco-nexus/danaco-users/sessions/admin", "/danaco-server/danaco-users/agent/notatki",
                        "/danaco-server/danaco-projects/x", "/home/agent/plik", "/srv/dane", "/tmp/x", "/var/www/strona", "/danaco-nexus/danaco-users/admin/projekt/podkatalog/plik.py",
                        "/danaco-nexus/danaco-users/admin/danaco-nexus-1.0/kod/a.py", "/srv/dane/.ukryty"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.ostrzezenia(sciezka), [])

    def test_warianty_nazw_zakazanych_dostaja_ostrzezenie(self) -> None:
        for sciezka in ("/danaco-nexus/danaco-users/admin/Klucze", "/danaco-nexus/danaco-users/admin/KLUCZE/x", "/danaco-nexus/danaco-users/admin/Sekrety",
                        "/danaco-nexus/danaco-users/admin/Secrets", "/danaco-nexus/danaco-users/admin/claude.md", "/danaco-nexus/danaco-users/admin/CLAUDE.MD",
                        "/danaco-nexus/danaco-users/admin/klucze.", "/home/agent/klucze ", "/home/agent/Klucze./x", "/srv/dane/.SSH/x", "/srv/dane/.Ssh",
                        "/srv/dane/Authorized_Keys/plik", "/srv/dane/authorized_keys2/x", "/srv/dane/a/AUTHORIZED_KEYS.bak/b", "/srv/dane/.DANACO-KOSZ/x",
                        "/danaco-nexus/danaco-users/admin/Kl\u0075cze", "/danaco-nexus/danaco-users/admin/sekrety.."):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(len(self.ostrzezenia(sciezka)), 1)
        self.assertEqual(self.ostrzezenia("/danaco-nexus/danaco-users/admin/klucze-projektu/x"), [])
        self.assertEqual(self.ostrzezenia("/srv/dane/authorized/x"), [])

    def test_tresc_ostrzezenia_dla_wpisow_systemowych_tmp_i_kont(self) -> None:
        for sciezka, fragment in (("/tmp/.X11-unix", "/tmp"), ("/danaco-nexus/danaco-users/admin/.claude", "ukryty wpis konta"),
                                  ("/danaco-nexus/danaco-users/admin/klucze", "wpis konta"), ("/var/www/acme", "certyfikat")):
            self.assertIn(fragment, self.ostrzezenia(sciezka)[0], sciezka)

    def test_kosz_i_katalog_uslugi_dostaja_ostrzezenie(self) -> None:
        zasady = u.Zasady(wylaczone=("/srv/diagnostyka",), kosze=("/srv/kosz",))
        for sciezka in ("/srv/diagnostyka", "/srv/diagnostyka/app/x", "/srv/kosz/a/b"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.ostrzezenia(sciezka, zasady), [u.OSTRZEZENIE_KOSZ_USLUGA])
        self.assertEqual(self.ostrzezenia("/srv/diagnostyka-inna/x", zasady), [])

    def test_zasady_z_ustawien_obejmuja_wyjscie_i_kosz(self) -> None:
        from .base import ustawienia_probne

        zasady = u.Zasady.z_ustawien(ustawienia_probne(self.katalog))
        self.assertIn(str(self.katalog / "wyjscie"), zasady.wylaczone)
        self.assertIn(str(self.katalog / "kosz"), zasady.kosze)

    def test_dziennik_akcji_poza_wyjsciem_tez_jest_wylaczony_ze_zmian_uprawnien(self) -> None:
        from .base import ustawienia_probne

        logi = self.katalog / "logs" / "danaco-diagnostic" / "production"
        zasady = u.Zasady.z_ustawien(ustawienia_probne(self.katalog, katalog_logow=str(logi)))
        self.assertEqual(zasady.wylaczone, (str(self.katalog / "wyjscie"), str(logi)))
        self.assertEqual(zasady.dziennik_cofania, str(logi))
        w_wyjsciu = u.Zasady.z_ustawien(ustawienia_probne(self.katalog))
        self.assertEqual(w_wyjsciu.wylaczone, (str(self.katalog / "wyjscie"),))

    def test_pominiecia_w_rekurencji(self) -> None:
        zasady = u.Zasady(wylaczone=("/srv/diagnostyka",))
        for nazwa, pelna in ((".ssh", "/srv/a/.ssh"), ("authorized_keys", "/srv/a/authorized_keys"), (".danaco-kosz", "/srv/a/.danaco-kosz"),
                             ("app", "/srv/diagnostyka/app")):
            self.assertTrue(zasady.zabroniona_w_drzewie(nazwa, pelna), pelna)
        self.assertFalse(zasady.zabroniona_w_drzewie("notatki.txt", "/srv/a/notatki.txt"))


class TestOtwierania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = Path(os.path.realpath(self.katalog))
        (self.k / "plik").write_text("x")
        (self.k / "katalog").mkdir()
        os.symlink("plik", self.k / "dowiazanie")
        os.symlink("katalog", self.k / "dowiazanie-katalogu")
        os.mkfifo(self.k / "rura")

    def kod(self, sciezka: Path) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            u.otworz_cel(str(sciezka))
        return kontekst.exception.kod

    def test_plik_i_katalog_otwieraja_sie(self) -> None:
        for nazwa in ("plik", "katalog"):
            deskryptor, st = u.otworz_cel(str(self.k / nazwa))
            os.close(deskryptor)
            self.assertEqual(stat.S_ISDIR(st.st_mode), nazwa == "katalog")

    def test_dowiazanie_na_koncu_i_w_drodze_jest_odrzucone(self) -> None:
        self.assertEqual(self.kod(self.k / "dowiazanie"), "uprawnienia-dowiazanie")
        self.assertEqual(self.kod(self.k / "dowiazanie-katalogu"), "uprawnienia-dowiazanie")
        (self.k / "katalog" / "w").write_text("")
        self.assertEqual(self.kod(self.k / "dowiazanie-katalogu" / "w"), "uprawnienia-dowiazanie")

    def test_rodzaje_niezwykle_i_brak_wpisu(self) -> None:
        self.assertEqual(self.kod(self.k / "rura"), "uprawnienia-rodzaj")
        self.assertEqual(self.kod(self.k / "brak"), "nie-ma")
        self.assertEqual(self.kod(self.k / "plik" / "x"), "nie-katalog")


class TestObliczania(PrzypadekZKatalogiem):
    def stan(self, tryb: int, katalog: bool = False, acl: Acl | None = None, domyslne: Acl | None = None) -> u.Stan:
        return u.Stan(1000, 1000, tryb, katalog, acl, domyslne)

    def test_prawa_i_setgid(self) -> None:
        stan = self.stan(0o755, katalog=True)
        cel = u.wylicz(stan, u.ZmianaWpisu(prawa=0o750, setgid=True), ())
        self.assertEqual(oct(cel.tryb(0)), oct(0o2750))
        self.assertTrue(u.zmienia(stan, cel))
        self.assertEqual(u.wylicz(stan, u.ZmianaWpisu(), ()).tryb(stan.tryb), stan.tryb)
        plik = u.wylicz(self.stan(0o644), u.ZmianaWpisu(prawa=0o600, setgid=True), ())
        self.assertEqual(plik.tryb(0o4000), 0o4600)

    def test_wpisy_acl_dodawanie_zmiana_i_usuwanie(self) -> None:
        stan = self.stan(0o640)
        dodaj = u.OperacjaAcl("ustaw", "konto", 1001, 6, False)
        cel = u.wylicz(stan, u.ZmianaWpisu(), (dodaj, u.OperacjaAcl("ustaw", "grupa", 2000, 4, False)))
        self.assertEqual((cel.acl.konta, cel.acl.grupy), ({1001: 6}, {2000: 4}))
        self.assertEqual(cel.maska_efektywna(), 6)
        self.assertEqual(cel.tryb(0), 0o660)
        po = self.stan(0o660, acl=cel.acl)
        usuniete = u.wylicz(po, u.ZmianaWpisu(), (u.OperacjaAcl("usun", "konto", 1001, 0, False), u.OperacjaAcl("usun", "grupa", 2000, 0, False)))
        self.assertIsNone(usuniete.acl)
        self.assertEqual(usuniete.tryb(0), 0o640)

    def test_maska_nie_zmienia_sie_bez_zmiany_acl(self) -> None:
        acl = Acl(6, 4, 0, {1001: 6}, {}, maska=4)
        stan = self.stan(0o640, acl=acl)
        cel = u.wylicz(stan, u.ZmianaWpisu(uid=1002), ())
        self.assertEqual(cel.maska_efektywna(), 4)
        self.assertFalse(u.zmienia(self.stan(0o640, acl=acl), u.wylicz(self.stan(0o640, acl=acl), u.ZmianaWpisu(), ())))
        self.assertEqual(u.wylicz(stan, u.ZmianaWpisu(prawa=0o660), ()).maska_efektywna(), 6)

    def test_wykonanie_w_plikach_z_zawartosci_tylko_dla_wykonywalnych(self) -> None:
        dodaj = (u.OperacjaAcl("ustaw", "konto", 1001, 7, False),)
        zwykly = u.wylicz(self.stan(0o644), u.ZmianaWpisu(), dodaj, plik_z_zawartosci=True)
        self.assertEqual(zwykly.acl.konta[1001], 6)
        wykonywalny = u.wylicz(self.stan(0o755), u.ZmianaWpisu(), dodaj, plik_z_zawartosci=True)
        self.assertEqual(wykonywalny.acl.konta[1001], 7)
        sam_cel = u.wylicz(self.stan(0o644), u.ZmianaWpisu(), dodaj)
        self.assertEqual(sam_cel.acl.konta[1001], 7)

    def test_domyslne_acl_tylko_dla_katalogow(self) -> None:
        dodaj = (u.OperacjaAcl("ustaw", "konto", 1001, 5, True),)
        katalog = u.wylicz(self.stan(0o750, katalog=True), u.ZmianaWpisu(), dodaj)
        self.assertEqual((katalog.domyslne.konta, katalog.domyslne.wlasciciel, katalog.domyslne.grupa, katalog.domyslne.inni), ({1001: 5}, 7, 5, 0))
        self.assertIsNone(u.wylicz(self.stan(0o644), u.ZmianaWpisu(), dodaj).domyslne)
        stan = self.stan(0o750, katalog=True, domyslne=katalog.domyslne)
        usuniete = u.wylicz(stan, u.ZmianaWpisu(), (u.OperacjaAcl("usun", "konto", 1001, 0, True),))
        self.assertIsNone(usuniete.domyslne)

    def test_serializacja_acl_jest_uporzadkowana_i_odwracalna(self) -> None:
        acl = Acl(7, 5, 4, {2000: 4, 1001: 6}, {3000: 1})
        dane = acl.bajty()
        odczytane = acl_posix.parsuj(dane)
        self.assertEqual((odczytane.konta, odczytane.grupy, odczytane.maska), ({1001: 6, 2000: 4}, {3000: 1}, 7))
        with self.assertRaises(acl_posix.AclUszkodzone):
            acl_posix.parsuj(b"\x01\x00")


@mock.patch.object(u, "konta_dozwolone", lambda: [JA, "root"])
@mock.patch.object(u, "grupy_dozwolone", lambda: [MOJA_GRUPA, "root"])
class TestOperacjiNaPlikach(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = Path(os.path.realpath(self.katalog)) / "dane"
        self.k.mkdir()
        polityka = dozwolone_drzewo(str(self.k.parent))
        polityka.start()
        self.addCleanup(polityka.stop)
        (self.k / "plik.txt").write_text("a")
        os.chmod(self.k / "plik.txt", 0o644)
        (self.k / "skrypt.sh").write_text("#!/bin/sh\n")
        os.chmod(self.k / "skrypt.sh", 0o755)
        (self.k / "pod").mkdir()
        (self.k / "pod" / "b.txt").write_text("b")
        (self.k / "pod" / "wew").mkdir()
        (self.k / "pod" / "wew" / "c.txt").write_text("c")

    def tryb(self, *sciezka: str) -> int:
        return os.lstat(self.k.joinpath(*sciezka)).st_mode & 0o7777

    def ustaw(self, nazwa: str = "", **parametry) -> dict:
        sciezka = self.k / nazwa if nazwa else self.k
        st = os.lstat(sciezka)
        return u.ustaw({"sciezka": str(sciezka), "oczekiwany_ino": st.st_ino, "oczekiwany_dev": st.st_dev, **parametry}, ZASADY)

    def test_prawa_pliku_i_setgid_katalogu(self) -> None:
        wynik = self.ustaw("plik.txt", prawa="600")
        self.assertEqual(self.tryb("plik.txt"), 0o600)
        self.assertEqual((wynik["bylo"]["prawa"], wynik["jest"]["prawa"], wynik["zmieniono"]), ("0644", "0600", {"pliki": 1, "katalogi": 0}))
        self.ustaw("pod", setgid=True)
        self.assertEqual(self.tryb("pod") & 0o2000, 0o2000)
        self.ustaw("pod", setgid=False)
        self.assertEqual(self.tryb("pod") & 0o2000, 0)

    def test_brak_zmian_i_niepoprawne_dane(self) -> None:
        for parametry, kod in (({}, "brak-zmian"), ({"prawa": "9"}, "dane-niepoprawne"), ({"prawa": 644}, "dane-niepoprawne"),
                               ({"setgid": "tak"}, "dane-niepoprawne"), ({"wlasciciel": "nie-ma-takiego"}, "konto-nieznane"),
                               ({"grupa": "nie-ma-takiej-grupy"}, "konto-nieznane"), ({"acl": [{"dzialanie": "ustaw", "rodzaj": "konto", "nazwa": "sudo", "prawa": 9}]}, "dane-niepoprawne")):
            with self.subTest(parametry=parametry), self.assertRaises(BladPliku) as kontekst:
                self.ustaw("plik.txt", **parametry)
            self.assertEqual(kontekst.exception.kod, kod)

    def test_konto_i_grupa_spoza_zalecanych_sa_przyjmowane_z_ostrzezeniem(self) -> None:
        plan = u.plan_z_parametrow({"wlasciciel": "nobody", "grupa": "daemon"})
        self.assertEqual(len(plan.ostrzezenia), 2)
        self.assertTrue(plan.ostrzezenia[0].startswith("Konto nobody"))
        self.assertTrue(plan.ostrzezenia[1].startswith("Grupa daemon"))
        self.assertEqual(u.plan_z_parametrow({"wlasciciel": JA, "grupa": MOJA_GRUPA}).ostrzezenia, [])
        self.assertNotIn("nobody", u.konta_dozwolone())
        self.assertIn("nobody", u.konta_pozostale())

    def test_dowiazania_sa_odrzucane_a_system_dostaje_ostrzezenie(self) -> None:
        os.symlink(self.k / "plik.txt", self.k / "link")
        with self.assertRaises(BladPliku) as kontekst:
            self.ustaw("link", prawa="777")
        self.assertEqual(kontekst.exception.kod, "uprawnienia-dowiazanie")
        wynik = u.podglad({"sciezka": "/etc/passwd", "prawa": "644"}, ZASADY)
        self.assertEqual(wynik["ostrzezenia"], [u.OSTRZEZENIE_SYSTEM])
        with self.assertRaises(BladPliku) as kontekst:
            u.ustaw({"sciezka": "/etc/passwd", "prawa": "644"}, ZASADY)
        self.assertEqual(kontekst.exception.kod, "brak-podgladu")
        self.assertEqual(self.tryb("plik.txt"), 0o644)

    def test_wlasciciel_i_grupa_idą_na_deskryptor(self) -> None:
        with mock.patch.object(os, "fchown") as zmiana, mock.patch.object(u, "_identyfikator", lambda rodzaj, nazwa, nadaje, ostrzezenia=None: 4242 if rodzaj == "konto" else 4243):
            wynik = self.ustaw("plik.txt", wlasciciel="root", grupa="root")
        zmiana.assert_called_once()
        self.assertEqual(zmiana.call_args.args[1:], (4242, 4243))
        self.assertEqual(wynik["zmieniono"], {"pliki": 1, "katalogi": 0})

    def test_acl_dodanie_odczyt_i_usuniecie(self) -> None:
        dodaj = {"dzialanie": "ustaw", "rodzaj": "grupa", "nazwa": "root", "prawa": 4, "domyslne": False}
        try:
            wynik = self.ustaw("plik.txt", acl=[dodaj])
        except BladPliku as odmowa:
            if odmowa.kod == "acl-niedostepne":
                self.skipTest("system plików katalogu próbnego nie obsługuje ACL")
            raise
        self.assertIn("g:root:r--", wynik["jest"]["acl"])
        odczyt = u.odczyt({"sciezki": [str(self.k / "plik.txt")]}, ZASADY)
        wpis = odczyt["wpisy"][0]
        self.assertEqual(wpis["acl"]["wpisy"], [{"rodzaj": "grupa", "nazwa": "root", "prawa": 4}])
        self.assertEqual(wpis["prawa"]["grupa"], 4)
        self.assertIn(JA, odczyt["konta"])
        wynik = self.ustaw("plik.txt", acl=[{"dzialanie": "usun", "rodzaj": "grupa", "nazwa": "root"}])
        self.assertNotIn("acl", wynik["jest"])
        self.assertEqual(self.tryb("plik.txt"), 0o644)

    def test_domyslne_acl_katalogu_dziedziczy_nowy_plik(self) -> None:
        dodaj = {"dzialanie": "ustaw", "rodzaj": "grupa", "nazwa": "root", "prawa": 5, "domyslne": True}
        try:
            wynik = self.ustaw("pod", acl=[dodaj])
        except BladPliku as odmowa:
            if odmowa.kod == "acl-niedostepne":
                self.skipTest("system plików katalogu próbnego nie obsługuje ACL")
            raise
        self.assertIn("d:g:root:r-x", wynik["jest"]["acl_domyslne"])
        (self.k / "pod" / "nowy.txt").write_text("")
        nowy = u.odczyt({"sciezki": [str(self.k / "pod" / "nowy.txt")]}, ZASADY)["wpisy"][0]
        self.assertEqual(nowy["acl"]["wpisy"], [{"rodzaj": "grupa", "nazwa": "root", "prawa": 5}])
        self.ustaw("pod", acl=[{**dodaj, "dzialanie": "usun"}])
        opis = u.odczyt({"sciezki": [str(self.k / "pod")]}, ZASADY)["wpisy"][0]
        self.assertIsNone(opis["acl"]["domyslne"])

    def test_odczyt_zbiorczy_z_ostrzezeniami_i_odmowami(self) -> None:
        wynik = u.odczyt({"sciezki": [str(self.k / "pod"), "/etc/passwd", str(self.k / "brak")]}, ZASADY)
        self.assertEqual([("odmowa" in w) for w in wynik["wpisy"]], [False, False, True])
        self.assertEqual(wynik["wpisy"][0]["typ"], "katalog")
        self.assertEqual(wynik["wpisy"][0]["ostrzezenia"], [])
        self.assertEqual(wynik["wpisy"][1]["ostrzezenia"], [u.OSTRZEZENIE_SYSTEM])
        self.assertEqual(wynik["wpisy"][2]["odmowa"]["kod"], "nie-ma")
        self.assertIn("nobody", wynik["konta_pozostale"])
        self.assertEqual(set(wynik["konta"]) & set(wynik["konta_pozostale"]), set())
        for zle in (None, [], "x", [str(self.k)] * 201):
            with self.subTest(zle=zle), self.assertRaises(BladPliku):
                u.odczyt({"sciezki": zle}, ZASADY)


@mock.patch.object(u, "konta_dozwolone", lambda: [JA, "root"])
@mock.patch.object(u, "grupy_dozwolone", lambda: [MOJA_GRUPA, "root"])
class TestRekurencji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        baza = Path(os.path.realpath(self.katalog))
        self.k = baza / "drzewo"
        polityka = dozwolone_drzewo(str(baza))
        polityka.start()
        self.addCleanup(polityka.stop)
        (self.k / "a" / "b").mkdir(parents=True)
        os.chmod(self.k, 0o755)
        (self.k / "a" / "plik.txt").write_text("1")
        (self.k / "a" / "skrypt.sh").write_text("#!/bin/sh\n")
        os.chmod(self.k / "a" / "skrypt.sh", 0o755)
        (self.k / "a" / "b" / "glebia.txt").write_text("2")
        (self.k / "korzen.txt").write_text("3")
        (self.k / ".ssh").mkdir()
        (self.k / ".ssh" / "klucz").write_text("tajne")
        os.chmod(self.k / ".ssh" / "klucz", 0o600)
        (self.k / "authorized_keys").write_text("k")
        self.na_zewnatrz = baza / "poza.txt"
        self.na_zewnatrz.write_text("poza")
        os.chmod(self.na_zewnatrz, 0o644)
        os.symlink(self.na_zewnatrz, self.k / "a" / "link")
        os.mkfifo(self.k / "a" / "rura")
        for nazwa in ("a", "a/b"):
            os.chmod(self.k / nazwa, 0o755)
        for nazwa in ("a/plik.txt", "a/b/glebia.txt", "korzen.txt", "authorized_keys"):
            os.chmod(self.k / nazwa, 0o644)

    def tryb(self, nazwa: str) -> int:
        return os.lstat(self.k / nazwa).st_mode & 0o7777

    def ustaw_drzewo(self, parametry: dict, zasady: u.Zasady = ZASADY) -> dict:
        st = os.lstat(parametry["sciezka"])
        return u.ustaw({"oczekiwany_ino": st.st_ino, "oczekiwany_dev": st.st_dev, **parametry}, zasady)

    def parametry(self, **dodatkowe) -> dict:
        return {"sciezka": str(self.k), "rekurencja": True, **dodatkowe}

    def test_podglad_liczy_i_niczego_nie_zmienia(self) -> None:
        wynik = u.podglad(self.parametry(zawartosc={"prawa_plikow": "600", "prawa_katalogow": "700"}), ZASADY)
        self.assertEqual(wynik["wpisy"], {"pliki": 4, "katalogi": 3})
        self.assertEqual(wynik["do_zmiany"], {"pliki": 4, "katalogi": 2})
        self.assertEqual(wynik["pominiete"], {"dowiazania": 1, "twarde_dowiazania": 0, "inne_systemy": 0, "chronione": 2, "specjalne": 1, "zbyt_gleboko": 0})
        self.assertEqual(self.tryb("a/plik.txt"), 0o644)

    def test_cel_poza_drzewami_danych_obejmuje_takze_wpisy_chronione(self) -> None:
        plan = u.plan_z_parametrow(self.parametry(zawartosc={"prawa_plikow": "600"}))
        przejscie = u.Przejscie(plan, ZASADY, False, 1e18, pomijaj_chronione=False)
        deskryptor, _ = u.otworz_cel(str(self.k))
        try:
            przejscie.cel(deskryptor, str(self.k))
        finally:
            os.close(deskryptor)
        self.assertEqual(przejscie.pominiete["chronione"], 0)
        self.assertEqual(przejscie.wpisy, {"pliki": 6, "katalogi": 4})

    def test_rozne_prawa_plikow_i_katalogow(self) -> None:
        podglad = u.podglad(self.parametry(zawartosc={"prawa_plikow": "640", "prawa_katalogow": "750", "setgid_katalogow": True}), ZASADY)
        wynik = self.ustaw_drzewo(self.parametry(zawartosc={"prawa_plikow": "640", "prawa_katalogow": "750", "setgid_katalogow": True},
                                       podglad_wpisow=sum(podglad["wpisy"].values())), ZASADY)
        self.assertEqual(wynik["bledy"], [])
        self.assertEqual((self.tryb("a/plik.txt"), self.tryb("a/b/glebia.txt"), self.tryb("korzen.txt")), (0o640, 0o640, 0o640))
        self.assertEqual((self.tryb("a"), self.tryb("a/b")), (0o2750, 0o2750))
        self.assertEqual(self.tryb("a/skrypt.sh"), 0o640)
        self.assertEqual(self.tryb(".ssh/klucz"), 0o600)
        self.assertEqual(self.tryb("authorized_keys"), 0o644)
        self.assertEqual(self.na_zewnatrz.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.tryb("."), 0o755)

    def test_zmiana_bez_podgladu_albo_po_zmianie_drzewa_jest_odrzucona(self) -> None:
        with self.assertRaises(BladPliku) as kontekst:
            self.ustaw_drzewo(self.parametry(zawartosc={"prawa_plikow": "600"}), ZASADY)
        self.assertEqual(kontekst.exception.kod, "brak-podgladu")
        for numer in range(200):
            (self.k / "a" / f"n{numer}.txt").write_text("")
        with self.assertRaises(BladPliku) as kontekst:
            self.ustaw_drzewo(self.parametry(zawartosc={"prawa_plikow": "600"}, podglad_wpisow=7), ZASADY)
        self.assertEqual(kontekst.exception.kod, "zmiana-drzewa")
        self.assertEqual(self.tryb("a/plik.txt"), 0o644)

    def test_acl_w_zawartosci_z_regula_wykonania(self) -> None:
        dodaj = [{"dzialanie": "ustaw", "rodzaj": "grupa", "nazwa": "root", "prawa": 7, "domyslne": False}]
        parametry = self.parametry(acl=dodaj)
        podglad = u.podglad(parametry, ZASADY)
        try:
            wynik = self.ustaw_drzewo({**parametry, "podglad_wpisow": sum(podglad["wpisy"].values())}, ZASADY)
        except BladPliku as odmowa:
            if odmowa.kod == "acl-niedostepne":
                self.skipTest("system plików katalogu próbnego nie obsługuje ACL")
            raise
        self.assertEqual(wynik["bledy"], [])
        wpisy = u.odczyt({"sciezki": [str(self.k / "a" / "plik.txt"), str(self.k / "a" / "skrypt.sh"), str(self.k / "a")]}, ZASADY)["wpisy"]
        self.assertEqual([w["acl"]["wpisy"][0]["prawa"] for w in wpisy], [6, 7, 7])

    def test_wlasciciel_zawartosci_i_bledy_pojedynczych_wpisow(self) -> None:
        wywolania: list[int] = []

        def zmien(deskryptor: int, uid: int, gid: int) -> None:
            wywolania.append(deskryptor)
            if len(wywolania) == 2:
                raise PermissionError(1, "Operacja niedozwolona")

        parametry = self.parametry(wlasciciel="root")
        podglad = u.podglad(parametry, ZASADY)
        with mock.patch.object(os, "fchown", zmien), mock.patch.object(u, "_identyfikator", lambda rodzaj, nazwa, nadaje, ostrzezenia=None: 4242):
            wynik = self.ustaw_drzewo({**parametry, "podglad_wpisow": sum(podglad["wpisy"].values())}, ZASADY)
        self.assertEqual(len(wywolania), 7)
        self.assertEqual(wynik["liczba_bledow"], 1)
        self.assertEqual(len(wynik["bledy"]), 1)
        self.assertTrue(wynik["bledy"][0]["sciezka"].startswith(str(self.k)))
        self.assertEqual(wynik["bledy"][0]["kod"], "eperm")

    def test_nie_wychodzi_na_inny_system_plikow(self) -> None:
        przejscie = u.Przejscie(u.plan_z_parametrow(self.parametry(zawartosc={"prawa_plikow": "600"})), ZASADY, False, 1e18)
        stary = os.lstat

        def inny_dysk(sciezka, *args, **kwargs):
            wynik = stary(sciezka, *args, **kwargs)
            if sciezka == "a" and kwargs.get("dir_fd") is not None:
                zmieniony = list(wynik)
                zmieniony[2] = wynik.st_dev + 1
                return os.stat_result(zmieniony)
            return wynik

        deskryptor, _ = u.otworz_cel(str(self.k))
        try:
            with mock.patch.object(os, "lstat", inny_dysk):
                przejscie.cel(deskryptor, str(self.k))
        finally:
            os.close(deskryptor)
        self.assertEqual(przejscie.pominiete["inne_systemy"], 1)
        self.assertEqual(przejscie.wpisy, {"pliki": 1, "katalogi": 1})

    def test_limit_wpisow_przerywa_podglad(self) -> None:
        with mock.patch.object(u, "MAKS_WPISOW_DRZEWA", 2):
            wynik = u.podglad(self.parametry(zawartosc={"prawa_plikow": "600"}), ZASADY)
        self.assertTrue(wynik["niepelny"])
        with mock.patch.object(u, "MAKS_WPISOW_DRZEWA", 2), self.assertRaises(BladPliku) as kontekst:
            self.ustaw_drzewo(self.parametry(zawartosc={"prawa_plikow": "600"}, podglad_wpisow=7), ZASADY)
        self.assertEqual(kontekst.exception.kod, "limit-wpisow")

    def test_rekurencja_na_pliku_dziala_jak_zwykla_zmiana(self) -> None:
        wynik = self.ustaw_drzewo({"sciezka": str(self.k / "korzen.txt"), "rekurencja": True, "prawa": "600"}, ZASADY)
        self.assertFalse(wynik["rekurencja"])
        self.assertEqual(self.tryb("korzen.txt"), 0o600)


class TestWykonawcy(PrzypadekZKatalogiem):
    def test_inne_operacje_ida_do_eksploratora(self) -> None:
        dalej = mock.Mock(return_value={"ok": 1})
        wykonaj = u.wykonawca(dalej, ZASADY)
        self.assertEqual(wykonaj("lista", {"sciezka": "/"}, None, io.BytesIO(), io.BytesIO()), {"ok": 1})
        dalej.assert_called_once()
        with self.assertRaises(BladPliku) as kontekst:
            wykonaj("uprawnienia-ustaw", "zle", None, io.BytesIO(), io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")

    def test_parser_przyjmuje_operacje_uprawnien(self) -> None:
        from danaco_diagnostic.__main__ import zbuduj_parser

        for operacja in u.OPERACJE:
            self.assertEqual(zbuduj_parser().parse_args(["pliki", operacja, "-"]).operacja, operacja)

    def wykaz_kont(self, serwer: str = KATALOG_SERWERA) -> Path:
        """Wiersze kont Nexusa 1.0 z wykazu kont danaco-config (podział kont 19.10.2026) dla wskazanego serwera. Wykaz jest podawany
        jawnie, bo konto testów na danaco-nexus nie czyta /danaco-nexus/danaco-config (katalog 0750)."""
        sciezka = self.katalog / "accounts.tsv"
        sciezka.write_text("".join(w.replace("{s}", serwer) + "\n" for w in WIERSZE_KONT_NEXUSA), encoding="utf-8")
        return sciezka

    def test_listy_kont_i_grup_pomijaja_systemowe(self) -> None:
        with mock.patch.object(u, "WYKAZ_KONT", self.wykaz_kont()):
            for nazwa in u.konta_dozwolone():
                uid = pwd.getpwnam(nazwa).pw_uid
                self.assertTrue(uid == 0 or uid >= 1000 or nazwa.startswith("danaco-"), nazwa)
            for nazwa in u.grupy_dozwolone():
                gid = grp.getgrnam(nazwa).gr_gid
                self.assertTrue(gid == 0 or gid >= 1000 or nazwa.startswith("danaco-") or nazwa not in u.GRUPY_UPRZYWILEJOWANE, nazwa)
            for uprzywilejowana in ("sudo", "docker", "adm", "shadow"):
                self.assertNotIn(uprzywilejowana, u.grupy_dozwolone())
            self.assertNotIn("sshd", u.konta_dozwolone())
            self.assertNotIn("danaco-nexus", u.konta_dozwolone())
            self.assertNotIn("danaco-nexus", u.grupy_dozwolone())
            self.assertEqual(u.konta_dozwolone()[0], "root")

    def test_konto_techniczne_z_wykazu_poza_lista_a_konto_uzytkownika_na_liscie(self) -> None:
        """Podział kont 19.10.2026: danaco-nexus (rodzaj `program`) jest kontem technicznym usług i wypada z list kont i grup,
        a danaco-nexus-agent (wiersze `czlonkostwo` i `asystent`) jest kontem użytkownika i zostaje na liście."""
        konta = []
        for nazwa, uid in (("root", 0), ("danaco-nexus", 1075), ("danaco-nexus-agent", 999), ("danaco-official", 1001), ("sshd", 110)):
            konto = mock.Mock(pw_uid=uid)
            konto.configure_mock(pw_name=nazwa)
            konta.append(konto)
        grupy = []
        for nazwa, gid, czlonkowie in (("root", 0, []), ("danaco-nexus", 1075, ["danaco-nexus-agent"]), ("danaco-nexus-agent", 986, []),
                                       ("danaco-official", 974, []), ("dane-etapow", 900, ["danaco-nexus"])):
            grupa = mock.Mock(gr_gid=gid, gr_mem=czlonkowie)
            grupa.configure_mock(gr_name=nazwa)
            grupy.append(grupa)
        wykaz = self.wykaz_kont("nexus")
        self.assertEqual(u.konta_techniczne(wykaz, "danaco-nexus"), {"danaco-nexus"})
        self.assertEqual(u.konta_techniczne(wykaz, "danaco-server"), frozenset())
        self.assertEqual(u.konta_techniczne(self.katalog / "nie-ma.tsv", "danaco-nexus"), frozenset())
        with mock.patch.object(u, "WYKAZ_KONT", wykaz), mock.patch.object(u.socket, "gethostname", return_value="danaco-nexus"), \
                mock.patch.object(pwd, "getpwall", return_value=konta), mock.patch.object(grp, "getgrall", return_value=grupy):
            self.assertEqual(u.konta_dozwolone(), ["root", "danaco-nexus-agent", "danaco-official"])
            self.assertIn("danaco-nexus", u.konta_pozostale())
            self.assertEqual(u.grupy_dozwolone(), ["root", "danaco-nexus-agent", "danaco-official"])
            self.assertEqual(set(u.grupy_pozostale()), {"danaco-nexus", "dane-etapow"})

    def test_grupa_ponizej_1000_ze_zwyklym_czlonkiem_jest_dozwolona(self) -> None:
        konto = mock.Mock(pw_uid=1001)
        konto.configure_mock(pw_name="danaco-official")
        grupy = [mock.Mock(gr_gid=974, gr_mem=["danaco-official"]), mock.Mock(gr_gid=27, gr_mem=["danaco-official"]), mock.Mock(gr_gid=500, gr_mem=[]),
                 mock.Mock(gr_gid=0, gr_mem=[])]
        for grupa, nazwa in zip(grupy, ("wlasciciel", "sudo", "techniczna", "root"), strict=True):
            grupa.configure_mock(gr_name=nazwa)
        with mock.patch.object(u, "WYKAZ_KONT", self.wykaz_kont()), mock.patch.object(pwd, "getpwall", return_value=[konto]), \
                mock.patch.object(grp, "getgrall", return_value=grupy):
            self.assertEqual(u.grupy_dozwolone(), ["root", "wlasciciel"])
