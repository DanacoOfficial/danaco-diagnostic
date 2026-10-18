"""Ekran „Dostępy”: model z pliku (bez kont w kodzie), klucze wynikające z modelu, skutki w plikach danaco-config, klucze SSH na serwerze
źródłowym (prawdziwy ssh-keygen w katalogu testu), zapis z zatwierdzeniem w git i kroki wdrożenia."""

import base64
import copy
import getpass
import hashlib
import importlib
import json
import os
import shutil
import stat
import subprocess
import time
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import config_akcje, config_git, config_zakres, config_zasoby, dostepy, dostepy_akcje, dostepy_klucze, dostepy_skutki
from danaco_diagnostic import serwer as modul_serwera
from danaco_diagnostic.domeny import dostepy as pakiet_dostepy
from danaco_diagnostic.kontekst import Kontekst, unix_z_iso
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .pomoce_config import git, wykonawca_lokalny, zaufany_katalog_testu
from .test_serwer import PodstawaSerwera

STARTOWY = json.loads(dostepy_akcje._tekst_startowy())
P = "danaco-server-config"
# Opis konta technicznego z danych startowych: generator wpisuje go do wykazu kont, więc testy biorą go stąd, a nie z własnej kopii tekstu.
OPIS_KONTA_DIAGNOSTIC_REMOTE = next(k["opis"] for k in STARTOWY["konta_techniczne"] if k["nazwa"] == "danaco-diagnostic-remote")
# Prawdziwe kontrole modelu (klasa PodstawaRepozytorium podmienia `_kontrole` atrapą; jeden test potrzebuje oryginału).
PRAWDZIWE_KONTROLE = dostepy_akcje._kontrole


def model(**zmiany: Any) -> dostepy.Model:
    dane = copy.deepcopy(STARTOWY)
    for klucz, wartosc in zmiany.items():
        dane[klucz] = wartosc
    return dostepy.z_danych(dane)


def klucz_publiczny(identyfikator: str) -> dostepy_skutki.KluczPubliczny:
    surowe = hashlib.sha512(identyfikator.encode()).digest()[:51]
    odcisk = "SHA256:" + base64.b64encode(hashlib.sha256(surowe).digest()).decode().rstrip("=")
    return dostepy_skutki.KluczPubliczny(f"ssh-ed25519 {base64.b64encode(surowe).decode()} {identyfikator.replace('-', '@', 1)}", odcisk)


POLECENIA = ("oba\tdanaco-diagnostic-remote\ttrue\tsonda\n"
             "oba\tdanaco-diagnostic-remote\tsudo -n /usr/local/sbin/danaco-diagnostic pliki *\tpliki\n"
             "oba\tdanaco-password-remote\tsudo -n /usr/local/sbin/danaco-password receive\todbiór stanu hasła\n"
             "oba\tdanaco-official-accounts-remote\tsudo -n /usr/local/sbin/danaco-official-accounts apply re:[1-9]\ttoken\n"
             "oba\tdanaco-config-remote\tsudo -n /usr/local/sbin/danaco-config-drift-check --stan\tstan klonu\n")


def ustawienia_serwera(serwer: str, inny: str) -> str:
    return json.dumps({"serwer": serwer, "sasiedzi": [{"serwer": inny, "adresy": [], "ssh": inny, "ssh_konto": "danaco-agent"},
                                                      {"serwer": "danaco-web", "adresy": [], "ssh": "danaco-web", "ssh_konto": "danaco-official", "wylaczony": True}],
                       "asystent": {"wlaczony": True, "uzytkownik": "danaco-agent"}}, ensure_ascii=False, indent=2) + "\n"


def pliki_repozytorium() -> dict[str, str]:
    """Najmniejszy układ plików danaco-config, których dotyka model startowy."""
    pliki = {
        "danaco-users-config/accounts.tsv": "# Wykaz kont\nserver\tdanaco-agent\t1002\t1006\tdanaco-official\tDanaco Agent\ttozsamosc\treczne\n",
        "danaco-users-config/ssh/keys.tsv": "# Rejestr kluczy\nid\ttyp\todcisk\tkonto\tplik_prywatny\tcel\tkomentarz\tstan\tuwagi\n"
                                      "danaco-agent-danaco-server\tssh-ed25519\tSHA256:x\tnexus:danaco-agent\t/etc/danaco/secrets/servers/danaco-agent-danaco-server\tsesje\tdanaco-agent@danaco-server\tzostaje\t\n",
        "danaco-users-config/ssh/authorized-keys.tsv": "# Autoryzacje\nserwer\tkonto\tid\topcje\nserver\tdanaco-agent\tdanaco-agent-danaco-server\tno-X11-forwarding\n",
        f"{P}/deploy/manifest.tsv": "# server\trepository file\tserver file\tmode (link or copy)\nnexus\tdiagnostic/nexus/ssh_config\t/etc/danaco/diagnostic/ssh_config\tcopy\n",
        f"{P}/guards/accounts.conf": "# Konta w decyzjach straży\nzawsze_odblokowane: danaco-pilot\n#\nkonto_ssh_hasla: danaco-official\n",
        f"{P}/bin/danaco-official-accounts": '#!/usr/bin/python3\nKONTO_POLACZEN = "danaco-official"  # konto połączeń\n',
        f"{P}/systemd/nexus/danaco-e-kancelaria/danaco-e-kancelaria-external-monitor.service": "[Service]\nEnvironment=MONITOR_SSH_UZYTKOWNIK=danaco-agent\n",
        "danaco-users-config/danaco-diagnostic-agent-config/profile.json": json.dumps({"miejsce": "code-cli/danaco-diagnostic-agent", "konto": "danaco-agent", "zawsze_odblokowane": False,
                                                                                      "terytorium": {"komputer": False}}, indent=2) + "\n",
        f"{P}/accounts/remote-commands.tsv": "# Polecenia kont technicznych\n" + POLECENIA,
        "danaco-users-config/ssh/networks.tsv": "nazwa\tadresy\topis\nvrack\t10.10.0.0/24\tvRack\nvrack-danaco-server\t10.10.0.1\tserver\nvrack-danaco-nexus\t10.10.0.2\tnexus\n"
                                          "danaco-vrack-serwery\t10.77.0.1,10.77.0.2\ttunel\n",
        "danaco-users-config/ssh/hosts.tsv": "alias\tadres\thostkeyalias\tinne_nazwy\topis\ndanaco-server\t{siec:vrack-danaco-server}\tdanaco-server\t\tserver\n"
                                       "danaco-nexus\t{siec:vrack-danaco-nexus}\tdanaco-nexus\t\tnexus\ndanaco-official-pc\t10.77.0.10\tdanaco-official-pc\tkomputer\tkomputer\n",
    }
    for katalog, serwer, inny in (("server", "danaco-server", "danaco-nexus"), ("nexus", "danaco-nexus", "danaco-server")):
        pliki[f"{P}/accounts/{katalog}/ssh/sshd_config.d/20-danaco-access.conf"] = "PermitRootLogin prohibit-password\nAllowUsers danaco-agent\n"
        pliki[f"{P}/accounts/{katalog}/sudoers.d/danaco-diagnostic-service"] = ("danaco-diagnostic-service ALL=(danaco-agent) NOPASSWD: DANACO_DIAGNOSTIC_ASYSTENT\n"
                                                                             "danaco-diagnostic-service ALL=(danaco-official) NOPASSWD: DANACO_DIAGNOSTIC_SSH\n")
        pliki[f"{P}/accounts/{katalog}/ssh/sshd_config.d/26-danaco-remote.conf"] = (
            "AllowUsers danaco-diagnostic-remote\n\nMatch User danaco-diagnostic-remote\n    ForceCommand /usr/local/sbin/danaco-remote-command\n\n"
            "Match User danaco-ekancelaria-mon-remote\n    ForceCommand /usr/sbin/nologin\n")
        pliki[f"{P}/diagnostic/{katalog}/ustawienia.json"] = ustawienia_serwera(serwer, inny)
        pliki[f"{P}/diagnostic/{katalog}/ssh_config"] = f"Host {inny}\n    HostName 10.10.0.9\n    User danaco-agent\n    IdentityFile /etc/danaco/secrets/servers/danaco-agent-{inny}\n"
    return pliki


def zbuduj(m: dostepy.Model, pliki: dict[str, str], publiczne: dict[str, dostepy_skutki.KluczPubliczny] | None = None) -> dostepy_skutki.Skutki:
    return dostepy_skutki.zbuduj(m, dostepy_skutki.serializuj_model(m.surowe), pliki.get, publiczne if publiczne is not None else {})


def wszystkie_klucze(m: dostepy.Model) -> dict[str, dostepy_skutki.KluczPubliczny]:
    return {k.id: klucz_publiczny(k.id) for k in dostepy.klucze_modelu(m)}


