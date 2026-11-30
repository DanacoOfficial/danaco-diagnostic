# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import time
import unittest

from danaco_diagnostic.cleanup import MAKS_DLUGOSC, MASKA, maskuj_tekst, oczysc_polecenie, oczysc_tekst


class TestOczyszczania(unittest.TestCase):
    def test_zwykle_polecenie_bez_zmian(self) -> None:
        self.assertEqual(oczysc_polecenie(["node", "server.js", "--port", "3000"]), "node server.js --port 3000")

    def test_flagi_z_wartoscia(self) -> None:
        self.assertEqual(oczysc_polecenie(["app", "--token", "abc123", "--name", "x"]), f"app --token {MASKA} --name x")
        self.assertEqual(oczysc_polecenie(["app", "--token=abc123", "--api-key", "k"]), f"app --token={MASKA} --api-key {MASKA}")
        self.assertEqual(oczysc_polecenie(["app", "--password=x"]), f"app --password={MASKA}")

    def test_flagi_niebedace_sekretami_zostaja(self) -> None:
        self.assertEqual(oczysc_polecenie(["x", "--key-file", "/etc/y.pem"]), "x --key-file /etc/y.pem")
        self.assertEqual(oczysc_polecenie(["ssh", "-p", "22", "host"]), "ssh -p 22 host")

    def test_mysql_haslo_przy_fladze(self) -> None:
        self.assertEqual(oczysc_polecenie(["mysql", "-uroot", "-psekret123", "-h", "x"]), f"mysql -uroot -p{MASKA} -h x")

    def test_adres_z_haslem(self) -> None:
        self.assertEqual(oczysc_polecenie(["psql", "postgresql://user:haslo@host/db"]), f"psql postgresql://{MASKA}@host/db")

    def test_zmienne_srodowiska_w_argumentach(self) -> None:
        wynik = oczysc_polecenie(["env", "DB_PASS=abc", "API_KEY=zzz", "PATH=/usr/bin", "run"])
        self.assertEqual(wynik, f"env DB_PASS={MASKA} API_KEY={MASKA} PATH=/usr/bin run")

    def test_przypisanie_w_skrypcie_powloki(self) -> None:
        wynik = oczysc_polecenie(["sh", "-c", "export TOKEN=abc; curl x; echo done"])
        self.assertNotIn("abc", wynik)
        self.assertIn("done", wynik)

    def test_naglowki_i_bearer(self) -> None:
        self.assertNotIn("abcdefghijkl", oczysc_polecenie(["curl", "-H", "Authorization: Bearer abcdefghijkl", "https://x"]))
        self.assertNotIn("pw", oczysc_polecenie(["curl", "-u", "admin:pw", "https://x"]).split("-u")[1])
        self.assertNotIn("hunter2", oczysc_polecenie(["sshpass", "-p", "hunter2", "ssh", "host"]))
        for argv in (["sshpass", "-pTajne123", "ssh", "h"], ["curl", "-uadmin:Tajne123", "https://x"], ["redis-cli", "-aTajne123"]):
            with self.subTest(argv=argv):
                self.assertNotIn("Tajne123", oczysc_polecenie(argv))
        self.assertIn("ssh -p2222", oczysc_polecenie(["sshpass", "-pTajne123", "ssh", "-p2222", "host"]))

    def test_znane_formaty_tokenow(self) -> None:
        for token in (
            "sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789", "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
            "AKIAABCDEFGHIJKLMNOP", "xoxb-1234567890-abcdefghij", "0123456789abcdef0123456789abcdef0123456789abcdef",  # gitleaks:allow — zmyślone tokeny do testu maskowania
            "dGhpcy1pcy1hLWxvbmctYmFzZTY0LXN0cmluZy1BQkNkZWYxMjM0", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc",
        ):
            with self.subTest(token=token):
                self.assertEqual(oczysc_polecenie(["tool", token]), f"tool {MASKA}")

    def test_sciezki_nie_sa_maskowane(self) -> None:
        sciezka = "/danaco-nexus/danaco-programs/kod/python/srodowiska/narzedzia/bin/python3"
        self.assertEqual(oczysc_polecenie([sciezka, "/danaco-nexus/danaco-services/claude/danaco-plugin/mcp/danaco-programy.py"]),
                         f"{sciezka} /danaco-nexus/danaco-services/claude/danaco-plugin/mcp/danaco-programy.py")
        wersja = "/danaco-nexus/danaco-users/admin/.claude/remote/ccd-cli/2.1.286"
        self.assertEqual(oczysc_polecenie([wersja, "--resume=6d66cf5f-fcac-4c65-9af2-1215149d8b26"]), f"{wersja} --resume=6d66cf5f-fcac-4c65-9af2-1215149d8b26")

    def test_skraca_do_200_znakow(self) -> None:
        wynik = oczysc_polecenie(["program", *[f"argument{i}" for i in range(100)]])
        self.assertEqual(len(wynik), MAKS_DLUGOSC)
        self.assertTrue(wynik.endswith("…"))

    def test_puste_polecenie(self) -> None:
        self.assertEqual(oczysc_polecenie([]), "")

    def test_znaki_sterujace_zwijane(self) -> None:
        self.assertEqual(oczysc_polecenie(["a", "b\nc\td"]), "a b c d")


    def test_dluzszy_limit_dla_pelnego_polecenia(self) -> None:
        argv = ["python3", "skrypt.py"] + [f"--opcja-{i}" for i in range(200)] + ["--token", "tajne"]
        krotkie = oczysc_polecenie(argv)
        pelne = oczysc_polecenie(argv, 1000)
        self.assertEqual(len(krotkie), 200)
        self.assertTrue(krotkie.endswith("…"))
        self.assertEqual(len(pelne), 1000)
        self.assertTrue(pelne.startswith(krotkie[:-1]))
        self.assertNotIn("tajne", oczysc_polecenie(["a", "--token", "tajne"], 1000))

