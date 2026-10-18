from pathlib import Path

from danaco_diagnostic import caddy_odczyt

from .podstawa import PrzypadekZKatalogiem

GLOWNY = """
{
	email admin@example.invalid
	admin unix//run/caddy/admin.sock
}
# komentarz na początku
(naglowki) {
	header X-Test "{args[0]}"
}
import witryny/*.caddy
http://127.0.0.1:8079 {
	respond /zdrowie "ok" 200
}
"""

WITRYNY = """
www.przyklad.pl, przyklad.pl {
	import naglowki wartosc-testowa
	redir https://www.przyklad.pl{uri} permanent
}
test.przyklad.pl {
	handle {
		respond <<HTML
			<h1>Podgląd { nie jest blokiem }</h1>
			HTML 401
	}
}
:80 {
	respond 404
}
"""


class TestOdczytuCaddy(PrzypadekZKatalogiem):
    def zapisz(self, nazwa: str, tresc: str) -> Path:
        sciezka = self.katalog / nazwa
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        sciezka.write_text(tresc, encoding="utf-8")
        return sciezka

    def test_witryny_i_fragmenty_z_importow_wzglednych(self) -> None:
        glowny = self.zapisz("Caddyfile", GLOWNY)
        self.zapisz("witryny/a.caddy", WITRYNY)
        konfiguracja = caddy_odczyt.wczytaj([glowny])
        self.assertEqual(konfiguracja.bledy, [])
        self.assertEqual([w.adresy for w in konfiguracja.witryny], [["www.przyklad.pl", "przyklad.pl"], ["test.przyklad.pl"], [":80"], ["http://127.0.0.1:8079"]])
        self.assertEqual(list(konfiguracja.fragmenty), ["naglowki"])

    def test_import_fragmentu_podstawia_argumenty(self) -> None:
        glowny = self.zapisz("Caddyfile", GLOWNY)
        self.zapisz("witryny/a.caddy", WITRYNY)
        konfiguracja = caddy_odczyt.wczytaj([glowny])
        witryna = konfiguracja.witryny[0]
        dyrektywy = caddy_odczyt.dyrektywy_pierwszego_poziomu(witryna.dyrektywy, konfiguracja.fragmenty)
        naglowek = next(d for d in dyrektywy if d.nazwa == "header")
        self.assertEqual(naglowek.argumenty, ["X-Test", "wartosc-testowa"])

    def test_dokument_wbudowany_nie_zjada_dalszej_czesci_pliku_i_zachowuje_status_po_znaczniku(self) -> None:
        glowny = self.zapisz("Caddyfile", GLOWNY)
        self.zapisz("witryny/a.caddy", WITRYNY)
        konfiguracja = caddy_odczyt.wczytaj([glowny])
        test = konfiguracja.witryny[1]
        wewnetrzna = test.dyrektywy[0].podrzedne
        self.assertEqual(wewnetrzna[0].nazwa, "respond")
        self.assertEqual(wewnetrzna[0].argumenty[-1], "401")
        self.assertEqual(konfiguracja.witryny[2].adresy, [":80"])

    def test_brak_pliku_i_nieczytelny_plik_trafiaja_do_bledow(self) -> None:
        konfiguracja = caddy_odczyt.wczytaj([self.katalog / "brak"])
        self.assertEqual(konfiguracja.witryny, [])
        self.assertEqual(len(konfiguracja.bledy), 1)
        self.assertIn("brak", konfiguracja.bledy[0])

    def test_cudzyslowy_komentarze_i_przecinki_w_adresach(self) -> None:
        glowny = self.zapisz("Caddyfile", 'a.pl, b.pl {\n\theader "Wartość ze spacją i # w środku" # komentarz\n}\n')
        witryna = caddy_odczyt.wczytaj([glowny]).witryny[0]
        self.assertEqual(witryna.adresy, ["a.pl", "b.pl"])
        self.assertEqual(witryna.dyrektywy[0].argumenty, ["Wartość ze spacją i # w środku"])

    def test_adresy_witryny_w_kilku_wierszach_zakonczonych_przecinkiem(self) -> None:
        """Przykład z dokumentacji Caddy: lista adresów może zajmować kilka wierszy, każdy oprócz ostatniego kończy się przecinkiem (A04-04)."""
        glowny = self.zapisz("Caddyfile", "a.example.com,\nb.example.com {\n\trespond 200\n}\n"
                                          "c.example.com,\n\nd.example.com, # komentarz\n\te.example.com {\n\trespond 404\n}\n"
                                          "inna.example.com {\n\trespond 204\n}\nostatni.example.com,\n")
        konfiguracja = caddy_odczyt.wczytaj([glowny])
        self.assertEqual(konfiguracja.bledy, [])
        self.assertEqual([w.adresy for w in konfiguracja.witryny],
                         [["a.example.com", "b.example.com"], ["c.example.com", "d.example.com", "e.example.com"], ["inna.example.com"]])
        self.assertEqual([[d.nazwa for d in w.dyrektywy] for w in konfiguracja.witryny], [["respond"], ["respond"], ["respond"]])

    def test_cykl_importow_fragmentow_jest_ograniczony(self) -> None:
        glowny = self.zapisz("Caddyfile", "(a) {\n\timport a\n}\nstrona.pl {\n\timport a\n}\n")
        konfiguracja = caddy_odczyt.wczytaj([glowny])
        dyrektywy = caddy_odczyt.dyrektywy_pierwszego_poziomu(konfiguracja.witryny[0].dyrektywy, konfiguracja.fragmenty)
        self.assertEqual([d.nazwa for d in dyrektywy], ["import"])
