# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Tunel SSH”: odczyt tunelu WireGuard, jednostek i procesów ssh, kluczy SSH i komputera w tunelu — na mockach (bez prawdziwego tunelu i bez ssh)."""

import base64
import json
import os
from datetime import datetime, timezone
from typing import Any
from unittest import mock

from danaco_diagnostic import connectivity_tunnel as tunel
from danaco_diagnostic import ssh_keys
from danaco_diagnostic.context import BladPolecenia

from .base import FalszywyProc, PrzypadekZKatalogiem, ustawienia_probne

SEKRET = "SEKRETNA-TRESC-KLUCZA-PRYWATNEGO"
TERAZ = 1_790_000_000.0
WYNIK_PINGU = "--- {adres} ping statistics ---\n3 packets transmitted, 3 received, 0% packet loss, time 413ms\nrtt min/avg/max/mdev = 1.822/2.032/2.514/0.172 ms\n"
BRAK_ODPOWIEDZI = "--- x ping statistics ---\n3 packets transmitted, 0 received, 100% packet loss, time 2040ms\n"
EXEC_AUTOSSH = ("{ path=/usr/bin/autossh ; argv[]=/usr/bin/autossh -M 0 -N -i /etc/danaco/secrets/servers/tunel-klucz -o ServerAliveInterval=15 "
                "-L 18080:127.0.0.1:8080 -R 2222:localhost:22 -D 1080 tunel@serwer-pomocniczy.example ; ignore_errors=no ; start_time=[n/a] }")


def peer(adres: str, uzgodnienie: int | None, rx: int = 100, tx: int = 200, endpoint: str | None = None) -> dict[str, Any]:
    return {"adresy_dozwolone": [adres + "/32"], "punkt_koncowy": endpoint, "ostatnie_uzgodnienie_s": uzgodnienie, "odebrano_b": rx, "wyslano_b": tx, "keepalive_s": 25 if endpoint else None}


def blok_show(**pola: str) -> str:
    return "\n".join(f"{k}={v}" for k, v in pola.items()) + "\n"


class PodstawaLacznosci(PrzypadekZKatalogiem):
    """Kontekst serwera danaco-nexus z tunelem danaco-vrack i mockiem poleceń systemowych."""

    jednostki_systemd: list[dict[str, str]]
    wireguard_odpowiedz: dict[str, Any] | None

    def setUp(self) -> None:
        super().setUp()
        self.polecenia: list[list[str]] = []
        self.jednostki_systemd = []
        self.wireguard_odpowiedz = {"port": 51820, "peery": [peer("10.77.0.1", int(TERAZ) - 20, 5000, 7000, "193.70.46.37:51820"), peer("10.77.0.10", int(TERAZ) - 30, 10, 20, "5.6.7.8:41000")]}
        self.ping = {"10.77.0.1": WYNIK_PINGU.format(adres="10.77.0.1"), "10.77.0.10": WYNIK_PINGU.format(adres="10.77.0.10")}
        self.u = ustawienia_probne(
            self.katalog, siec={"wireguard": "danaco-vrack", "monitoring_json": None},
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "admin"}],
        )
        zalozenie = mock.patch("danaco_diagnostic.wireguard.odczytaj", side_effect=lambda nazwa: self.wireguard_odpowiedz)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if argv[0] == "ping":
            adres = argv[-1]
            return (0, self.ping[adres]) if adres in self.ping else (1, BRAK_ODPOWIEDZI)
        if argv[:4] == ["ip", "-j", "-d", "addr"]:
            return 0, json.dumps([{"ifname": argv[-1], "mtu": 1420, "operstate": "UNKNOWN", "addr_info": [{"family": "inet", "local": "10.77.0.2", "prefixlen": 24}, {"family": "inet6", "local": "fe80::1", "prefixlen": 64}]}])
        if argv[:2] == ["systemctl", "list-units"]:
            return 0, json.dumps([{"unit": w["Id"], "load": "loaded"} for w in self.jednostki_systemd] + [{"unit": "ssh.service", "load": "loaded"}])
        if argv[:2] == ["systemctl", "list-unit-files"]:
            return 0, json.dumps([{"unit_file": "cloudflared-tunnel.service", "state": "disabled"}])
        if argv[:2] == ["systemctl", "show"]:
            nazwy = argv[6:]
            bloki = [w for n in nazwy for w in self.jednostki_systemd if w["Id"] == n]
            return 0, "\n".join(blok_show(**w) for w in bloki)
        return 1, ""

    def k(self, **pola: Any) -> Any:
        return self.kontekst(self.u, wykonawca=self.wykonawca, **pola)


