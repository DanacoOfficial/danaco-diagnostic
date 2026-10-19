# okno-naprawy

## Cel
Okno potwierdzenia naprawy (okno skutków): ocena ryzyka, ostrzeżenia, hasło i wykonanie naprawy; tą samą drogą idą inne działania przez okno skutków
(Danaco Config, Dostępy, paleta poleceń).
Kontekst okna (`otworzOknoAkcji`) ma pola: `serwer`, `akcja`, `cel`, `tytul`, `przycisk`, `fakty`, `coSieStanie`, `ryzyko`, `cofniecie`, `ostrzezenia` oraz opcjonalne
`nadtytul` (tekst nad tytułem, np. „Dostępy”, „Centrum napraw”; dawna nazwa `kicker` działa do fali 3; bez niego okno jest naprawą z nadtytułem „Naprawa”),
`naprawa: true` (naprawa z własnym nadtytułem, np. Połączenia i Centrum napraw: okno mówi o naprawie, nie o działaniu),
`tytulSukcesu` i `tytulBledu` (nagłówki wyniku; domyślnie „Naprawa wykonana”/„Naprawa się nie udała” dla naprawy, a „Wykonano”/„Nie udało się” dla kontekstu
z własnym nadtytułem — decyzja D-33), `poSukcesie(dane)` (wywoływane po udanym wykonaniu, np. unieważnienie danych widoku) i `nastepne(dane)` (lista kroków
`{tekst, opis, dziala}` pokazanych po sukcesie, np. wdrożenie zmiany na innym serwerze; każdy krok przechodzi tę samą drogę przygotowania i potwierdzenia).
Po przygotowaniu fokus trafia na tytuł okna (`#okno-akcji-tytul`, `tabindex=-1`), a „Wykonaj” jest osiągalny Tabem: Enter zaraz po otwarciu nie wykonuje
naprawy bez przeczytania skutków (decyzja D-34).
Typografię etykiet czyta ze zmiennych motywu `--rozmiar-etykiety` i `--odstep-etykiety`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/config-akcje.js`, `wspolne/config-dane.js`, `wspolne/config-zasoby-akcje.js`, `wspolne/config-zasoby-dane.js`,
  `wspolne/hooki-dane.js`, `wspolne/komunikacja.js`, `wspolne/konfiguracja-dane.js`, `komponenty/aktualizacje`, `komponenty/alarmy-dzialania`,
  `komponenty/asystent`, `komponenty/automatyzacje`, `komponenty/centrum-napraw`, `komponenty/config-code-cli`, `komponenty/config-edycja`,
  `komponenty/config-historia-zasobow`, `komponenty/config-podglad-zasobu`, `komponenty/config-polityka`, `komponenty/config-publikacja`,
  `komponenty/config-wersje`, `komponenty/config-zmiany`, `komponenty/danaco-too`, `komponenty/dostep`, `komponenty/dostepy`, `komponenty/dyski`,
  `komponenty/eksplorator`, `komponenty/historia-napraw`, `komponenty/hooki`, `komponenty/konta`, `komponenty/konta-modelu`, `komponenty/kontenery`,
  `komponenty/logowanie`, `komponenty/maszyny`, `komponenty/odwiedziny`, `komponenty/polaczenia`, `komponenty/procesy`, `komponenty/profil`,
  `komponenty/serwery-dodawanie`, `komponenty/sesje-claude`, `komponenty/siec`, `komponenty/strony`, `komponenty/szukaj`, `komponenty/telefon`,
  `komponenty/terminal`, `komponenty/uslugi`, `komponenty/ustawienia-asystenta`, `komponenty/uwierzytelnienia`, `komponenty/witryny`,
  `komponenty/wydania`, `komponenty/zadania`, `komponenty/zakladka-config`, `komponenty/zapora`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `liczbaDzialajacych(st)`
  - `kontekstZakonczProces(p, serwer, nadrzedny)`
  - `kontekstAkcjiUslugi(akcja, u, serwer)`
  - `kontekstZatrzymajMaszyne(strefa, x, serwer)`
  - `oknoAkcji`
  - `OKNO`
  - `KOMUNIKATY_BLEDOW`
  - `async zadanieUslugi(sciezka, cialo, limit)`
  - `bladZOdpowiedzi(odp)`
  - `otworzOknoAkcji(kontekst)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `okno-naprawy-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `okno-naprawy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `okno-naprawy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
