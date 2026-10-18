# config-raport

## Cel
Zakładka „Raport” w Danaco Config: wszystkie miejsca wszystkich serwerów (projekt, funkcja, serwer, konto, program i wersja, model, wysiłek, konta Claude, wypełnienie treści, ostatnie użycie, liczba uruchomień, zgodność), rotacja kont Claude i wersje Code CLI na serwerach.

## Kto korzysta
- Moduły importujące: `komponenty/zakladka-config`.
- Publiczny interfejs (eksporty): `trescRaportu(raport)`.
- Punkty styku: komponent nie ma własnych klas (korzysta z `tabela`, `filtry`, `lista-stopniowa`, `plakietka`, `blok`); kolumna „Model” ma modyfikator `tabela-wasko` (nazwa modelu w jednym wierszu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-raport.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
