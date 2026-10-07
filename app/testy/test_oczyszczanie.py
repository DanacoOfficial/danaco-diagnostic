import unittest

from danaco_diagnostic.oczyszczanie import MAKS_DLUGOSC, MASKA, oczysc_polecenie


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
        sciezka = "/danaco/programy/kod/python/srodowiska/narzedzia/bin/python3"
        self.assertEqual(oczysc_polecenie([sciezka, "/danaco/uslugi/claude/danaco-plugin/mcp/danaco-programy.py"]),
                         f"{sciezka} /danaco/uslugi/claude/danaco-plugin/mcp/danaco-programy.py")
        wersja = "/danaco/uzytkownik/admin/.claude/remote/ccd-cli/2.1.286"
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


if __name__ == "__main__":
    unittest.main()