class TestModelu(unittest.TestCase):
    def test_wartosci_startowe_leza_w_katalogu_diagnostic_config_obok_programu(self) -> None:
        """Kandydaci liczeni od pliku modułu: `app/diagnostic-config` (program zainstalowany) albo `diagnostic-config` obok `app` (repozytorium)."""
        self.assertEqual([k.name for k in dostepy_akcje.KANDYDACI_STARTOWI], ["diagnostic-config", "diagnostic-config"])
        self.assertTrue(any((k / dostepy_akcje.PLIK_STARTOWY).is_file() for k in dostepy_akcje.KANDYDACI_STARTOWI), dostepy_akcje.KANDYDACI_STARTOWI)
        self.assertEqual(dostepy_akcje.KANDYDACI_STARTOWI[0].parent.name, "app")

    def test_wartosci_startowe_sa_poprawnym_modelem_bez_nieistniejacego_konta(self) -> None:
        m = model()
        self.assertEqual((m.terminal.konto, m.wlasciciel.konto, m.asystent.konto), ("danaco-official", "danaco-official", "danaco-diagnostic-agent"))
        self.assertTrue(m.terminal.lokalny and m.terminal.zdalny and m.asystent.bez_hasla and m.asystent.drugi_serwer and m.asystent.komputer)
        self.assertEqual([k.id for k in m.terminal.konsole if k.wlaczona], ["bash", "pwsh", "node"])
        self.assertEqual({a.id: a.konto for a in m.automaty}, {
            "diagnostic": "danaco-diagnostic-remote", "password": "danaco-password-remote", "official-accounts": "danaco-official-accounts-remote",
            "drift-check": "danaco-config-remote", "e-kancelaria-monitor": "danaco-ekancelaria-mon-remote"})
        self.assertNotIn('"admin"', json.dumps(STARTOWY), "konto `admin` już nie istnieje: wartości startowe go nie podsuwają")
        self.assertTrue(all(len(k.nazwa) <= 32 for k in m.konta_techniczne), "nazwa konta Linuksa ma najwyżej 32 znaki")

    def test_klucze_automatow_naleza_do_konta_technicznego_zrodla_z_from_vrack(self) -> None:
        klucze = {k.id: k for k in dostepy.klucze_modelu(model())}
        k = klucze["danaco-diagnostic-remote-danaco-server-danaco-nexus"]
        self.assertEqual((k.komentarz, k.zrodlo, k.wlasciciel, k.cel_serwer, k.cel_konto), ("danaco-diagnostic-remote@danaco-server-danaco-nexus", "danaco-server",
                                                                                            "danaco-diagnostic-remote", "danaco-nexus", "danaco-diagnostic-remote"))
        self.assertEqual(k.opcje, 'restrict,from="{siec:vrack-danaco-server}"', "polecenie wymusza sshd (ForceCommand), nie command=; adres z networks.tsv")
        monitor = klucze["e-kancelaria-monitor-danaco-nexus-danaco-server"]
        self.assertEqual((monitor.wlasciciel, monitor.cel_konto), ("root", "danaco-ekancelaria-mon-remote"))
        self.assertEqual(monitor.opcje, 'restrict,port-forwarding,permitopen="127.0.0.1:3500",permitopen="127.0.0.1:8792",from="{siec:vrack-danaco-nexus}"')
        self.assertEqual(len([i for i in klucze if i.startswith("e-kancelaria-monitor-")]), 1)

    def test_klucze_kont_panelu_na_to_samo_konto_celu_bez_kluczy_komputera(self) -> None:
        klucze = {k.id: k for k in dostepy.klucze_modelu(model())}
        k = klucze["danaco-official-danaco-nexus-danaco-server"]
        self.assertEqual((k.wlasciciel, k.cel_konto, k.opcje), ("danaco-official", "danaco-official", 'from="{siec:vrack-danaco-nexus}",no-agent-forwarding,no-X11-forwarding,no-port-forwarding'))
        a = klucze["danaco-diagnostic-agent-danaco-server-danaco-nexus"]
        self.assertEqual((a.komentarz, a.wlasciciel, a.cel_konto), ("danaco-diagnostic-agent@danaco-server-danaco-nexus", "danaco-diagnostic-agent", "danaco-diagnostic-agent"))
        # D13: do komputera prowadzi tylko wspólny klucz D10 (rejestr klucze-grupy), ekran nie tworzy własnych.
        self.assertFalse([i for i in klucze if i.endswith("-danaco-official-pc")])

    def test_wylaczenie_terminala_zdalnego_i_asystenta_usuwa_klucze_wlasciciela(self) -> None:
        dane = dostepy.zastosuj_wybory(model(), {"terminal": {"zdalny": False}, "asystent": {"drugi_serwer": False, "komputer": False}})
        ids = [k.id for k in dostepy.klucze_modelu(dostepy.z_danych(dane))]
        self.assertFalse([i for i in ids if i.startswith(("danaco-official-danaco-", "danaco-diagnostic-agent-danaco-"))])
        dane = dostepy.zastosuj_wybory(model(), {"terminal": {"zdalny": False}})
        ids = [k.id for k in dostepy.klucze_modelu(dostepy.z_danych(dane))]
        self.assertIn("danaco-diagnostic-agent-danaco-server-danaco-nexus", ids, "asystent nadal potrzebuje klucza")
        self.assertNotIn("danaco-official-danaco-server-danaco-nexus", ids)

    def test_automat_bez_konta_nie_ma_kluczy(self) -> None:
        dane = dostepy.zastosuj_wybory(model(), {"automaty": {"password": ""}})
        self.assertFalse([k for k in dostepy.klucze_modelu(dostepy.z_danych(dane)) if k.id.startswith("danaco-password-")])

    def test_zle_wybory_i_zle_modele_sa_odrzucane(self) -> None:
        zle_wybory = (
            {"automaty": {"diagnostic": "danaco-official"}}, {"automaty": {"nie-ma": "danaco-config-remote"}}, {"terminal": {"konsole": {"nie-ma": True}}},
            {"terminal": {"konsole": {"bash": False}}}, {"terminal": {"konto": "Zly Konto"}}, {"asystent": {"komputer": "tak"}}, {"inne": {}},
        )
        for zmiany in zle_wybory:
            with self.subTest(zmiany=zmiany), self.assertRaises(BladAkcji):
                dostepy.zastosuj_wybory(model(), zmiany)
        zle_modele = []
        for sciezka, wartosc in ((("klucze", "katalog"), "wzgledny"), (("pliki", "konta"), "/etc/passwd"), (("pliki", "klucze"), "danaco-server-config/secrets/x"),
                                 (("terminal", "konsole"), [{"id": "bash", "etykieta": "bash", "polecenie": ["bash"]}]), (("wersja",), 2)):
            dane = copy.deepcopy(STARTOWY)
            cel = dane
            for czlon in sciezka[:-1]:
                cel = cel[czlon]
            cel[sciezka[-1]] = wartosc
            zle_modele.append(dane)
        dane = copy.deepcopy(STARTOWY)
        dane["konta_techniczne"][0]["uid"] = 1001
        zle_modele.append(dane)
        dane = copy.deepcopy(STARTOWY)
        dane["konta_techniczne"][0]["nazwa"] = "danaco-e-kancelaria-monitor-remote"
        zle_modele.append(dane)
        for dane in zle_modele:
            with self.subTest(dane=str(dane)[:60]), self.assertRaises(BladAkcji):
                dostepy.z_danych(dane)

    def test_komentarze_kluczy_serwerow_nigdy_w_postaci_konto_at_serwer(self) -> None:
        # D7: <konto>@<serwer> mają tylko klucze z komputera; ekran nadaje kluczom serwerów <kto>@<skąd>-<dokąd>.
        serwery = set(STARTOWY["serwery"])
        for k in dostepy.klucze_modelu(model()):
            reszta = k.komentarz.partition("@")[2]
            self.assertNotIn(reszta, serwery, k.komentarz)
            self.assertTrue(reszta.startswith(k.zrodlo + "-"), k.komentarz)
        self.assertEqual(dostepy.komentarz_klucza("danaco-official", "danaco-server", "danaco-official-pc"), "danaco-official@danaco-server-danaco-official-pc")

    def test_wybory_pokazuja_pola_ekranu(self) -> None:
        w = dostepy.wybory(model())
        self.assertEqual(w["terminal"]["konsole"], {"bash": True, "pwsh": True, "node": True, "python": False, "sh": False})
        self.assertEqual(w["asystent"], {"konto": "danaco-diagnostic-agent", "bez_hasla": True, "drugi_serwer": True, "komputer": True})


