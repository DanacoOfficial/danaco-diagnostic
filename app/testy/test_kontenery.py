import json
import socket
import threading
import unittest

from danaco_diagnostic import kontenery

from .podstawa import PrzypadekZKatalogiem

ID = {n: f"{n:x}" * 64 for n in range(1, 7)}
LISTA = [
    {"Id": ID[1], "Names": ["/nexus-minio-1"], "Image": "minio:1", "State": "running", "Labels": {"com.docker.compose.project": "nexus"}},
    {"Id": ID[2], "Names": ["/nexus-postgres-1"], "Image": "postgres:18", "State": "running", "Labels": {}},
    {"Id": ID[3], "Names": ["/nexus-migrate-1"], "Image": "app:dev", "State": "exited", "Labels": {}},
    {"Id": ID[4], "Names": ["/pada"], "Image": "x", "State": "exited", "Labels": {}},
    {"Id": ID[5], "Names": ["/petla"], "Image": "x", "State": "restarting", "Labels": {}},
    {"Id": ID[6], "Names": ["/srodowisko-linux-1"], "Image": "vm", "State": "paused", "Labels": {}},
]
SZCZEGOLY = {
    ID[1]: {"RestartCount": 0, "State": {"Status": "running", "StartedAt": "2026-10-01T13:08:37.64467586Z", "ExitCode": 0, "Health": {"Status": "healthy"}}},
    ID[2]: {"RestartCount": 3, "State": {"Status": "running", "StartedAt": "2026-10-02T01:02:03Z", "ExitCode": 0, "Health": {"Status": "unhealthy"}}},
    ID[3]: {"RestartCount": 0, "State": {"Status": "exited", "FinishedAt": "2026-10-01T13:09:00.1Z", "StartedAt": "2026-10-01T13:08:50Z", "ExitCode": 0}},
    ID[4]: {"RestartCount": 0, "State": {"Status": "exited", "FinishedAt": "2026-10-03T00:00:00Z", "ExitCode": 137}},
    ID[5]: {"RestartCount": 9, "State": {"Status": "restarting", "FinishedAt": "0001-01-01T00:00:00Z", "ExitCode": 1}},
    ID[6]: {"RestartCount": 0, "State": {"Status": "paused", "StartedAt": "2026-10-03T10:00:00Z", "ExitCode": 0}},
}


class FalszywyDocker:
    def __init__(self, sciezka: str) -> None:
        self.gniazdo = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.gniazdo.bind(sciezka)
        self.gniazdo.listen(8)
        self.watek = threading.Thread(target=self._obsluguj, daemon=True)
        self.watek.start()

    def _obsluguj(self) -> None:
        while True:
            try:
                polaczenie, _ = self.gniazdo.accept()
            except OSError:
                return
            with polaczenie:
                zadanie = polaczenie.makefile("rb")
                while True:
                    wiersz = zadanie.readline()
                    if not wiersz:
                        break
                    sciezka = wiersz.split()[1].decode()
                    while zadanie.readline().strip():
                        pass
                    if sciezka.startswith("/containers/json"):
                        tresc, kod = LISTA, 200
                    elif sciezka.endswith("/json") and sciezka.split("/")[2] in SZCZEGOLY:
                        tresc, kod = SZCZEGOLY[sciezka.split("/")[2]], 200
                    else:
                        tresc, kod = {"message": "brak"}, 404
                    surowe = json.dumps(tresc).encode()
                    polaczenie.sendall(f"HTTP/1.1 {kod} X\r\nContent-Type: application/json\r\nContent-Length: {len(surowe)}\r\n\r\n".encode() + surowe)

    def zamknij(self) -> None:
        self.gniazdo.close()