class TestBrakowMaskowania(unittest.TestCase):
    """Sekrety w formach, których nie wyłapywały wcześniejsze wzorce; to samo maskowanie stosuje asystent (`zamaskuj`)."""

    def test_haslo_przy_fladze_p_programow_bazodanowych_i_archiwizerow(self) -> None:
        for argv in (["mysql", "-u", "root", "-p", "Tajne123", "baza"], ["mariadb-dump", "-pTajne123", "baza"],
                     ["mysqlcheck", "-u", "root", "-pTajne123", "--all-databases"], ["mariabackup", "--backup", "-pTajne123"],
                     ["7z", "a", "-pTajne123", "arch.7z", "plik"], ["unrar", "x", "-pTajne123", "arch.rar"]):
            with self.subTest(argv=argv):
                self.assertNotIn("Tajne123", oczysc_polecenie(argv))
        self.assertIn("baza", oczysc_polecenie(["mysqlcheck", "-pTajne123", "baza"]))

    def test_haslo_przy_fladze_p_w_wolnym_tekscie(self) -> None:
        for tekst in ("+ mysql -u root -p Tajne123 baza", "sh -c 'mysqlcheck -u root -pTajne123 baza'", "7z a -pTajne123 a.7z x"):
            with self.subTest(tekst=tekst):
                self.assertNotIn("Tajne123", oczysc_tekst(tekst, 400))
                self.assertNotIn("Tajne123", maskuj_tekst(tekst))

    def test_flaga_pw(self) -> None:
        for argv in (["narzedzie", "--pw", "Tajne123", "x"], ["narzedzie", "--pw=Tajne123", "x"], ["sh", "-c", "narzedzie --pw Tajne123 x"]):
            with self.subTest(argv=argv):
                wynik = oczysc_polecenie(argv)
                self.assertNotIn("Tajne123", wynik)
                self.assertTrue(wynik.endswith(" x"))
        self.assertNotIn("Tajne123", oczysc_tekst("narzedzie --pw Tajne123 x", 400))
        self.assertNotIn("Tajne123", maskuj_tekst("narzedzie --pw Tajne123 x"))

    def test_ldap_haslo_przy_fladze_w(self) -> None:
        for argv in (["ldapsearch", "-x", "-D", "cn=a", "-w", "Tajne123", "-b", "dc=x"], ["ldapsearch", "-wTajne123", "-b", "dc=x"],
                     ["ldapmodify", "-x", "-w", "Tajne123"], ["sh", "-c", "ldapsearch -x -w Tajne123 -b dc=x"]):
            with self.subTest(argv=argv):
                self.assertNotIn("Tajne123", oczysc_polecenie(argv))
        self.assertIn("-b dc=x", oczysc_polecenie(["ldapsearch", "-w", "Tajne123", "-b", "dc=x"]))
        self.assertEqual(oczysc_polecenie(["ldapsearch", "-W", "-b", "dc=x"]), "ldapsearch -W -b dc=x")
        self.assertNotIn("Tajne123", oczysc_tekst("ldapsearch -x -w Tajne123 -b dc=x", 400))
        self.assertNotIn("Tajne123", maskuj_tekst("ldapsearch -x -w Tajne123 -b dc=x"))

    def test_kod_python_z_haslem_w_argumencie_c(self) -> None:
        for kod in ("pw = 'Tajne123'; print(1)", "import x; x.login(password = 'Tajne123')", "import os; os.environ['DB_PASS'] = 'Tajne123'",
                    "import x; x.set_password('Tajne123')", 'haslo = "Tajne 123"; print(1)', "d = {'secret': 'Tajne123'}"):
            with self.subTest(kod=kod):
                self.assertNotIn("Tajne123", oczysc_polecenie(["python3", "-c", kod]))
                self.assertNotIn("Tajne123", maskuj_tekst(f'python3 -c "{kod}"'))
        self.assertIn("print(1)", oczysc_polecenie(["python3", "-c", "pw = 'Tajne123'; print(1)"]))

    def test_kodowanie_procentowe_znaku_rownosci_w_adresach(self) -> None:
        for adres in ("http://h/?password%3DTajne123", "http://h/p?a%3D1&token%3dTajne123", "http://h/?a%3D1%26api_key%3DTajne123"):
            with self.subTest(adres=adres):
                self.assertNotIn("Tajne123", oczysc_polecenie(["curl", adres]))
                self.assertNotIn("Tajne123", oczysc_polecenie(["sh", "-c", f"curl {adres}"]))
                self.assertNotIn("Tajne123", oczysc_tekst(f"GET {adres}", 400))
                self.assertNotIn("Tajne123", maskuj_tekst(adres))

    def test_zwykle_polecenia_z_podobnymi_flagami_bez_zmian(self) -> None:
        for argv in (["ssh", "-p", "22", "host"], ["ldapsearch", "-x", "-b", "dc=x"], ["python3", "-c", "print('ok')"],
                     ["mysql", "-u", "root", "-h", "x", "baza"], ["curl", "http://h/?a%3D1&b%3D2"]):
            with self.subTest(argv=argv):
                self.assertEqual(oczysc_polecenie(argv), " ".join(argv))


    def test_haslo_w_cudzyslowie_z_odstepem_jest_zasloniete_w_calosci(self) -> None:
        polecenia = (
            "mysql -u root -p'Tajne 123' baza", 'mysql -u root -p"Tajne 123" baza', "mysql -u root -p 'Tajne 123' baza",
            "mariadb-dump --password='Tajne 123' baza", 'mysqladmin --password="Tajne 123" status', '7z a -p"Tajne 123" a.7z x',
            "unrar x -p'Tajne 123' a.rar", "ldapsearch -x -w 'Tajne 123' -b dc=x", 'ldapsearch -x -w"Tajne 123" -b dc=x',
        )
        for polecenie in polecenia:
            with self.subTest(polecenie=polecenie):
                for wynik in (oczysc_tekst(polecenie, 400), maskuj_tekst(polecenie), oczysc_polecenie(["sh", "-c", polecenie], 400)):
                    self.assertNotIn("Tajne", wynik)
                    self.assertNotIn("123", wynik)
                    self.assertNotIn("'", wynik)
                    self.assertNotIn('"', wynik)
        self.assertEqual(oczysc_tekst("mysql -u root -p'Tajne 123' baza", 400), f"mysql -u root -p{MASKA} baza")
        self.assertEqual(oczysc_tekst("ldapsearch -w 'Tajne 123' -b dc=x", 400), f"ldapsearch -w {MASKA} -b dc=x")

    def test_haslo_w_niezamknietym_cudzyslowie_nie_wycieka(self) -> None:
        wynik = oczysc_tekst("mysql -u root -p'Tajne 123 baza", 400)
        self.assertNotIn("Tajne", wynik)
        self.assertNotIn("123", wynik)

    def test_sqlcmd_haslo_przy_fladze_wielkie_p(self) -> None:
        for argv in (["sqlcmd", "-S", "h", "-U", "sa", "-P", "Tajne123", "-Q", "x"], ["sqlcmd", "-PTajne123", "-Q", "x"],
                     ["/opt/mssql-tools/bin/sqlcmd", "-U", "sa", "-P", "Tajne 123"], ["sh", "-c", "sqlcmd -U sa -P Tajne123 -Q x"],
                     ["sh", "-c", "sqlcmd -U sa -P 'Tajne 123' -Q x"]):
            with self.subTest(argv=argv):
                wynik = oczysc_polecenie(argv)
                self.assertNotIn("Tajne", wynik)
                self.assertNotIn("123", wynik)
        self.assertEqual(oczysc_polecenie(["sqlcmd", "-S", "h", "-P", "Tajne123", "-Q", "x"]), f"sqlcmd -S h -P {MASKA} -Q x")
        self.assertNotIn("Tajne123", oczysc_tekst("sqlcmd -U sa -P Tajne123 -Q x", 400))
        self.assertNotIn("Tajne123", maskuj_tekst("sqlcmd -U sa -P Tajne123 -Q x"))

    def test_htpasswd_haslo_jako_ostatni_argument_pozycyjny(self) -> None:
        przypadki = (
            (["htpasswd", "-b", "/etc/p.htpasswd", "jan", "Tajne123"], f"htpasswd -b /etc/p.htpasswd jan {MASKA}"),
            (["htpasswd", "-bc", "p.htpasswd", "jan", "Tajne 123"], f"htpasswd -bc p.htpasswd jan {MASKA}"),
            (["htpasswd", "-nb", "jan", "Tajne123"], f"htpasswd -nb jan {MASKA}"),
            (["htpasswd", "-n", "-b", "jan", "Tajne123"], f"htpasswd -n -b jan {MASKA}"),
            (["htpasswd", "-B", "-C", "12", "-b", "p.htpasswd", "jan", "Tajne123"], f"htpasswd -B -C 12 -b p.htpasswd jan {MASKA}"),
            (["/usr/bin/htpasswd", "-b", "p.htpasswd", "jan", "Tajne123"], f"/usr/bin/htpasswd -b p.htpasswd jan {MASKA}"),
        )
        for argv, oczekiwane in przypadki:
            with self.subTest(argv=argv):
                self.assertEqual(oczysc_polecenie(argv), oczekiwane)
        for polecenie in ("htpasswd -b /etc/p.htpasswd jan Tajne123", "htpasswd -nb jan Tajne123", "htpasswd -cb p.htpasswd jan 'Tajne 123'",
                          "cd /etc && htpasswd -b p.htpasswd jan Tajne123 && echo gotowe"):
            with self.subTest(polecenie=polecenie):
                for wynik in (oczysc_tekst(polecenie, 400), maskuj_tekst(polecenie), oczysc_polecenie(["sh", "-c", polecenie], 400)):
                    self.assertNotIn("Tajne", wynik)
                    self.assertNotIn("123", wynik)
        self.assertTrue(oczysc_tekst("htpasswd -b p.htpasswd jan Tajne123 && echo gotowe", 400).endswith("&& echo gotowe"))

    def test_polecenia_bez_hasla_w_argumentach_zostaja_bez_zmian(self) -> None:
        for argv in (["htpasswd", "p.htpasswd", "jan"], ["htpasswd", "-D", "p.htpasswd", "jan"], ["htpasswd", "-b", "p.htpasswd", "jan"],
                     ["sqlcmd", "-S", "h", "-E", "-Q", "select 1"], ["sqlcmd", "-p", "-Q", "x"],
                     ["nginx", "-c", "/etc/nginx/.htpasswd", "-b", "x", "y", "z"]):
            with self.subTest(argv=argv):
                self.assertEqual(oczysc_polecenie(argv), " ".join(argv))

    def test_htpasswd_kazde_haslo_w_wierszu_z_kilkoma_poleceniami_jest_zasloniete(self) -> None:
        polecenia = (
            "htpasswd -b a.htpasswd jan Tajne1 ; htpasswd -b b.htpasswd ewa Tajne2",
            "htpasswd -b a.htpasswd jan Tajne1 && htpasswd -b b.htpasswd ewa Tajne2",
            "htpasswd -b a.htpasswd jan Tajne1 | htpasswd -b b.htpasswd ewa Tajne2",
            "htpasswd -nb jan Tajne1;htpasswd -nb ewa Tajne2",
            "for u in jan ewa; do htpasswd -b p.htpasswd $u Tajne1 ; htpasswd -b q.htpasswd $u Tajne2 ; done",
            "bash -c 'htpasswd -b a.htpasswd jan Tajne1; htpasswd -b b.htpasswd ewa Tajne2'",
        )
        for polecenie in polecenia:
            with self.subTest(polecenie=polecenie):
                for wynik in (oczysc_tekst(polecenie, 400), maskuj_tekst(polecenie), oczysc_polecenie(["sh", "-c", polecenie], 400)):
                    self.assertNotIn("Tajne", wynik)
        self.assertEqual(
            oczysc_tekst("htpasswd -b a jan Tajne1 ; htpasswd -b b ewa Tajne2", 400), f"htpasswd -b a jan {MASKA} ; htpasswd -b b ewa {MASKA}",
        )

    def test_htpasswd_haslo_zaczynajace_sie_od_myslnika_jest_haslem_a_nie_opcja(self) -> None:
        for argv, oczekiwane in (
            (["htpasswd", "-b", "p.htpasswd", "jan", "-Tajne1"], f"htpasswd -b p.htpasswd jan {MASKA}"),
            (["htpasswd", "-nb", "jan", "-Tajne1"], f"htpasswd -nb jan {MASKA}"),
            (["htpasswd", "-b", "--", "p.htpasswd", "jan", "Tajne1"], f"htpasswd -b -- p.htpasswd jan {MASKA}"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(oczysc_polecenie(argv), oczekiwane)
        for polecenie in ("htpasswd -b p.htpasswd jan -Tajne1", "htpasswd -nb jan -Tajne1", "htpasswd -b -- p.htpasswd jan Tajne1"):
            with self.subTest(polecenie=polecenie):
                self.assertNotIn("Tajne", oczysc_tekst(polecenie, 400))

    def test_haslo_z_ukosnikiem_przed_odstepem_i_cudzyslowem_jest_zasloniete_w_calosci(self) -> None:
        polecenia = (
            "mysql -u root -pTajne\\ 123 baza", "mysql -u root -p Tajne\\ 123 baza", 'mysql -u root -p"Tajne \\" 123" baza',
            "mysql -u root -p'Tajne'\\''x 123' baza", "mysql -u root -p$'Tajne \\'x 123' baza", "sqlcmd -U sa -P Tajne\\ 123 -Q x",
            'sqlcmd -U sa -P "Tajne \\" 123" -Q x', "ldapsearch -x -w Tajne\\ 123 -b dc=x", "7z a -pTajne\\ 123 a.7z x",
            "htpasswd -b p.htpasswd jan Tajne\\ 123", 'htpasswd -b p.htpasswd jan "Tajne \\" 123"',
        )
        for polecenie in polecenia:
            with self.subTest(polecenie=polecenie):
                for wynik in (oczysc_tekst(polecenie, 400), maskuj_tekst(polecenie), oczysc_polecenie(["sh", "-c", polecenie], 400)):
                    self.assertNotIn("Tajne", wynik)
                    self.assertNotIn("123", wynik)
        self.assertEqual(oczysc_tekst("mysql -u root -pTajne\\ 123 baza", 400), f"mysql -u root -p{MASKA} baza")


class TestGranicArgumentowZaOpakowaniami(unittest.TestCase):
    def test_haslo_ze_spacja_za_opakowaniem_jest_zasloniete_w_calosci(self) -> None:
        przypadki = [
            (["sudo", "htpasswd", "-b", "p", "jan", "AAA BBB"], f"sudo htpasswd -b p jan {MASKA}"),
            (["docker", "exec", "c", "htpasswd", "-nb", "jan", "AAA BBB"], f"docker exec c htpasswd -nb jan {MASKA}"),
            (["nsenter", "-t", "1", "-m", "htpasswd", "-b", "p", "jan", "AAA BBB"], f"nsenter -t 1 -m htpasswd -b p jan {MASKA}"),
            (["sudo", "mysql", "-p", "AAA BBB"], f"sudo mysql -p{MASKA}"),
            (["sudo", "-u", "baza", "mysql", "-pAAA BBB", "db"], f"sudo -u baza mysql -p{MASKA} db"),
            (["sudo", "sqlcmd", "-P", "AAA BBB"], f"sudo sqlcmd -P {MASKA}"),
            (["env", "X=1", "sshpass", "-p", "AAA BBB", "ssh", "host"], f"env X=1 sshpass -p {MASKA} ssh host"),
            (["timeout", "5", "curl", "-u", "jan:AAA BBB", "https://x"], f"timeout 5 curl -u {MASKA} https://x"),
        ]
        for argv, oczekiwane in przypadki:
            with self.subTest(argv=argv):
                wynik = oczysc_polecenie(argv)
                self.assertEqual(wynik, oczekiwane)
                self.assertNotIn("BBB", wynik)

    def test_opakowanie_bez_znanego_programu_zostaje_bez_zmian(self) -> None:
        self.assertEqual(oczysc_polecenie(["sudo", "ls", "-p", "AAA BBB"]), "sudo ls -p AAA BBB")
        self.assertEqual(oczysc_polecenie(["sudo", "vim", "/etc/mysql"]), "sudo vim /etc/mysql")


class TestMaskowaniaZnakowUcieczkiIDodatkowychPolecen(unittest.TestCase):
    def test_ogolne_reguly_znaja_odstep_poprzedzony_ukosnikiem(self) -> None:
        for tekst, oczekiwane in (
            ("mysql --password=AAA\\ BBB baza", f"mysql --password={MASKA} baza"),
            ("app --token AAA\\ BBB --x", f"app --token {MASKA} --x"),
            ("hasloX=AAA\\ BBB koniec", f"hasloX={MASKA} koniec"),
        ):
            with self.subTest(tekst=tekst):
                wynik = oczysc_tekst(tekst)
                self.assertEqual(wynik, oczekiwane)
                self.assertNotIn("BBB", wynik)

    def test_dodatkowe_polecenia_z_haslem_w_wolnym_tekscie_i_argumentach(self) -> None:
        przypadki = [
            ("ldappasswd -x -D cn=a -w AAA -a BBB -s CCC uid=u", ["AAA", "BBB", "CCC"]),
            ("zip -P AAA archiwum.zip plik", ["AAA"]),
            ("unzip -P AAA archiwum.zip", ["AAA"]),
            ("rar a -hpAAA archiwum.rar plik", ["AAA"]),
            ("openssl enc -aes-256-cbc -k AAA -in plik", ["AAA"]),
            ("mongo -u jan -p AAA baza", ["AAA"]),
            ("ssh-keygen -t ed25519 -N AAA -f klucz", ["AAA"]),
            ("xfreerdp /v:host /u:jan /p:AAA", ["AAA"]),
            ("sqlcmd -S host -P AAA -P BBB", ["AAA", "BBB"]),
        ]
        for tekst, sekrety in przypadki:
            with self.subTest(tekst=tekst):
                wynik = oczysc_tekst(tekst)
                for sekret in sekrety:
                    self.assertNotIn(sekret, wynik)
        argumenty = [
            ["ldappasswd", "-s", "AAA", "uid=u"], ["zip", "-P", "AAA", "a.zip"], ["unzip", "-P", "AAA", "a.zip"], ["rar", "a", "-hpAAA", "a.rar"],
            ["openssl", "enc", "-k", "AAA"], ["openssl", "enc", "-passin", "pass:AAA"], ["mongosh", "-p", "AAA"], ["ssh-keygen", "-N", "AAA", "-f", "k"],
            ["xfreerdp", "/v:host", "/p:AAA"], ["sqlcmd", "-P", "AAA", "-P", "BBB"],
        ]
        for argv in argumenty:
            with self.subTest(argv=argv):
                wynik = oczysc_polecenie(argv)
                self.assertNotIn("AAA", wynik)
                self.assertNotIn("BBB", wynik)

    def test_podobne_flagi_innych_polecen_zostaja_bez_zmian(self) -> None:
        for argv in (["ssh", "-N", "-f", "host"], ["zip", "-r", "a.zip", "katalog"], ["openssl", "x509", "-noout", "-in", "c.pem"], ["rar", "a", "-m5", "a.rar"],
                     ["xfreerdp", "/v:host", "/u:jan"], ["mongo", "--port", "27017"]):
            with self.subTest(argv=argv):
                self.assertEqual(oczysc_polecenie(argv), " ".join(argv))


class TestCzasuMaskowania(unittest.TestCase):
    def test_wiele_cudzyslowow_w_wierszu_nie_wydluza_maskowania_kwadratowo(self) -> None:
        for tekst in ("htpasswd " + '"' * 3900, "x " + "'" * 3900, "x " + "\\" * 3900, "x " + "\"'\\" * 1300):
            with self.subTest(poczatek=tekst[:12]):
                # Czas procesora, a nie ścienny: kwadratowy czas maskowania rośnie w czasie procesora, a opóźnienia planisty przy
                # obciążonym serwerze go nie zmieniają (zwykle ok. 0,015 s).
                poczatek = time.process_time()
                oczysc_tekst(tekst)
                maskuj_tekst(tekst)
                self.assertLess(time.process_time() - poczatek, 0.4)

    def test_sekret_po_dlugim_ciagu_cudzyslowow_nadal_jest_zasloniety(self) -> None:
        self.assertNotIn("TAJNE", oczysc_tekst('"' * 5 + "password=TAJNE"))
        self.assertNotIn("TAJNE", oczysc_tekst('x "password": "TAJNE"'))


class TestOczyszczaniaWierszyDziennika(unittest.TestCase):
    def test_sekrety_w_wolnym_tekscie(self) -> None:
        przypadki = {
            "+ mysql -u root -pTajne123 baza": "+ mysql -u root -p••• baza",
            'curl -H "Authorization: Basic dXNlcjpwYXNz" https://x': 'curl -H "Authorization: •••" https://x',
            "Cookie: sesja=abc123def456": "Cookie: •••",
            "X-Api-Key: 0123456789abcdef": "X-Api-Key: •••",
            "rclone sync --s3-secret-access-key Tajne123 a b": "rclone sync --s3-secret-access-key ••• a b",
            "app --token Tajne123 --tryb x": "app --token ••• --tryb x",
            "keytool -importcert -storepass Tajne123 -file c.pem": "keytool -importcert -storepass ••• -file c.pem",
            "openssl enc -aes256 -pass pass:Tajne123 -in a": "openssl enc -aes256 -pass ••• -in a",
            "backup --dbpwd Tajne123 /srv": "backup --dbpwd ••• /srv",
            "sshpass -p Tajne123 ssh x": "sshpass -p ••• ssh x",
            "redis-cli -h x -a Tajne123 ping": "redis-cli -h x -a ••• ping",
            "curl -u jan:Tajne123 https://x": "curl -u ••• https://x",
            "lftp -u jan,Tajne123 ftp://x": "lftp -u jan,••• ftp://x",
            "smbclient -U jan%Tajne123 //x/y": "smbclient -U jan%••• //x/y",
            "BAZA_HASLO=Tajne123 ./start": "BAZA_HASLO=••• ./start",
            "hasło: Tajne123": "hasło: •••",
            '{"token": "Tajne123", "x": 1}': '{"token": •••, "x": 1}',
            "api_key: Tajne123": "api_key: •••",
            '"client_secret":"Tajne123"': '"client_secret": •••',
            "Cookie: sesja=abc; X-Api-Key: 0123": "Cookie: •••",
            r'Started x - /bin/sh -c "echo \"{\\\"haslo\\\": \\\"Tajne123\\\"}\""': r'Started x - /bin/sh -c "echo \"{\\\"haslo\\\": •••}\""',
            "-----BEGIN OPENSSH PRIVATE KEY----- b3BlbnNzaC1rZXk": "-----BEGIN OPENSSH PRIVATE KEY----- •••",
            "GET https://api.example.com/v1?token=Tajne123&x=1": "GET https://api.example.com/v1?token=•••",
        }
        for wejscie, oczekiwane in przypadki.items():
            with self.subTest(wejscie=wejscie):
                self.assertEqual(oczysc_tekst(wejscie, 400), oczekiwane)

    def test_zwykle_wiersze_bez_zmian(self) -> None:
        for wiersz in (
            "danaco-haslo-wyslij.service: Deactivated successfully.",
            "Unable to locate executable '/usr/local/sbin/danaco-haslo': No such file or directory",
            "gpg --batch --passphrase-file h.txt -c -o u.gpg u.txt",
            "restic --password-file /etc/restic/haslo backup /srv",
            "Finished danaco-kopia-zrzuty.service - zrzuty baz przed nocną kopią OVH.",
        ):
            with self.subTest(wiersz=wiersz):
                self.assertEqual(oczysc_tekst(wiersz, 400), wiersz)


class TestLukMaskowania(unittest.TestCase):
    def test_literaly_pozycyjne_hasla_w_wywolaniu_logowania(self) -> None:
        for polecenie in (["python3", "-c", "login('jan','Tajne123')"], ["python3", "-c", "client.authenticate(\"jan\", \"Tajne123\")"]):
            with self.subTest(polecenie=polecenie):
                wynik = oczysc_polecenie(polecenie)
                self.assertNotIn("Tajne123", wynik)
                self.assertIn("jan", wynik)

    def test_parametry_podpisu_w_adresach_i_argumentach(self) -> None:
        for tekst in ("GET https://k.blob.core.windows.net/c/p?sv=2024&sig=Tajne123AbC&se=2027", "curl https://h/p?X-Amz-Signature=Tajne123 -o p", "tool --sig=Tajne123"):
            with self.subTest(tekst=tekst):
                self.assertNotIn("Tajne123", oczysc_tekst(tekst, 400))
        self.assertNotIn("Tajne123", oczysc_polecenie(["tool", "--sig", "Tajne123"]))

    def test_sciezka_z_wielkimi_literami_i_cyframi_nie_jest_ciagiem_base64(self) -> None:
        sciezka = "/home/Admin/projects/Nexus2/data-files-and-more"
        self.assertEqual(oczysc_polecenie(["tool", "--config", sciezka]), f"tool --config {sciezka}")
        self.assertEqual(oczysc_tekst(f"tool --config {sciezka}", 400), f"tool --config {sciezka}")

    def test_ciag_base64_z_ukosnikami_nadal_jest_zaslaniany(self) -> None:
        self.assertEqual(oczysc_polecenie(["tool", "dGhpcy9pcy/hL0xvbmdCYXNlNjQrU3RyaW5nMTIzNDU2Nzg5"]), f"tool {MASKA}")


if __name__ == "__main__":
    unittest.main()