class TestRozbioruPolecenia(PrzypadekZKatalogiem):
    def test_autossh_z_przekierowaniami_i_kluczem(self) -> None:
        argv = tunel.argv_jednostki({"ExecStart": EXEC_AUTOSSH})
        wynik = tunel.rozbierz_polecenie_ssh(argv)
        assert wynik is not None
        self.assertEqual(wynik["program"], "autossh")
        self.assertEqual([(p["rodzaj"], p["specyfikacja"]) for p in wynik["przekierowania"]], [("L", "18080:127.0.0.1:8080"), ("R", "2222:localhost:22"), ("D", "1080")])
        self.assertEqual(wynik["klucze"], ["/etc/danaco/secrets/servers/tunel-klucz"])
        self.assertEqual((wynik["uzytkownik"], wynik["cel"]), ("tunel", "serwer-pomocniczy.example"))
        self.assertTrue(wynik["bez_polecenia"])

    def test_opcja_m_ma_argument_tylko_w_autossh(self) -> None:
        autossh = tunel.rozbierz_polecenie_ssh(["autossh", "-M", "20000", "-NL", "1:h:2", "host"])
        zwykly = tunel.rozbierz_polecenie_ssh(["ssh", "-M", "-N", "-L", "1:h:2", "host"])
        assert autossh is not None and zwykly is not None
        self.assertEqual((autossh["cel"], zwykly["cel"]), ("host", "host"))
        self.assertTrue(zwykly["bez_polecenia"])
        self.assertEqual(zwykly["przekierowania"][0]["specyfikacja"], "1:h:2")

    def test_opcje_o_i_przylepione_argumenty(self) -> None:
        wynik = tunel.rozbierz_polecenie_ssh(["/usr/bin/ssh", "-oLocalForward=9000 db:5432", "-o", "IdentityFile=/k", "-p2222", "-lroot", "-FPlik", "serwer", "ls"])
        assert wynik is not None
        self.assertEqual(wynik["przekierowania"], [{"rodzaj": "L", "etykieta": "lokalne (-L)", "specyfikacja": "9000 db:5432"}])
        self.assertEqual((wynik["klucze"], wynik["port"], wynik["uzytkownik"], wynik["plik_ustawien"], wynik["cel"]), (["/k"], "2222", "root", "Plik", "serwer"))

    def test_terminal_ssh_i_obce_programy(self) -> None:
        wynik = tunel.rozbierz_polecenie_ssh(["/usr/bin/ssh", "-F", "/etc/x", "-tt", "-o", "ControlPath=none", "danaco-nexus", "bash -l"])
        assert wynik is not None
        self.assertEqual((wynik["przekierowania"], wynik["bez_polecenia"], wynik["cel"]), ([], False, "danaco-nexus"))
        self.assertIsNone(tunel.rozbierz_polecenie_ssh(["/bin/bash", "-l"]))
        self.assertIsNone(tunel.rozbierz_polecenie_ssh([]))

    def test_haslo_w_wierszu_polecen_nie_trafia_do_wyniku(self) -> None:
        wynik = tunel.rozbierz_polecenie_ssh(["sshpass", "-p", "TAJNE-HASLO", "ssh", "-N", "-L", "1:h:2", "u@host"])
        self.assertNotIn("TAJNE-HASLO", json.dumps(wynik))


