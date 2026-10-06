# Projekt nowego interfejsu danaco-diagnostic

| Pole | Wartość |
|---|---|
| Program | `danaco-diagnostic` (`/danaco/projekty/danaco-serwer-config/danaco-diagnostic`, gałąź `main` = `5a35fca`) |
| Dotyczy | `app/szablon/index.html`, `app/danaco_diagnostic/strona.py`, teksty w modułach Pythona, nowe pola stanu |
| Wzór wyglądu | strona firmowa www.danaco-group.pl (kopia: `/danaco/cache/konta/admin/tmp/witryna-danaco-group`) |
| Autor | projektant interfejsu (podagent sesji `d5969700`) |
| Data | 04.10.2026 |
| Zrzuty wzoru | `dokumentacja/interfejs/zrzuty/wzor-1366*.png`, `wzor-400.png` |
| Zasoby przygotowane | `dokumentacja/interfejs/zasoby/` (logo w dwóch motywach, znak do ikony karty) |

Specyfikacja jest wiążąca dla wykonawcy. Gdzie podaje wartość, wykonawca jej używa; gdzie daje wybór, wskazuje rozstrzygnięcie. Brzmienie
dłuższych zdań (opisy, dymki, komunikaty z Pythona) ustala równolegle redaktor w `teksty-strony.md`; terminy, nazwy obszarów, etykiety
nawigacji, kolumn i stanów ustala słownik z rozdziału 8.2 tej specyfikacji.

---

## 1. Rejestr decyzji

| Nr | Decyzja | Uzasadnienie |
|---|---|---|
| D1 | Strona staje się aplikacją z podstronami w części `#` adresu (pulpit → serwer → obszar → szczegół), z okruszkami i działającym „wstecz” przeglądarki. | Uwaga 5 właściciela; jeden plik, działa z `file://` i na żywo. |
| D2 | Statystyki obszaru stoją na górze jego strony; długie listy mają stopniowe „Pokaż więcej” (10 na start, +20). | Uwaga 2. |
| D3 | Tabele bez przycinania: kolumny mają priorytety i chowają się według szerokości kontenera (container queries), kolumna akcji zawsze widoczna, długi tekst przenosi się do strony szczegółów; poniżej 560 px szerokości tabeli wiersze stają się kartami. | Uwaga 1 (ucięta kolumna „Akcja”, „Dlaczego tu” na 6 wierszy). |
| D4 | Wygląd z danaco-group.pl: biały papier, kremowe pasmo nagłówka strony, włoskowate linie `#E7E2D6`, granatowe przyciski bez zaokrągleń, złoty kicker wersalikami, szewron » z logo na kafelkach, granatowa stopka. | Uwaga 4. |
| D5 | Kroje: Plus Jakarta Sans (nagłówki i duże liczby), Manrope (treść, tabele, liczby — ma cyfry tabelaryczne), DM Sans (etykiety wersalikami, nawigacja, nagłówki kolumn). Wszystkie na SIL OFL 1.1, osadzone jako `data:` w wariantach `latin` + `latin-ext`. | Rozdz. 9: licencje potwierdzone plikami OFL. |
| D6 | **General Sans odrzucony** (krój display witryny). Zastępuje go Plus Jakarta Sans 300. | Licencja ITF FFL 2.0 §03 pozwala osadzać krój w dokumencie tylko wtedy, gdy nie da się go wyodrębnić — `data:` w pliku otwieranym z dysku K: da się wyodrębnić; §02 zakazuje zmian w plikach, a kopie witryny `general-sans-400/700` mają zmienioną tabelę nazw („false”), więc nie są wersją oficjalną. |
| D7 | **Brinnan Black odrzucony.** Logo osadzane jako PNG. | Typogama EULA 2.0 pozwala osadzać krój tylko w formacie niepozwalającym edytować tekstu; krój webowy w HTML tego nie spełnia. |
| D8 | Fraunces (kursywa edytorska witryny) nie jest używany. | Strona diagnostyczna nie ma tekstów edytorskich; oszczędność 130–150 KB. |
| D9 | Kroje i obrazy leżą w repozytorium jako osobne pliki (`app/szablon/zasoby/`), a `strona.py` wstawia je do wyniku jako `data:` przez znaczniki `zasob:<plik>`. Wynik nadal jest jednym plikiem. | Szablon zostaje czytelny (bez 200 KB base64), licencje leżą obok plików, CSP liczy skrót stylu już po wstawieniu. |
| D10 | Żółty `#FDD000` jest tylko akcentem marki (logo, kreska aktywnej zakładki, szewron w najechaniu, fokus w motywie ciemnym). Nigdy nie oznacza stanu. Stan „uwaga” ma bursztyn z palety witryny (`--state-warning*`), zawsze z ikoną trójkąta i słowem. | Reguła proporcji witryny (żółty 7%); kolor nie może mylić się z ostrzeżeniem. |
| D11 | Słowo „awaria” znika z interfejsu. Stan systemd `failed` to „Błąd”, ocena serwera „Wymaga reakcji”. Wartości kontraktu (`"awaria"`) zostają bez zmian. | Uwaga 3. |
| D12 | Nowe pola stanu tylko tam, gdzie dane już są w pamięci usługi (koszt ~0): pełne polecenie procesu, katalog roboczy, rodzic, wątki, rola procesu, rodzaj blokady, szczegóły zakończenia usługi, porty i polityka restartu kontenera, procesy grupy, identyfikator i rada alarmu. Kontrakt zostaje w wersji 1 (uzupełnienie). | Uwaga 5 (strony szczegółów); rozdz. 10. |
| D13 | Pomoc jest podstroną (`#/pomoc`), a nie oknem; klawisz `?` przenosi do niej. | Uwaga 5; okno pomocy przesłaniało stronę. |
| D14 | Nazwy prymitywów kolorów zostają takie jak w witrynie (`--brand-yellow`, `--neutral-200`…), nazwy semantyczne są polskie i zgodne z obecnym szablonem (`--tlo`, `--tekst`, `--powierzchnia`…). | Śledzenie wzorca i zgodność z konwencją projektu. |
| D15 | Złoty tekst ma wartość `#7A6100` zamiast `#8A6E00` z witryny. | `#8A6E00` na kremowym tle `#F6F3EC` ma kontrast 4,40:1 (poniżej AA); `#7A6100` ma 5,36:1. |

---

## 2. Analiza wzorca: danaco-group.pl

Źródła: `assets/css/styles.css` (wygenerowany z `_source/`), wartości obliczone przez Playwright na żywej stronie (1366 i 400 px),
zrzuty `zrzuty/wzor-*.png`.

### 2.1. Paleta (z `styles.css`, wartości dosłowne)

**Prymitywy marki i rampy**

| Zmienna | Wartość | Rola na witrynie |
|---|---|---|
| `--brand-yellow` | `#FDD000` | żółty element strzałki logo; wypełnienia i podkreślenia |
| `--brand-blue-solid` | `#0084B2` | niebieski bez gradientu |
| `--brand-cyan` | `#1AB4EA` | górny stop gradientu logo |
| `--brand-navy` | `#22325C` | dolny stop gradientu; kolor tytułów kart (`.p2__title`, `.cpath__title`) |
| `--brand-mono-grey` | `#DADADA` | strzałka w wersji mono |
| `--brand-ink` | `#1A1A1A` | podpis „HOLDING” |
| `--blue-50 … --blue-950` | `#ECF8FE`, `#CFEEFB`, `#A6DFF6`, `#66C8EE`, `#1AB4EA`, `#0E9BD0`, `#0084B2`, `#0A6486`, `#14406A`, `#22325C`, `#131D33` | `--blue-950` = tło przycisku głównego i stopki |
| `--yellow-200 … --yellow-700` | `#FFF1A8`, `#FEE45C`, `#FDD000`, `#E6BC00`, `#B89400`, `#8A6E00` | `--yellow-700` = złoty tekst |
| `--neutral-0 … --neutral-900` | `#FFFFFF`, `#F5F8FB`, `#ECEFF3`, `#DDE3EA`, `#C3CCD6`, `#9AA6B3`, `#6B7785`, `#4A5562`, `#333D49`, `#1F2733`, `#131A24` | chłodne szarości oparte na granacie |

**Semantyka (tryb jasny)**

| Zmienna | Wartość |
|---|---|
| `--bg-default` / `--bg-subtle` / `--bg-surface` / `--bg-sunken` | `#F5F8FB` / `#ECEFF3` / `#FFFFFF` / `#E6ECF2` |
| `--bg-inverse` / `--bg-inverse-2` / `--bg-overlay` | `#131D33` / `#22325C` / `rgba(19,29,51,.58)` |
| `--text-strong` / `--text-body` / `--text-muted` / `--text-subtle` / `--text-link` | `#131A24` / `#333D49` / `#5A6573` / `#7C8794` / `#0A6486` |
| `--text-on-dark` / `--text-on-dark-muted` | `#F5F8FB` / `rgba(245,248,251,.72)` |
| `--color-primary` / `--color-primary-button` / `--color-accent` / `--color-accent-strong` | `#0084B2` / `#0A6486` / `#FDD000` / `#8A6E00` |
| `--border-default` / `--border-strong` / `--border-glass` / `--rule` / `--rule-accent` | `#DDE3EA` / `#C3CCD6` / `rgba(19,29,51,.12)` / `rgba(19,29,51,.10)` / `rgba(253,208,0,.45)` |
| `--focus-ring` | `#0E9BD0` (w praktyce `:focus-visible` ma obrys `2px solid var(--gold)`, odsunięcie 3 px) |
| `--state-success` / `-bg` | `#1E8E5A` / `#E4F4EC` |
| `--state-warning` / `-text` / `-bg` | `#B89400` / `#8A6E00` / `#FFF6D6` |
| `--state-danger` / `-bg` | `#D1453B` / `#FBE7E5` |
| `--state-info` / `-bg` | `#0084B2` / `#E4F3FA` |

**Kolory regionów (`typography.css`) — faktycznie widoczne na stronie**

| Zmienna | Wartość | Gdzie |
|---|---|---|
| `--ink` | `#18233B` | nagłówki, przyciski obrysowe |
| `--ink-soft` | `#3B4658` | tekst główny (body `rgb(59,70,88)`) |
| `--ink-muted` | `#6A7486` | podpisy, sekcje `secno` |
| `--gold` / `--gold-line` | `#8A6E00` / `#C9A227` | kicker / kreska aktywnej zakładki, obrys węzła „apex” |
| `--cream` / `--cream-2` | `#F6F3EC` / `#F1ECE1` | pasmo hero i nagłówka podstrony, pigułki marek, najechanie wiersza tabeli |
| `--paper` | `#FFFFFF` | tło strony i sekcji |
| `--line` / `--line-cool` | `#E7E2D6` / `#E4E9EF` | wszystkie włoskowate linie i obrysy kart |

**Tryb ciemny witryny (`tokens.css`)**: `--bg-default #0E1626`, `--bg-subtle #15203A`, `--bg-surface #18243F`, `--bg-sunken #0B1322`,
`--text-strong #F5F8FB`, `--text-body #C7D2DF`, `--text-muted #93A1B3`, `--text-subtle #6B7A8E`, `--text-link #66C8EE`,
`--color-primary #1AB4EA`, `--border-default rgba(245,248,251,.12)`, `--border-strong rgba(245,248,251,.22)`. Na ciemnym tle witryna
używa kickera w `--brand-yellow` (`.kicker--light`) i przycisków `.btn--on-dark` / `.btn--solid-light`.

**Gradienty**: `--grad-brand 135deg #22325C → #0084B2 55% → #1AB4EA`, `--grad-hero 160deg #131D33 → #22325C 48% → #0A4E6E`,
pasmo nagłówka podstrony `linear-gradient(180deg, var(--cream) 0%, var(--paper) 88%)`.

### 2.2. Kroje i ich role na witrynie (obliczone style)

| Rola | Krój | Przykład z witryny |
|---|---|---|
| Display (h1 hero, h2 sekcji, duże liczby) | General Sans 300 | h1 90 px / 93,8 px, `letter-spacing -0.025em`; h2 51,2 px; liczby `.stat .num` 62,8 px w kolorze `--gold` |
| Tytuły kart i bloków | General Sans 500 (`.p2__title`, `.cpath__title`), kolor `--brand-navy` | 32,8 px i 30 px, `letter-spacing -0.015em` |
| Nagłówki h3–h5, nagłówki stopki | Plus Jakarta Sans 400–600 | stopka h5 13,4 px, `letter-spacing .18em`, wersaliki |
| Treść, lead, przyciski, pola | Manrope 400–600 | body 18,56 px / 1,72; lead 21,9 px; przycisk 13,44 px, 600, wersaliki, `letter-spacing .06em` |
| UI: nawigacja, kicker, nagłówki tabel, podpisy, okruszki | DM Sans 600 | nawigacja 15,2 px, `letter-spacing .1em`, wersaliki; kicker 16 px (`.78rem` w tokenach), `letter-spacing .22em` |
| Akcent edytorski | Fraunces kursywa | „kierunek wzrostu.” w kolorze `--gold` |

Skala z tokenów: `--fs-micro 11px`, `--fs-caption 12px`, `--fs-small 14px`, `--fs-body 16px`, `--fs-lead 18px`, `--fs-h4 20px`,
`--fs-h3 24px`, `--fs-h2 32px`, `--fs-h1 40px`, `--fs-display 52px`, `--fs-hero 68px`. Grubości `300/400/500/600/700/800`.
Interlinia `--lh-tight 1.15`, `--lh-snug 1.3`, `--lh-normal 1.55`, `--lh-relaxed 1.7`. Śledzenie `--ls-tight -0.02em` … `--ls-widest 0.14em`.

### 2.3. Odstępy, zaokrąglenia, cienie, ruch

- Odstępy (baza 4 px): `--space-3xs 4`, `--space-2xs 8`, `--space-xs 12`, `--space-sm 16`, `--space-md 24`, `--space-lg 32`,
  `--space-xl 48`, `--space-2xl 64`, `--space-3xl 80`, `--space-4xl 128` (px).
- Układ: `--page-max 1560px`, `--page-margin clamp(20px, 4vw, 72px)`, `--content-max 720px`, `--sidebar-width 264px`, `--nav-height 72px`.
- Zaokrąglenia: `--radius-xs 3`, `--radius-sm 6`, `--radius-md 10`, `--radius-lg 16`, `--radius-xl 22`, `--radius-pill 999`. Faktycznie:
  **przyciski i karty obszarów 0 px** (ostre prostokąty — znak rozpoznawczy), pola formularza 6 px, karta „Grupa w skrócie” 16 px,
  węzły diagramu 14 px, pigułki marek 999 px.
- Cienie (granatowe): `--shadow-sm 0 1px 2px rgba(19,29,51,.06)`, `--shadow-md 0 4px 12px rgba(19,29,51,.08)`,
  `--shadow-lg 0 10px 28px rgba(19,29,51,.12)`, `--shadow-xl 0 22px 48px rgba(19,29,51,.16)`; karta po najechaniu
  `0 14px 36px rgba(19,29,51,.06)` + `translateY(-2px)`; karta skrótu `0 1px 2px rgba(11,19,34,.04), 0 18px 44px -30px rgba(11,19,34,.24)`;
  nagłówek po przewinięciu `0 2px 24px rgba(19,29,51,.08)`.
