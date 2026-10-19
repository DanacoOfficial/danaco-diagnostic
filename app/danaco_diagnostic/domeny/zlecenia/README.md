# app/danaco_diagnostic/domeny/zlecenia

## Cel
Domena zleceń (warstwa 4): Centrum zleceń agentów — odczyt stanu programu zespołu agentów części A (agenci w tle trzech kont, zlecenia zespołów,
sprawy czekające na Danaco Official), kolejka zleceń zapisanych z panelu, akcje sterowania (zatrzymanie, wiadomość, wstrzymanie, wznowienie,
przejęcie) przez polecenia `background_agents.py` oraz nadzór z alarmami budżetu i braku postępu. Panel nie powiela logiki programu zespołu
i nie ma własnego stanu zlecenia.

## Kto korzysta
`serwer.py` (odczyty `/api/orders/*`: `lista`, `agenci`, `sprawy`, `szczegoly`, `slad`, `CACHE`, `SERWER`, `BladZlecen`), `usluga/kompozycja.py` (`zlecenia.CACHE`,
`nadzor.Nadzor`; pętla `zlecenia-nadzor` w `usluga/__init__.py`), `akcje_zarzadzania.py` (W04: `orders_actions.AKCJE`), domena `konta_modelu` (katalog agentów), `skladanie_interfejsu.py`
(pakiet `narzedzia`). Do fali 3 także przez aliasy w korzeniu pakietu (`danaco_diagnostic/orders.py`, `orders_actions.py`, `orders_supervision.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `zlecenia.py` | odczyt stanu z `danaco-cache` (agenci, zlecenia, sprawy, ślad przebiegu z redakcją sekretów), pamięć agentów pod blokadą, program zespołu (`program_zespolu`, `polecenie_programu_zespolu` przez `systemd-run --uid`), kolejka `data/orders/queue/` (warstwa 4) | administrator | tak |
| `akcje.py` | akcje `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents`: cel, okno skutków, wykonanie (warstwa 4) | administrator | tak |
| `nadzor.py` | `Nadzor`: co 5 s odciski plików stanu, alarmy budżetu 80 %/100 %, braku postępu i spraw; plik kontroli `data/kontrole/zlecenia.json` (warstwa 4) | administrator | tak |

## Sprzątanie
`data/orders/queue/<id>.json` to pozycje kolejki dla programu zespołu — panel ich nie usuwa (odbiorcą jest program części A; dziś nic w tym repozytorium
ich nie czyta, A05-15 f). `data/kontrole/zlecenia.json` jest nadpisywany co najmniej co 30 s (ważność pliku). Katalogi agentów w `danaco-cache` należą
do kont sesji i programu zespołu.
