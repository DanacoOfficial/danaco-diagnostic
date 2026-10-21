# zadania

## Cel
Obszar „Zadania”: zadania zaplanowane (timery systemd), przebiegi i dzienniki.

## Kto korzysta
- Moduły importujące: `komponenty/alarm/alarm.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/asystent/asystent.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kosz/kosz.js`, `komponenty/pulpit/pulpit.js`, `komponenty/uslugi/uslugi.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `zadaniaZStanu`, `nazwaZadania`, `adresZadania`, `ocenaObszaruZadania`, `sekcjaZadanDostepna`, `liczbaZadanZBledem`, `trescZadania`, `kontekstUruchomZadanie`, `kontekstZmianyZadania`, `pobierzSzczegolyZadania`, `widokZadanie`.
- Punkty styku: klasy z przedrostkiem `zadania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zadania.js` | moduł ES komponentu | administrator | tak |
| `tasks-view.js` | widok obszaru „Zadania” (pakiet „obszary”): jedna lista zadań, uruchom/włącz/wyłącz zbiorczo | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