class TestKluczy(PrzypadekZKatalogiem):
    def zapisz_klucz(self, nazwa: str, prawa: int = 0o600, publiczny: bool = True) -> tuple[str, str]:
        sciezka = self.katalog / nazwa
        sciezka.write_text(SEKRET, encoding="utf-8")
        os.chmod(sciezka, prawa)
        tresc = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519" + b"k" * 40).decode("ascii")
        if publiczny:
            (self.katalog / (nazwa + ".pub")).write_text(f"ssh-ed25519 {tresc} komentarz@serwer\n", encoding="utf-8")
        return str(sciezka), ssh_keys.odcisk_klucza(tresc) or ""

    def test_sciezka_odcisk_i_prawa_bez_tresci_klucza(self) -> None:
        sciezka, odcisk = self.zapisz_klucz("id_tunel")
        wpis = tunel.opis_klucza(sciezka)
        self.assertEqual((wpis["istnieje"], wpis["prawa"], wpis["typ"], wpis["odcisk"], wpis["komentarz"]), (True, "0600", "ssh-ed25519", odcisk, "komentarz@serwer"))
        self.assertEqual(wpis["uwagi"], [])
        self.assertTrue(odcisk.startswith("SHA256:"))
        self.assertNotIn(SEKRET, json.dumps(wpis))

    def test_szerokie_prawa_brak_pub_i_brak_pliku(self) -> None:
        sciezka, _ = self.zapisz_klucz("szeroki", 0o640, publiczny=False)
        wpis = tunel.opis_klucza(sciezka)
        self.assertEqual((wpis["prawa"], wpis["odcisk"]), ("0640", None))
        self.assertEqual(len(wpis["uwagi"]), 2)
        brak = tunel.opis_klucza(str(self.katalog / "nie-ma"))
        self.assertFalse(brak["istnieje"])
        self.assertIn("nie istnieje", brak["uwagi"][0])
        self.assertIn("nie jest bezwzględna", tunel.opis_klucza("wzgledna/sciezka")["uwagi"][0])

    def test_plik_ustawien_ssh_z_aliasami(self) -> None:
        plik = self.katalog / "ssh_config"
        plik.write_text("# komentarz\nHost danaco-server\n  IdentityFile /k/jeden\nMatch localuser x host y\n  IdentityFile = /k/dwa\n", encoding="utf-8")
        wpisy, powod = tunel.klucze_z_ustawien_ssh(str(plik))
        self.assertIsNone(powod)
        self.assertEqual(wpisy, [{"alias": "Host danaco-server", "sciezka": "/k/jeden"}, {"alias": "Match localuser x host y", "sciezka": "/k/dwa"}])
        self.assertIn("nie istnieje", tunel.klucze_z_ustawien_ssh(str(self.katalog / "brak"))[1] or "")