class TestSkutkow(unittest.TestCase):
    def setUp(self) -> None:
        self.m = model()
        self.pliki = pliki_repozytorium()

    def test_bez_kluczy_publicznych_skutki_nie_zawieraja_kluczy_tylko_liste_brakujacych(self) -> None:
        s = zbuduj(self.m, self.pliki)
        self.assertEqual(len(s.brakujace), len(dostepy.klucze_modelu(self.m)))
        self.assertNotIn("danaco-diagnostic-service", s.pliki.get("danaco-users-config/ssh/keys.tsv", self.pliki["danaco-users-config/ssh/keys.tsv"]))
        self.assertFalse([p for p in s.pliki if p.endswith(".pub")])

    def test_konta_techniczne_w_wykazie_kont(self) -> None:
        s = zbuduj(self.m, self.pliki, wszystkie_klucze(self.m))
        wiersze = s.pliki["danaco-users-config/accounts.tsv"].splitlines()
        # Opis konta pochodzi z danych startowych (`diagnostic-config/dostepy.json`), więc test nie powtarza jego treści na stałe.
        self.assertIn("nexus\tdanaco-diagnostic-remote\t1062\t1062\t\t" + OPIS_KONTA_DIAGNOSTIC_REMOTE + "\tprogram\t"
                      "dom=/danaco-nexus/danaco-services/danaco-diagnostic/remote,mechaniczny,ssh-wymuszone", wiersze, "wiersz konta technicznego w wykazie kont")
        self.assertEqual([w.split("\t")[0] for w in wiersze if "\tdanaco-ekancelaria-mon-remote\t" in w], ["server"])
        self.assertIn("server\tdanaco-agent\t1002", s.pliki["danaco-users-config/accounts.tsv"])

    def test_istniejacy_wiersz_konta_i_rownowazne_sudoers_zostaja(self) -> None:
        pliki = dict(self.pliki)
        stan = {**pliki, **zbuduj(self.m, pliki, wszystkie_klucze(self.m)).pliki}
        self.assertEqual(stan["danaco-users-config/accounts.tsv"].count(OPIS_KONTA_DIAGNOSTIC_REMOTE), 2, "opis konta z danych startowych jest w wykazie dla każdego z dwóch serwerów danych próbnych")
        konta = stan["danaco-users-config/accounts.tsv"].replace(OPIS_KONTA_DIAGNOSTIC_REMOTE, "opis z sesji kont: automaty")
        stan["danaco-users-config/accounts.tsv"] = konta
        sudoers = f"{P}/accounts/nexus/sudoers.d/danaco-password-remote"
        stan[sudoers] = ("# z gałęzi kont\nCmnd_Alias HASLO = /usr/local/sbin/danaco-password receive\n"
                         "danaco-password-remote ALL=(root) NOPASSWD: HASLO\n")
        s = zbuduj(self.m, stan, wszystkie_klucze(self.m))
        self.assertNotIn("danaco-users-config/accounts.tsv", s.pliki, "opis i dom konta prowadzą sesje kont")
        self.assertNotIn(sudoers, s.pliki, "Cmnd_Alias z tymi samymi poleceniami nie jest przepisywany")
        stan["danaco-users-config/accounts.tsv"] = konta.replace("nexus\tdanaco-password-remote\t1063\t1063", "nexus\tdanaco-password-remote\t1070\t1070")
        with self.assertRaises(BladAkcji):
            zbuduj(self.m, stan, wszystkie_klucze(self.m))

    def test_rejestr_kluczy_pliki_publiczne_i_autoryzacje(self) -> None:
        publiczne = wszystkie_klucze(self.m)
        s = zbuduj(self.m, self.pliki, publiczne)
        rejestr = {w.split("\t")[0]: w.split("\t") for w in s.pliki["danaco-users-config/ssh/keys.tsv"].splitlines() if "\t" in w}
        wiersz = rejestr["danaco-official-danaco-server-danaco-nexus"]
        self.assertEqual(wiersz[1:5], ["ssh-ed25519", publiczne["danaco-official-danaco-server-danaco-nexus"].odcisk, "server:danaco-official",
                                       "/etc/danaco/secrets/servers/danaco-official-danaco-server-danaco-nexus"])
        self.assertEqual((wiersz[6], wiersz[7]), ("danaco-official@danaco-server-danaco-nexus", "zostaje"))
        self.assertIn(dostepy.ZNACZNIK_EKRANU, wiersz[8])
        self.assertEqual(s.pliki["danaco-users-config/ssh/keys/danaco-official-danaco-server-danaco-nexus.pub"], publiczne["danaco-official-danaco-server-danaco-nexus"].linia + "\n")
        autoryzacje = s.pliki["danaco-users-config/ssh/authorized-keys.tsv"].splitlines()
        self.assertIn('nexus\tdanaco-official\tdanaco-official-danaco-server-danaco-nexus\tfrom="{siec:vrack-danaco-server}",no-agent-forwarding,no-X11-forwarding,no-port-forwarding', autoryzacje)
        self.assertIn('nexus\tdanaco-diagnostic-remote\tdanaco-diagnostic-remote-danaco-server-danaco-nexus\trestrict,from="{siec:vrack-danaco-server}"', autoryzacje)
        self.assertEqual(rejestr["danaco-diagnostic-remote-danaco-nexus-danaco-server"][3], "nexus:danaco-diagnostic-remote")
        self.assertFalse([w for w in autoryzacje if w.startswith("komputer\t")], "autoryzację wspólnego klucza na komputerze prowadzi klucze-grupy")
        self.assertIn("server\tdanaco-agent\tdanaco-agent-danaco-server\tno-X11-forwarding", autoryzacje)
        self.assertFalse(s.brakujace)

    def test_ponowne_zastosowanie_niczego_nie_zmienia(self) -> None:
        publiczne = wszystkie_klucze(self.m)
        pierwsze = zbuduj(self.m, self.pliki, publiczne)
        drugie = zbuduj(self.m, {**self.pliki, **pierwsze.pliki}, publiczne)
        self.assertEqual(drugie.pliki, {})

    def test_odznaczenie_odbiera_dostep_i_oznacza_klucz_do_usuniecia(self) -> None:
        publiczne = wszystkie_klucze(self.m)
        stan = {**self.pliki, **zbuduj(self.m, self.pliki, publiczne).pliki}
        bez = dostepy.z_danych(dostepy.zastosuj_wybory(self.m, {"automaty": {"password": ""}, "asystent": {"komputer": False}}))
        s = zbuduj(bez, stan, publiczne)
        self.assertEqual(sorted(s.wycofane), ["danaco-password-remote-danaco-nexus-danaco-server", "danaco-password-remote-danaco-server-danaco-nexus"])
        autoryzacje = s.pliki["danaco-users-config/ssh/authorized-keys.tsv"]
        self.assertNotIn("danaco-password-", autoryzacje)
        self.assertNotIn("danaco-official-pc", autoryzacje)
        stany = {w.split("\t")[0]: w.split("\t")[7] for w in s.pliki["danaco-users-config/ssh/keys.tsv"].splitlines() if "\t" in w and not w.startswith("id\t")}
        self.assertEqual(stany["danaco-password-remote-danaco-server-danaco-nexus"], "do-usuniecia")
        self.assertEqual(stany["danaco-agent-danaco-server"], "zostaje", "klucza spoza ekranu generator nie rusza")

    def test_dwa_automaty_na_jednym_koncie_to_odmowa(self) -> None:
        # Klucz należy do konta technicznego (komentarz <konto>@<źródło>-<cel>), więc jedno konto nie może obsługiwać dwóch automatów.
        with self.assertRaises(BladAkcji):
            dostepy.zastosuj_wybory(self.m, {"automaty": {"drift-check": "danaco-diagnostic-remote"}})

    def test_sudoers_z_polecen_manifest_allowusers_i_match(self) -> None:
        s = zbuduj(self.m, self.pliki, wszystkie_klucze(self.m))
        sudoers = s.pliki[f"{P}/accounts/nexus/sudoers.d/danaco-password-remote"]
        self.assertIn("danaco-password-remote ALL=(root) NOPASSWD: /usr/local/sbin/danaco-password receive\n", sudoers)
        self.assertIn("danaco-official-accounts-remote ALL=(root) NOPASSWD: /usr/local/sbin/danaco-official-accounts apply [1-9]\n",
                      s.pliki[f"{P}/accounts/server/sudoers.d/danaco-official-accounts-remote"], "re:[1-9] jako klasa znaków sudoers")
        self.assertNotIn(f"{P}/accounts/nexus/sudoers.d/danaco-ekancelaria-mon-remote", s.pliki, "konto bez poleceń sudo nie dostaje pliku")
        manifest = s.pliki[f"{P}/deploy/manifest.tsv"].splitlines()
        self.assertIn("nexus\taccounts/nexus/sudoers.d/danaco-password-remote\t/etc/sudoers.d/danaco-password-remote\tcopy", manifest)
        self.assertIn("server\tdiagnostic/server/ssh_config-danaco-official\t/etc/danaco/diagnostic/ssh_config-danaco-official\tcopy", manifest)
        self.assertEqual(len(manifest), len(set(manifest)))
        zdalne = s.pliki[f"{P}/accounts/server/ssh/sshd_config.d/26-danaco-remote.conf"].splitlines()
        self.assertEqual(zdalne[0], "AllowUsers danaco-diagnostic-remote danaco-password-remote danaco-official-accounts-remote danaco-config-remote danaco-ekancelaria-mon-remote")
        self.assertEqual(zdalne[2], "Match User danaco-diagnostic-remote,danaco-password-remote,danaco-official-accounts-remote,danaco-config-remote")
        self.assertIn("Match User danaco-ekancelaria-mon-remote", zdalne, "konto tunelu ma własny blok bez ForceCommand danaco-remote-command")
        self.assertNotIn("danaco-official", zdalne[0].split())
        allow = s.pliki[f"{P}/accounts/server/ssh/sshd_config.d/20-danaco-access.conf"].splitlines()[1].split()
        self.assertEqual(allow, ["AllowUsers", "danaco-agent", "danaco-official", "danaco-diagnostic-agent"], "istniejące konto zostaje, konta modelu są dopisane")
        self.assertNotIn("danaco-ekancelaria-mon-remote", s.pliki[f"{P}/accounts/nexus/ssh/sshd_config.d/26-danaco-remote.conf"].splitlines()[0], "monitor tylko na danaco-server")

    def test_ssh_config_wlasciciela(self) -> None:
        s = zbuduj(self.m, self.pliki, wszystkie_klucze(self.m))
        tekst = s.pliki[f"{P}/diagnostic/server/ssh_config-danaco-official"]
        self.assertIn("Match localuser danaco-official host danaco-nexus\n    HostName 10.10.0.2\n    HostKeyAlias danaco-nexus\n    User danaco-official\n"
                      "    IdentityFile /etc/danaco/secrets/servers/danaco-official-danaco-server-danaco-nexus\n", tekst)
        self.assertIn("Match localuser danaco-diagnostic-agent host danaco-nexus\n    HostName 10.10.0.2\n    HostKeyAlias danaco-nexus\n    User danaco-diagnostic-agent\n"
                      "    IdentityFile /etc/danaco/secrets/servers/danaco-diagnostic-agent-danaco-server-danaco-nexus\n", tekst)
        self.assertIn("Match host danaco-official-pc,komputer\n    HostName 10.77.0.10\n    HostKeyAlias danaco-official-pc\n    User Użytkownik\n"
                      "    IdentityFile /etc/danaco/secrets/servers/danaco-agent-danaco-official-pc\n", tekst)
        self.assertIn("    ProxyCommand /usr/local/sbin/danaco-diagnostic --ustawienia /etc/danaco/diagnostic/ustawienia.json dostep-komputera %h %p\n", tekst)
        self.assertNotIn("Host danaco-server\n", tekst)

    def test_wpisy_w_ustawieniach_programow(self) -> None:
        s = zbuduj(self.m, self.pliki, wszystkie_klucze(self.m))
        ustawienia = json.loads(s.pliki[f"{P}/diagnostic/nexus/ustawienia.json"])
        self.assertEqual(ustawienia["sasiedzi"][0]["ssh_konto"], "danaco-diagnostic-remote")
        self.assertNotIn("ssh_konfiguracja", ustawienia["sasiedzi"][0], "panel łączy się sudo -u konta technicznego (~/.ssh/config generuje danaco-ssh-keys-deploy)")
        self.assertEqual(ustawienia["sasiedzi"][1], {"serwer": "danaco-web", "adresy": [], "ssh": "danaco-web", "ssh_konto": "danaco-official", "wylaczony": True},
                         "sąsiad spoza kierunków automatu zostaje bez zmian")
        self.assertEqual(ustawienia["asystent"]["uzytkownik"], "danaco-diagnostic-agent")
        self.assertNotIn(f"{P}/diagnostic/nexus/ssh_config", s.pliki)
        self.assertIn("danaco-diagnostic-service ALL=(danaco-diagnostic-remote) NOPASSWD: DANACO_DIAGNOSTIC_SSH", s.pliki[f"{P}/accounts/nexus/sudoers.d/danaco-diagnostic-service"])
        self.assertIn("konto_ssh_hasla: danaco-password-remote\n", s.pliki[f"{P}/guards/accounts.conf"])
        self.assertIn("zawsze_odblokowane: danaco-pilot\n", s.pliki[f"{P}/guards/accounts.conf"])
        self.assertIn('KONTO_POLACZEN = "danaco-official-accounts-remote"  # konto połączeń\n', s.pliki[f"{P}/bin/danaco-official-accounts"], "komentarz zostaje")
        self.assertIn("Environment=MONITOR_SSH_UZYTKOWNIK=danaco-ekancelaria-mon-remote", s.pliki[f"{P}/systemd/nexus/danaco-e-kancelaria/danaco-e-kancelaria-external-monitor.service"])
        self.assertIn("danaco-diagnostic-service ALL=(danaco-diagnostic-agent) NOPASSWD: DANACO_DIAGNOSTIC_ASYSTENT", s.pliki[f"{P}/accounts/server/sudoers.d/danaco-diagnostic-service"])
        profil = json.loads(s.pliki["danaco-users-config/danaco-diagnostic-agent-config/profile.json"])
        self.assertEqual((profil["konto"], profil["zawsze_odblokowane"], profil["terytorium"]["komputer"]), ("danaco-diagnostic-agent", True, True))
        # Identyfikator miejsca z indeksu kont (pole „miejsce” profilu konta, `config_git.rozbierz_plik_miejsca`); indeks jest wspólny dla procesu,
        # więc test podaje go sam zamiast czytać repozytorium serwera.
        plik = "danaco-users-config/danaco-diagnostic-agent-config/profile.json"
        with mock.patch.dict(config_git._konta, {"code-cli/danaco-diagnostic-agent": config_git.WZOR_PLIKU_KONTA.match(plik).group(1)}, clear=True):
            self.assertEqual(zbuduj(self.m, self.pliki, wszystkie_klucze(self.m)).miejsca, ["code-cli/danaco-diagnostic-agent"])

    def test_ustawienia_bez_sekcji_asystenta_sa_pominiete_z_uwaga(self) -> None:
        pliki = dict(self.pliki)
        sciezka = f"{P}/diagnostic/nexus/ustawienia.json"
        dane = json.loads(pliki[sciezka])
        del dane["asystent"]
        pliki[sciezka] = json.dumps(dane)
        s = zbuduj(self.m, pliki, wszystkie_klucze(self.m))
        self.assertNotIn("asystent", json.loads(s.pliki.get(sciezka, pliki[sciezka])))
        self.assertTrue([u for u in s.uwagi if sciezka in u and "asystent" in u], s.uwagi)

    def test_wszystkie_zmienione_pliki_sa_na_liscie_dozwolonych(self) -> None:
        s = zbuduj(self.m, self.pliki, wszystkie_klucze(self.m))
        for sciezka in s.pliki:
            config_zakres.sprawdz_sciezke("dostepy", sciezka)
        for zla in (f"{P}/secrets/x", f"{P}/accounts/../secrets/x", "/etc/passwd", "danaco-users-config/ssh/keys/../../x.pub"):
            with self.subTest(zla=zla), self.assertRaises(BladAkcji):
                config_zakres.sprawdz_sciezke("dostepy", zla)

    def test_brak_pliku_albo_wiersza_to_czytelna_odmowa(self) -> None:
        for sciezka, tresc in ((f"{P}/guards/accounts.conf", "# bez klucza\n"), (f"{P}/bin/danaco-official-accounts", None),
                               (f"{P}/accounts/server/ssh/sshd_config.d/20-danaco-access.conf", "PermitRootLogin no\n")):
            pliki = dict(self.pliki)
            if tresc is None:
                del pliki[sciezka]
            else:
                pliki[sciezka] = tresc
            with self.subTest(sciezka=sciezka), self.assertRaises(BladAkcji) as blad:
                zbuduj(self.m, pliki, wszystkie_klucze(self.m))
            self.assertEqual(blad.exception.kod, "cel-niedozwolony")

    def test_zajety_numer_konta_to_odmowa(self) -> None:
        pliki = dict(self.pliki)
        pliki["danaco-users-config/accounts.tsv"] += "nexus\tktos-inny\t1063\t1063\t\tinne\tprogram\tdom=/x\n"
        with self.assertRaises(BladAkcji) as blad:
            zbuduj(self.m, pliki, wszystkie_klucze(self.m))
        self.assertIn("1063", blad.exception.komunikat)

    def test_obcy_klucz_o_tym_samym_id_z_innym_odciskiem_to_odmowa(self) -> None:
        pliki = dict(self.pliki)
        pliki["danaco-users-config/ssh/keys.tsv"] += "danaco-config-remote-danaco-server-danaco-nexus\tssh-ed25519\tSHA256:inny\tserver:root\t/x\tręczny\tk\tzostaje\t\n"
        with self.assertRaises(BladAkcji):
            zbuduj(self.m, pliki, wszystkie_klucze(self.m))

    def test_klucz_spoza_ekranu_z_tym_samym_odciskiem_zostaje_bez_zmian(self) -> None:
        publiczne = wszystkie_klucze(self.m)
        monitor = "e-kancelaria-monitor-danaco-nexus-danaco-server"
        wiersz = f"{monitor}\tssh-ed25519\t{publiczne[monitor].odcisk}\tnexus:root\t/etc/danaco/secrets/servers/{monitor}\ttunel\te-kancelaria-monitor@danaco-nexus-danaco-server\tzmiana-komentarza\tdawniej e-kancelaria-monitor-danaco-server"
        pliki = dict(self.pliki)
        pliki["danaco-users-config/ssh/keys.tsv"] += wiersz + "\n"
        s = zbuduj(self.m, pliki, publiczne)
        self.assertIn(wiersz + "\n", s.pliki["danaco-users-config/ssh/keys.tsv"])
        self.assertNotIn(f"danaco-users-config/ssh/keys/{monitor}.pub", s.pliki)
        self.assertIn(f"server\tdanaco-ekancelaria-mon-remote\t{monitor}\t", s.pliki["danaco-users-config/ssh/authorized-keys.tsv"])

    def test_polecenia_kont_technicznych_z_ekranu(self) -> None:
        nowe = dostepy.sprawdz_polecenia(self.m, [
            {"serwer": "oba", "konto": "danaco-password-remote", "wzorzec": "sudo -n /usr/local/sbin/danaco-password receive", "opis": "odbiór"},
            {"serwer": "danaco-nexus", "konto": "danaco-password-remote", "wzorzec": "sudo -n /usr/local/sbin/danaco-password status", "opis": "stan"},
        ])
        s = dostepy_skutki.zbuduj(self.m, dostepy_skutki.serializuj_model(self.m.surowe), self.pliki.get, wszystkie_klucze(self.m), nowe, "2026-10-16")
        tekst = s.pliki[f"{P}/accounts/remote-commands.tsv"]
        self.assertTrue(tekst.startswith("# Polecenia kont technicznych\n"), "komentarze pliku zostają")
        self.assertEqual(tekst.splitlines()[1:], ["oba\tdanaco-password-remote\tsudo -n /usr/local/sbin/danaco-password receive\todbiór",
                                                  "danaco-nexus\tdanaco-password-remote\tsudo -n /usr/local/sbin/danaco-password status\tstan"])
        self.assertIn("NOPASSWD: /usr/local/sbin/danaco-password receive, /usr/local/sbin/danaco-password status\n", s.pliki[f"{P}/accounts/nexus/sudoers.d/danaco-password-remote"])
        self.assertIn("NOPASSWD: /usr/local/sbin/danaco-password receive\n", s.pliki[f"{P}/accounts/server/sudoers.d/danaco-password-remote"])
        for zle in ([{"serwer": "gdzies", "konto": "danaco-password-remote", "wzorzec": "true"}], [{"serwer": "oba", "konto": "danaco-official", "wzorzec": "true"}],
                    [{"serwer": "oba", "konto": "danaco-password-remote", "wzorzec": "a\tb"}], [{"serwer": "oba", "konto": "danaco-password-remote", "wzorzec": ""}]):
            with self.subTest(zle=zle), self.assertRaises(BladAkcji):
                dostepy.sprawdz_polecenia(self.m, zle)
        with self.assertRaises(BladAkcji):
            dostepy.polecenie_sudo("sudo -n /usr/local/sbin/x apply re:[0-9]+")
        self.assertIsNone(dostepy.polecenie_sudo("cat /run/danaco-diagnostic/stan.json"))

    def test_sudoers_o_tej_samej_liscie_polecen_nie_jest_przepisywany(self) -> None:
        pliki = dict(self.pliki)
        pliki[f"{P}/accounts/nexus/sudoers.d/danaco-password-remote"] = "# ręczny opis\ndanaco-password-remote ALL=(root) NOPASSWD: /usr/local/sbin/danaco-password receive\n"
        s = zbuduj(self.m, pliki, wszystkie_klucze(self.m))
        self.assertNotIn(f"{P}/accounts/nexus/sudoers.d/danaco-password-remote", s.pliki)
        self.assertIn(f"{P}/accounts/server/sudoers.d/danaco-password-remote", s.pliki)

    def test_pc_access_pozycja_asystenta(self) -> None:
        s = dostepy_skutki.zbuduj(self.m, dostepy_skutki.serializuj_model(self.m.surowe), self.pliki.get, wszystkie_klucze(self.m), None, "2026-10-16")
        tekst = s.pliki["danaco-users-config/ssh/pc-access.tsv"]
        self.assertEqual(tekst.splitlines(), ["serwer\tkonto\tklucz\tdostep\tzmienil\tkiedy",
                                              "server\tdanaco-diagnostic-agent\tdanaco-agent-danaco-official-pc\ttak\twlasciciel\t2026-10-16",
                                              "nexus\tdanaco-diagnostic-agent\tdanaco-agent-danaco-official-pc\ttak\twlasciciel\t2026-10-16"])
        bez = dostepy.z_danych(dostepy.zastosuj_wybory(self.m, {"asystent": {"komputer": False}}))
        druga = dostepy_skutki.zbuduj(bez, dostepy_skutki.serializuj_model(bez.surowe), {**self.pliki, **s.pliki}.get, wszystkie_klucze(self.m), None, "2026-10-17")
        self.assertIn("server\tdanaco-diagnostic-agent\tdanaco-agent-danaco-official-pc\tnie\twlasciciel\t2026-10-17", druga.pliki["danaco-users-config/ssh/pc-access.tsv"])
        trzecia = dostepy_skutki.zbuduj(self.m, dostepy_skutki.serializuj_model(self.m.surowe), {**self.pliki, **s.pliki}.get, wszystkie_klucze(self.m), None, "2026-10-18")
        self.assertNotIn("danaco-users-config/ssh/pc-access.tsv", trzecia.pliki, "bez zmiany wartości data zostaje")

    def test_przelacznik_kont_do_wspolnego_klucza_komputera(self) -> None:
        klucz = "danaco-agent-danaco-official-pc"
        s = dostepy_skutki.zbuduj(self.m, dostepy_skutki.serializuj_model(self.m.surowe), self.pliki.get, wszystkie_klucze(self.m), None, "2026-10-16",
                                  {("server", "danaco-agent"): "tak", ("nexus", "danaco-agent"): "haslo"})
        self.assertIn(f"server\tdanaco-agent\t{klucz}\ttak\twlasciciel\t2026-10-16", s.pliki["danaco-users-config/ssh/pc-access.tsv"].splitlines())
        self.assertIn(f"nexus\tdanaco-agent\t{klucz}\thaslo\twlasciciel\t2026-10-16", s.pliki["danaco-users-config/ssh/pc-access.tsv"].splitlines())

    def test_odwolanie_do_sieci_spoza_networks_tsv_to_odmowa(self) -> None:
        pliki = dict(self.pliki)
        pliki["danaco-users-config/ssh/networks.tsv"] = "nazwa\tadresy\topis\nvrack\t10.10.0.0/24\tvRack\n"
        with self.assertRaises(BladAkcji) as blad:
            zbuduj(self.m, pliki, wszystkie_klucze(self.m))
        self.assertIn("networks.tsv", blad.exception.komunikat)
        del pliki["danaco-users-config/ssh/networks.tsv"]
        with self.assertRaises(BladAkcji):
            zbuduj(self.m, pliki, wszystkie_klucze(self.m))

    def test_rejestry_sieci_i_hostow(self) -> None:
        sieci = dostepy_skutki.czytaj_sieci(self.pliki["danaco-users-config/ssh/networks.tsv"])
        self.assertEqual(dostepy_skutki.rozwin_sieci('from="{siec:danaco-vrack-serwery}"', sieci), 'from="10.77.0.1,10.77.0.2"')
        hosty = dostepy_skutki.czytaj_hosty(self.pliki["danaco-users-config/ssh/hosts.tsv"])
        self.assertEqual(hosty["komputer"], ("10.77.0.10", "danaco-official-pc", ("danaco-official-pc", "komputer")))

    def test_miejsca_code_cli_do_zlozenia_liczy_funkcja_repozytorium_takze_dla_projektu_z_przedrostkiem(self) -> None:
        """Identyfikator miejsca (projekt/miejsce) dla każdej zmienionej ścieżki daje `config_git.rozbierz_plik_miejsca`, a nie własny wzór generatora,
        który dla `danaco-official-config` dawał `official/…` (A05-01). Poprawność samej funkcji repozytorium sprawdzają jej testy (W07)."""
        dane = copy.deepcopy(STARTOWY)
        plik_miejsca = "danaco-code-cli-config/danaco-official-config/admin-aplikacja/ustawienia.json"
        dane["asystent"]["wpisy"].append({"plik": plik_miejsca, "format": "dwukropek", "klucz": "konto", "wartosc": "konto"})
        pliki = {**self.pliki, plik_miejsca: "konto: stare\n"}

        def rozbierz(sciezka: str) -> tuple[str, str, str, str] | None:
            return ("danaco-official", "admin-aplikacja", config_git.UKLAD_NOWY, "ustawienia.json") if sciezka == plik_miejsca else None

        with mock.patch.object(config_git, "rozbierz_plik_miejsca", side_effect=rozbierz) as funkcja:
            s = zbuduj(dostepy.z_danych(dane), pliki, wszystkie_klucze(self.m))
        self.assertEqual(s.pliki[plik_miejsca], "konto: danaco-diagnostic-agent\n")
        self.assertEqual(s.miejsca, ["danaco-official/admin-aplikacja"])
        self.assertEqual(sorted({w.args[0] for w in funkcja.call_args_list}), sorted(s.pliki), "każda zmieniona ścieżka przechodzi przez funkcję repozytorium")
        self.assertFalse(hasattr(dostepy_skutki, "WZOR_PLIKU_MIEJSCA"), "własny wzór generatora usunięty")

    def test_miejsca_do_zlozenia_maja_pelna_nazwe_projektu_dla_obu_ukladow_katalogow(self) -> None:
        """Bez atrapy: `danaco-official-config` to projekt `danaco-official` (tak ma go rejestr miejsc i `render`), a nie `official`; projekt bez
        przedrostka w nazwie (`lex-pl`) i dawny układ katalogów dają ten sam wynik (A05-01). Funkcja repozytorium zwraca tu sam człon nazwy,
        więc pełną nazwę uzupełnia generator skutków."""
        oczekiwane = {
            "danaco-code-cli-config/danaco-official-config/admin-aplikacja/ustawienia.json": "danaco-official/admin-aplikacja",
            "danaco-code-cli-config/danaco-too-config/rdzen/ustawienia.json": "danaco-too/rdzen",
            "danaco-code-cli-config/danaco-lex-pl-config/panel/ustawienia.json": "lex-pl/panel",
            "danaco-code-cli-config/danaco-official/asystent/ustawienia.json": "danaco-official/asystent",
        }
        dane = copy.deepcopy(STARTOWY)
        for plik in oczekiwane:
            dane["asystent"]["wpisy"].append({"plik": plik, "format": "dwukropek", "klucz": "konto", "wartosc": "konto"})
        pliki = {**self.pliki, **dict.fromkeys(oczekiwane, "konto: stare\n")}
        bazowe = zbuduj(self.m, self.pliki, wszystkie_klucze(self.m)).miejsca
        s = zbuduj(dostepy.z_danych(dane), pliki, wszystkie_klucze(self.m))
        self.assertEqual(s.miejsca, sorted({*bazowe, *oczekiwane.values()}), "miejsca z modelu (konto asystenta) plus miejsca projektów z wpisów")
        self.assertNotIn("official/admin-aplikacja", s.miejsca)
        for plik, miejsce in oczekiwane.items():
            with self.subTest(plik=plik):
                self.assertEqual(dostepy_skutki.identyfikator_miejsca(plik), miejsce)
        self.assertIsNone(dostepy_skutki.identyfikator_miejsca(f"{P}/diagnostic/nexus/ustawienia.json"), "plik poza katalogami miejsc nie jest miejscem")

    def test_roznice_wyborow(self) -> None:
        nowy = dostepy.z_danych(dostepy.zastosuj_wybory(self.m, {"terminal": {"konsole": {"python": True}}, "automaty": {"password": ""}}))
        roznice = {r["etykieta"]: (r["bylo"], r["jest"]) for r in dostepy_skutki.roznice_wyborow(self.m, nowy)}
        self.assertEqual(roznice, {"Terminal: konsola python": (False, True), "Automat danaco-password send: konto": ("danaco-password-remote", None)})
        self.assertIn("Terminal: konto", {r["etykieta"] for r in dostepy_skutki.roznice_wyborow(None, self.m)})