- Ruch: `--ease-standard cubic-bezier(.2,.7,.2,1)`, `--ease-out cubic-bezier(.1,.6,.3,1)`, `--ease-spring cubic-bezier(.34,1.4,.5,1)`,
  `--dur-fast 140ms`, `--dur-normal 240ms`, `--dur-slow 360ms`, `--dur-slower 560ms`. Treść wjeżdża przy przewijaniu
  (`opacity 0 → 1`, `translateY(26px) → 0`, 0,8 s).

### 2.4. Elementy

- **Nagłówek strony**: przyklejony, `rgba(255,255,255,.94)` z `backdrop-filter: saturate(180%) blur(14px)`, dolna linia 1 px `--line`,
  wysokość 104 px (78 px na telefonie). Logo poziome (PNG) wys. 40–56 px po lewej; linki DM Sans 600, 15,2 px, wersaliki,
  `letter-spacing .1em`, kolor `--ink-soft`, aktywny/najechany: `--ink` i kreska 2 px `--gold-line` przy dolnej krawędzi; po prawej
  pionowa kreska, przełącznik języka i **okrągłe przyciski ikon 44 × 44 px** z obrysem 1 px `#C3CCD6`. Poniżej 1024 px menu chowa się
  pod przyciskiem z trzema kreskami.
- **Nagłówek podstrony (`.page-head`)**: pasmo krem → biel, kicker złoty, h1 General Sans 300 (`clamp(3rem, 6vw, 5.4rem)`), lead Manrope,
  po prawej **karta „Grupa w skrócie”**: obrys 1 px `--line`, promień 16 px, tło `rgba(255,255,255,.55)`, tytuł DM Sans 600 `.72rem`,
  `letter-spacing .16em`, złoty; wiersze: etykieta `.78rem` szara nad wartością `1.04rem` 600 granat, rozdzielone linią `--line`.
- **Kicker**: DM Sans 600, wersaliki, `letter-spacing .22em`, `--gold`, za nim kreska 40 × 1 px (`.secno::after`, kolor `--line`).
- **Przyciski**: `.btn` min. 52–54 px, `padding 0 28–30px`, promień 0, Manrope 600 13,4 px wersalikami `letter-spacing .06em`;
  `.btn--primary` tło `--blue-950`, najechanie `--blue-900`; `.btn--outline` obrys 1 px `--blue-950`, najechanie wypełnia;
  strzałka 16 px przesuwa się o 5 px (`--ease-spring`). `.tlink` — link tekstowy wersalikami ze strzałką, najechanie złote.
- **Karty**: `.area` — obrys 1 px `--line`, promień 0, padding 32 px, szewron » (`M6 6l6 6-6 6M13 6l6 6-6 6`, 36 px, `--blue-700`,
  najechanie: żółty `--brand-yellow` i przesunięcie 6 px), nad tytułem etykieta `.tag` (12,5 px, 600, wersaliki, `letter-spacing .14em`, złota).
  `.card` z najechaniem `translateY(-4px)`. Blok liczb `.statblock`: linie górna i dolna `--line`, liczby General Sans 300 złote,
  podpisy DM Sans 12,8 px wersalikami `letter-spacing .14em` `--ink-muted`.
- **Plakietki**: na witrynie to tekst `.tag` bez tła albo pigułka `.chip` (tło `--cream`, obrys `--line`, promień 999 px, 13,6 px, padding 8 × 16).
- **Tabela `table.dg`**: górna linia 1 px `--ink`, nagłówki DM Sans 600 11,5 px wersalikami `letter-spacing .1em` złote, komórki Manrope 14 px
  `--ink-soft`, padding 16 × 24, linie dolne `--line`, najechanie wiersza `--cream`; `min-width 560px` w `overflow-x: auto` (tego nie przenosimy).
- **Stopka**: tło `--blue-950`, tekst `rgba(245,248,251,.78)`, nagłówki Plus Jakarta 600 13,4 px białe wersalikami, linki DM Sans 16 px,
  dolna linia praw `rgba(245,248,251,.62)`, logo białe 44 px.
- **Motywy graficzne**: znak (`primary-mark.png`) jako duży znak wodny w hero, odbarwiony (`grayscale(1) brightness(1.5) contrast(.55)`,
  `opacity .45`), w najechaniu odzyskuje barwy; szewron `motif/deco.png`; szewron » na kartach.
- **Żółty akcent**: tylko kreski (aktywna zakładka), szewron w najechaniu, logo, przycisk `.btn--gold`; żadnych żółtych teł w treści.

### 2.5. Usterki wzoru, których nie przenosimy

- Przy 400 px strona przewija się poziomo (szerokość dokumentu 467 px), a logo w nagłówku jest zgniecione (zrzut `wzor-400.png`).
- Złoty kicker na kremowym paśmie ma kontrast 4,40:1 (D15).
- Tabela `table.dg` ma `min-width: 560px` i poziome przewijanie — u nas zastępują ją priorytety kolumn (rozdz. 6.6).

---

## 3. Diagnoza obecnej strony

| Objaw (zrzuty właściciela) | Przyczyna w kodzie | Rozwiązanie |
|---|---|---|
| Kolumna „Akcja” ucięta przy prawej krawędzi (zrzuty 2, 3) | `.tabela-opakowanie { overflow-x: auto }` + 9 kolumn procesów przy 1366 px; nic nie chowa kolumn | priorytety kolumn, akcja P1 (6.6) |
| „Dlaczego tu” łamie się na 6 wierszy | `.skutek { max-width: 24rem }` w wąskiej kolumnie, pełne zdanie `skutek` w tabeli | w tabeli krótka etykieta roli (pole `rola`), zdanie na stronie procesu |
| Długie opisy kończą się „…” bez dostępu do całości | `skroc()` i `skrotSkutku()` (72 znaki), `.polecenie { text-overflow: ellipsis }`, `polecenie` przycięte do 200 znaków już w Pythonie | jedna linia z „…” tylko tam, gdzie wiersz prowadzi do szczegółów; pełne polecenie (do 1000 znaków) na stronie procesu |
| Bardzo długie tabele, statystyki na dole | 13 sekcji `<details>` jedna pod drugą; `tabelaZLimitem` ma jeden krok („Pokaż wszystkie”) | podstrony obszarów, statystyki na górze, „Pokaż więcej” w krokach |
| Niezrozumiałe słowa („awaria”, „uzgodnienie”, „wykrzacza”, „Dlaczego tu”, „strażnik systemd”) | teksty w `OPISY`, `STANY_USLUG`, `alarmy.py`, `uslugi.py`, `procesy.py` | słownik i zasady z rozdz. 8 |
| Wygląd „pierwszy lepszy” (zielono-szara paleta, Segoe UI) | `:root` w `<style>` | tokeny i kroje z rozdz. 5 i 9 |
| Strona płaska | jeden widok `#panel` z sekcjami | trasy i widoki z rozdz. 4 |

Zostaje (sprawdzone i dobre): budowanie DOM wyłącznie przez `h()`/`s()` (bez `innerHTML`), uzgadnianie drzewa przy odświeżaniu
(`uzgodnijZawartosc`), dymki z klawiatury, nawigacja strzałkami po siatkach, okno naprawy z tokenem i odliczaniem, obsługa połączenia
(`polacz`, `pobierzStan`, `cykl`), motyw w `localStorage`, formatowanie liczb i czasu (`bajty`, `wiek`, `dataGodzina`, `mnoga`).

---

## 4. Architektura informacji

### 4.1. Mapa tras

Adresy w części `#`, segmenty kodowane `encodeURIComponent`. Pusty adres = `#/`.

| Trasa | Widok | Tytuł dokumentu |
|---|---|---|
| `#/` | Pulpit (oba serwery) | `Stan serwerów Danaco` |
| `#/serwer/<serwer>` | Strona serwera | `<serwer> · Stan serwerów Danaco` |
| `#/serwer/<serwer>/<obszar>` | Strona obszaru (lista obszarów: 4.3) | `<Obszar> · <serwer> · Stan serwerów Danaco` |
| `#/serwer/<serwer>/pamiec/<podwidok>` | Pamięć: `grupy` (domyślnie), `procesy`, `swap` | jw. |
| `#/serwer/<serwer>/pamiec/grupy/<rodzaj>:<nazwa>` | Szczegóły grupy pamięci | `<nazwa> · Pamięć · …` |
| `#/serwer/<serwer>/procesy/<pid>-<start>` | Szczegóły procesu | `<nazwa> (PID <pid>) · …` |
| `#/serwer/<serwer>/uslugi/<jednostka>` | Szczegóły usługi | `<jednostka> · …` |
| `#/serwer/<serwer>/kontenery/<nazwa>` | Szczegóły kontenera | `<nazwa> · …` |
| `#/serwer/<serwer>/maszyny/<strefa>-<gniazdo>` | Szczegóły maszyny | `Maszyna <strefa>, gniazdo <n> · …` |
| `#/serwer/<serwer>/sesje/<pid>-<start>` | Szczegóły sesji Claude | `<nazwa sesji> · …` |
| `#/serwer/<serwer>/alarmy/<id>` | Szczegóły alarmu | `Alarm: <skrót tekstu> · …` |
| `#/pomoc` oraz `#/pomoc/<rozdzial>` | Pomoc: `czytanie`, `kolory`, `naprawy`, `slowniczek`, `klawiatura` | `Pomoc · Stan serwerów Danaco` |
| każda inna | „Nie ma takiej strony” | `Nie ma takiej strony · …` |

Przy co najmniej jednym alarmie krytycznym albo niedostępnym serwerze tytuł dostaje przedrostek `(N) ` jak dziś (`aktualizujTytul`).

### 4.2. Nawigacja i historia

- Każdy przejściowy element jest prawdziwym `<a href="#/…">` (kafelki, nazwy w tabelach, okruszki, linki „Wszystkie …”). Kliknięcie
  środkowym przyciskiem otwiera kartę — tak ma być.
- **Okruszki** na każdej stronie poza pulpitem: `Pulpit / danaco-nexus / Usługi / danaco-poczta.service`; ostatni element bez linku,
  z `aria-current="page"`. `<nav aria-label="Ścieżka">`.
- **Wstecz**: przeglądarka. Dodatkowo na stronach szczegółów link „Wróć” (strzałka w lewo) — `history.back()`, gdy poprzedni wpis jest
  tej strony (`history.state.nr > 0`), w przeciwnym razie przejście do rodzica trasy.
- **Zapamiętywanie miejsca** (działa na `file://`): adresu nie zmienia się przez `pushState`/`replaceState` z argumentem URL (w Chromium
  bywa to zablokowane dla `file://`). Zasada:
  1. `history.scrollRestoration = "manual"`.
  2. Przed każdym przejściem (kliknięcie linku `a[href^="#/"]` przechwycone na `document` w fazie przechwytywania, albo funkcja
     `nawiguj(adres)`) wywołaj `history.replaceState({ ...history.state, nr, przewiniecie: scrollY, listy }, "")` — bez URL.
  3. Przejście: domyślne działanie linku albo `location.hash = adres`. Przekierowanie bez nowego wpisu: `location.replace("#/…")`.
  4. Na `hashchange`: jeżeli `history.state?.przewiniecie` istnieje (powrót/naprzód), przywróć przewinięcie i stan list; w przeciwnym razie
     `scrollTo(0, 0)` i ustaw `history.replaceState({ nr: poprzedni + 1 }, "")`.
- Po przejściu fokus trafia na `h1` widoku (`tabindex="-1"`, bez obrysu przy fokusie programowym), a region `#ogloszenie`
  (`aria-live="polite"`) ogłasza „Otwarto: Usługi, serwer danaco-nexus”.
- **Odświeżanie co 5 s** przerysowuje tylko bieżący widok przez `uzgodnijZawartosc`; nie przewija, nie zabiera fokusu, nie zwija list.

### 4.3. Obszary serwera (kolejność wiążąca)

| `obszar` | Nazwa w nawigacji i h1 | Zawiera (dziś sekcja) |
|---|---|---|
| `alarmy` | Alarmy | Alarmy |
| `procesor` | Procesor | część „Procesor i pamięć”: zajętość, obciążenie, oczekiwanie, najbardziej zajęte procesy |
| `pamiec` | Pamięć | część „Procesor i pamięć” (RAM, swap) + „Kto trzyma pamięć” |
| `dyski` | Dyski | Dyski |
| `uslugi` | Usługi | Usługi |
| `kontenery` | Kontenery | Kontenery Docker |
| `procesy` | Procesy | Procesy problemowe |
| `maszyny` | Maszyny wirtualne | Maszyny wirtualne |
| `siec` | Sieć | Sieć prywatna |
| `sesje` | Sesje Claude | Sesje Claude |
| `kosz` | Kosz | Kosz |
| `trend` | Ostatnia godzina | Ostatnia godzina |
| `naprawy` | Naprawy | Naprawy serwera + historia napraw |

### 4.4. Szablon każdej strony

```
[nagłówek aplikacji — przyklejony]
[baner połączenia — tylko gdy jest powód]
[pasmo nagłówka strony: okruszki · kicker · h1 · lead · (karta „W skrócie” po prawej)]
[statystyki — rząd liczb z podpisami]           ← zawsze na górze
[treść: filtry → lista ze stopniowym „Pokaż więcej” → bloki dodatkowe]
[stopka]
```

Na stronach obszarów przy szerokości ≥ 1200 px po lewej stoi przyklejony panel „Obszary serwera” (6.4).

---

## 5. Tokeny i typografia

### 5.1. Blok tokenów do wklejenia na początek `<style>`