class TestWireGuard(PodstawaLacznosci):
    def test_interfejs_peery_transfer_uzgodnienie_mtu_i_opoznienie(self) -> None:
        wynik = tunel.zbierz_wireguard(self.k(), TERAZ)
        self.assertEqual((wynik["interfejs"], wynik["port"], wynik["mtu"], wynik["stan_lacza"], wynik["adresy"]), ("danaco-vrack", 51820, 1420, "UNKNOWN", ["10.77.0.2/24"]))
        self.assertEqual((wynik["poziom"], wynik["podsiec"]), ("ok", "10.77.0.0/24"))
        serwer, komputer = wynik["peery"]
        self.assertEqual((serwer["nazwa"], serwer["adres"], serwer["stan"], serwer["wiek_s"]), ("danaco-server", "10.77.0.1", "ok", 20))
        self.assertEqual((serwer["odebrano_b"], serwer["wyslano_b"], serwer["punkt_koncowy"], serwer["keepalive_s"]), (5000, 7000, "193.70.46.37:51820", 25))
        self.assertEqual((serwer["opoznienie_ms"], serwer["strata_proc"]), (2.032, 0.0))
        self.assertEqual(komputer["nazwa"], "komputer")

    def test_stare_uzgodnienie_i_brakujacy_peer(self) -> None:
        self.wireguard_odpowiedz = {"port": 51820, "peery": [peer("10.77.0.1", int(TERAZ) - 400)]}
        self.ping.clear()
        wynik = tunel.zbierz_wireguard(self.k(), TERAZ)
        serwer, komputer = wynik["peery"]
        self.assertEqual(serwer["stan"], "stare")
        self.assertIsNone(serwer["opoznienie_ms"])
        self.assertEqual(serwer["strata_proc"], 100.0)
        self.assertEqual((komputer["nazwa"], komputer["stan"], komputer["uzgodnienie"]), ("komputer", "brak", None))
        self.assertEqual(wynik["poziom"], "uwaga")

    def test_brak_interfejsu_i_brak_tunelu_na_serwerze(self) -> None:
        self.wireguard_odpowiedz = None
        wynik = tunel.zbierz_wireguard(self.k(), TERAZ)
        self.assertEqual((wynik["jest"], wynik["poziom"], wynik["peery"]), (False, "krytyczne", []))
        bez = ustawienia_probne(self.katalog, siec={"wireguard": None, "monitoring_json": None})
        self.assertEqual(tunel.zbierz_wireguard(self.kontekst(bez, wykonawca=self.wykonawca), TERAZ), {"skonfigurowany": False, "tekst": "Tunel nie jest używany na tym serwerze."})

    def test_blad_odczytu_jadra_nie_przerywa_odczytu(self) -> None:
        with mock.patch("danaco_diagnostic.wireguard.odczytaj", side_effect=tunel.BladZrodla("Zapytanie do jądra o WireGuard nie powiodło się.")):
            wynik = tunel.zbierz_wireguard(self.k(), TERAZ)
        self.assertEqual((wynik["dostepny"], wynik["poziom"]), (False, "uwaga"))

    def test_mtu_z_sys_gdy_brak_polecenia_ip(self) -> None:
        (self.katalog / "sys" / "class" / "net" / "danaco-vrack").mkdir(parents=True)
        (self.katalog / "sys" / "class" / "net" / "danaco-vrack" / "mtu").write_text("1380\n", encoding="ascii")

        def bez_ip(argv: list[str], czas: float) -> tuple[int, str]:
            if argv[0] == "ip":
                raise BladPolecenia("brak ip")
            return self.wykonawca(argv, czas)
        wynik = tunel.zbierz_wireguard(self.kontekst(self.u, wykonawca=bez_ip, sys=self.katalog / "sys"), TERAZ)
        self.assertEqual((wynik["mtu"], wynik["adresy"]), (1380, []))


