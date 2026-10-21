# config-alarmy

## Cel
Zakładka „Alarmy” w Danaco Config: naruszenia zasady Code CLI (miejsce działa inaczej, wywołanie spoza rejestru, binarka spoza Code CLI, błędy wersji), wynik przeszukania kodu projektów (treść zapisana w kodzie, wywołania bez `danaco-code-cli`) i wyjątki zatwierdzone przez właściciela.

Klocki (etap C2): `data-table` (treść w kodzie, wywołania, wyjątki), `section` (zwijane).

## Kto korzysta
- Moduły importujące: `komponenty/zakladka-config`.
- Publiczny interfejs (eksporty): `trescAlarmow(raport)`.
- Punkty styku: klasy z przedrostkiem `config-alarmy-` należą wyłącznie do tego komponentu; karty alarmów rysuje komponent `alarm` (alarm obszaru `config` prowadzi do tej zakładki).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-alarmy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-alarmy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