class TestKontenerow(PrzypadekZKatalogiem):
    def test_zatrzymany_kontener_nie_ma_wyniku_kontroli(self) -> None:
        wpis = {"Id": "abc123def456789", "Names": ["/nexus-valkey-1"], "State": "exited"}
        szczegoly = {"State": {"Status": "exited", "ExitCode": 0, "FinishedAt": "2026-10-07T03:00:00Z", "Health": {"Status": "unhealthy"}}}
        kontener = kontenery._kontener(wpis, szczegoly)
        self.assertEqual((kontener["stan"], kontener["zdrowie"]), ("zatrzymany", None))

    def test_lista_stany_i_nazwy(self) -> None:
        sciezka = str(self.katalog / "docker.sock")
        docker = FalszywyDocker(sciezka)
        self.addCleanup(docker.zamknij)
        k = self.kontekst()
        sekcja = kontenery.zbierz(k, sciezka)
        self.assertTrue(sekcja["dostepne"])
        po_nazwie = {c["nazwa"]: c for c in sekcja["lista"]}
        self.assertEqual(len(po_nazwie), 6)
        minio = po_nazwie["nexus-minio-1"]
        self.assertEqual((minio["stan"], minio["zdrowie"], minio["od"], minio["kod_wyjscia"], minio["projekt"]), ("dziala", "zdrowy", "2026-10-01T13:08:37Z", None, "nexus"))
        self.assertEqual(po_nazwie["nexus-postgres-1"]["zdrowie"], "chory")
        self.assertEqual(po_nazwie["nexus-postgres-1"]["restarty"], 3)
        migracja = po_nazwie["nexus-migrate-1"]
        self.assertEqual((migracja["stan"], migracja["od"], migracja["kod_wyjscia"]), ("zatrzymany", "2026-10-01T13:09:00Z", 0))
        self.assertEqual(po_nazwie["pada"]["kod_wyjscia"], 137)
        self.assertEqual(po_nazwie["petla"]["stan"], "restartuje")
        self.assertIsNone(po_nazwie["petla"]["od"])
        self.assertEqual(po_nazwie["srodowisko-linux-1"]["stan"], "wstrzymany")
        self.assertEqual(k.nazwy_kontenerow[ID[1]], "nexus-minio-1")
        self.assertNotIn("identyfikator", minio)

    def test_pamiec_z_grup_procesow(self) -> None:
        sciezka = str(self.katalog / "docker.sock")
        docker = FalszywyDocker(sciezka)
        self.addCleanup(docker.zamknij)
        k = self.kontekst()
        sekcja = kontenery.zbierz(k, sciezka)
        k.pamiec_grup[("kontener", ID[1])] = {"pamiec_b": 5000, "swap_b": 0, "procesy": 2}
        kontenery.uzupelnij_pamiec(k, sekcja)
        po_nazwie = {c["nazwa"]: c for c in sekcja["lista"]}
        self.assertEqual(po_nazwie["nexus-minio-1"]["pamiec_b"], 5000)
        self.assertIsNone(po_nazwie["nexus-postgres-1"]["pamiec_b"])
        self.assertIsNone(po_nazwie["nexus-migrate-1"]["pamiec_b"])

    def test_brak_gniazda_to_serwer_bez_dockera_a_nie_brak_danych(self) -> None:
        """Serwer bez Dockera: sekcja dostępna z pustą listą i uwagą dla strony, bez „brak danych: kontenery” na pulpicie (A08-05)."""
        k = self.kontekst()
        k.nazwy_kontenerow = {"stare": "nexus-minio-1"}
        sekcja = kontenery.zbierz(k, str(self.katalog / "nie-ma.sock"))
        self.assertEqual(sekcja, {"dostepne": True, "powod": None, "lista": [], "uwaga": "Docker nie jest uruchomiony na tym serwerze (brak gniazda)."})
        self.assertEqual(k.nazwy_kontenerow, {})

    def test_gniazdo_bez_serwera_to_awaria_dockera(self) -> None:
        martwe = self.katalog / "martwe.sock"
        gniazdo = socket.socket(socket.AF_UNIX)
        gniazdo.bind(str(martwe))
        gniazdo.close()
        sekcja = kontenery.zbierz(self.kontekst(), str(martwe))
        self.assertIs(sekcja["dostepne"], False)
        self.assertEqual(sekcja["lista"], [])
        self.assertNotIn("uwaga", sekcja)
        self.assertIn("Docker", sekcja["powod"])

    def test_dawna_nazwa_polaczenia_jest_aliasem(self) -> None:
        self.assertIs(kontenery._PolaczenieUnixowe, kontenery.PolaczenieUnixowe)


    def test_porty_polityka_blad_i_polecenie(self) -> None:
        wpis = {"Id": ID[1], "Names": ["/nexus-minio-1"], "Image": "minio:1", "State": "exited", "Labels": {}, "Ports": [
            {"IP": "127.0.0.1", "PrivatePort": 9000, "PublicPort": 9000, "Type": "tcp"}, {"PrivatePort": 9001, "Type": "tcp"},
            {"IP": "127.0.0.1", "PrivatePort": 9000, "PublicPort": 9000, "Type": "tcp"}, {"Type": "tcp"}]}
        szczegoly = {
            "RestartCount": 2, "Created": "2026-09-30T10:00:00.123Z", "Path": "/usr/bin/minio",
            "Args": ["server", "/data", "--access-key=tajny-klucz"], "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}},
            "State": {"Status": "exited", "FinishedAt": "2026-10-03T00:00:00Z", "ExitCode": 137, "OOMKilled": True, "Error": "oom token=abc"},
        }
        k = kontenery._kontener(wpis, szczegoly)
        self.assertEqual(k["porty"], ["127.0.0.1:9000→9000/tcp", "9001/tcp"])
        self.assertEqual((k["restart_polityka"], k["utworzono"], k["oom"]), ("unless-stopped", "2026-09-30T10:00:00Z", True))
        self.assertTrue(k["polecenie"].startswith("/usr/bin/minio server /data"))
        self.assertNotIn("tajny-klucz", k["polecenie"])
        self.assertNotIn("abc", k["blad"])
        pusty = kontenery._kontener({"Id": ID[2], "Names": ["/x"], "State": "running"}, {"State": {"Status": "running"}})
        self.assertEqual((pusty["porty"], pusty["restart_polityka"], pusty["oom"], pusty["blad"], pusty["polecenie"]), ([], None, False, None, None))


if __name__ == "__main__":
    unittest.main()
