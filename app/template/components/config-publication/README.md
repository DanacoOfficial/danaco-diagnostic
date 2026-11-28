<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-publikacja

## Cel
Stan wysyłania zmian konfiguracji na drugi serwer w zakładce Danaco Config: czy publikacja jest włączona w ustawieniach usługi, czy skonfigurowano poświadczenia
do wysyłania, ile zatwierdzeń klon ma przed i za repozytorium zdalnym oraz czy czekają niewysłane zatwierdzenia spoza panelu. Powody blokady są zapisane zwykłym językiem, bez poleceń
do terminala. Na serwerze zapisu jest przycisk wysłania zmian (okno potwierdzenia z jednym przyciskiem).

Klocki: `section` na serwer + `fact-list`, wysłanie przez `confirm`, stan odczytu przez `resource-state`.

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescPublikacji()`.
- Dane: `GET /api/danaco-config/publikacja` (stan obu serwerów), akcja `opublikuj-konfiguracje` (`kontekstPublikacji`).
- Punkty styku: klasy z przedrostkiem `config-publikacja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-publication.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-publication.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
