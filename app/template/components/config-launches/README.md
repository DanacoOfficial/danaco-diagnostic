<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-uruchomienia

## Cel
Zakładka „Uruchomienia” w Danaco Config: stan wychwytywania uruchomień Claude na obu serwerach, lista grup uruchomień z filtrami (zgodność, serwer, wyszukiwanie) i szczegóły uruchomień spoza rejestru miejsc.

Klocki: `section`, `data-table` (wychwytywanie na serwerach i grupy uruchomień) z `filter-list` (filtry w adresie `?f=`, wyszukiwanie `?q=`) i wierszem rozwijanym ocenionego uruchomienia (`?row=`).

## Kto korzysta
- Moduły importujące: `components/config-tab`.
- Publiczny interfejs (eksporty): `trescUruchomien(raport)`.
- Punkty styku: klasy z przedrostkiem `config-uruchomienia-` należą wyłącznie do tego komponentu; korzysta z komponentów `tabela`, `filtry`, `lista-stopniowa`, `plakietka`, `rozwijany-blok`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-launches.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-launches.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