```css
:root {
  color-scheme: light;
  /* prymitywy z danaco-group.pl (nazwy bez zmian) */
  --brand-yellow: #FDD000; --brand-blue-solid: #0084B2; --brand-cyan: #1AB4EA; --brand-navy: #22325C;
  --blue-50: #ECF8FE; --blue-200: #A6DFF6; --blue-700: #0A6486; --blue-800: #14406A; --blue-900: #22325C; --blue-950: #131D33;
  --yellow-300: #FEE45C; --yellow-500: #E6BC00; --yellow-700: #8A6E00;
  --neutral-50: #F5F8FB; --neutral-100: #ECEFF3; --neutral-200: #DDE3EA; --neutral-300: #C3CCD6; --neutral-400: #9AA6B3;
  --neutral-500: #6B7785; --neutral-600: #4A5562;
  --ink: #18233B; --ink-soft: #3B4658; --ink-muted: #6A7486; --gold-line: #C9A227; --cream: #F6F3EC; --cream-2: #F1ECE1;
  --paper: #FFFFFF; --line: #E7E2D6; --line-cool: #E4E9EF; --rule-accent: rgba(253, 208, 0, 0.45);

  /* semantyka strony diagnostyki */
  --tlo: var(--paper);
  --tlo-pasma: linear-gradient(180deg, var(--cream) 0%, var(--paper) 88%);
  --powierzchnia: var(--paper);
  --powierzchnia-2: var(--cream);          /* najechanie wiersza, tło faktów w oknie */
  --powierzchnia-3: var(--cream-2);        /* wciśnięte, wybrane */
  --powierzchnia-chlodna: var(--neutral-50); /* szkielety ładowania, przyciski wyłączone */
  --linia: var(--line);
  --linia-chlodna: var(--line-cool);
  --linia-mocna: var(--neutral-300);       /* obrysy pól i małych przycisków */
  --linia-tusz: var(--ink);                /* górna linia tabeli */
  --tekst-silny: var(--ink);
  --tekst: var(--ink-soft);
  --tekst-2: #5A6573;                      /* --text-muted, 5,9:1 */
  --tekst-3: var(--ink-muted);             /* tylko ≥ 14 px */
  --naglowek: var(--brand-navy);
  --zloto: #7A6100;                        /* kicker, nagłówki kolumn (D15) */
  --zloto-linia: var(--gold-line);
  --granat: var(--blue-950);
  --granat-2: var(--blue-900);
  --niebieski: var(--brand-blue-solid);    /* wypełnienia mierników, linie wykresów */
  --niebieski-tekst: var(--blue-700);      /* linki w treści */
  --przycisk-tlo: var(--blue-950); --przycisk-tekst: #FFFFFF; --przycisk-tlo-najechany: var(--blue-900);
  --fokus: var(--yellow-700);
  --tor: var(--neutral-100);
  --zaslona: rgba(19, 29, 51, 0.58);
  --dymek-tlo: var(--blue-950); --dymek-tekst: var(--neutral-50);
  --naglowek-aplikacji-tlo: rgba(255, 255, 255, 0.94);

  /* stany: tekst / tło plakietki / wypełnienie (mierniki, paski, kreski) / obrys plakietki */
  --ok: #17714A; --ok-tlo: #E4F4EC; --ok-wyp: #1E8E5A; --ok-linia: #B5DEC8;
  --uwaga: #7A6100; --uwaga-tlo: #FFF6D6; --uwaga-wyp: #A88700; --uwaga-linia: #E9D27A;
  --krytyczne: #B3362D; --krytyczne-tlo: #FBE7E5; --krytyczne-wyp: #D1453B; --krytyczne-linia: #EFB4AE;
  --info: var(--blue-700); --info-tlo: #E4F3FA; --info-wyp: var(--brand-blue-solid); --info-linia: var(--blue-200);
  --neutralne: var(--neutral-600); --neutralne-tlo: var(--neutral-100); --neutralne-wyp: var(--neutral-500); --neutralne-linia: var(--neutral-200);
  --niebezpieczny: #B3362D; --niebezpieczny-najechany: #962B23; --na-niebezpiecznym: #FFFFFF;

  /* cienie, ruch, układ */
  --cien-1: 0 1px 2px rgba(19, 29, 51, 0.06);
  --cien-2: 0 4px 12px rgba(19, 29, 51, 0.08);
  --cien-karty: 0 14px 36px rgba(19, 29, 51, 0.06);
  --cien-skrotu: 0 1px 2px rgba(11, 19, 34, 0.04), 0 18px 44px -30px rgba(11, 19, 34, 0.24);
  --cien-okna: 0 22px 48px rgba(19, 29, 51, 0.16);
  --cien-naglowka: 0 2px 24px rgba(19, 29, 51, 0.08);
  --ruch-standard: cubic-bezier(0.2, 0.7, 0.2, 1); --ruch-wyjscie: cubic-bezier(0.1, 0.6, 0.3, 1); --ruch-sprezyna: cubic-bezier(0.34, 1.4, 0.5, 1);
  --czas-krotki: 140ms; --czas-zwykly: 240ms; --czas-dlugi: 360ms;
  --szerokosc-strony: 1560px; --margines: clamp(20px, 4vw, 72px); --szerokosc-panelu: 264px;
  --wysokosc-gory: 72px;
  --odstep-1: 4px; --odstep-2: 8px; --odstep-3: 12px; --odstep-4: 16px; --odstep-5: 24px; --odstep-6: 32px; --odstep-7: 48px; --odstep-8: 64px;
  --promien-pola: 6px; --promien-faktow: 10px; --promien-karty: 16px; --promien-pigulki: 999px;

  /* kroje (rozdz. 9) */
  --kroj-naglowka: "Plus Jakarta Sans", "Segoe UI", system-ui, sans-serif;
  --kroj-tresci: "Manrope", "Segoe UI", system-ui, sans-serif;
  --kroj-etykiety: "DM Sans", "Segoe UI", system-ui, sans-serif;
  --kroj-mono: ui-monospace, "Cascadia Mono", Consolas, "SF Mono", Menlo, "DejaVu Sans Mono", monospace;
}
```

**Motyw ciemny** — te same nazwy, blok powtórzony w `:root[data-theme="dark"]` i w
`@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { … } }` (jak dziś):

```css
  color-scheme: dark;
  --tlo: #0E1626;
  --tlo-pasma: linear-gradient(180deg, #15203A 0%, #0E1626 88%);
  --powierzchnia: #18243F; --powierzchnia-2: #1E2C4B; --powierzchnia-3: #24345A; --powierzchnia-chlodna: #0B1322;
  --linia: rgba(245, 248, 251, 0.12); --linia-chlodna: rgba(245, 248, 251, 0.08); --linia-mocna: rgba(245, 248, 251, 0.22);
  --linia-tusz: rgba(245, 248, 251, 0.55);
  --tekst-silny: #F5F8FB; --tekst: #C7D2DF; --tekst-2: #93A1B3; --tekst-3: #93A1B3; --naglowek: #ECF8FE;
  --zloto: #FDD000; --zloto-linia: #FDD000;
  --niebieski: #1AB4EA; --niebieski-tekst: #66C8EE;
  --przycisk-tlo: #F5F8FB; --przycisk-tekst: #131D33; --przycisk-tlo-najechany: #FDD000;
  --fokus: #FDD000;
  --tor: rgba(245, 248, 251, 0.10);
  --zaslona: rgba(5, 9, 18, 0.72);
  --dymek-tlo: #F5F8FB; --dymek-tekst: #131D33;
  --naglowek-aplikacji-tlo: rgba(14, 22, 38, 0.92);
  --ok: #5FD39A; --ok-tlo: #12301F; --ok-wyp: #3FBF7F; --ok-linia: #2E6B4C;
  --uwaga: #FEE45C; --uwaga-tlo: #33290A; --uwaga-wyp: #E6BC00; --uwaga-linia: #7A6100;
  --krytyczne: #FF8A80; --krytyczne-tlo: #3A1A1E; --krytyczne-wyp: #F0645A; --krytyczne-linia: #8C3B36;
  --info: #66C8EE; --info-tlo: #10304A; --info-wyp: #1AB4EA; --info-linia: #14406A;
  --neutralne: #C3CCD6; --neutralne-tlo: #1F2B45; --neutralne-wyp: #6B7785; --neutralne-linia: rgba(245, 248, 251, 0.18);
  --niebezpieczny: #FF8A80; --niebezpieczny-najechany: #FFB3AC; --na-niebezpiecznym: #2B0907;
  --cien-1: 0 1px 2px rgba(0, 0, 0, 0.4); --cien-2: 0 4px 12px rgba(0, 0, 0, 0.4); --cien-karty: 0 14px 36px rgba(0, 0, 0, 0.35);
  --cien-skrotu: 0 18px 44px -30px rgba(0, 0, 0, 0.6); --cien-okna: 0 22px 48px rgba(0, 0, 0, 0.55); --cien-naglowka: 0 2px 24px rgba(0, 0, 0, 0.45);
```

W motywie ciemnym w nagłówku i stopce stoi logo `logo-ciemny-motyw.png`, a w jasnym `logo-jasny-motyw.png` (przełączane klasami,
jak `.logo-light`/`.logo-dark` na witrynie). Stopka ma w obu motywach tło `--blue-950` (`#131D33`); w ciemnym oddziela ją linia `--linia`.

**Sprawdzone kontrasty (WCAG 2.2)** — jasny: `--tekst-silny` 15,6:1, `--tekst` 9,5:1, `--tekst-2` 5,9:1 (5,6:1 na `#F5F8FB`), `--zloto` 5,9:1
na bieli i 5,4:1 na kremie, link 6,6:1, `--ok` 6,0:1 (5,3:1 na swoim tle), `--krytyczne` 6,0:1 (5,1:1 na tle), `--uwaga` 5,5:1 na swoim tle,
`--info` 5,8:1 na tle, biały na `--przycisk-tlo` 16,8:1, biały na `--niebezpieczny` 6,0:1; wypełnienia (≥ 3:1 na bieli): `--niebieski` 4,25,
`--ok-wyp` 4,14, `--uwaga-wyp` 3,43, `--krytyczne-wyp` 4,54, `--neutralne-wyp` 4,56. Ciemny: `--tekst` 10,1:1 i `--tekst-2` 5,9:1 na
`--powierzchnia`, link 8,1:1, `--ok` 8,3:1, `--krytyczne` 6,8:1, `--uwaga` 12,1:1, `--zloto` 10,4:1, przycisk główny 16,8:1.
Skrypt sprawdzający: `$TMPDIR/projekt-interfejsu/kontrast.py` (roboczy).

### 5.2. Role krojów i skala

| Klasa | Krój i grubość | Rozmiar / interlinia / śledzenie | Kolor | Użycie |
|---|---|---|---|---|
| `.k-tytul-strony` (h1) | Plus Jakarta Sans 300 | `clamp(2rem, 1.35rem + 2.4vw, 3.25rem)` / 1.08 / `-0.025em` | `--tekst-silny` | jedno `h1` na widok |
| `.k-h2` | Plus Jakarta Sans 400 | `clamp(1.5rem, 1.2rem + 1vw, 2rem)` / 1.15 / `-0.015em` | `--naglowek` | nagłówki bloków strony |
| `.k-tytul-karty` | Plus Jakarta Sans 500 | `1.25rem` / 1.25 / `-0.01em` | `--naglowek` | kafelki, karty alarmów, okno naprawy |
| `.k-h3` | Plus Jakarta Sans 600 | `1.0625rem` / 1.3 | `--naglowek` | podsekcje szczegółów |
| `.k-liczba` | Plus Jakarta Sans 300, `tabular-nums` | `clamp(2rem, 1.5rem + 1.6vw, 2.75rem)` / 1 / `-0.02em` | `--tekst-silny` | statystyki |
| `.k-lead` | Manrope 400 | `clamp(1.0625rem, 1rem + 0.3vw, 1.25rem)` / 1.55, `max-width: 64ch` | `--tekst-2` | zdanie pod h1 |
| body | Manrope 400, `font-variant-numeric: tabular-nums` | `1rem` / 1.6 | `--tekst` | treść |
| `.k-tabela` | Manrope 400 (nazwy 600) | `.9375rem` / 1.45 | `--tekst` | komórki tabel |
| `.k-maly` | Manrope 400 | `.8125rem` / 1.45 | `--tekst-2` | podpisy, drugie linie komórek |
| `.k-kicker` | DM Sans 600, wersaliki | `.75rem` / 1.4 / `.2em`; `::after` kreska 40 × 1 px `--rule-accent` | `--zloto` | nad h1 i h2 |
| `.k-etykieta` | DM Sans 600, wersaliki | `.6875rem` / 1.35 / `.12em` | `--zloto` (nagłówki kolumn), `--tekst-2` (podpisy statystyk, okruszki) | nagłówki tabel, podpisy liczb, okruszki |
| `.k-nawigacja` | DM Sans 600, wersaliki | `.8125rem` / 1.2 / `.1em` | `--tekst`, aktywny `--tekst-silny` | nawigacja nagłówka i panelu obszarów |
| `.k-przycisk` | Manrope 600, wersaliki | `.8125rem` (mały `.75rem`) / 1.2 / `.06em` | wg wariantu | przyciski |
| `.k-mono` | `--kroj-mono` 400 | `.8125rem` / 1.45 | `--tekst` | PID, ścieżki, polecenia, adresy IP |

Cyfry: wszystkie liczby w tabelach i statystykach z `tabular-nums` (Manrope i Plus Jakarta mają `tnum`; DM Sans nie ma — więc DM Sans
nigdy nie wyświetla wartości liczbowych). Nazwy usług i kontenerów: Manrope 600 (nie mono), ścieżki i polecenia: mono.

---

## 6. Komponenty

### 6.1. Nagłówek aplikacji (`header#gora`)

- Przyklejony, `top: 0`, wysokość `--wysokosc-gory` = 72 px (≥ 820 px) / 60 px (< 820 px); tło `--naglowek-aplikacji-tlo` z
  `backdrop-filter: saturate(180%) blur(14px)`; dolna linia 1 px `--linia`; po przewinięciu > 8 px klasa `przewiniety` → `--cien-naglowka`.
- Wnętrze w `.opakowanie` (`max-width: var(--szerokosc-strony)`, `padding-inline: var(--margines)`), flex, `gap: clamp(12px, 2vw, 32px)`:
  1. **Logo** — `<a href="#/" class="logo">` z dwoma `<img>` (`zasob:logo-jasny-motyw.png`, `zasob:logo-ciemny-motyw.png`),
     `alt="Danaco Group — pulpit stanu serwerów"`, wysokość 32 px (26 px < 820), `width: auto`. Drugi obraz ukryty zależnie od motywu.
  2. Pionowa kreska 1 × 28 px `--linia` i napis „STAN SERWERÓW” (`.k-nawigacja`, `--tekst-silny`) — ukryte < 600 px.
  3. **Nawigacja główna** (`<nav aria-label="Główna">`, ≥ 1024 px): „Pulpit”, „danaco-nexus”, „danaco-server” (nazwy z `kolejnosc`), „Pomoc”.
     Przy serwerze znacznik liczby problemów (pigułka 20 px, kolor stanu, DM Sans 700 `.6875rem`). Aktywny link: `aria-current="page"`,
     kolor `--tekst-silny`, kreska 2 px `--zloto-linia` przyklejona do dolnej krawędzi nagłówka.
  4. `margin-left: auto`: **plakietka połączenia** („Na żywo · 23:58:02”, „Łączenie…”, „Bez połączenia · stan z 23:57”, „Błąd usługi”).
  5. Okrągłe przyciski ikon 44 × 44 px (obrys 1 px `--linia-mocna`, ikona 18 px, najechanie: obrys `--tekst-silny`): **Odśwież**, **Motyw**,
     a < 1024 px także **Menu** (trzy kreski). Każdy z `aria-label` i dymkiem; Pomoc jest linkiem w nawigacji (≥ 1024) albo w menu.
- **Menu (< 1024 px)**: przycisk `aria-expanded`, `aria-controls="menu"`; panel pod nagłówkiem, pełna szerokość, tło `--powierzchnia`,
  linia dolna, `--cien-okna`; zawiera: Pulpit, serwery (ze znacznikami), obszary bieżącego serwera (siatka 2 kolumny), Pomoc.
  Esc i kliknięcie poza panelem zamykają; fokus wraca na przycisk.
- Przy 400 px w nagłówku mieszczą się: logo 26 px (156 × 26), plakietka połączenia skrócona do „Na żywo” / „Bez połączenia”, Odśwież,
  Motyw, Menu — razem ok. 360 px.

### 6.2. Pasmo nagłówka strony (`.naglowek-strony`)

- Tło `--tlo-pasma`, dolna linia 1 px `--linia`, `padding-block: clamp(24px, 3.5vw, 48px) clamp(24px, 3vw, 40px)`.
- Siatka: ≥ 1024 px `grid-template-columns: minmax(0, 1fr) minmax(300px, 400px)`, `gap: 48px`, wyrównanie `end`; węziej — jedna kolumna.
- Lewa kolumna: okruszki (`.k-etykieta`, `--tekst-2`, separator „/” z `aria-hidden`, linki najechanie `--zloto`), odstęp 16 px,
  kicker (`.k-kicker`), odstęp 12 px, `h1.k-tytul-strony`, odstęp 16 px, `p.k-lead`, opcjonalnie rząd akcji (16 px).
