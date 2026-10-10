# komunikat

## Cel
Komunikat w bloku (uwaga, informacja, błąd) i pusty stan listy.

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/alarmy/alarmy.js`, `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kontenery/kontenery.js`, `komponenty/kopie/kopie.js`, `komponenty/kosz/kosz.js`, `komponenty/maszyny/maszyny.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pamiec/pamiec.js`, `komponenty/poczta/poczta.js`, `komponenty/procesor/procesor.js`, `komponenty/procesy/procesy.js`, `komponenty/profil/profil.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/pulpit/pulpit.js`, `komponenty/samouczek/samouczek.js`, `komponenty/serwery-dodawanie/serwery-dodawanie.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/siec/siec.js`, `komponenty/strona-obszaru/strona-obszaru.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/strony/strony.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/telefon/telefon.js`, `komponenty/terminal/terminal.js`, `komponenty/uprawnienia/uprawnienia.js`, `komponenty/uslugi/uslugi.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`, `komponenty/witryny/witryny.js`, `komponenty/wlasciwosci/wlasciwosci.js`, `komponenty/wykres/wykres.js`, `komponenty/zadania/zadania.js`, `komponenty/zapora/zapora.js`, `wspolne/serwery.js`, `wspolne/zarzadzanie.js`.
- Publiczny interfejs (eksporty): `komunikat`, `pustyKomunikat`, `niedostepna`.
- Punkty styku: klasy z przedrostkiem `komunikat-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `komunikat.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `komunikat.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
