# Zasady prostych opisów dla właściciela

Właściciel wybiera konfigurację silnika Code CLI na stronie HTML. Dotychczasowe opisy pozycji były dla niego niezrozumiałe
(żargon, nazwy techniczne, angielskie terminy, wartości typu „1” bez wyjaśnienia). Piszesz dla każdej pozycji trzy krótkie
teksty zwykłym językiem, tak jak tłumaczy się sprawę osobie, która zna swoją firmę i serwery, ale nie jest programistą.

## Co piszesz

Plik TSV, UTF-8, separator tabulator, nagłówek dokładnie: `nazwa	co_robi	polecam	dlaczego`
Jeden wiersz na **każdą** pozycję paczki, w tej samej kolejności co w paczce (nazwy mogą się powtarzać — wtedy też powtarzasz
wiersz, w tej samej kolejności). Bez tabulatorów i nowych linii w polach.

- `co_robi` — jedno zdanie (do ok. 20 słów): co się dzieje, gdy to jest włączone lub ustawione. Opis skutku, nie mechanizmu.
- `polecam` — krótko, zaczynając od jednego z poniższych:
  - `Wyłączyć` / `Włączyć` — gdy to przełącznik (tłumacz wartości: zmienna `DISABLE_…`/`SKIP_…` z wartością 1 to „Wyłączyć …”,
    `ENABLE_…` z wartością 1 to „Włączyć …”; zawsze z czego, np. „Wyłączyć wysyłanie danych o użyciu”);
  - `Ustawić: …` — gdy liczba lub tekst; wartość słownie z jednostką („Ustawić: 1 godzina”, „Ustawić: język polski”);
  - `Zostawić jak jest` — nie ruszamy, program działa dobrze bez tego;
  - `Nie ruszać — program ustawia to sam`;
  - `Nie dotyczy naszych serwerów`;
  - `Nie ustawiać — zakazane` — gdy ustawienie zepsułoby coś ważnego;
  - `Twoja decyzja: …` — dla pozycji `do_decyzji`, z krótką propozycją.
  Jeśli dla aplikacji (e-kancelaria, pilot, lynx, console, nexus) zalecenie jest inne niż dla sesji właściciela, dopisz po
  średniku: „w aplikacjach: …”.
- `dlaczego` — jedno zdanie (do ok. 25 słów): powód w kategoriach skutku dla właściciela (koszt, bezpieczeństwo, prywatność,
  stabilność, „nie mamy takiej rzeczy”). Dla `nie_dotyczy` wystarczy np. „Nie korzystamy z Amazona.”.

## Zasady języka

- Po polsku, pełne znaki diakrytyczne, zdania proste.
- Bez żargonu: nie pisz „flaga”, „zmienna środowiskowa”, „env”, „system[]”, „hook”, „MCP”, „OAuth”, „token”, „bwrap”,
  „headless”, „stdio”, „cache”, „prompt”. Zamiast tego: „ustawienie”, „skrypt strażnika”, „połączenie z narzędziami Danaco”,
  „logowanie do subskrypcji”, „hasło dostępu”, „piaskownica serwera”, „sesja bez rozmowy”, „pamięć podręczna”, „polecenie dla
  modelu”. Nazwy własne zostają (Claude, Anthropic, Amazon, Google, VS Code, GitHub, e-kancelaria, nexus).
- Bez nazw innych zmiennych w tekście, chyba że naprawdę konieczne.
- „Model” = sztuczna inteligencja odpowiadająca w sesji. „Program” albo „silnik” = Code CLI.
- Nie przepisuj dosłownie technicznego uzasadnienia — przetłumacz jego sens.
- Treść merytoryczna musi się zgadzać z zaleceniem w paczce (pole `zalecenie`: `decyzja`, `wartosc`, `wartosc_aplikacji`,
  `uzasadnienie`) — nie zmieniasz decyzji, tylko ją objaśniasz. Jeśli zalecenie wydaje Ci się błędne, i tak piszesz zgodnie z nim,
  a wątpliwość zgłaszasz w raporcie końcowym.

## Przykłady

| nazwa | co_robi | polecam | dlaczego |
|---|---|---|---|
| `CLAUDE_CODE_IDE_SKIP_AUTO_INSTALL` | Program sam instaluje dodatek do edytora VS Code, gdy wykryje, że działa w jego oknie. | Wyłączyć samoczynną instalację dodatku | Na serwerach nie pracujemy w VS Code; to zabezpieczenie, żeby nic się samo nie instalowało. |
| `DISABLE_TELEMETRY` | Program wysyła do Anthropic dane o tym, jak jest używany. | Wyłączyć wysyłanie danych o użyciu | Prywatność: dane o pracy na serwerach nie powinny wychodzić na zewnątrz. |
| `CLAUDE_CODE_USE_BEDROCK` | Przełącza program na korzystanie z modelu przez chmurę Amazona zamiast bezpośrednio. | Nie ustawiać — zakazane | Nie mamy konta w Amazonie; sesje przestałyby się uruchamiać. |
| `CLAUDE_CODE_PROMPT_CACHE_TTL` | Określa, jak długo serwer modelu pamięta początek rozmowy, żeby kolejne odpowiedzi były tańsze. | Ustawić: 1 godzina | Przy przerwach w pracy dłuższych niż 5 minut płaciłbyś wielokrotnie za to samo. |
| `AWS_REGION` | Wskazuje region chmury Amazona. | Nie dotyczy naszych serwerów | Nie korzystamy z Amazona. |