- Prawa kolumna: karta **„W skrócie”** (`.skrot`): obrys 1 px `--linia`, promień 16 px, tło `--powierzchnia` z przezroczystością
  `color-mix(in srgb, var(--powierzchnia) 70%, transparent)`, `--cien-skrotu`, padding `clamp(20px, 2.2vw, 28px)`; tytuł `.k-etykieta`
  `--zloto` „W skrócie”; wiersze `<dl>`: `dt` `.8125rem` `--tekst-2`, `dd` Manrope 600 `1rem` `--tekst-silny`, wiersze rozdzielone
  linią `--linia`, padding 10 px 0. Wartości mogą mieć plakietkę stanu.
- Pulpit ma w paśmie znak wodny: `zasob:motyw-szewron.png` po prawej, wysokość 140 % pasma, `filter: grayscale(1) brightness(1.5) contrast(.55)`,
  `opacity: .25`, `pointer-events: none`, ukryty < 820 px i w motywie ciemnym ma `opacity: .08`.

### 6.3. Statystyki (`.statystyki`)

- `display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 11rem), 1fr)); gap: 24px 32px;` linie górna i dolna 1 px `--linia`,
  `padding-block: 24px`, odstęp od pasma 32 px.
- Pozycja: `.k-liczba` (wartość z jednostką mniejszą: `<small>` Manrope 600 `.9375rem` `--tekst-2`), pod nią `.k-etykieta` `--tekst-2`
  (podpis), pod nią opcjonalnie plakietka stanu albo `.k-maly` (kontekst, np. „z 128 GiB”).
- Pozycja może być linkiem (`<a class="statystyka statystyka-link">`) do obszaru albo filtra — wtedy po prawej szewron » 20 px,
  najechanie jak kafelek (6.5).

### 6.4. Panel „Obszary serwera” (strony obszarów i szczegółów, ≥ 1200 px)

- Kolumna `--szerokosc-panelu` (264 px) po lewej, `position: sticky; top: calc(var(--wysokosc-gory) + 24px)`; treść obok, `gap: 48px`.
- Góra: przełącznik serwera (dwa linki-pigułki z nazwami, aktywny `--powierzchnia-3` + obrys `--zloto-linia`; przejście zachowuje obszar).
- Lista 13 obszarów: Manrope 600 `.9375rem` (bez wersalików — dłuższe nazwy), wiersz 40 px, padding 0 12 px, po prawej
  znacznik liczby problemów; aktywny: tło `--powierzchnia-2`, lewa kreska 2 px `--zloto-linia`, `aria-current="page"`.
- 820–1199 px: zamiast panelu pod pasmem nagłówka rząd linków obszarów z `flex-wrap: wrap` (bez przewijania poziomego), pigułki
  obrys 1 px `--linia`, aktywna wypełniona `--granat`/biały tekst.
- < 820 px: przycisk „Obszary serwera (13)” (`.przycisk-obrys` pełnej szerokości, `aria-expanded`) rozwija siatkę 2 kolumn linków.

### 6.5. Kafelki

**Wspólne** (`.kafelek`, wzór `.area`): `<a>` blokowy, obrys 1 px `--linia`, promień 0, tło `--powierzchnia`, padding `clamp(20px, 2.4vw, 32px)`,
`display: flex; flex-direction: column; gap: 12px`; najechanie i fokus: obrys `--zloto-linia`, `--cien-karty`, `translateY(-2px)`, szewron
koloru `--brand-yellow` przesunięty o 6 px (`--ruch-sprezyna`, `--czas-zwykly`). Problem: górna kreska 3 px w kolorze `-wyp` stanu
(`uwaga`, `krytyczne`); stan „w porządku” bez kreski. Wewnątrz kafelka nie ma innych elementów interaktywnych.

**Kafelek serwera** (pulpit): góra — nazwa (`.k-tytul-karty`, ikona serwera) i plakietka oceny po prawej; `.k-maly` z systemem i czasem
działania; ocena słowna (`.k-h2` w kolorze stanu z ikoną) + zdanie wyjaśnienia; 4 mini-mierniki w siatce (2 × 2 < 600 px, 4 × 1 wyżej):
nazwa `.k-etykieta`, wartość Manrope 700 `1rem`, pasek 6 px (`--tor`, wypełnienie `--niebieski`, przy uwadze `--uwaga-wyp`, przy krytycznym
`--krytyczne-wyp`, znaczniki progów); wstęga ostatniej godziny (bez obsługi strzałek — interaktywna jest na stronie serwera); stopka
kafelka: link-tekst „OTWÓRZ SERWER” z szewronem » po prawej.

**Kafelek obszaru** (strona serwera): góra — plakietka stanu po lewej, szewron 28 px po prawej; tytuł `.k-tytul-karty`; jedno zdanie faktu
`.k-maly` (rozdz. 7.2); `min-height: 9.5rem`. Siatka `repeat(auto-fill, minmax(min(100%, 17rem), 1fr))`, `gap: clamp(12px, 1.6vw, 24px)`.

### 6.6. Tabela (`.tabela`, wzór `table.dg`, bez przycinania)

- Opakowanie `.tabela-opakowanie { container: tabela / inline-size; border-top: 1px solid var(--linia-tusz); }` — bez ramki i bez
  zaokrągleń; `overflow-x` **nie** jest ustawiane (test pilnuje, że nic nie wystaje).
- `table { width: 100%; border-collapse: collapse; table-layout: auto; }`.
- `th`: `.k-etykieta` `--zloto`, padding 12 px 16 px, linia dolna 1 px `--linia`, `text-align` jak kolumna, dymek z opisem kolumny (jak dziś).
- `td`: `.k-tabela`, padding 14 px 16 px, linia dolna 1 px `--linia`, `vertical-align: top`; liczby `text-align: right; white-space: nowrap`.
  Najechanie wiersza: `--powierzchnia-2`. Wiersz z problemem: `box-shadow: inset 3px 0 0 var(--uwaga-wyp)` / `--krytyczne-wyp` na pierwszej komórce.
- **Kolumna nazwy (P1)**: `<a class="link-wiersza">` do strony szczegółów — Manrope 600 `--tekst-silny`, `overflow-wrap: anywhere`;
  najechanie: podkreślenie 1 px `--zloto-linia`, `text-underline-offset: 3px`. Druga linia (opis, polecenie, projekt): `.k-maly`,
  **jedna linia** (`white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%`) — dopuszczalne wyłącznie dlatego, że
  pełny tekst jest na stronie szczegółów; dymek komórki pokazuje pełny tekst.
- **Kolumna akcji (P1, zawsze ostatnia)**: `width: 1%; white-space: nowrap; text-align: right`; zawiera mały przycisk albo etykietę blokady
  (ikona kłódki + 1–2 słowa: „Chroniony”, „Czeka na dysk”, „Sesja w użyciu”, „Proces systemu”, „Usługa strony”), pełny powód w dymku i
  na stronie szczegółów.
- **Priorytety kolumn**: każda kolumna ma `priorytet` 1–4 → klasa `kol-p1…kol-p4`:

```css
@container tabela (max-width: 999px) { .kol-p4 { display: none; } }
@container tabela (max-width: 759px) { .kol-p3 { display: none; } }
@container tabela (max-width: 559px) { /* tryb kart */ }
```

- **Tryb kart (< 560 px szerokości tabeli)**: `thead` ukryty wizualnie (`.tylko-czytnik`), `tbody` jako `display: grid; gap: 12px`, wiersz
  `tr` jako karta: obrys 1 px `--linia`, padding 16 px, `display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px`; komórka P1-nazwa
  `grid-column: 1 / -1` (z plakietką stanu obok, jeżeli stan jest P1); komórki P2 jako pary etykieta–wartość (`td::before { content: attr(data-etykieta); }`
  w stylu `.k-etykieta`); komórka akcji `grid-column: 1 / -1`, przycisk na pełną szerokość, wysokość 44 px; P3 i P4 ukryte.
  Każda komórka dostaje `data-etykieta` z nagłówkiem kolumny.
- **Klawiatura**: zostaje `role="grid"` i nawigacja strzałkami (`przesunFokusSiatki`), ale funkcja pomija komórki ukryte
  (`komorka.offsetParent === null`); w trybie kart strzałki góra/dół przechodzą między kartami.
- Puste wyniki: wiersz z jedną komórką `colspan`, tekst pozytywny („Wszystkie usługi działają.”) albo „Nic nie pasuje do filtra. Wyczyść filtr.”
  z przyciskiem czyszczenia.

### 6.7. Stopniowe „Pokaż więcej” (`listaStopniowa`)

- Pod listą wiersz `.wiecej` (flex, `gap: 16px`, `flex-wrap: wrap`, linia górna nie jest potrzebna — tabela kończy się linią):
  tekst `.k-maly` „Widzisz 10 z 40” (`aria-live="polite"`), przycisk `.przycisk-obrys.przycisk-maly` „Pokaż 20 więcej” (mniej, gdy zostało mniej:
  „Pokaż ostatnie 7”), link-tekst „Pokaż wszystkie (40)” — tylko gdy zostało więcej niż jeden krok; po pokazaniu wszystkich: „Zwiń do 10”.
- Po rozwinięciu fokus przechodzi na nazwę pierwszego nowo pokazanego wiersza; nowe wiersze wchodzą `opacity 0 → 1` w `--czas-krotki`.
- Liczba widocznych pozycji zapisuje się w `app.ui.listy[klucz]` i w `history.state.listy` (powrót przywraca). Zmiana filtra lub szukania
  wraca do liczby startowej.

| Lista | Na start | Krok |
|---|---|---|
| alarmy (strona obszaru) | 10 | 20 |
| procesy (każda lista procesów), grupy pamięci, sesje, historia napraw | 10 | 20 |
| usługi, kontenery | 15 | 25 |
| interfejsy sieci | 6 | 20 |
| dyski, maszyny, urządzenia tunelu, sprawdzenia monitoringu, katalogi sesji | wszystkie | — |
| alarmy na stronie serwera / problemy na pulpicie | 3 / 5 | link „Wszystkie alarmy (N)” |

### 6.8. Filtry

- Pasek `.filtry` nad listą: grupa przełączników (`role="group"`, przyciski `aria-pressed`) w stylu witryny — prostokąty bez zaokrągleń,
  obrys 1 px `--linia-mocna`, wysokość 40 px (44 px przy `pointer: coarse`), `.k-przycisk` `.75rem`, aktywny `--granat` + biały tekst;
  przy każdym licznik w nawiasie („Wymagają uwagi (2)”). Obok pole szukania: wysokość 44 px, promień 6 px, obrys 1 px `--linia-mocna`,
  fokus obrys `--fokus`, ikona lupy po lewej, `type="search"`, `aria-label`. < 600 px pole pod przełącznikami, pełna szerokość.
- Stan filtra: `app.ui.filtry[klucz]` (jak dziś) + `history.state`.

### 6.9. Plakietki

- `.plakietka`: `display: inline-flex; gap: 6px; align-items: center; padding: 2px 10px 2px 8px; border-radius: 999px; border: 1px solid;`
  Manrope 600 `.8125rem`, `white-space: nowrap`; warianty `ok | uwaga | krytyczne | info | neutralna` (tekst/tło/obrys z tokenów stanu).
  Ikony 14 px (jak dziś): kółko z haczykiem (ok), trójkąt (uwaga), ośmiokąt (krytyczne), kółko z „i” (info), kółko z kreską (neutralna).
- `.plakietka-ryzyka` (okno naprawy, strony szczegółów): to samo z wagą 700 i słowem „Ryzyko niskie/średnie/wysokie”.
- Znacznik liczby (nawigacja, panel obszarów): pigułka 20 px, DM Sans 700 `.6875rem`, tło `-tlo`, tekst stanu.

### 6.10. Przyciski i linki

| Klasa | Wygląd |
|---|---|
| `.przycisk` (główny) | tło `--przycisk-tlo`, tekst `--przycisk-tekst`, min. wys. 48 px, `padding: 0 24px`, promień 0, `.k-przycisk`; najechanie `--przycisk-tlo-najechany`; opcjonalna strzałka 16 px przesuwana o 5 px |
| `.przycisk-obrys` | przezroczysty, obrys 1 px `--tekst-silny`, tekst `--tekst-silny`; najechanie wypełnia (`--przycisk-tlo`/`--przycisk-tekst`) |
| `.przycisk-niebezpieczny` | tło `--niebezpieczny`, tekst `--na-niebezpiecznym`; najechanie `--niebezpieczny-najechany` |
| `.przycisk-maly` (modyfikator) | min. wys. 36 px, `padding: 0 14px`, `.75rem`; przy `pointer: coarse` 44 px |
| `.przycisk-ikona` | koło 44 px (6.1) |
| `[aria-disabled="true"]` | tło `--powierzchnia-chlodna`, tekst `--tekst-3`, obrys `--linia`, `cursor: not-allowed`; kliknięcie pokazuje powód w powiadomieniu (jak dziś) |
| `.link-strzalka` (wzór `.tlink`) | DM Sans 600 `.78rem` wersalikami, `letter-spacing .12em`, `--tekst-silny`, strzałka 16 px; najechanie `--zloto`, strzałka +5 px |
| fokus (wszystko) | `outline: 2px solid var(--fokus); outline-offset: 3px` (w komórkach siatki `-3px`) |

W tabelach przycisk naprawy to `.przycisk-obrys.przycisk-maly` (np. „ZAKOŃCZ”, „URUCHOM PONOWNIE”); na stronach szczegółów w panelu
„Co możesz zrobić” — pełnej wielkości `.przycisk-niebezpieczny` (zakończenie, zatrzymanie maszyny, restart serwera) albo `.przycisk`
(restart usługi, zwolnienie pamięci podręcznej).

### 6.11. Karty alarmów (`.alarm`)

Lista `<ul>` kart: obrys 1 px `--linia`, lewa kreska 3 px w kolorze `-wyp` poziomu, padding 16 px 20 px, siatka
`grid-template-columns: auto 1fr auto` (< 600 px jedna kolumna): plakietka poziomu | tekst alarmu (Manrope 600) i pod nim „Co zrobić: …”
(`.k-maly`, `--tekst`) | czas „od 10 godz.” (`.k-maly`) i `.link-strzalka` „SZCZEGÓŁY”. Pod tekstem pigułki: serwer (na pulpicie) i element
(„Usługa danaco-zapis-kontrola.service” jako link do szczegółów).

### 6.12. Okno naprawy

Logika bez zmian (`otworzOknoAkcji`, `przygotujAkcje`, `wykonajAkcje`, odliczanie, błędy). Wygląd: `<dialog>` `width: min(40rem, calc(100vw - 24px))`,
promień 16 px, obrys 1 px `--linia`, `--cien-okna`, `::backdrop` `--zaslona` + `backdrop-filter: blur(2px)`. Nagłówek: kicker
„NAPRAWA · danaco-nexus”, h2 Plus Jakarta 400 `1.5rem` (pytanie z usługi), przycisk zamknięcia `.przycisk-ikona`. Fakty `<dl>` na tle
`--powierzchnia-2`, promień 10 px. Wiersze oceny: „Co się stanie”, „Ryzyko” (plakietka), „Czy da się cofnąć”. Pole hasła: wys. 52 px,
promień 6 px, etykieta `.k-etykieta`. Stopka: `--powierzchnia-2`, przyciski po prawej: `.przycisk-obrys` „Anuluj”, akcja
`.przycisk-niebezpieczny` albo `.przycisk`. < 600 px przyciski pełnej szerokości jeden pod drugim (akcja na górze).

### 6.13. Dymki, powiadomienia, baner połączenia

