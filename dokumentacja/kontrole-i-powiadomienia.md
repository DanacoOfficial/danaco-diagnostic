# Kontrole aplikacji i powiadomienia push
- **Kiedy przychodzi push.** Alarm krytyczny dowolnego serwera i brak łączności z serwerem idą e-mailem i pushem z serwera
  naprawczego (dziś danaco-server), więc dociera także przy niedziałającym danaco-nexus; gdy nie działa sam serwer naprawczy, powiadomienia
  nie wyśle nikt (ryzyko przyjęte przy przeniesieniu całej diagnostyki na danaco-server). Zwykły alarm musi trwać 3 minuty;
  alarmy stron i usług (obszar `strony`) oraz kontroli aplikacji (obszar `kontrola`) są już potwierdzone u źródła
  kilkoma kolejnymi nieudanymi próbami, więc idą od razu. Ten sam alarm przypomina się najwyżej raz na dobę.
- **Wraca do normy.** Gdy alarm stron, kontroli albo brak łączności zniknie na 3 minuty, przychodzi osobne powiadomienie
  „Wraca do normy: <serwer>” (push ze znacznikiem `norma-…` i e-mail „Wróciło do normy…”). Alarmy serwera bez łączności,
  alarmy stron zastąpione alarmem zbiorczym i kontrole monitora bez świeżego wyniku nie są wtedy uznawane za minione.
- **Kontrole aplikacji.** Monitor aplikacji zapisuje wynik do `data/kontrole/<źródło>.json` (format i zasady:
  `data/kontrole/README.md`); usługa robi z niego alarmy w obszarze `kontrola` („Kontrola aplikacji” na stronie).
- **e-kancelaria.app.** Strony i usługi sprawdzane z danaco-server z zewnątrz co 60 s (`strony.co_ile_s`
  na wszystkich serwerach), alarm po 2 kolejnych nieudanych cyklach (każdy z dwiema powtórkami po 5 s): `https://e-kancelaria.app`
  (cel z Caddy), `…/api/health`, `…/cennik`, `…/przepisy`, `…/silnik/stan` (proxy analiz; adres publiczny bez zmian) i
  `https://api.e-kancelaria.app/health` (Worker z bazą D1) — wpisy `strony.dodatkowe` w ustawieniach danaco-server.
  Zakresy adresów Cloudflare są w `strony.dopuszczone_sieci_dns` wszystkich serwerów, bo domeny e-kancelarii są za jego proxy.
  Usługi na pętli zwrotnej (proxy 3100, 3200, 3400, generator PDF 3500, engine analizy 8792), kolejkę engine, błędy biegów i
  próbny bieg `/asystent` sprawdza monitor `ekancelaria-alarm-szybki.timer` (co minutę, repozytorium e-kancelarii,
  `infrastruktura/monitoring/README.md`) i przekazuje przez `data/kontrole/e-kancelaria.json` (ważność 5 min).

## Pomiar czasu na stronie witryn
Katalog `app/pomiar/` zawiera skrypt `o.js`, który witryny firmy (www.danaco-group.pl, danaco-lex.pl, e-kancelaria.app,
danaco-nexus.pl, nexus.danaco-nexus.pl) ładują z własnej domeny pod `/_o.js`. Skrypt mierzy czas widoczności karty i
przewinięcie, nie używa ciasteczek ani zapisu w przeglądarce, nie wysyła nic przy GPC albo Do Not Track i działa tylko na
liście hostów wpisanej w pliku. Dane idą pod `/_o` w parametrach adresu, a Caddy odpowiada 204, więc trafiają do
dzienników dostępu razem z adresem IP i danymi przeglądarki. Instalator wdraża katalog razem z `app/` (prawa 0755 i 0644),
a samokontrola (`sprawdz`) pilnuje, że plik jest czytelny dla Caddy. Format parametrów: `app/pomiar/README.md`; obsługa w Caddy
(`/_o.js` i `/_o`) jest konfigurowana poza programem, w plikach Caddy wszystkich serwerów. Wysyłka danych (`sendBeacon`/`fetch` na `/_o`) wymaga w polityce
treści każdej witryny także `connect-src 'self'` (samo `script-src 'self'` nie wystarcza): bez tego przeglądarka blokuje pomiar po cichu, a `sendBeacon`
zwraca `true` niezależnie od polityki — ślad zostaje tylko w konsoli witryny.