class TestJednostekISprocesow(PodstawaLacznosci):
    def dodaj_jednostke(self, nazwa: str = "autossh-tunel.service", aktywna: bool = True, **pola: str) -> None:
        self.jednostki_systemd.append({
            "Id": nazwa, "Description": "Tunel SSH do serwera pomocniczego", "LoadState": "loaded", "ActiveState": "active" if aktywna else "failed",
            "SubState": "running" if aktywna else "failed", "ActiveEnterTimestamp": f"@{int(TERAZ) - 3600}", "InactiveEnterTimestamp": "", "MainPID": "4321" if aktywna else "0",
            "NRestarts": "2", "Type": "simple", "UnitFileState": "enabled", "Result": "success" if aktywna else "exit-code", "ExecStart": EXEC_AUTOSSH,
            "FragmentPath": f"/etc/systemd/system/{nazwa}", "User": "tunel", **pola,
        })

    def test_jednostki_tunelu_ze_stanem_przekierowaniami_i_kluczem(self) -> None:
        self.dodaj_jednostke()
        self.dodaj_jednostke("cloudflared-tunnel.service", aktywna=False)
        jednostki = tunel.zbierz_jednostki(self.k())
        self.assertEqual([j["jednostka"] for j in jednostki], ["autossh-tunel.service", "cloudflared-tunnel.service"])
        pierwsza, druga = jednostki
        self.assertEqual((pierwsza["stan"], pierwsza["restarty"], pierwsza["uzytkownik"], pierwsza["restart_dozwolony"]), ("dziala", 2, "tunel", True))
        self.assertEqual(len(pierwsza["przekierowania"]), 3)
        self.assertEqual(pierwsza["klucze"], ["/etc/danaco/secrets/servers/tunel-klucz"])
        self.assertEqual(pierwsza["ssh"]["cel"], "serwer-pomocniczy.example")
        self.assertEqual(druga["stan"], "awaria")
        for j in jednostki:
            self.assertNotIn("ExecStart", json.dumps(j))
        self.assertNotIn("ssh.service", [j["jednostka"] for j in jednostki])

    def test_brak_jednostek_tunelu(self) -> None:
        self.assertEqual(tunel.zbierz_jednostki(self.k()), [])

    def test_procesy_ssh_tylko_z_przekierowaniem_lub_bez_polecenia(self) -> None:
        proc = FalszywyProc(self.katalog, czas_rozruchu=int(TERAZ) - 100_000)
        proc.dodaj(500, "autossh", argv=["/usr/bin/autossh", "-M", "0", "-N", "-L", "18080:127.0.0.1:8080", "-i", "/k/id", "tunel@pomocniczy"], start=1000, cgroup="/system.slice/autossh-tunel.service")
        proc.dodaj(501, "ssh", argv=["/usr/bin/ssh", "-tt", "-F", "/etc/x", "danaco-nexus", "bash"], start=1100)
        proc.dodaj(502, "ssh", argv=["ssh", "-N", "-o", "ControlMaster=yes", "danaco-server"], start=1200)
        proc.dodaj(503, "bash", argv=["bash", "-c", "ssh -L 1:h:2 x"])
        procesy = tunel.zbierz_procesy(self.kontekst(self.u, proc=proc, wykonawca=self.wykonawca))
        self.assertEqual([p["pid"] for p in procesy], [500, 502])
        self.assertEqual((procesy[0]["rodzaj"], procesy[0]["jednostka"], procesy[0]["cel"], procesy[0]["klucze"]), ("przekierowanie", "autossh-tunel.service", "pomocniczy", ["/k/id"]))
        self.assertEqual(procesy[1]["rodzaj"], "polaczenie-trwale")
        self.assertIsNotNone(procesy[0]["start"])