- Dymek (`#dymek`): jak dziś, kolory `--dymek-tlo`/`--dymek-tekst`, promień 6 px, `max-width: min(26rem, calc(100vw - 16px))`, Manrope `.875rem`.
  Na stronach szczegółów treść opisów jest widoczna wprost, więc dymki zostają głównie na nagłówkach kolumn, plakietkach i miernikach.
- Powiadomienia: prawy dolny róg, karta z lewą kreską 3 px stanu, promień 0, `--cien-2`.
- **Baner połączenia** (`#baner`, pod nagłówkiem, pełna szerokość): tło `-tlo` stanu, dolna linia `-linia`, w `.opakowanie`: ikona, tytuł
  Manrope 700, zdanie, przycisk `.przycisk-obrys.przycisk-maly` „Spróbuj ponownie”, rozwijane „Szczegóły połączenia”. Treści jak dziś (`rysujBaner`).

### 6.14. Wykresy, mierniki, wstęga

- Wykres (`wykres()` bez zmian logiki): karta bez zaokrągleń, obrys 1 px `--linia`, padding 20 px; tytuł `.k-etykieta`, wartość „teraz”
  `.k-liczba` w rozmiarze `1.75rem`; linia 1 `--niebieski` (1,6 px) z polem 12 %; linia 2 `--naglowek` przerywana `5 3`; linia 3
  `--uwaga-wyp` kropkowana `1.5 3`; siatka `--linia`; próg `--krytyczne-wyp` przerywany `4 3`. Legenda pokazuje wzór linii, nie tylko kolor.
- Miernik: wysokość 6 px (8 px w tabelach dysków), promień 0, tor `--tor`, wypełnienie wg 6.5; znaczniki progów 1 px `--tekst-2`.
- Wstęga: słupki `--neutralne-wyp` (spokój), `--uwaga-wyp`, `--krytyczne-wyp`, brak danych `--tor`; na stronie serwera wysokość 40 px,
  na kafelku 28 px.

### 6.15. Przejścia między stronami

- Kontener widoku `#widok` przy zmianie trasy dostaje klasę wg kierunku (porównanie głębokości tras: pulpit 0, serwer 1, obszar 2, szczegół 3,
  pomoc 1):
  - głębiej: `@keyframes wejscie-glebiej { from { opacity: 0; transform: translateX(16px); } }`
  - płycej (wstecz): `wejscie-wstecz` z `translateX(-16px)`
  - na tym samym poziomie (inny obszar, inny serwer): `wejscie-obok` z `translateY(8px)`
  - czas `--czas-zwykly`, krzywa `--ruch-wyjscie`; klasa zdejmowana po `animationend`.
- Odświeżenie danych nie animuje widoku.
- `@media (prefers-reduced-motion: reduce)`: brak animacji widoku, brak `transform` przy najechaniu kafelków, przewijanie `auto`
  (obecna reguła globalna zostaje).

### 6.16. Stany

| Stan | Co widać |
|---|---|
| Ładowanie bez osadzonego stanu | pasmo nagłówka z h1 „Stan serwerów”, dwa szkielety kafelków (bloki `--powierzchnia-chlodna` o wymiarach kafelka, bez animacji migotania), wiersz `role="status"`: kółko ładowania + „Łączę się z usługą diagnostyki…” |
| Brak danych i brak połączenia | karta: h2 „Brak danych do pokazania”, zdanie „Ta strona nie ma zapisanego stanu serwerów i nie może połączyć się z usługą diagnostyki. Sprawdź, czy komputer jest połączony z tunelem danaco-vrack.”, przycisk „Spróbuj ponownie” |
| Bez połączenia (jest stan z pliku) | baner `uwaga` (jak dziś), przyciski napraw wyłączone z powodem |
| Błąd usługi | baner `krytyczne` (`role="alert"`) |
| Serwer nieosiągalny | na pulpicie kafelek z oceną „Brak łączności” i „Ostatni znany stan z 23:51”; na stronach tego serwera komunikat w paśmie nagłówka + plakietka „Ostatni znany stan” przy statystykach |
| Sekcja niedostępna (`dostepne: false`) | karta komunikatu `uwaga`: „Nie udało się odczytać: <powód>.” zamiast listy; statystyki obszaru „—” |
| Element zniknął (szczegóły procesu, sesji, kontenera, maszyny, alarmu) | komunikat `info`: „Tego procesu już nie ma na liście — zakończył się albo przestał spełniać warunki listy.” + ostatnio widziane fakty (z `app.ui.ostatnioWidziane[trasa]`) z dopiskiem „stan z 23:58”, przyciski napraw ukryte, link „Wróć do listy” |
| Nieznana trasa | h1 „Nie ma takiej strony”, zdanie, linki „Pulpit” i „Pomoc” |
| Nieznany serwer w trasie | jw. z „Serwera <nazwa> nie ma w danych.” |
| Pusta lista | pozytywne zdanie z ikoną ok (6.6) |

### 6.17. Stopka

Tło `--blue-950`, tekst `rgba(245,248,251,.78)`, `padding-block: 40px 32px`. Rząd: logo białe 28 px | dwa wiersze `.k-maly` (jak dziś
`rysujStopke`: „Stan z dziś 23:58. Dane pobrane na żywo z usługi na serwerze danaco-nexus.” / „Czas w strefie Europe/Warsaw, wersja programu
5a35fca, wersja kontraktu 1.”) | po prawej linki-tekst „PULPIT”, „POMOC”. Linia 1 px `rgba(245,248,251,.12)` i pod nią „Danaco Group — stan serwerów
danaco-nexus i danaco-server” (`rgba(245,248,251,.62)`).

---

## 7. Widoki

Opisy w kolejności od góry. „Stat.” = pozycje rzędu statystyk (6.3). „P” = priorytet kolumny (6.6). Kolumna akcji zawsze P1.

### 7.1. Pulpit `#/`

```
1366 px
┌ nagłówek: [logo] | STAN SERWERÓW   PULPIT  DANACO-NEXUS(3)  DANACO-SERVER  POMOC   [Na żywo · 23:58:02] (⟳)(◐) ┐
├ pasmo (krem): DANACO GROUP · INFRASTRUKTURA ——                                   ┌ W SKRÓCIE ───────────┐  [znak wodny]
│               Stan serwerów                                                       │ Stan z      23:58:02 │
│               Jeden serwer wymaga reakcji: na danaco-nexus programy czekają…      │ Źródło      na żywo  │
│                                                                                   │ Alarmy kryt.     1   │
│                                                                                   │ Ostrzeżenia      2   │
├ [kafelek danaco-nexus ──────────────────────] [kafelek danaco-server ─────────────────]   (2 kolumny)
├ NAJWAŻNIEJSZE PROBLEMY ——   h2 „Co wymaga uwagi”
│  [alarm 1 krytyczny · danaco-nexus · tekst · Co zrobić: … · od 1 min · SZCZEGÓŁY]
│  [alarm 2 …] [alarm 3 …]                                    WSZYSTKIE ALARMY DANACO-NEXUS (3) →
├ OSTATNIE NAPRAWY ——  (tylko na żywo; 5 wpisów z /api/akcje/dziennik: czas, serwer, akcja, cel, wynik)   HISTORIA NAPRAW →
└ stopka
```

```
400 px
[logo] [Na żywo] (⟳)(◐)(≡)
DANACO GROUP · INFRASTRUKTURA
Stan serwerów
(lead)
┌ W skrócie ┐ (pełna szerokość)
[kafelek danaco-nexus]  (mierniki 2×2)
[kafelek danaco-server]
Co wymaga uwagi — karty alarmów 1 kolumna
```

- Lead: jedno zdanie zbiorcze z `werdykt()` obu serwerów: „Oba serwery działają bez zastrzeżeń.” / „danaco-nexus wymaga uwagi: 2 ostrzeżenia.” /
  „danaco-nexus wymaga reakcji: 1 alarm krytyczny.” / „Brak łączności z danaco-server od 23:51.”
- „Co wymaga uwagi”: do 5 pozycji z obu serwerów — najpierw serwery nieosiągalne i nieświeże dane, potem alarmy krytyczne, ostrzeżenia
  (informacje tylko gdy nic innego nie ma). Pusta: „Na obu serwerach wszystko w porządku. Ostatni pomiar: 23:58.”
- „Ostatnie naprawy”: `GET /api/akcje/dziennik` pobierane przy wejściu na pulpit i na stronę Naprawy (nie co 5 s; co 60 s, gdy widok jest otwarty).
  Bez połączenia: „Historia napraw jest dostępna, gdy strona ma połączenie z usługą diagnostyki.”

### 7.2. Strona serwera `#/serwer/<s>`

```
1366 px
pasmo: PULPIT / DANACO-NEXUS                                              ┌ W SKRÓCIE ─────────────┐
       SERWER ——                                                          │ System  Ubuntu 26.04.1 │
       danaco-nexus                [plakietka: Wymaga reakcji]            │ Jądro   7.0.0-34       │
       Programy czekają na dysk przez 37% czasu. 2 ostrzeżenia.           │ Działa od 5 dni 3 godz.│
                                                                          │ Pomiar z 23:58:02      │
statystyki: PROCESOR 28% » | PAMIĘĆ DOSTĘPNA 100 GiB z 128 » | SWAP 10 GiB z 16 » | NAJPEŁNIEJSZY DYSK 88% /danaco »
OSTATNIA GODZINA —— wstęga 40 px (interaktywna)                                      CAŁA OSTATNIA GODZINA →
ALARMY —— 3 karty                                                                    WSZYSTKIE ALARMY (3) →
OBSZARY —— siatka 13 kafelków (4 kolumny przy 1366, 5 przy 1920, 2 przy 820, 1 przy 400)
```

Fakty kafelków obszarów (zdanie `.k-maly`; poziom plakietki = dzisiejszy `podsumowanie.poziom` / `znacznik` sekcji):

| Obszar | Zdanie faktu (przykład) | Plakietka |
|---|---|---|
| Alarmy | „1 krytyczny, 2 ostrzeżenia” / „Brak alarmów” | najwyższy poziom |
| Procesor | „28% zajęte, obciążenie 3,1 na 32 wątki” | ocena procesora i oczekiwania |
| Pamięć | „100 GiB dostępne z 128 GiB, swap 10 GiB” | ocena pamięci i swapu |
| Dyski | „Najpełniejszy: /danaco, 88%” | ocena dysku |
| Usługi | „48 działa, 1 zakończona błędem” | jak dziś |
| Kontenery | „29 działa, 2 wymagają uwagi” | jak dziś |
| Procesy | „300 procesów, 5 do przejrzenia” | jak dziś |
| Maszyny wirtualne | „1 działa, 1 nie odpowiada” / „Ten serwer nie ma maszyn” | jak dziś |
| Sieć | „Drugi serwer odpowiada przez tunel (2,1 ms)” | jak dziś |
| Sesje Claude | „11 sesji, 5,1 GiB pamięci” | informacja |
| Kosz | „41 GiB, 218 pozycji, czyszczenie za 9 godz.” | informacja |
| Ostatnia godzina | „Procesor najwyżej 40%, oczekiwanie na dysk do 6%” | informacja |
| Naprawy | „Zwolnienie pamięci podręcznej, restart serwera” | neutralna |

### 7.3. Strony obszarów `#/serwer/<s>/<obszar>`

Wspólne: pasmo (okruszki `PULPIT / DANACO-NEXUS / USŁUGI`, kicker „DANACO-NEXUS ——”, h1 nazwa obszaru, lead = jedno zdanie, czym jest obszar
— z `OPISY.sekcje` po redakcji), statystyki, notatka o wyłączonych naprawach (gdy `ctx.blokada`), treść.

**Alarmy** — Stat.: Krytyczne · Ostrzeżenia · Informacje · Najdłużej trwający („od 3 dni”). Filtry: Wszystkie / Krytyczne / Ostrzeżenia / Informacje.
Lista kart alarmów (6.11), 10 + 20.

**Procesor** — Stat.: Zajętość (%) · Obciążenie 1 min (z „na 32 wątki”) · Oczekiwanie na procesor (%) · Oczekiwanie na pamięć · Oczekiwanie na
dysk · Liczba wątków procesów. Blok „Ostatnia godzina” z dwoma wykresami (Procesor, Oczekiwanie na zasoby). Tabela „Najbardziej zajęte procesy”
(`procesor.najwiecej`, 10 pozycji, bez kroku):

| Kolumna | P | Treść |
|---|---|---|
| Proces | 1 | nazwa (link do szczegółów) + polecenie w jednej linii |
| CPU | 1 | `procent(cpu_proc)` |
| Pamięć | 2 | `bajty(pamiec_b)` |
| Należy do | 3 | etykieta grupy (7.3.1) w max. 2 liniach |
| Działa od | 4 | `wiekOd(od)` |
| PID | 4 | mono |
| Akcja | 1 | „Zakończ” / blokada |

7.3.1. Etykieta „Należy do”: z `grupa` → „Usługa danaco-nexus-api” (bez `.service`), „Kontener nexus-minio-1”, „Sesja admin”, „Maszyna windows”,
„Jądro systemu”; pełna nazwa w dymku i w szczegółach. `line-clamp: 2`.

**Pamięć** — Stat.: Dostępna (GiB, „z 128 GiB”) · Zajęta przez programy · Pamięć podręczna · Swap zajęty („z 16 GiB”) · Przenoszenie do swapu
(stron/s, łącznie we+wy) · Zamknięte z braku pamięci (`oom_od_rozruchu`). Pod statystykami pasek pamięci z legendą (jak dziś `pasek-pamieci`).
Przełącznik podwidoków (trasa): **Grupy** | **Największe procesy** | **Swap** (pigułki jak 6.4 820–1199; aktywna z `aria-current`).

- Grupy (`pamiec.grupy`, 10 + 20): Nazwa P1 (link do szczegółów grupy) · Rodzaj P2 · Pamięć P1 (wartość + udział %, miernik 6 px) ·
  Swap P2 · Procesy P3 · Uwaga P2 (krótka plakietka „Do przejrzenia” gdy `uwaga`, pełne zdanie w szczegółach grupy).
- Największe procesy (`najwieksze`, 10 + 20): Proces P1 · Pamięć P1 (+ „swap X” w drugiej linii) · CPU P3 · Należy do P2 · Rola P2 (pigułka
  z pola `rola`, 7.3.2) · Działa od P4 · Użytkownik P4 · Akcja P1.
- Swap (`najwieksze_swap`, 10 + 20): jak wyżej, ale „Swap” P1 przed „Pamięć” P2. Nad tabelą zdanie: „Dane procesów w swapie: razem 9 GiB.”

7.3.2. Pigułka roli procesu (z nowego pola `rola`, rozdz. 10): `glowny-uslugi` „Główny proces usługi”, `czesc-uslugi` „Część usługi”,
`glowny-kontenera` „Główny proces kontenera”, `w-kontenerze` „W kontenerze”, `glowny-maszyny` „Maszyna wirtualna”, `w-maszynie` „W maszynie”,
`sesja-claude` „Sesja Claude”, `zbedny` „Zbędny”, `zwykly` — brak pigułki. Do czasu wdrożenia pola `rola` wykonawca nie parsuje zdań
`skutek` — pokazuje tylko kategorię z list (`sieroty` „Osierocony” itd.).

