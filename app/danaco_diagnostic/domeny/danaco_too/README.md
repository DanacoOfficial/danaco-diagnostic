# app/danaco_diagnostic/domeny/danaco_too

## Cel
Domena Danaco Too (warstwa 4): zakładka Danaco Too w panelu — stan rdzenia i jego usług systemd, wydania klientów, kolejka kont modelu,
urządzenia sparowane z panelem, dziennik rdzenia i akcje przez API rdzenia (parowanie urządzenia, wymiana klucza, odwołanie, wiadomość).
Trasy HTTP `/api/danaco-too/*` leżą w `http/trasy/danaco_too.py` (warstwa 6); odmowy tej domeny to `BladToo(BladAkcji)`.

## Kto korzysta
`http/trasy/danaco_too.py` (trasy `/api/danaco-too/*`), komponent `szablon/komponenty/danaco-too/` przez te trasy. Do fali 3 także przez alias w korzeniu pakietu
(`danaco_diagnostic/danaco_too.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `danaco_too.py` | klient API rdzenia (podpisy Ed25519 urządzenia, limity czasu), odczyty stanu, urządzeń i dziennika, akcje, wyjątek `BladToo` (warstwa 4) | administrator | tak |

## Sprzątanie
Jedyny plik domeny to klucz sparowanego urządzenia `data/danaco-too/urzadzenie.json` (zapis atomowy); usuwa go odwołanie urządzenia. Nic nie przyrasta.
