# okno-naprawy

## Cel
Okno potwierdzenia naprawy: ocena ryzyka, ostrzeżenia, hasło i wykonanie naprawy.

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