**Dyski** — Stat.: Najpełniejszy (% + punkt) · Wolne na najpełniejszym · Dysków · Najwyższe zajęcie i-węzłów. Tabela (wszystkie):
Dysk P1 (mono) · Zajęte P1 (procent + plakietka + miernik z progami) · Wolne P2 („216 GiB z 1,8 TiB”) · Miejsce na pliki P2 (procent i-węzłów)
· Urządzenie P3 · System plików P4. Bez akcji i bez szczegółów. Pod tabelą przy dysku `/danaco` link „Kosz zajmuje 41 GiB na tym dysku →”.

**Usługi** — Stat.: Działa · Zakończone błędem · W innym stanie · Restartowane automatycznie (≥ 3 restarty) · Dozwolony restart z tej strony.
Filtry: Wszystkie / Wymagają uwagi / Działające + szukanie. Tabela (15 + 25): Usługa P1 (nazwa-link, druga linia: opis `Description`) ·
Stan P1 (plakietka) · Od kiedy P2 · Pamięć P3 · Restarty P3 · Akcja P1 („Uruchom ponownie” / „Chroniona”). Zdanie `uwaga` nie trafia do tabeli
(jest w szczegółach); wiersz z `uwaga` ma kreskę problemu i ikonę informacji przy stanie.

**Kontenery** — Stat.: Działa · Zakończone · Wymagają uwagi · Bez kontroli zdrowia. Filtry: Wszystkie / Wymagają uwagi / Działające / Zakończone
+ szukanie. Tabela (15 + 25): Kontener P1 (link, druga linia „projekt nexus”) · Stan P1 (plakietka; przy zakończonym z błędem „Zakończony, kod 137”)
· Zdrowie P2 · Od kiedy P3 · Pamięć P3 · Obraz P4 (mono, jedna linia). Brak kolumny akcji (kontrakt nie ma akcji na kontenerach) — w szczegółach
kontenera akcja na głównym procesie.

**Procesy** — Stat.: Procesów · Wątków · Martwe · Osierocone · Wiszące · Zapomniane · Zatrzymane (każda liczba > 0 jest linkiem ustawiającym filtr).
Filtry: Wszystkie do przejrzenia / Martwe / Osierocone / Wiszące / Zapomniane / Zatrzymane. **Jedna** tabela zamiast pięciu (10 + 20):
Proces P1 · Rodzaj P1 (pigułka kategorii) · Pamięć P2 · Należy do P3 · Od kiedy P3 · Użytkownik P4 · PID P4 · Akcja P1. Dla martwych:
„Proces” = nazwa martwego, „Należy do” = rodzic, akcja „Zakończ rodzica”. Pod tabelą linki: „Największe procesy według pamięci →”,
„Najbardziej zajęte procesy →”. Pusta: „Wszystkie 300 procesów działają, jak powinny.”

**Maszyny wirtualne** — Stat.: Działają · Nie odpowiadają · Wolne gniazda · W kolejce. Dla każdej strefy blok: h2 „Strefa windows”, `.k-maly`
„2 gniazda · 85,3 GB wolnego miejsca · 1 w kolejce”; tabela: Gniazdo P1 (link do szczegółów) · Stan P1 · Odpowiada P1 („Tak, bezczynna 30 s” /
plakietka „Nie odpowiada”) · Uruchomił P2 · Sesja P3 (mono) · Rola P3 · Od kiedy P2 · Akcja P1. Bez stref: „Ten serwer nie ma maszyn wirtualnych.”

**Sieć** — Stat.: Drugi serwer (plakietka „Odpowiada”/„Nie odpowiada”) · Droga („Tunel danaco-vrack” / „SSH — zapasowa”) · Opóźnienie (ms) ·
Urządzenia w tunelu (połączone / wszystkie) · Interfejsy wyłączone. Bloki: „Drugi serwer” (tabela jak dziś), „Tunel danaco-vrack” (Urządzenie P1 ·
Adres P2 · Ostatnia łączność P1 · Odebrano P3 · Wysłano P3), „Interfejsy” (6 + 20: Interfejs P1 · Rola P1 · Stan P1 · Adresy P2 · MTU P4),
„Monitoring sieci” (gdy jest). Bloki dwukolumnowo ≥ 1200 px (Drugi serwer | Tunel), reszta pełnej szerokości.

**Sesje Claude** — Stat.: Sesje · Pamięć razem · W użyciu (chronione) · Bez ostatniej aktywności · Podagenci. Tabela (10 + 20): Sesja P1 (nazwa-link;
bez nazwy „Sesja bez nazwy · PID 7102”; druga linia katalog roboczy mono) · Pamięć P1 · Ostatnia aktywność P2 · Konto P2 · Działa od P3 · CPU P3
· Rodzaj P4 · Wersja P4 · Akcja P1 (blokada „Sesja w użyciu”). Blok „Zapisane sesje według kont” (tabela jak dziś).

**Kosz** — Stat.: Rozmiar · Pozycje · Najstarsza („20 godz. temu”) · Następne czyszczenie („za 9 godz., 00:00”). Akapit: „Pliki skasowane
poleceniem rm trafiają do kosza i leżą w nim do najbliższego czyszczenia (codziennie o 00:00 UTC usuwane są wpisy starsze niż doba). Rozmiar
jest mierzony co 15 minut; ostatni pomiar: 23:45.” Link do dysku `/danaco`.

**Ostatnia godzina** — Stat.: Procesor najwyżej · Pamięć zmiana (pierwszy → ostatni punkt, „+0,6 pp”) · Swap najwyżej · Obciążenie najwyżej ·
Oczekiwanie najwyżej. Siatka 5 wykresów `repeat(auto-fit, minmax(min(100%, 24rem), 1fr))`.

**Naprawy** — Stat.: Naprawy dostępne („tak” / „nie — powód”) · Ostatnia naprawa (czas) · Nieudane w ostatnich 30 wpisach. Blok „Naprawy całego
serwera”: dwie karty (wzór `.area` bez linku): tytuł, opis, plakietka ryzyka, „Czy da się cofnąć”, przycisk. Blok „Historia napraw” (dziennik
`GET /api/akcje/dziennik`, filtrowany po `serwer`, 10 + 20): Czas P1 · Akcja P1 (nazwa po polsku) · Cel P2 · Wynik P1 (plakietka: „Wykonano”,
„Odmowa: złe hasło”…) · Źródło P4. Akapit: „Pojedyncze procesy, usługi i maszyny naprawiasz na ich stronach.”

### 7.4. Strony szczegółów

Wspólny układ ≥ 1024 px: pasmo (okruszki, kicker z rodzajem i serwerem, h1, lead) z kartą „W skrócie”; pod pasmem siatka
`minmax(0, 1fr) 360px`: lewa kolumna — panel **„Co możesz zrobić”** (pierwszy, obrys 1 px `--linia`, padding 24 px: zdanie skutku, plakietka
ryzyka, „Czy da się cofnąć”, przycisk; przy blokadzie: ikona kłódki + pełny powód + co zrobić zamiast), potem sekcje h2; prawa kolumna —
„Powiązane” (linki do grupy, usługi, kontenera, alarmów tego elementu). < 1024 px wszystko w jednej kolumnie w tej kolejności: pasmo,
„Co możesz zrobić”, sekcje, „Powiązane”. Link „Wróć” nad okruszkami.

Wyszukiwanie elementu po trasie:
- proces `<pid>-<start>`: przeszukaj `pamiec.najwieksze`, `pamiec.najwieksze_swap`, `procesor.najwiecej`, `procesy.{sieroty,zapomniane,wiszace,zatrzymane}`,
  rodziców w `procesy.zombie[].rodzic`, `sesje.claude`; scal pola (pierwsze niepuste), `powod` z list problemów;
- usługa po `jednostka`, kontener po `nazwa`, maszyna po `strefa` i `gniazdo`, sesja po `pid`+`start`, alarm po `id`, grupa po `rodzaj:nazwa`.

**Proces** — kicker „PROCES · DANACO-NEXUS”, h1 nazwa, lead: zdanie roli („To główny proces usługi danaco-nexus-api.service.” / „Proces jest
osierocony: katalog roboczy został usunięty.”). „W skrócie”: PID · Użytkownik · Stan (słowo, 8.2) · Działa od (czas i data) · Pamięć RAM · Swap ·
CPU teraz · CPU średnio 10 min (nowe) · Wątki (nowe). Sekcje: „Polecenie” (blok mono, `white-space: pre-wrap; overflow-wrap: anywhere`, tło
`--powierzchnia-2`, pełne polecenie do 1000 znaków), „Dlaczego jest na liście” (gdy `powod`), „Co się stanie po zakończeniu” (`skutek` albo
zdanie ogólne), „Gdzie działa”: Należy do (link), Katalog roboczy (nowe, mono), Rodzic (nowe: nazwa i PID; link, gdy rodzic jest w danych),
Procesy potomne (nowe, liczba). Akcja: „Zakończ proces” / „Zakończ rodzica” (martwy).

**Usługa** — kicker „USŁUGA · DANACO-NEXUS”, h1 jednostka, lead: opis (`opis`) + zdanie stanu („Działa od 4 godz.” / „Nie działa: przy ostatnim
uruchomieniu zakończyła się kodem błędu.”). „W skrócie”: Stan · Od kiedy · Główny proces (PID) · Pamięć · Restarty automatyczne · Uruchamiana przy
starcie systemu (tak/nie, z `autostart`) · Restart z tej strony (dozwolony / chroniona). Sekcje: „Co się dzieje” (`uwaga` po redakcji), „Ostatnie
zakończenie” (nowe: wynik, kod wyjścia, czas), „Uruchamiana przez” (nowe: wyzwalacze, np. `danaco-kosz-czysc.timer`), „Procesy usługi” (nowe
`procesy_lista` grupy: do 5 procesów z linkami), „Jak sprawdzić przyczynę” (stały tekst: „Dziennik usługi: `journalctl -u <jednostka> -n 50`”).
Akcja: „Uruchom ponownie”.

**Kontener** — kicker „KONTENER · DANACO-NEXUS”, h1 nazwa, lead stanu. „W skrócie”: Stan · Zdrowie · Od kiedy · Pamięć · Restarty · Kod wyjścia ·
Projekt. Sekcje: „Obraz” (mono), „Polecenie” (nowe), „Porty” (nowe), „Polityka ponownego uruchamiania” (nowe), „Ostatni błąd” (nowe: `blad`,
`oom`), „Procesy kontenera” (nowe `procesy_lista`), „Jak sprawdzić przyczynę”: `docker logs --tail 50 <nazwa>`. Akcja: gdy główny proces
kontenera jest w danych i ma `zakoncz-proces` — „Zakończ główny proces (zatrzyma kontener)”; inaczej zdanie: „Z tej strony nie można
zatrzymać ani uruchomić kontenera. Polecenie: `docker restart <nazwa>`.”

**Maszyna** — kicker „MASZYNA WIRTUALNA · DANACO-NEXUS”, h1 „Strefa windows, gniazdo 1”. „W skrócie”: Stan · Odpowiada · Sesja · Uruchomił · Rola ·
Od kiedy · Trwa · Bezczynna. Sekcja „Dlaczego podejrzewamy zawieszenie” (`powod_podejrzenia`). Akcja: „Zatrzymaj maszynę”.

**Sesja Claude** — kicker „SESJA CLAUDE · DANACO-NEXUS”, h1 nazwa sesji. „W skrócie”: Konto · Rodzaj · Wersja · Działa od · Ostatnia aktywność ·
Pamięć · CPU · Podprocesy · PID. Sekcje: „Katalog roboczy” (mono), „Dlaczego jest chroniona” (`blokada`) albo „Co się stanie po zakończeniu”
(`skutek`). Akcja: „Zakończ sesję” albo blokada z radą „Zakończ ją w aplikacji Claude”.

**Alarm** — kicker „ALARM · DANACO-NEXUS”, h1 = tekst alarmu (Plus Jakarta 300 w rozmiarze `.k-h2`, bo bywa długi), lead = „Co zrobić: <rada>”.
„W skrócie”: Poziom · Dotyczy (obszar) · Trwa od · Element (link). Sekcje: „Element, którego dotyczy” — skrót faktów elementu z przyciskiem jego
naprawy (ta sama akcja co na stronie elementu). Trasa elementu: `usluga`/`powiadomienie` → usługa `cel`; `kontener` → kontener; `proces` → proces
(PID `cel` wyszukany na listach); `maszyna` → maszyna; `sasiad` → strona serwera `cel`; `dysk` → Dyski; `pamiec` → Pamięć; `procesor` → Procesor;
`siec` → Sieć; `kosz` → Kosz.

**Grupa pamięci** — kicker „GRUPA PAMIĘCI · DANACO-NEXUS”, h1 nazwa. „W skrócie”: Rodzaj · Pamięć (+ udział) · Swap · Procesy. Sekcje: „Uwaga”
(zdanie `uwaga`), „Największe procesy grupy” (nowe `procesy_lista`), link do usługi/kontenera/sesji, gdy rodzaj na to pozwala.

### 7.5. Pomoc `#/pomoc`

≥ 1024 px spis rozdziałów po lewej (lista linków `#/pomoc/<rozdzial>`, aktywny jak w panelu obszarów), treść po prawej (`max-width: 68ch`).
Rozdziały i treść (z dzisiejszego `rysujPomoc`, po redakcji): **Jak czytać tę stronę** (pulpit → serwer → obszar → szczegóły, na żywo / z pliku),
**Kolory i znaczki** (próbki plakietek; zdanie: „Kolor nigdy nie jest jedyną informacją — zawsze towarzyszy mu słowo i kształt znaczka.”;
nazwy kolorów: zielony, bursztynowy, czerwony, niebieski, szary), **Naprawy i ryzyko**, **Słowniczek** (8.2), **Klawiatura** (`?` pomoc, Esc,
strzałki/Home/End w tabelach i wykresach, Alt+← wstecz).

---

## 8. Język

### 8.1. Zasady

1. Zdanie mówi, co się dzieje i co to znaczy dla właściciela; termin techniczny tylko z wyjaśnieniem przy pierwszym użyciu albo w słowniczku.
2. Bez potocyzmów i kalek: „wykrzacza się”, „pudełko”, „wisi na dysku”, „uzgodnienie”, „peer”, „zabiło”, „strażnik”.
3. Stan opisuje skutek, nie mechanizm: zamiast „jest w stanie awarii” — „nie działa: przy ostatnim uruchomieniu zakończyła się błędem”.
4. Etykiety interfejsu: rzeczownik albo czasownik w trybie rozkazującym, do trzech słów („Uruchom ponownie”, „Pokaż więcej”, „Wróć”).
5. Liczby z jednostką i polską odmianą (`mnoga()`); czasy względne („od 10 godz.”) z pełną datą w dymku.
6. Myślnik „ — ” w zdaniach z Pythona zastępujemy kropką albo dwukropkiem, gdy rozdziela dwa zdania.
7. Druga osoba liczby pojedynczej („Sprawdź”, „Twój komputer”) — tak jak dziś, konsekwentnie.

### 8.2. Słownik wiążący (etykiety)