class TestKluczy(PrzypadekZKatalogiem):
    def test_walidacja_celu(self) -> None:
        dobry = {"katalog": "/etc/danaco/secrets/servers", "klucze": [{"id": "danaco-x-danaco-a-danaco-b", "komentarz": "danaco-x@danaco-a-danaco-b", "wlasciciel": "root"}]}
        self.assertEqual(dostepy_klucze.waliduj_klucze(dobry)["katalog"], "/etc/danaco/secrets/servers")
        zle = [
            {**dobry, "katalog": "/tmp"}, {**dobry, "katalog": "/etc/danaco/secrets/../x"}, {**dobry, "klucze": []},
            {**dobry, "klucze": [{**dobry["klucze"][0], "id": "inne-id"}]}, {**dobry, "klucze": [{**dobry["klucze"][0], "wlasciciel": "Zly"}]},
            {**dobry, "klucze": [{**dobry["klucze"][0], "komentarz": "x; rm -rf /"}]}, {**dobry, "klucze": dobry["klucze"] * 2}, {"klucze": []},
        ]
        for cel in zle:
            with self.subTest(cel=str(cel)[:80]), self.assertRaises(BladAkcji):
                dostepy_klucze.waliduj_klucze(cel)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "Brak programu ssh-keygen.")
    def test_prawdziwy_klucz_powstaje_raz_z_prawami_0600(self) -> None:
        katalog = self.katalog / "klucze"
        katalog.mkdir()
        k = Kontekst(ustawienia_probne(self.katalog), wykonawca=wykonawca_lokalny)
        cel = {"katalog": str(katalog), "klucze": [{"id": "danaco-x-danaco-a-danaco-b", "komentarz": "danaco-x@danaco-a-danaco-b", "wlasciciel": getpass.getuser()}]}
        pierwszy = dostepy_klucze.zapewnij(k, cel)["danaco-x-danaco-a-danaco-b"]
        plik = katalog / "danaco-x-danaco-a-danaco-b"
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        self.assertTrue(pierwszy.linia.startswith("ssh-ed25519 ") and pierwszy.linia.endswith(" danaco-x@danaco-a-danaco-b"))
        self.assertTrue(pierwszy.odcisk.startswith("SHA256:"))
        przed = plik.read_bytes()
        drugi = dostepy_klucze.zapewnij(k, cel)["danaco-x-danaco-a-danaco-b"]
        self.assertEqual((drugi, plik.read_bytes()), (pierwszy, przed), "istniejący klucz nie jest nadpisywany")
        (katalog / "danaco-x-danaco-a-danaco-b.pub").unlink()
        self.assertEqual(dostepy_klucze.zapewnij(k, cel)["danaco-x-danaco-a-danaco-b"].odcisk, pierwszy.odcisk, "brakujący plik publiczny odtworzony z prywatnego")

    @unittest.skipUnless(shutil.which("ssh-keygen"), "Brak programu ssh-keygen.")
    def test_klucz_konta_jeszcze_niezalozonego_powstaje_jako_klucz_roota(self) -> None:
        # Konto techniczne powstaje dopiero wdrożeniem; klucz należy do tego czasu do konta, które go założyło (w usłudze: root), a krok kluczy wdrożenia przekaże go kontu.
        katalog = self.katalog / "klucze"
        katalog.mkdir()
        k = Kontekst(ustawienia_probne(self.katalog), wykonawca=wykonawca_lokalny)
        cel = {"katalog": str(katalog), "klucze": [{"id": "a-b-c", "komentarz": "a@b-c", "wlasciciel": "konto-ktorego-nie-ma"}]}
        klucz = dostepy_klucze.zapewnij(k, cel)["a-b-c"]
        self.assertTrue(klucz.linia.endswith(" a@b-c"))
        self.assertEqual(((katalog / "a-b-c").stat().st_uid, stat.S_IMODE((katalog / "a-b-c").stat().st_mode)), (os.getuid(), 0o600))

    def test_odpowiedz_drugiego_serwera_jest_sprawdzana(self) -> None:
        dobry = klucz_publiczny("a-b-c")
        self.assertEqual(dostepy_klucze.z_odpowiedzi({"klucze": {"a-b-c": {"linia": dobry.linia, "odcisk": dobry.odcisk}}}, ["a-b-c"]), {"a-b-c": dobry})
        for zla in (None, {}, {"klucze": {}}, {"klucze": {"a-b-c": {"linia": "ssh-rsa AAAA x", "odcisk": dobry.odcisk}}},
                    {"klucze": {"a-b-c": {"linia": dobry.linia, "odcisk": "MD5:x"}}}):
            with self.subTest(zla=zla), self.assertRaises(BladAkcji):
                dostepy_klucze.z_odpowiedzi(zla, ["a-b-c"])