class TestKomputera(PodstawaLacznosci):
    def test_porty_komputera_i_przekierowania_do_drukarki(self) -> None:
        odpowiedzi = {22: {"otwarty": True, "czas_ms": 12.5, "powod": None}, 8080: {"otwarty": True, "czas_ms": 14.0, "powod": None}, 631: {"otwarty": False, "czas_ms": None, "powod": "połączenie odrzucone (nic nie słucha na porcie)"}}
        u = ustawienia_probne(self.katalog, siec={"wireguard": "danaco-vrack", "monitoring_json": None}, printer={"host": "10.77.0.10", "host_header": "192.168.137.102"})
        wg = tunel.zbierz_wireguard(self.kontekst(u, wykonawca=self.wykonawca), TERAZ)
        wynik = tunel.zbierz_komputer(self.kontekst(u, wykonawca=self.wykonawca), wg, port_otwarty=lambda adres, port: odpowiedzi[port])
        self.assertEqual((wynik["adres"], wynik["stan_tunelu"], wynik["opoznienie_ms"]), ("10.77.0.10", "ok", 2.032))
        self.assertEqual([(p["port"], p["otwarty"], p["przekierowanie_na"]) for p in wynik["porty"]], [(22, True, None), (8080, True, "192.168.137.102:80"), (631, False, "192.168.137.102:631")])
        self.assertIn("nie zmienia", wynik["uwaga"])

    def test_bez_drukarki_tylko_ssh_i_brak_komputera_w_ustawieniach(self) -> None:
        wg = tunel.zbierz_wireguard(self.k(), TERAZ)
        wynik = tunel.zbierz_komputer(self.k(), wg, port_otwarty=lambda adres, port: {"otwarty": True, "czas_ms": 1.0, "powod": None})
        self.assertEqual([p["port"] for p in wynik["porty"]], [22])
        bez = ustawienia_probne(self.katalog, siec={"wireguard": "danaco-vrack", "monitoring_json": None, "nazwy_peerow": {"10.77.0.1": "danaco-server"}})
        self.assertFalse(tunel.zbierz_komputer(self.kontekst(bez, wykonawca=self.wykonawca), {})["skonfigurowany"])

    def test_port_otwarty_odrzucone_polaczenie(self) -> None:
        wynik = tunel._port_otwarty("127.0.0.1", 1)
        self.assertFalse(wynik["otwarty"])
        self.assertIsNotNone(wynik["powod"])


class TestOdczytu(PodstawaLacznosci):
    def test_pelny_odczyt_bez_sekretow_i_z_kluczami_jednostek(self) -> None:
        proc = FalszywyProc(self.katalog)
        klucz = self.katalog / "tunel-klucz"
        klucz.write_text(SEKRET, encoding="utf-8")
        os.chmod(klucz, 0o600)
        self.jednostki_systemd.append({"Id": "autossh-x.service", "LoadState": "loaded", "ActiveState": "active", "SubState": "running", "ExecStart": EXEC_AUTOSSH.replace("/etc/danaco/secrets/servers/tunel-klucz", str(klucz)),
                                       "ActiveEnterTimestamp": f"@{int(TERAZ) - 5}", "MainPID": "1", "UnitFileState": "enabled", "Type": "simple"})
        with mock.patch.object(tunel, "_port_otwarty", return_value={"otwarty": True, "czas_ms": 1.0, "powod": None}), mock.patch.object(tunel, "_model_dostepow", side_effect=RuntimeError("bez modelu")):
            wynik = tunel.odczytaj(self.kontekst(self.u, proc=proc, wykonawca=self.wykonawca, teraz=datetime.fromtimestamp(TERAZ, timezone.utc)))
        self.assertEqual(wynik["serwer"], "danaco-nexus")
        self.assertEqual([j["jednostka"] for j in wynik["jednostki"]], ["autossh-x.service"])
        self.assertEqual([k["sciezka"] for k in wynik["klucze"]["klucze"]], [str(klucz)])
        self.assertEqual(wynik["klucze"]["klucze"][0]["uzycia"], ["jednostka autossh-x.service"])
        self.assertNotIn(SEKRET, json.dumps(wynik))
        self.assertEqual(wynik["wireguard"]["interfejs"], "danaco-vrack")
        self.assertTrue(wynik["komputer"]["skonfigurowany"])

    def test_blad_jednej_sekcji_nie_psuje_pozostalych(self) -> None:
        with mock.patch.object(tunel, "zbierz_jednostki", side_effect=BladPolecenia("systemctl nie odpowiada")), mock.patch.object(tunel, "_port_otwarty", return_value={"otwarty": False, "czas_ms": None, "powod": "x"}):
            wynik = tunel.odczytaj(self.k())
        self.assertEqual(wynik["jednostki"], [])
        self.assertEqual(wynik["jednostki_blad"], "systemctl nie odpowiada")
        self.assertEqual(wynik["wireguard"]["interfejs"], "danaco-vrack")