| Było | Jest | Uwagi |
|---|---|---|
| Awaria (stan usługi, `awaria`) | **Błąd** | plakietka `krytyczne`; dymek: „Usługa zakończyła się błędem i nie działa.” |
| Awaria (ocena serwera) | **Wymaga reakcji** | |
| „jest w stanie awarii”, „zgłosiła awarię” | „nie działa”, „zakończyła się błędem” | alarmy i powiadomienia |
| Kto trzyma pamięć / Kto trzyma swap | Co zajmuje pamięć / Co zajmuje swap | |
| Dlaczego tu | Powód (w tabeli: pigułka roli/kategorii) | |
| Należy do | Należy do | zostaje; wartość bez `.service` i bez „(admin)” w nawiasie → „Sesja admin” |
| Reakcja (maszyny) | Odpowiada | |
| Ostatnie uzgodnienie / uzgodnienie | Ostatnia łączność | tunel |
| Peer | Urządzenie | |
| Inody, i-węzły | Miejsce na pliki | dymek wyjaśnia i-węzły |
| Wymiana stron | Przenoszenie do swapu | jednostka „stron/s” + przeliczenie MiB/s w dymku |
| PSI, oczekiwanie | Oczekiwanie na procesor / pamięć / dysk | |
| Zombie | Martwy proces (zombie) | |
| Wiszący | Czeka na dysk | etykieta; w słowniczku „proces wiszący” |
| Zapomniany | Zapomniany | zostaje, z definicją |
| Restartuje się (kontener) | Uruchamia się w pętli | |
| Chory (kontener) | Nie przechodzi kontroli | zdrowie: „Zdrowy” / „Nie przechodzi kontroli” / „Sprawdzanie” / „Bez kontroli” |
| Zakończ rodzica | Zakończ rodzica | zostaje |
| Stan procesu R/S/D/Z/T/I | Pracuje / Czeka / Czeka na dysk / Martwy / Zatrzymany / Bezczynny | |
| Jądro zabiło proces z braku pamięci | System zamknął program z braku pamięci | |
| Strażnik systemd | (opisowo) „przestała potwierdzać, że działa, więc systemd ją zatrzymał” | |
| Obszary (nazwy) | 4.3 | wiążące |

### 8.3. Teksty z Pythona do zmiany

Brzmienie ostateczne w `teksty-strony.md` (redaktor); tu kierunek i miejsca.

| Plik:wiersz | Dziś | Kierunek |
|---|---|---|
| `uslugi.py:24–31` `OPISY_WYNIKU` | „zakończyła się kodem błędu”, „uległa awarii (zrzut pamięci)”, „przestała odpowiadać strażnikowi systemd”, „została zabita z braku pamięci”, „nie dostała potrzebnych zasobów” | „zakończyła się błędem (kod wyjścia różny od 0)”, „przerwała pracę z powodu błędu programu (zapisano zrzut pamięci)”, „przestała potwierdzać, że działa, więc systemd ją zatrzymał”, „system zamknął ją z braku pamięci”, „nie mogła wystartować: brakowało pliku, katalogu albo uprawnień” |
| `uslugi.py:69–83` `_uwaga` | „Usługa {powod}; od tego czasu nie działa.”, „Usługa ciągle się restartuje — poprzedni start zakończył się błędem.” | „Usługa nie działa: przy ostatnim uruchomieniu {powod}.”, „Usługa uruchamia się w pętli: każdy start kończy się błędem.” |
| `alarmy.py:57–61` | „Usługa X zgłosiła awarię: …”, „…zgłosiła awarię, ale zanim wysłano powiadomienie, została uruchomiona ponownie.” | „Usługa X zakończyła się błędem: …”, „Usługa X zakończyła się błędem, ale systemd od razu uruchomił ją ponownie.” |
| `alarmy.py:139` | „Usługa X jest w stanie awarii. {uwaga}” | „Usługa X nie działa. {uwaga}” |
| `alarmy.py:97` | „Dostępna pamięć RAM: … — serwer może zacząć zabijać procesy.” | „Kończy się pamięć RAM: dostępne {proc} ({bajty}). Gdy zabraknie jej całkiem, system zacznie zamykać programy.” |
| `alarmy.py:101` | „System intensywnie wymienia strony ze swapem (…) — to oznacza zbyt mało pamięci.” | „Serwer stale przenosi dane między pamięcią a swapem ({n} stron/s). Brakuje pamięci RAM i programy zwalniają.” |
| `alarmy.py:111` | „Od rozruchu jądro zabiło N procesów z braku pamięci.” | „Od uruchomienia serwera system N razy zamknął program z braku pamięci.” |
| `alarmy.py:119–121` | „Procesy stoją, bo czekają na …” | „Programy czekają na {zasób} przez {proc} czasu (ostatnie 10 s).” |
| `alarmy.py:133` | „… — kolejka procesów czeka na swoją kolej.” | „Procesor jest przeciążony: na każdy wątek przypada średnio {x} programu gotowego do pracy.” |
| `alarmy.py:149–153` | „restartuje się bez przerwy”, „kontrola zdrowia kończy się błędem” | „uruchamia się w pętli”, „działa, ale nie przechodzi kontroli zdrowia” |
| `alarmy.py:168` | „wisi na dysku lub urządzeniu od ponad 10 sekund” | „czeka na dysk lub urządzenie dłużej niż 10 sekund” |
| `alarmy.py:188` | „Interfejs X — opis — powód.” | „Połączenie X ({opis}) {jest wyłączone / nie istnieje}.” |
| `procesy.py:416–475` | zdania blokad i skutków z „ — ” | dwa zdania zamiast myślnika; „Proces działa w kontenerze X; aplikacja w środku może przestać działać poprawnie.” → „Proces należy do kontenera X. Jego zakończenie może zakłócić działanie aplikacji w tym kontenerze.” |
| `akcje.py:414` | „…nie uruchomiła się po restarcie (awaria).” | „…nie uruchomiła się po restarcie. Sprawdź dziennik: journalctl -u X.” |
| `maszyny.py:15` | „…mogła zostać po awarii.” | „…mogła zostać po nieudanym zamknięciu.” |

Komentarze i docstringi z „awaria” w kodzie (`alarmy.py:1, 58, 203, 230`, `uslugi.py:91`) — poprawić przy okazji tych samych funkcji;
wartość kontraktu `"awaria"` i wzorzec `WZOR_POWIADOMIENIA` (dopasowuje tekst `danaco-powiadom`) **zostają**.

### 8.4. Nowe pole alarmu `rada` (teksty)

| Reguła (`alarmy.py`) | `rada` |
|---|---|
| dysk zajęty | „Zwolnij miejsce: usuń zbędne pliki. Skasowane poleceniem rm zajmują miejsce w koszu do najbliższego czyszczenia.” |
| inody | „Na dysku jest bardzo dużo małych plików. Usuń zbędne katalogi z plikami tymczasowymi lub pamięcią podręczną.” |
| pamięć dostępna, przenoszenie do swapu, oczekiwanie na pamięć | „Zakończ zbędne procesy z listy Pamięć › Największe procesy albo nieużywane sesje Claude.” |
| swap (informacja) | „Nic nie trzeba robić. Swap zwolni się, gdy programy znów użyją tych danych albo po ich ponownym uruchomieniu.” |
| oom | „Sprawdź, które programy zajmują najwięcej pamięci i czy któryś nie rośnie bez końca.” |
| oczekiwanie na procesor, obciążenie | „Sprawdź Procesor › Najbardziej zajęte procesy. Jeśli to chwilowe zadanie, wystarczy poczekać.” |
| oczekiwanie na dysk | „Sprawdź, czy trwa duże kopiowanie albo kopia zapasowa. Jeśli nie, przejrzyj procesy czekające na dysk.” |
| usługa nie działa (stała) | „Uruchom usługę ponownie na jej stronie. Jeśli znów się zatrzyma, przyczyna jest w dzienniku: journalctl -u {jednostka} -n 50.” |
| usługa nie działa (z harmonogramu lub jednorazowa) | „Nie trzeba jej uruchamiać ręcznie — harmonogram zrobi to sam. Jeśli błąd się powtarza, sprawdź dziennik: journalctl -u {jednostka}.” |
| usługa uruchamia się w pętli | „Restart nie pomoże, dopóki przyczyna nie zostanie usunięta. Sprawdź dziennik: journalctl -u {jednostka} -n 50.” |
| usługa włączona, a stoi | „Uruchom ją ponownie na jej stronie.” |
| kontener w pętli / nie przechodzi kontroli | „Sprawdź dziennik kontenera: docker logs --tail 50 {nazwa}.” |
| kontener zakończony z błędem | „Jeśli kontener powinien działać, uruchom go: docker start {nazwa}. Jeśli to zadanie jednorazowe, sprawdź dziennik i usuń kontener.” |
| martwy proces | „Zwykle nic nie trzeba robić: martwy wpis nie zajmuje zasobów i zniknie po zakończeniu rodzica.” |
| osierocony | „Jeśli nie jest potrzebny, zakończ go na jego stronie.” |
| czeka na dysk | „Tego procesu nie da się zakończyć. Sprawdź dysk i zamontowane udziały sieciowe.” |
| zapomniany | „Upewnij się, że nikt z niego nie korzysta, i zakończ go.” |
| zatrzymany | „Wznów go w terminalu, w którym został zatrzymany, albo zakończ.” |
| maszyna nie odpowiada | „Zatrzymaj maszynę na jej stronie. Wyniki pracy z tej maszyny zostaną utracone.” |
| interfejs publiczny | „Serwer nie ma połączenia z internetem. Sprawdź sieć w konsoli awaryjnej dostawcy (OVH).” |
| vRack / tunel / serwer w tunelu | „Serwery łączą się teraz zapasowo przez SSH. Sprawdź tunel danaco-vrack na obu serwerach.” |
| komputer właściciela | „Nic nie trzeba robić.” |
| drugi serwer | „Sprawdź, czy drugi serwer działa i czy działa na nim usługa danaco-diagnostic.” |
| monitoring sieci | „Zobacz szczegóły sprawdzenia w obszarze Sieć.” |
| kosz | „Nic nie trzeba robić: kosz opróżni się sam {czas}.” |
| powiadomienie | „Usługa działa ponownie. Jeśli to się powtarza, sprawdź dziennik: journalctl -u {jednostka}.” |

---

## 9. Kroje, zasoby, budżet, CSP

### 9.1. Wybór i licencje

| Krój | Pliki (kopia witryny, bajty bez zmian) | Rozmiar | Licencja i potwierdzenie | Rola |
|---|---|---|---|---|
| Plus Jakarta Sans (zmienny, wght 200–800) | `plus-jakarta-sans-variable-latin.woff2`, `…-latin-ext.woff2` | 27 348 + 21 728 B | SIL OFL 1.1 — `/danaco/programy/zasoby/web/kroje/google/ofl/plusjakartasans/OFL.txt`; w pliku URL licencji | nagłówki, duże liczby |
| Manrope (zmienny, wght 200–800, ma `tnum`) | `manrope-variable-latin.woff2`, `…-latin-ext.woff2` | 24 836 + 15 120 B | SIL OFL 1.1 — `…/google/ofl/manrope/OFL.txt` | treść, tabele, przyciski, liczby |
| DM Sans (zmienny, wght 100–1000) | `dm-sans-variable-latin.woff2`, `…-latin-ext.woff2` | 36 932 + 18 228 B | SIL OFL 1.1 — `…/google/ofl/dmsans/OFL.txt` | etykiety wersalikami, nawigacja |

Sprawdzone `fontTools`: wariant `latin` ma A–Z, cyfry i „ó/Ó”; `latin-ext` ma „ąćęłńśźż ĄĆĘŁŃŚŹŻ” i **nie ma** podstawowej łaciny, więc oba pliki
każdego kroju są potrzebne i muszą mieć `unicode-range` (bez niego przeglądarka użyje tylko ostatniej deklaracji). Znaki „…”, „„”, „−”, „·” są
w wariantach `latin`; strzałek „→” (U+2192) nie ma w żadnym — strzałki rysujemy SVG. OFL wymaga dołączenia licencji przy redystrybucji: pliki
`OFL.txt` trafiają do repozytorium obok krojów, a nad deklaracjami `@font-face` stoi komentarz z prawami autorskimi i nazwą licencji.

Odrzucone: General Sans (D6), Brinnan Black (D7), Fraunces (D8).

### 9.2. Deklaracje

```css
/* Plus Jakarta Sans — Copyright 2020 The Plus Jakarta Sans Project Authors; Manrope — Copyright 2019 The Manrope Project Authors;
   DM Sans — Copyright 2014 The DM Sans Project Authors. SIL Open Font License 1.1 (pliki licencji w app/szablon/zasoby). */
@font-face { font-family: "Plus Jakarta Sans"; font-style: normal; font-weight: 200 800; font-display: swap;
  src: url("zasob:plus-jakarta-sans-variable-latin-ext.woff2") format("woff2");
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF; }
@font-face { font-family: "Plus Jakarta Sans"; font-style: normal; font-weight: 200 800; font-display: swap;
  src: url("zasob:plus-jakarta-sans-variable-latin.woff2") format("woff2");
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
/* Manrope: te same dwa bloki z font-weight: 200 800; DM Sans: z font-weight: 100 1000. */
```

Zakresy `unicode-range` pobrane z `fonts.googleapis.com/css2` (te same podzbiory co pliki witryny).

### 9.3. Mechanizm osadzania (`strona.py`)

- Nowy katalog `app/szablon/zasoby/` (z `README.md` według standardu katalogów): 6 plików `.woff2`, `licencja-plus-jakarta-sans.txt`,
  `licencja-manrope.txt`, `licencja-dm-sans.txt` (kopie `OFL.txt`), `logo-jasny-motyw.png` (480 × 80, 5 948 B), `logo-ciemny-motyw.png`
  (480 × 80, 3 269 B), `znak-64.png` (64 × 62, 1 741 B — ikona karty), `motyw-szewron.png` (kopia `assets/img/motif/deco.png`, 9 620 B).
  Trzy pierwsze obrazy są gotowe w `dokumentacja/interfejs/zasoby/` (zmniejszone z `assets/img/logo/horizontal.png`, `logo_h_white.png`,
  `primary-mark.png`, paleta 96 kolorów).
- W szablonie odwołania mają postać `zasob:<plik>` (w `url(...)` w stylu, w `src` obrazów i w `href` ikony karty).
- `strona.wygeneruj()`: przed liczeniem skrótów zamienia każde `zasob:([a-z0-9-]+\.(woff2|png))` na `data:font/woff2;base64,…` /
  `data:image/png;base64,…` (pliki z `Path(sciezka_szablonu).parent / "zasoby"`, czytane raz i trzymane w pamięci procesu); brak pliku →
  `ValueError("Szablon strony jest uszkodzony: brak zasobu <plik>.")`. Skrót `style-src` liczony z treści stylu **po** zamianie.
- `zbuduj_polityke()`: dochodzi `"font-src data:"` (po `img-src data:`). W szablonie początkowa polityka w `<meta>` też dostaje `font-src data:`.
- Testy `test_strona.py`: (1) wynik nie zawiera `zasob:`; (2) każdy plik z `zasoby/` użyty w szablonie istnieje; (3) polityka zawiera
  `font-src data:`; (4) rozmiar wyniku dla `stan_probny` < 1 200 000 B; (5) test „poza stanem i polityką szablon zostaje bez zmian” porównuje
  także po zamianie zasobów (funkcja pomocnicza zamienia `data:` z powrotem albo porównuje na szablonie po `wstaw_zasoby`).

### 9.4. Budżet rozmiaru

| Składnik | Dziś | Po zmianie (szacunek) |
|---|---|---|
| CSS + JS szablonu | 224 KB | 250–290 KB (router i widoki +, sekcje i okno pomocy −) |
| Kroje (base64) | 0 | 192 KB (144 192 B surowo) |
| Obrazy (base64): logo ×2, znak, szewron | 1 KB (SVG ikony) | 28 KB |
| Osadzony stan (produkcja 04.10, 22:25) | 129 KB | 150–175 KB (pola z rozdz. 10) |
| **Razem** | **353 KB** | **≈ 620–690 KB**, limit 1 200 KB |