class PodstawaRepozytorium(PrzypadekZKatalogiem):
    """Próbne repozytorium danaco-config w git z plikami, których dotyka model startowy (bez modelu: ekran startuje od wartości startowych)."""

    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.korzen = self.katalog / "danaco-config"
        for sciezka, tresc in pliki_repozytorium().items():
            plik = self.korzen / sciezka
            plik.parent.mkdir(parents=True, exist_ok=True)
            plik.write_text(tresc, encoding="utf-8")
        subprocess.run(["git", "init", "--quiet", "--initial-branch=main", str(self.korzen)], check=True)
        git(self.korzen, "add", "-A")
        git(self.korzen, "commit", "--quiet", "-m", "Stan początkowy")
        self.u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "danaco-agent"}])
        self.k = Kontekst(self.u, wykonawca=wykonawca_lokalny)
        self.zdalne: list[tuple[str, dict[str, Any]]] = []
        self.k.polecenie_sasiada = self.sasiad
        for nazwa, wartosc in (("_proba", lambda *a, **_: ({}, None)), ("_zloz_miejsca", lambda k, u, miejsca: (list(miejsca), None, ""))):
            zalozenie = mock.patch.object(config_zasoby, nazwa, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        zalozenie = mock.patch.object(dostepy_klucze, "zapewnij", self.lokalne_klucze)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.kontrole: list[str] = []
        zalozenie = mock.patch.object(dostepy_akcje, "_kontrole", lambda k, u, m: self.kontrole.append(git(self.korzen, "status", "--porcelain")))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.lokalne: list[str] = []

    def lokalne_klucze(self, k: Kontekst, cel: dict[str, Any]) -> dict[str, dostepy_skutki.KluczPubliczny]:
        self.lokalne += [x["id"] for x in cel["klucze"]]
        return {x["id"]: klucz_publiczny(x["id"]) for x in cel["klucze"]}

    def sasiad(self, serwer: str, tresc: dict[str, Any], limit: float) -> dict[str, Any]:
        self.zdalne.append((serwer, tresc))
        klucze = {x["id"]: {"linia": klucz_publiczny(x["id"]).linia, "odcisk": klucz_publiczny(x["id"]).odcisk} for x in tresc["cel"]["klucze"]}
        return {"ok": True, "komunikat": "ok", "szczegoly": {"klucze": klucze}}

    def podglad(self, **zadanie: Any) -> dict[str, Any]:
        return config_zasoby.przygotuj_propozycje(self.k, self.u, {"rodzaj": "dostepy", **zadanie})


class TestOdczytuIZapisu(PodstawaRepozytorium):
    def test_odczyt_bez_modelu_to_wartosci_startowe(self) -> None:
        d = dostepy_akcje.odczyt(self.u)
        self.assertEqual((d["zrodlo"], d["zapisany"], d["serwer"]), ("wartosci-startowe", False, "danaco-nexus"))
        self.assertEqual(d["wybory"]["automaty"]["diagnostic"], "danaco-diagnostic-remote")
        self.assertTrue(all(k["stan"] == "do-wygenerowania" for k in d["klucze"]))
        self.assertIn("danaco-ekancelaria-mon-remote", [k["nazwa"] for k in d["konta_techniczne"]])

    def test_podglad_pokazuje_klucze_do_wygenerowania_i_nic_nie_zapisuje(self) -> None:
        wynik = self.podglad(zmiany={"terminal": {"konsole": {"python": True}}})
        self.assertEqual(wynik["rodzaj"], "dostepy")
        self.assertEqual(wynik["ryzyko"]["poziom"], "wysokie")
        self.assertIn(dostepy.PLIK_MODELU, wynik["pliki_zmienione"])
        self.assertTrue(any("powstanie przy zapisie na serwerze danaco-server" in u for u in wynik["uwagi"]))
        self.assertEqual(git(self.korzen, "status", "--porcelain"), "")
        self.assertEqual(self.zdalne + [(x, {}) for x in self.lokalne], [], "podgląd nie zakłada kluczy")

    def test_zapis_zaklada_klucze_po_obu_stronach_i_zatwierdza_jednym_commitem(self) -> None:
        propozycja = self.podglad()["propozycja"]
        with mock.patch.object(config_zasoby.config_zapis, "publikuj", return_value={"opublikowano": False, "powod": "publikacja wyłączona w teście"}):
            wynik = dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": propozycja})
        klucze = dostepy.klucze_modelu(model())
        self.assertEqual(sorted(self.lokalne), sorted(k.id for k in klucze if k.zrodlo == "danaco-nexus"))
        self.assertEqual([s for s, _ in self.zdalne], ["danaco-server"])
        self.assertEqual(self.zdalne[0][1]["akcja"], "dostepy-klucze")
        self.assertEqual(sorted(x["id"] for x in self.zdalne[0][1]["cel"]["klucze"]), sorted(k.id for k in klucze if k.zrodlo == "danaco-server"))
        self.assertEqual(git(self.korzen, "status", "--porcelain"), "")
        self.assertEqual(git(self.korzen, "rev-list", "--count", "HEAD").strip(), "2")
        tresc = git(self.korzen, "log", "-1", "--format=%B")
        self.assertIn("Zakres: dostepy/dostepy", tresc)
        pliki = git(self.korzen, "show", "--name-only", "--format=", "HEAD").split()
        self.assertIn(dostepy.PLIK_MODELU, pliki)
        self.assertIn("danaco-users-config/ssh/keys/danaco-official-danaco-server-danaco-nexus.pub", pliki)
        self.assertEqual([n["akcja"] for n in wynik["szczegoly"]["nastepne"]], ["wdroz-dostepy"])
        self.assertEqual(len(self.kontrole), 1)
        self.assertIn("?? danaco-users-config/ssh/keys/", self.kontrole[0], "kontrola widzi zapisane, jeszcze niezatwierdzone pliki")
        self.assertEqual(dostepy_akcje.odczyt(self.u)["zrodlo"], "repozytorium")
        self.assertTrue(all(k["stan"] == "jest" for k in dostepy_akcje.odczyt(self.u)["klucze"]))
        druga = self.podglad(zmiany={"automaty": {"password": ""}})
        self.assertEqual([r for r in druga["roznice"] if r["etykieta"].startswith("Klucz ")], [], "klucze już są w rejestrze")

    def test_nieudana_kontrola_przywraca_pliki_bez_zatwierdzenia(self) -> None:
        propozycja = self.podglad()["propozycja"]

        def odmowa(k: Any, u: Any, m: Any) -> None:
            raise BladAkcji("blad-wykonania", "tests/ssh-keys: błąd")

        with mock.patch.object(dostepy_akcje, "_kontrole", odmowa), self.assertRaises(BladAkcji):
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": propozycja})
        self.assertEqual(git(self.korzen, "rev-list", "--count", "HEAD").strip(), "1")
        self.assertEqual(git(self.korzen, "status", "--porcelain"), "")

    def test_polecenia_z_ekranu_w_podgladzie_i_zapisie(self) -> None:
        polecenia = [{"serwer": "oba", "konto": "danaco-config-remote", "wzorzec": "sudo -n /usr/local/sbin/danaco-config-drift-check --stan", "opis": "stan"}]
        wynik = self.podglad(polecenia=polecenia)
        self.assertIn(f"{P}/accounts/remote-commands.tsv", wynik["pliki_zmienione"])
        with mock.patch.object(config_zasoby.config_zapis, "publikuj", return_value={"opublikowano": False, "powod": "test"}):
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": wynik["propozycja"]})
        self.assertEqual((self.korzen / P / "accounts" / "remote-commands.tsv").read_text(encoding="utf-8").splitlines()[1:],
                         ["oba\tdanaco-config-remote\tsudo -n /usr/local/sbin/danaco-config-drift-check --stan\tstan"])
        self.assertEqual(dostepy_akcje.odczyt(self.u)["polecenia"], [dict(polecenia[0])])

    def test_dostep_do_komputera_wedlug_pc_access(self) -> None:
        with mock.patch.object(config_zasoby.config_zapis, "publikuj", return_value={"opublikowano": False, "powod": "test"}):
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": self.podglad()["propozycja"]})
        asystent = "danaco-diagnostic-agent"
        mozna, powod, polaczenie = dostepy_akcje.dostep_do_komputera(self.u, asystent)
        self.assertEqual((mozna, powod, polaczenie.trasa), (True, "", "/usr/local/sbin/danaco-pc-route"))
        self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, "danaco-agent")[0], "bez wiersza w pc-access.tsv nie ma dostępu")
        plik = self.korzen / "danaco-users-config" / "ssh" / "pc-access.tsv"
        plik.write_text(plik.read_text(encoding="utf-8").replace(f"nexus\t{asystent}\tdanaco-agent-danaco-official-pc\ttak",
                                                                 f"nexus\t{asystent}\tdanaco-agent-danaco-official-pc\tnie"), encoding="utf-8")
        mozna, powod, _ = dostepy_akcje.dostep_do_komputera(self.u, asystent)
        self.assertFalse(mozna)
        self.assertIn("dostep=nie", powod)
        self.assertEqual([x["dostep"] for x in dostepy_akcje.odczyt(self.u)["dostep_komputera"]], ["tak", "nie"])
        self.assertEqual(dostepy_akcje.odczyt(self.u)["komputer_dopisz"], [], "bez pliku wspólnego klucza w rejestrze nie ma czego dopisać")
        (self.korzen / "danaco-users-config" / "ssh" / "keys" / "danaco-agent-danaco-official-pc.pub").write_text(
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIwspolny danaco-agent@danaco-official-pc\n", encoding="utf-8")
        self.assertEqual(len(dostepy_akcje.odczyt(self.u)["komputer_dopisz"]), 1, "jeden wspólny klucz (D10), adresy rozwinięte z networks.tsv")
        self.assertTrue(all(w.startswith('from="10.77.0.1,10.77.0.2" ssh-ed25519 ') for w in dostepy_akcje.odczyt(self.u)["komputer_dopisz"]))

    def test_dostep_dorazny_tylko_przy_dostep_haslo(self) -> None:
        # klucze-grupy: dostep=haslo — tylko po /haslo (plik D11), dostep=nie — nigdy, także z plikiem doraźnym.
        with mock.patch.object(config_zasoby.config_zapis, "publikuj", return_value={"opublikowano": False, "powod": "test"}):
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": self.podglad()["propozycja"]})
        plik = self.korzen / "danaco-users-config" / "ssh" / "pc-access.tsv"
        wspolny = "danaco-agent-danaco-official-pc"
        plik.write_text(plik.read_text(encoding="utf-8") + f"nexus\tdanaco-official\t{wspolny}\thaslo\twlasciciel\t2026-10-17\n"
                        f"nexus\tdanaco-harvey-agent\t{wspolny}\tnie\twlasciciel\t2026-10-17\n", encoding="utf-8")
        wazny = [{"sesja": "s1", "wygasa": "2999-01-01T00:00:00Z"}]
        with mock.patch.object(dostepy_akcje, "_dorazne", return_value=[]):
            mozna, powod, _ = dostepy_akcje.dostep_do_komputera(self.u, "danaco-official")
            self.assertFalse(mozna)
            self.assertIn("tylko po /haslo", powod)
        with mock.patch.object(dostepy_akcje, "_dorazne", return_value=wazny):
            self.assertTrue(dostepy_akcje.dostep_do_komputera(self.u, "danaco-official")[0])
            self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, "danaco-harvey-agent")[0], "dostep=nie odmawia mimo pliku doraźnego")
            self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, "danaco-agent")[0], "bez wiersza nie ma dostępu doraźnego")
        with mock.patch.object(dostepy_akcje, "_dorazne", return_value=[{"sesja": "s1", "wygasa": "2000-01-01T00:00:00Z"}]):
            self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, "danaco-official")[0], "wygasły dostęp doraźny")
        # Wpis bez końca ważności albo z nieczytelną datą nie otwiera dostępu bez końca; porównanie idzie po sekundach, nie po tekście (A05-21).
        for wpis in ({"sesja": "s2"}, {"sesja": "s3", "wygasa": None}, {"sesja": "s4", "wygasa": "jutro"}, {"sesja": "s5", "wygasa": 4102444800}, {"sesja": "s6", "wygasa": "2999-01-01 00:00:00"}):
            with self.subTest(wpis=wpis), mock.patch.object(dostepy_akcje, "_dorazne", return_value=[wpis]):
                self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, "danaco-official")[0])
        self.assertTrue(dostepy_akcje._dostep_dorazny_wazny({"wygasa": "2999-01-01T00:00:00Z"}, time.time()))
        self.assertFalse(dostepy_akcje._dostep_dorazny_wazny({"wygasa": "2999-01-01T00:00:00Z"}, unix_z_iso("2999-01-01T00:00:00Z") + 1), "po terminie ważności")

    def test_polecenie_dostep_komputera_odmawia_bez_trasy_i_przy_dostep_nie(self) -> None:
        from danaco_diagnostic import __main__ as glowny

        argumenty = mock.Mock(host="komputer", port="22")
        with mock.patch.object(dostepy_akcje, "dostep_do_komputera", return_value=(False, "dostep=nie", None)), mock.patch("os.execv") as uruchom:
            self.assertEqual(glowny.polecenie_dostep_komputera(self.u, argumenty), 1)
        uruchom.assert_not_called()
        polaczenie = dostepy.PolaczenieKomputera("komputer", "10.77.0.10", "Użytkownik", "danaco-official-pc", ("10.77.0.1",), "/usr/local/sbin/danaco-pc-route", "danaco-official")
        with mock.patch.object(dostepy_akcje, "dostep_do_komputera", return_value=(True, "", polaczenie)), mock.patch("os.execv") as uruchom:
            glowny.polecenie_dostep_komputera(self.u, argumenty)
        uruchom.assert_called_once_with("/usr/local/sbin/danaco-pc-route", ["/usr/local/sbin/danaco-pc-route", "komputer", "22"])

    def test_wiersze_pc_access_wspolnego_klucza_sa_osobne_dla_kazdego_konta(self) -> None:
        # klucze-ssh 4.5a + D13: wszystkie konta używają wspólnego klucza, o dostępie decyduje para (konto, klucz).
        with mock.patch.object(config_zasoby.config_zapis, "publikuj", return_value={"opublikowano": False, "powod": "test"}):
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": self.podglad()["propozycja"]})
        plik = self.korzen / "danaco-users-config" / "ssh" / "pc-access.tsv"
        wspolny = "danaco-agent-danaco-official-pc"
        asystent = "danaco-diagnostic-agent"
        plik.write_text(plik.read_text(encoding="utf-8") + f"nexus\tdanaco-official\t{wspolny}\tnie\twlasciciel\t2026-10-16\n", encoding="utf-8")
        self.assertTrue(dostepy_akcje.dostep_do_komputera(self.u, asystent)[0], "dostep=nie innego konta nie odbiera dostępu asystentowi")
        self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, "danaco-official")[0])
        tekst = plik.read_text(encoding="utf-8").replace(f"nexus\t{asystent}\t{wspolny}\ttak", f"nexus\t{asystent}\t{wspolny}\tnie")
        plik.write_text(tekst.replace(f"nexus\tdanaco-official\t{wspolny}\tnie", f"nexus\tdanaco-official\t{wspolny}\ttak"), encoding="utf-8")
        self.assertFalse(dostepy_akcje.dostep_do_komputera(self.u, asystent)[0], "dostep=tak innego konta nie daje dostępu asystentowi")
        self.assertTrue(dostepy_akcje.dostep_do_komputera(self.u, "danaco-official")[0])
        wiersze = dostepy_skutki.czytaj_dostep_komputera(plik.read_text(encoding="utf-8"))
        self.assertEqual((wiersze[("nexus", "danaco-official", wspolny)], wiersze[("nexus", asystent, wspolny)]), ("tak", "nie"))

    def test_przelacznik_kont_komputera_w_podgladzie_i_zapisie(self) -> None:
        d = dostepy_akcje.odczyt(self.u)
        self.assertEqual([(k["serwer"], k["konto"], k["rodzaj"], k["dostep"], k["domyslnie"]) for k in d["konta_komputera"]["konta"]],
                         [("danaco-server", "danaco-agent", "tozsamosc", None, False)], "D13: danaco-agent bez stałego dostępu (tylko doraźnie)")
        with self.assertRaises(BladAkcji):
            self.podglad(konta_komputera={"danaco-server/danaco-official": "tak"})
        with self.assertRaises(BladAkcji):
            self.podglad(konta_komputera={"danaco-server/danaco-agent": True})
        wynik = self.podglad(konta_komputera={"danaco-server/danaco-agent": "tak"})
        self.assertIn({"etykieta": "Komputer: konto danaco-agent (server)", "bylo": None, "jest": "stały dostęp"}, wynik["roznice"])
        with mock.patch.object(config_zasoby.config_zapis, "publikuj", return_value={"opublikowano": False, "powod": "test"}):
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": wynik["propozycja"]})
        konta = {(k["serwer"], k["konto"]): k["dostep"] for k in dostepy_akcje.odczyt(self.u)["konta_komputera"]["konta"]}
        self.assertEqual(konta, {("danaco-server", "danaco-agent"): "tak"})

    def test_zapis_po_zmianie_plikow_to_odmowa(self) -> None:
        propozycja = self.podglad()["propozycja"]
        (self.korzen / P / "guards" / "accounts.conf").write_text("konto_ssh_hasla: ktos\n", encoding="utf-8")
        with self.assertRaises(BladAkcji) as blad:
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": propozycja})
        self.assertIn(blad.exception.kod, ("cel-zmienil-sie", "cel-niedozwolony"))
        self.assertEqual(self.lokalne, [])

    def test_zapis_tylko_na_serwerze_zapisu_i_zawsze_z_haslem(self) -> None:
        propozycja = self.podglad()["propozycja"]
        inny = ustawienia_probne(self.katalog, serwer_akcji="danaco-server", sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "x"}])
        with self.assertRaises(BladAkcji) as blad:
            dostepy_akcje.wykonaj(self.k, inny, dostepy_akcje.ZAPISZ, {"propozycja": propozycja})
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertTrue(dostepy_akcje.wymaga_hasla(self.u, dostepy_akcje.ZAPISZ, {}))
        self.assertTrue(dostepy_akcje.wymaga_hasla(self.u, dostepy_akcje.WDROZ, {}))
        self.assertFalse(dostepy_akcje.wymaga_hasla(self.u, dostepy_akcje.KLUCZE, {}))
        opis = dostepy_akcje.przygotuj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": propozycja})
        self.assertTrue(opis.wymaga_hasla)

    def test_ogolny_zapis_zasobu_nie_przyjmuje_dostepow(self) -> None:
        propozycja = self.podglad()["propozycja"]
        with self.assertRaises(BladAkcji):
            config_akcje.waliduj_cel(config_akcje.ZAPISZ_ZASOB, {"zakres": "dostepy/dostepy", "propozycja": propozycja})

    def test_brak_polaczenia_z_drugim_serwerem_przerywa_zapis_bez_zatwierdzenia(self) -> None:
        propozycja = self.podglad()["propozycja"]
        self.k.polecenie_sasiada = None
        with self.assertRaises(BladAkcji) as blad:
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZAPISZ, {"propozycja": propozycja})
        self.assertEqual(blad.exception.kod, "serwer-niedostepny")
        self.assertEqual(git(self.korzen, "rev-list", "--count", "HEAD").strip(), "1")


