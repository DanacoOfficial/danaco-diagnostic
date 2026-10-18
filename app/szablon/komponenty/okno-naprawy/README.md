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

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/asystent/asystent.js`, `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/konta/konta.js`, `komponenty/kontenery/kontenery.js`, `komponenty/logowanie/logowanie.js`, `komponenty/maszyny/maszyny.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/procesy/procesy.js`, `komponenty/profil/profil.js`, `komponenty/serwery-dodawanie/serwery-dodawanie.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/strony/strony.js`, `komponenty/telefon/telefon.js`, `komponenty/terminal/terminal.js`, `komponenty/uslugi/uslugi.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`, `komponenty/zapora/zapora.js`, `wspolne/komunikacja.js`.
- Publiczny interfejs (eksporty): `liczbaDzialajacych`, `kontekstZakonczProces`, `kontekstAkcjiUslugi`, `kontekstZatrzymajMaszyne`, `oknoAkcji`, `OKNO`, `KOMUNIKATY_BLEDOW`, `zadanieUslugi`, `bladZOdpowiedzi`, `otworzOknoAkcji`.
- Punkty styku: klasy z przedrostkiem `okno-naprawy-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `okno-naprawy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `okno-naprawy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