Gdyby wynik przekroczył 1 000 KB, pierwszy do usunięcia jest DM Sans (−74 KB; jego role przejmuje Manrope 600), potem `motyw-szewron.png` (−13 KB).

### 9.5. Polityka treści po zmianie

```
default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; img-src data:; font-src data:;
connect-src 'self' <adresy_strony>; base-uri 'none'; form-action 'none'
```

Konsekwencje dla kodu: żadnych atrybutów `style="…"` w HTML ani `setAttribute("style", …)` (test już tego pilnuje); dynamiczne wartości tylko
przez `element.style.setProperty(...)` (CSSOM, dozwolone). Animacje i przejścia wyłącznie w jedynym `<style>`.

---

## 10. Dane potrzebne podstronom

Zasada: tylko dane, które usługa już ma w pamięci podczas zbierania (koszt ≈ 0) i które są potrzebne na stronie szczegółów. Wszystkie pola
dopisuje się do rozdziału „Stan i API” w `README.md`; `wersja_kontraktu` zostaje `1` (uzupełnienie), strona radzi sobie z ich brakiem
(pole nieobecne = sekcja ukryta).

| Pole | Gdzie (moduł) | Skąd | Koszt | Decyzja |
|---|---|---|---|---|
| `polecenie_pelne` (≤ 1000 znaków, zamaskowane) | proces, `procesy.do_slownika` | `p.argv` przez `oczysc_polecenie(argv, maks=1000)` (nowy parametr, domyślnie 200) | tylko eksportowane procesy (~60 na serwer), +20–40 KB stanu | **tak** |
| `katalog_roboczy` (≤ 300 znaków) | proces | `p.cwd` już czytane w `odczytaj_proces` | 0 | **tak** |
| `ppid`, `rodzic_nazwa` | proces | `p.ppid`, `po_pid` | 0 | **tak** |
| `watki` | proces | `p.watki` (z `/proc/<pid>/stat`) | 0 | **tak** |
| `potomne` (liczba) | proces | zliczenie `ppid` w `tabela` (jedna mapa na próbkę) | O(n) raz na próbkę | **tak** |
| `cpu_10min_proc` | proces | `p.cpu_10min` | 0 | **tak** |
| `rola` (`glowny-uslugi`, `czesc-uslugi`, `glowny-kontenera`, `w-kontenerze`, `glowny-maszyny`, `w-maszynie`, `sesja-claude`, `zbedny`, `zwykly`) | proces, `_skutek_i_ryzyko` | gałęzie już istnieją | 0 | **tak** (zastępuje parsowanie zdań) |
| `blokada_rodzaj` (`watek-jadra`, `pierwszy-proces`, `diagnostyka`, `usluga-chroniona`, `zombie`, `stan-d`, `sesja-aktywna`) | proces, `ocen_zakonczenie` | gałęzie już istnieją | 0 | **tak** (zastępuje `etykietaBlokady()` z `includes`) |
| `wynik`, `kod_wyjscia`, `zakonczono`, `uruchomiono`, `wyzwalacze`, `typ`, `restart_polityka` | usługa, `uslugi._usluga` | dopisać `ExecMainStatus`, `ExecMainCode`, `ExecMainExitTimestamp`, `ExecMainStartTimestamp`, `Restart` do `WLASCIWOSCI` (to samo wywołanie `systemctl show`) | 0 dodatkowych wywołań | **tak** |
| `procesy_lista` (do 5: `pid`, `start`, `nazwa`, `pamiec_b`, `swap_b`, `cpu_proc`) | grupa pamięci, `procesy._grupy` | członkowie grupy już policzeni | ~+8 KB stanu | **tak** |
| `porty`, `restart_polityka`, `utworzono`, `oom`, `blad`, `polecenie` (zamaskowane, ≤ 300) | kontener, `kontenery._kontener` | `/containers/<id>/json` już pobierane | 0 | **tak** |
| `id` (stabilny klucz `obszar:klucz:poziom`), `rada` | alarm, `alarmy.Zbieracz.dodaj` | `pelny_klucz` już liczony; `rada` — tekst reguły (8.4) | 0 | **tak** (bez `id` nie ma trwałego adresu alarmu) |
| historia napraw | — | istniejące `GET /api/akcje/dziennik` | 1 żądanie przy wejściu na widok | **tak** (bez zmian w usłudze) |
| ostatnie wpisy dziennika usługi (`journalctl -u`) | — | nowe wywołanie na żądanie | wywołanie na każdą usługę lub nowy punkt API | **nie** — wpisy mogą zawierać sekrety, a stan czyta każda strona w tunelu (README, „Bezpieczeństwo”); zamiast tego podpowiedź polecenia |
| dziennik kontenera (`docker logs`) | — | API Dockera | jw. | **nie** (jw.) |
| pełne drzewo procesów | — | cała tabela procesów | +200–400 KB stanu | **nie** — wystarczą rodzic i liczba potomnych |
| historia zużycia pojedynczego procesu | — | pamięć usługi na każdy proces | rośnie z liczbą procesów | **nie** |
| otwarte pliki i gniazda procesu | — | przejście po `/proc/<pid>/fd` | kosztowne, wymaga roota przy każdej próbce | **nie** |
| zajętość katalogów na dysku (`du`) | — | przejście po dysku | bardzo kosztowne | **nie** |

---

## 11. Kod strony: struktura dla wykonawcy

- **HTML** (`<body>`): `a.pomin` → `svg.symbole` (ikony; dochodzą: `i-szewron-podwojny` (`M6 6l6 6-6 6M13 6l6 6-6 6`), `i-strzalka` (`M5 12h14M13 6l6 6-6 6`),
  `i-strzalka-wstecz`, `i-menu`, `i-lupa`) → `header#gora` → `div#baner` → `main#tresc > div#widok` → `footer#stopka` → `dialog#okno-akcji` →
  `div#dymek` → `div#powiadomienia` → `div#ogloszenie.tylko-czytnik[aria-live=polite]` → `noscript` → `script#stan-poczatkowy` → `script#program`.
  `dialog#okno-pomocy` znika (pomoc jest widokiem).
- **JS** (jeden IIFE, nazwy po polsku bez znaków diakrytycznych, jak dziś):
  - trasy: `rozbierzAdres(hash)` → `{ widok, serwer, obszar, podwidok, id }`; budowniczy `adresPulpitu()`, `adresSerwera(n)`, `adresObszaru(n, o, pod)`,
    `adresProcesu(n, p)`, `adresUslugi(n, j)`, `adresKontenera(n, k)`, `adresMaszyny(n, strefa, gniazdo)`, `adresSesji(n, s)`, `adresAlarmu(n, a)`,
    `adresGrupy(n, g)`, `adresPomocy(r)`; `glebokosc(trasa)`; `nawiguj(adres)`; obsługa `hashchange` i przechwytywania kliknięć (4.2).
  - widoki: `WIDOKI = { pulpit, serwer, obszar, proces, usluga, kontener, maszyna, sesja, alarm, grupa, pomoc, brak }`; każdy zwraca
    `{ tytul, okruszki, kicker, naglowek, lead, skrot, statystyki, tresc }`; `rysujWidok()` składa pasmo i treść i woła `uzgodnijZawartosc(#widok, …)`.
  - obszary: `OBSZARY = [{ id, tytul, funkcja, fakt }]` — obecne `sekcjaX(ctx)` przerobione na `obszarX(ctx)` zwracające
    `{ statystyki, tresc, podsumowanie, znacznik }`; `fakt(ctx)` daje zdanie kafelka (7.2).
  - komponenty: `naglowekStrony()`, `kartaSkrotu()`, `statystyki()`, `kafelekSerwera()`, `kafelekObszaru()`, `kartaAlarmu()`, `panelObszarow()`,
    `panelAkcji()`, `tabela(opcje)` (kolumny z `priorytet`, `etykieta`; komórki z `data-etykieta`; `linkWiersza`), `listaStopniowa(opcje)`
    (zastępuje `tabelaZLimitem`), `filtry()` (dzisiejsze `paskiFiltrow` z licznikami), `plakietka()`, `przyciskAkcji()`.
  - zostają bez zmian logiki: formatowanie, `h`/`s`/`ikona`, uzgadnianie, dymki, `normalizujSiatki` (z pomijaniem ukrytych komórek),
    `normalizujPrzegladanie`, okno akcji, połączenie i cykl, motyw.
  - usuwane: `karta()`, `zbudujPanel()`, `elementSekcji()`, `nawigacja()`, `przejdzDoSekcji()`, `aktualizujBiezacaSekcje()`, nasłuch `scroll`
    (zostaje tylko przełączanie klasy `przewiniety` nagłówka), `rysujPomoc()`/`otworzPomoc()` jako okno, `etykietaBlokady()` (po wdrożeniu `blokada_rodzaj`).
  - pamięć widoku: `app.ui = { filtry, listy, siatki, wstega, wykresy, przegladanie, ostatnioWidziane: Map, kierunek }`.
- **CSS**: kolejność bloków: tokeny (5.1) → kroje (9.2) → podstawy → nagłówek → pasmo → statystyki → kafelki → panel obszarów → tabela i tryb kart
  → lista stopniowa → filtry → plakietki → przyciski → alarmy → okno → dymki/powiadomienia/baner → wykresy → stopka → przejścia → media
  (`pointer: coarse`, `prefers-reduced-motion`, `forced-colors`). Klasy po polsku (jak dziś).

---

## 12. Responsywność — wymagania na szerokościach kontrolnych

| Szerokość | Nagłówek | Pasmo | Pulpit | Serwer | Obszar | Szczegóły | Tabele |
|---|---|---|---|---|---|---|---|
| 400 | logo 26 px, plakietka skrócona, 3 przyciski ikon (Odśwież, Motyw, Menu) | jedna kolumna, „W skrócie” pod lead | kafelki 1 kol., mierniki 2 × 2 | statystyki 2 kol., kafelki obszarów 1 kol. | przycisk „Obszary serwera” | jedna kolumna, akcja pod pasmem | tryb kart |
| 820 | logo 26 px, przyciski ikon, Menu | jedna kolumna | kafelki 2 kol. | statystyki 4 kol., kafelki 2 kol. | rząd zawijanych pigułek obszarów | jedna kolumna | P1+P2 (P3 przy ≥ 760 px kontenera) |
| 1366 | pełna nawigacja | dwie kolumny | 2 kol. | kafelki 4 kol. | panel 264 px + treść ≈ 945 px | 1fr + 360 px | P1–P3 |
| 1920 | pełna nawigacja | dwie kolumny, treść do 1560 px | 2 kol. | kafelki 5 kol. | panel + treść ≈ 1100 px | 1fr + 360 px | P1–P4 |

Na każdej z tych szerokości: `document.documentElement.scrollWidth === innerWidth` i dla każdej `.tabela-opakowanie`
`scrollWidth <= clientWidth + 1`; kolumna akcji w pełni widoczna (prawa krawędź przycisku ≤ prawej krawędzi tabeli).

---

## 13. Testy i kryteria odbioru

1. `PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app` — zielone, w tym nowe testy z 9.3 i testy
   nowych pól (rozdz. 10) w `test_procesy.py`, `test_uslugi.py`, `test_kontenery.py`, `test_alarmy.py`.
2. `app/testy/stan_probny.py` uzupełniony o nowe pola i o przypadki: proces z poleceniem 900 znaków, usługa z `wynik: "exit-code"` i wyzwalaczem
   `.timer`, kontener z portami, 45 procesów w `najwieksze` (sprawdzenie kroków „Pokaż więcej”), alarm z `id` i `rada`.
3. `scenariusze.cjs` przepisane na trasy; nowe scenariusze:
   - każda trasa z 4.1 otwiera się z `file://` i na żywo (atrapa `stub-api.cjs` + `GET /api/akcje/dziennik`), bez błędów konsoli i naruszeń CSP;
   - przejście pulpit → serwer → Usługi → usługa → „wstecz” ×3 wraca na pulpit, a powrót do Usług przywraca przewinięcie, filtr i liczbę
     pokazanych wierszy;
   - brak poziomego przewijania i pełna widoczność kolumny akcji (12) na 400, 820, 1366, 1920 dla: pulpitu, serwera, Usług, Pamięć/procesy,
     Procesów, Sesji, szczegółów procesu z długim poleceniem;
   - „Pokaż więcej”: 10 → 30 → „Pokaż wszystkie (45)” → 45 → „Zwiń do 10”; licznik zgodny; fokus na pierwszym nowym wierszu;
   - kroje: `document.fonts.check('600 16px Manrope')`, `'300 40px "Plus Jakarta Sans"'`, `'600 12px "DM Sans"'` → `true`, a w tekście
     „Zażółć gęślą jaźń” wszystkie znaki z kroju (porównanie szerokości z czcionką zastępczą);
   - motyw jasny i ciemny, `prefers-reduced-motion: reduce` (brak animacji widoku), axe-core bez naruszeń poziomu A/AA na pulpicie, serwerze,
     obszarze i szczegółach;
   - wszystkie obecne scenariusze okna naprawy (błędy, wygaśnięcie, ponowienie, restart serwera z nazwą) — uruchamiane ze stron szczegółów i Napraw;
   - element znikający między odświeżeniami (atrapa usuwa proces) → komunikat „Tego procesu już nie ma…” bez błędu.
4. Zrzuty kontrolne (Playwright) pulpitu, serwera, Usług, szczegółów usługi i procesu w 400 i 1366, oba motywy — obejrzane i porównane
   ze zrzutami wzoru (`zrzuty/wzor-*.png`): kicker, h1, karty, przyciski, tabela, stopka zgodne z rozdz. 2.4.
5. Rozmiar `index.html` ze stanem próbnym i produkcyjnym (odczyt `/danaco-diagnostic/index.html` tylko do pomiaru) < 1 200 000 B.
6. W interfejsie nie występuje słowo „awaria” (scenariusz przeszukuje `document.body.innerText` na wszystkich trasach).

---

## 14. Ryzyka i obserwacje

- **Container queries** (`@container`) wymagają Chrome 105+, Firefox 110+, Safari 16+. Starsza przeglądarka pokaże wszystkie kolumny
  z `overflow-x: auto` — zostawić `@supports not (container-type: inline-size) { .tabela-opakowanie { overflow-x: auto; } }` jako zabezpieczenie.
- `history.replaceState(state, "")` bez URL działa na `file://`; zmiana adresu wyłącznie przez `location.hash`/`location.replace` — nie używać
  `pushState` z URL (4.2).
- Plik otwierany z dysku K: ma źródło `null`; kroje i obrazy są w `data:`, więc nie zależą od źródła.
- Równoległa praca redaktora (`teksty-strony.md`): nazwy obszarów i etykiety stanów z 8.2 są wiążące dla struktury; przy rozbieżności w brzmieniu
  zdań wygrywa tekst redaktora, przy rozbieżności terminu — ten słownik (do rozstrzygnięcia przez główną sesję).
- Poza zakresem: witryna danaco-group.pl przy 400 px przewija się poziomo (467 px) i ma zgniecione logo — usterka strony firmowej do zgłoszenia
  jej opiekunom.
- Pola z rozdz. 10 zwiększają stan o 25–45 KB; przy kolejnych rozszerzeniach warto rozważyć osobny punkt API szczegółów pobierany na żądanie.