class TestWdrozenia(PodstawaRepozytorium):
    def setUp(self) -> None:
        super().setUp()
        dane = copy.deepcopy(STARTOWY)
        program = self.katalog / "narzedzie"
        program.write_text("#!/bin/sh\necho \"$@\" >> \"$(dirname \"$0\")/wywolania\"\n", encoding="utf-8")
        program.chmod(0o755)
        dane["wdrozenie"] = [{"opis": "Konta", "polecenie": [str(program), "create", "{konto}"], "dla_kont": True},
                             {"opis": "Klucze", "klucze": True},
                             {"opis": "Wdrożenie", "polecenie": [str(program), "deploy", "{serwer}"]}]
        (self.korzen / dostepy.PLIK_MODELU).write_text(json.dumps(dane), encoding="utf-8")
        self.program = program

    def test_kroki_z_modelu_dla_kont_tego_serwera(self) -> None:
        with mock.patch.object(dostepy_akcje, "sprawdz_program", lambda sciezka: None):
            wynik = dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.WDROZ, {})
        wywolania = (self.katalog / "wywolania").read_text(encoding="utf-8").splitlines()
        self.assertEqual(wywolania, ["create danaco-diagnostic-remote", "create danaco-password-remote", "create danaco-official-accounts-remote",
                                     "create danaco-config-remote", "deploy danaco-nexus"])
        self.assertEqual(len(wynik["szczegoly"]["kroki"]), 6)
        self.assertEqual(sorted(self.lokalne), sorted(k.id for k in dostepy.klucze_modelu(model()) if k.zrodlo == "danaco-nexus"), "krok kluczy: klucze tego serwera")

    def test_blad_kroku_zatrzymuje_wdrozenie(self) -> None:
        self.program.write_text("#!/bin/sh\necho nie wyszlo\nexit 3\n", encoding="utf-8")
        with mock.patch.object(dostepy_akcje, "sprawdz_program", lambda sciezka: None), self.assertRaises(BladAkcji) as blad:
            dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.WDROZ, {})
        self.assertIn("nie wyszlo", blad.exception.komunikat)
        self.assertEqual(len(blad.exception.dodatkowe["kroki"]), 1)

    def zdalne_wdrozenie(self, wynik: dict[str, Any]) -> Any:
        def sasiad(serwer: str, tresc: dict[str, Any], limit: float) -> dict[str, Any]:
            self.zdalne.append((serwer, tresc))
            return wynik
        return sasiad

    def test_zastosowanie_wdraza_ten_serwer_potem_drugi(self) -> None:
        self.k.polecenie_sasiada = self.zdalne_wdrozenie({"ok": True, "komunikat": "ok", "szczegoly": {"kroki": [{"opis": "Zdalny krok", "wynik": "ok"}]}})
        with mock.patch.object(dostepy_akcje, "sprawdz_program", lambda sciezka: None):
            wynik = dostepy_akcje._zastosuj(self.k, self.u, {})
        self.assertEqual([(s["serwer"], s["stan"]) for s in wynik["szczegoly"]["serwery"]], [("danaco-nexus", "ok"), ("danaco-server", "ok")])
        self.assertEqual(self.zdalne, [("danaco-server", {"akcja": dostepy_akcje.WDROZ, "cel": {}, "tryb": "wykonaj"})])
        self.assertEqual(len(wynik["szczegoly"]["serwery"][0]["kroki"]), 6, "kroki tego serwera widoczne w postępie")
        self.assertEqual(wynik["szczegoly"]["serwery"][1]["kroki"], [{"opis": "Zdalny krok", "wynik": "ok"}])
        self.assertFalse(wynik["szczegoly"]["zapisano"])

    def test_blad_na_tym_serwerze_nie_rusza_drugiego(self) -> None:
        self.program.write_text("#!/bin/sh\necho nie wyszlo\nexit 3\n", encoding="utf-8")
        self.k.polecenie_sasiada = self.zdalne_wdrozenie({"ok": True})
        with mock.patch.object(dostepy_akcje, "sprawdz_program", lambda sciezka: None), self.assertRaises(BladAkcji) as blad:
            dostepy_akcje._zastosuj(self.k, self.u, {})
        self.assertEqual(self.zdalne, [])
        self.assertIn("Bez zmian zostały: danaco-server", blad.exception.komunikat)
        self.assertEqual([(s["serwer"], s["stan"]) for s in blad.exception.dodatkowe["serwery"]], [("danaco-nexus", "blad"), ("danaco-server", "pominiety")])

    def test_odmowa_drugiego_serwera_jest_bledem_zastosowania(self) -> None:
        self.k.polecenie_sasiada = self.zdalne_wdrozenie({"ok": False, "komunikat": "krok sshd", "szczegoly": {"kroki": [{"opis": "sshd", "wynik": "blad"}]}})
        with mock.patch.object(dostepy_akcje, "sprawdz_program", lambda sciezka: None), self.assertRaises(BladAkcji) as blad:
            dostepy_akcje._zastosuj(self.k, self.u, {})
        self.assertIn("danaco-server: krok sshd", blad.exception.komunikat)
        self.assertEqual(blad.exception.dodatkowe["serwery"][1]["kroki"], [{"opis": "sshd", "wynik": "blad"}])

    def test_zastosowanie_w_tle_wraca_od_razu_a_odczyt_pokazuje_wynik(self) -> None:
        self.k.polecenie_sasiada = self.zdalne_wdrozenie({"ok": True, "szczegoly": {"kroki": []}})
        self.assertEqual(dostepy_akcje.waliduj_cel(dostepy_akcje.ZASTOSUJ, {}), {})
        with self.assertRaises(BladAkcji):
            dostepy_akcje.waliduj_cel(dostepy_akcje.ZASTOSUJ, {"serwer": "x"})
        with mock.patch.object(dostepy_akcje, "sprawdz_program", lambda sciezka: None):
            wynik = dostepy_akcje.wykonaj(self.k, self.u, dostepy_akcje.ZASTOSUJ, {})
            self.assertTrue(wynik["szczegoly"]["w_tle"])
            for _ in range(200):
                stan = dostepy_akcje.stan_zadania()
                if stan and stan["stan"] != "trwa":
                    break
                time.sleep(0.05)
        self.assertEqual((stan["id"], stan["stan"]), (wynik["szczegoly"]["zadanie"], "ok"), stan)
        self.assertEqual(dostepy_akcje.odczyt(self.u)["zadanie"]["serwery"][1]["serwer"], "danaco-server")

    def test_kontrola_sprawdza_kazda_sciezke_bezwzgledna_a_nie_tylko_program(self) -> None:
        """`python3 -I <skrypt z klonu danaco-config>` jako root: skrypt podany interpreterowi przechodzi tę samą kontrolę co program, więc plik
        zapisywalny dla innych (albo podmieniony cudzym zatwierdzeniem) nie jest uruchamiany (A05-08, decyzja D-54)."""
        skrypt = self.katalog / "test_ssh_keys_deploy.py"
        skrypt.write_text("print('kontrola')\n", encoding="utf-8")
        skrypt.chmod(0o666)
        dane = copy.deepcopy(STARTOWY)
        dane["kontrole"] = [["/usr/bin/python3", "-I", str(skrypt)]]
        m = dostepy.z_danych(dane)
        with mock.patch.object(dostepy_akcje, "uruchom_poza_sandbox") as uruchom, self.assertRaises(BladAkcji) as blad:
            PRAWDZIWE_KONTROLE(self.k, self.u, m)
        self.assertEqual(blad.exception.kod, "cel-niedozwolony")
        self.assertIn(str(skrypt), blad.exception.komunikat)
        uruchom.assert_not_called()
        with mock.patch.object(dostepy_akcje, "sprawdz_program") as sprawdz, mock.patch.object(dostepy_akcje, "uruchom_poza_sandbox", return_value=(0, "")) as uruchom:
            PRAWDZIWE_KONTROLE(self.k, self.u, m)
        self.assertEqual([w.args[0] for w in sprawdz.call_args_list], ["/usr/bin/python3", str(skrypt)], "sprawdzane są obie ścieżki bezwzględne, nie opcja -I")
        self.assertEqual(uruchom.call_args.args[1], ["/usr/bin/python3", "-I", str(skrypt)])
        if os.geteuid() == 0:
            skrypt.chmod(0o644)
            with mock.patch.object(dostepy_akcje, "uruchom_poza_sandbox", return_value=(0, "")) as uruchom:
                PRAWDZIWE_KONTROLE(self.k, self.u, m)
            uruchom.assert_called_once()

    def test_sprawdz_programy_pomija_argumenty_niebedace_sciezkami(self) -> None:
        with mock.patch.object(dostepy_akcje, "sprawdz_program") as sprawdz:
            dostepy_akcje.sprawdz_programy(["/usr/local/sbin/danaco-account", "create", "danaco-config-remote", "--deploy", "/etc/danaco/x"])
        self.assertEqual([w.args[0] for w in sprawdz.call_args_list], ["/usr/local/sbin/danaco-account", "/etc/danaco/x"])

    def test_program_musi_byc_plikiem_roota_bez_zapisu_dla_innych(self) -> None:
        with self.assertRaises(BladAkcji):
            dostepy_akcje.sprawdz_program(str(self.program)) if os.geteuid() != 0 else dostepy_akcje.sprawdz_program("wzgledny")
        with self.assertRaises(BladAkcji):
            dostepy_akcje.sprawdz_program(str(self.katalog / "nie-ma"))
        dostepy_akcje.sprawdz_program("/bin/sh")


class TestTrasyDostepow(PodstawaSerwera):
    def test_odczyt_wymaga_sesji_i_podaje_pola_wyboru_bez_kluczy_prywatnych(self) -> None:
        zaufany_katalog_testu(self)
        korzen = self.katalog / "danaco-config"
        korzen.mkdir()
        subprocess.run(["git", "init", "--quiet", "--initial-branch=main", str(korzen)], check=True)
        git(korzen, "commit", "--quiet", "--allow-empty", "-m", "Pusto")
        status, _, dane = self.json("GET", "/api/dostepy", naglowki={"Origin": "null"})
        self.assertEqual(status, 401, dane)
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("GET", "/api/dostepy", naglowki=naglowki)
        self.assertEqual(status, 200, dane)
        self.assertEqual((dane["zrodlo"], dane["plik"]), ("wartosci-startowe", dostepy.PLIK_MODELU))
        self.assertEqual(sorted(dane["wybory"]), ["asystent", "automaty", "terminal"])
        self.assertNotIn("PRIVATE KEY", json.dumps(dane))



class TestPakietuDostepy(unittest.TestCase):
    """Pakiet domeny dostępów (`domeny/dostepy/`): kody błędów zgodne z HTTP, wykaz modułów i aliasy dawnych ścieżek (etap 1 migracji);
    położenie wartości startowych sprawdza `TestModelu.test_wartosci_startowe_leza_w_katalogu_diagnostic_config_obok_programu`."""

    ALIASY = {"dostepy": "domeny.dostepy.model", "dostepy_akcje": "domeny.dostepy.akcje", "dostepy_klucze": "domeny.dostepy.klucze", "dostepy_skutki": "domeny.dostepy.skutki"}

    def test_kody_bledow_domeny_sa_w_tablicy_statusow_http(self) -> None:
        for kod, status in pakiet_dostepy.KODY_BLEDOW.items():
            with self.subTest(kod=kod):
                self.assertEqual(modul_serwera.STATUSY_BLEDOW[kod], status)

    def test_wykaz_modulow_wskazuje_istniejace_moduly(self) -> None:
        for nazwa in pakiet_dostepy.__all__:
            with self.subTest(modul=nazwa):
                importlib.import_module(f"danaco_diagnostic.domeny.dostepy.{nazwa}")
        self.assertEqual(pakiet_dostepy.__all__, sorted(pakiet_dostepy.__all__))

    def test_dawne_sciezki_sa_tym_samym_modulem(self) -> None:
        for stara, nowa in self.ALIASY.items():
            with self.subTest(modul=stara):
                self.assertIs(importlib.import_module(f"danaco_diagnostic.{stara}"), importlib.import_module(f"danaco_diagnostic.{nowa}"))


if __name__ == "__main__":
    unittest.main()
