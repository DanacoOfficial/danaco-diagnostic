// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { FRESHNESS_STATES } from "../../common/labels.js";
import { ROZDZIALY_POMOCY, adresPomocy } from "../../common/routes.js";
import { ROUTE_LIST, TOPICS, topicLabelOfRoute } from "../../common/route-registry.js";
import { ryzykoPlakietka } from "../../common/for-areas.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";

/* ---------- Pomoc: rozdziały jako karty strony (`page-tabs`), sekcje (`section`), fakty (`fact-list`) i tabela napraw (`data-table`) ----------
   Adresy bez zmian: #/pomoc (wszystkie rozdziały) i #/pomoc/<rozdział>. Opis skrótów powstaje z rejestru tras (dziesięć zakładek nawigacji): `g` + cyfra 1–9 albo 0 to zakładka,
   `g` + litera to jedna z najczęstszych stron (dziś 18). Strona jest w programie głównym, bo pomoc ma działać także bez połączenia z usługą. */
const HELP_LABELS = { title: "Pomoc", kicker: topicLabelOfRoute("help"), all: "Wszystkie", tabs: "Rozdziały pomocy", repair: "Czynność", what: "Co robi", risk: "Ryzyko", undo: "Cofnięcie", topic: "Zakładka", page: "Strona", keys: "Skrót" };
const HELP_RISK_NAMES = { niskie: "Niskie", srednie: "Średnie", wysokie: "Wysokie" };
const HELP_LEAD ="Objaśnienie kolorów, poziomów ryzyka, napraw, pojęć i obsługi z klawiatury.";

function helpKey(text) {
  return h("kbd", { klasa: "help-key" }, text);
}

function helpKeys(...keys) {
  return h("span", { klasa: "help-keys" }, keys.map((key, index) => [index ? " " : null, helpKey(key)]));
}

/* Skróty „g”: cyfry to zakładki menu (TOPICS), litery to strony z rejestru, które mają `shortcut`; kolejność alfabetyczna po literze. */
export function helpShortcutTopics() {
  return TOPICS.map((topic) => ({ id: "topic-" + topic.shortcut, label: helpKeys("g", topic.shortcut), value: topic.label }));
}

export function helpShortcutPages() {
  return ROUTE_LIST.filter((route) => route.shortcut && route.pattern !== null)
    .sort((a, b) => (a.shortcut < b.shortcut ? -1 : 1))
    .map((route) => ({ id: "page-" + route.shortcut, label: helpKeys("g", route.shortcut), value: route.menu && route.menu.label ? route.menu.label : String(route.title) }));
}

function helpParagraphs(...texts) {
  return texts.map((text, index) => h("p", { klucz: "p|" + index }, text));
}

/* Napraw nie ma w rejestrze: lista jest tekstem pomocy (nazwa, skutek, ryzyko, możliwość cofnięcia). */
const HELP_REPAIRS = [
  ["end-process", "Zakończ proces", "Kończy jeden proces: najpierw prosi go o zamknięcie, po 10 sekundach wymusza.", "niskie", "Nie da się cofnąć. Ryzyko zależy od procesu: niskie dla zbędnych, średnie dla zwykłych, wysokie dla głównych procesów usług, kontenerów i maszyn."],
  ["restart-service", "Uruchom ponownie (usługa)", "Zatrzymuje usługę i uruchamia ją od nowa; na kilka sekund przestaje odpowiadać.", "srednie", "Usługa wraca do pracy sama."],
  ["drop-cache", "Zwolnij pamięć podręczną", "Opróżnia pamięć podręczną plików; programy nie są przerywane.", "niskie", "Nie ma czego cofać."],
  ["run-task", "Uruchom zadanie teraz", "Uruchamia zadanie zaplanowane od razu, poza harmonogramem; działa pod nadzorem systemu i kończy się, nawet gdy zamkniesz stronę.", "niskie", "Nie da się go zatrzymać z tej strony. Ryzyko jest średnie dla kopii zapasowych i czyszczenia kosza."],
  ["toggle-task", "Włącz albo wyłącz zadanie", "Włącza albo wyłącza timer zadania zaplanowanego: wyłączone zadanie nie uruchamia się samo.", "srednie", "Można je włączyć z powrotem. Wyłączenie zadania krytycznego (kosz, kopie, certyfikaty, system, kontrole) ma w oknie potwierdzenia opis skutku."],
  ["stop-machine", "Zatrzymaj maszynę", "Wymusza zatrzymanie maszyny wirtualnej; jej sesja i zawartość znikają.", "srednie", "Nie da się cofnąć. Ryzyko jest niskie, gdy maszyna się zawiesiła."],
  ["restore-access", "Przywróć dostęp", "W obszarze Dostęp: naprawia tylko różnice z zapamiętanym wzorcem (brakujące klucze logowania, pliki ustawień SSH, tunel). Obcych kluczy nie usuwa.", "srednie", "Przy błędzie wracają poprzednie pliki."],
  ["install-security", "Zainstaluj poprawki bezpieczeństwa", "W obszarze Aktualizacje instaluje w tle poprawki bezpieczeństwa; usługi nie są przy tym uruchamiane ponownie.", "niskie", "Nie da się cofnąć."],
  ["install-all", "Zainstaluj wszystkie", "W obszarze Aktualizacje instaluje w tle wszystkie czekające aktualizacje; niczego nie usuwa.", "srednie", "Nie da się cofnąć."],
  ["mute-alarm", "Wycisz alarm", "Wyłącza na wybrany czas (1 godzinę, 4 godziny, 24 godziny albo do jutra rana) e-maile i powiadomienia na telefon o jednym alarmie krytycznym. Alarm zostaje na liście z dopiskiem „wyciszony” i czasem końca; w jego karcie można zdjąć wyciszenie.", "srednie", "Dopóki wyciszenie trwa, o krytycznym problemie nie przyjdzie wiadomość. Wygasa samo albo można je zdjąć w każdej chwili."],
  ["restart-server", "Uruchom serwer ponownie", "Uruchamia cały serwer ponownie; wszystko, co działa, zostaje przerwane na kilka minut.", "wysokie", "Nie da się cofnąć."],
  ["veeam-job-start", "Uruchom kopię zapasową", "Uruchamia zadanie kopii Veeam poza harmonogramem; obciąża dyski i łącze, a na czas kopii agent robi migawkę dysku. Skutek sprawdza się później: sesja ma zakończyć się stanem Success (do 2 godzin).", "srednie", "Nie da się cofnąć z tej strony (powstaje nowy punkt przywracania). Trwającą kopię można przerwać w panelu kopii OVH."],
  ["veeam-difference-storage-create", "Załóż katalog migawek", "Zakłada brakujący katalog pamięci różnicowej kopii; pusty katalog nie wpływa na inne programy.", "niskie", "Cofa ją naprawa „Usuń katalog migawek”."],
  ["veeam-difference-storage-remove", "Usuń katalog migawek", "Usuwa pusty katalog pamięci różnicowej, założony wcześniejszą naprawą.", "niskie", "Katalog można założyć ponownie naprawą „Załóż katalog migawek”."],
  ["zombie-reap", "Odbierz proces zakończony", "Prosi program nadrzędny o odebranie zakończonego procesu (zwykły sygnał SIGCHLD). Taki proces nie zajmuje pamięci ani procesora, tylko wpis w tablicy procesów. Gdy sygnał nie pomoże, można przygotować zakończenie programu nadrzędnego.", "niskie", "Nie ma czego cofać."],
  ["io-throttle", "Ogranicz zapis na dysk", "Ogranicza zapis procesu, który najbardziej obciąża dysk: dostaje klasę I/O „idle” albo jego jednostka limit MiB/s. Niczego nie zatrzymuje. Skutek sprawdza się przez wskaźnik obciążenia dysku, który ma spaść poniżej progu na 60 sekund.", "niskie", "Cofa ją „Cofnij ograniczenie zapisu”: wraca zapisana wcześniej klasa albo limity."],
  ["disk-cleanup-run", "Sprzątanie pamięci podręcznych", "Pokazuje plan i usuwa pliki starsze niż okres ochrony z pamięci podręcznych, przez kosz. Miejsce wraca dopiero po opróżnieniu kosza. Ryzyko jest niskie dla jednego obszaru, a średnie dla wszystkich obszarów albo gdy plan obejmuje Docker lub polecenia narzędzi.", "niskie", "Pliki w koszu przywraca „Cofnij sprzątanie” (do opróżnienia kosza, do 48 godzin). Docker i polecenia narzędzi nie wracają."],
  ["trash-empty", "Opróżnij kosz", "Opróżnia kosz na stałe. Przy krytycznie pełnym dysku proponowana, gdy kosz ma ponad 10 GiB.", "wysokie", "Nie da się cofnąć. Usunięte pliki trzeba odtworzyć z kopii zapasowej."],
  ["config-deploy-area", "Wdróż obszar konfiguracji", "Kopiuje pliki obszaru z repozytorium konfiguracji na serwer, zakłada dowiązania, włącza jednostki i sprawdza składnię (sudoers, ssh, fstab, systemd, Caddy). Usług nie uruchamia ponownie. Wymaga potwierdzenia hasłem.", "wysokie", "Cofnięcie przywraca pliki z kopii zapisanej przed wdrożeniem; pliki zmienione po wdrożeniu pomija."],
].map(([id, name, what, risk, undo]) => ({ id, name, what, risk, undo }));

const HELP_GLOSSARY = [
  ["Proces", "Uruchomiony program. Jeden program może składać się z wielu procesów."],
  ["Proces zakończony, nieodebrany (zombie)", OPISY.procesy.zombie],
  ["Proces pozostawiony po sesji", OPISY.procesy.sieroty],
  ["Proces czekający na dysk", OPISY.procesy.wiszace],
  ["Proces bezczynny po próbach", OPISY.procesy.zapomniane],
  ["Proces wstrzymany", OPISY.procesy.zatrzymane],
  ["Pozostałość po sesji", OPISY.stanyGrup.pozostalosc],
  ["Ważność usługi", OPISY.kolumny.uslugi.waznosc],
  ["Program nadrzędny", OPISY.procesy.nadrzedny],
  ["Pamięć podręczna", OPISY.zasoby.ramPodreczna],
  ["Pamięć zapasowa (swap)", OPISY.zasoby.swapZajety],
  ["Obciążenie", OPISY.zasoby.obciazenie],
  ["Oczekiwanie programów", OPISY.zasoby.oczekiwanie],
  ["Usługa", OPISY.sekcje.uslugi],
  ["Zadanie zaplanowane (timer)", OPISY.zadania.sekcja],
  ["Kontener", OPISY.sekcje.kontenery],
  ["Kontrola działania kontenera", OPISY.kolumny.kontenery.zdrowie],
  ["Limit liczby plików (i-węzły)", OPISY.kolumny.dyski.pliki],
  ["Maszyna wirtualna", OPISY.sekcje.maszyny],
  ["vRack OVH i tunel danaco-vrack", OPISY.sekcje.siec],
  ["GiB, MiB", "Jednostki pamięci i dysków: 1 GiB to 1024 MiB, czyli około 1,07 GB."],
].map(([term, text], index) => ({ id: "term-" + index, label: term, value: text }));

const HELP_KEYBOARD = [
  [helpKeys("Tab"), "Przechodzi między linkami, przyciskami i tabelami; Shift+Tab wraca."],
  [helpKeys("↑", "↓", "Home", "End"), "Poruszają się po tabelach, wykresach, wstędze ostatniej godziny i liczbach na górze strony; PageUp i PageDown przewijają tabelę o 10 wierszy."],
  [helpKeys("Enter"), "Na nazwie w tabeli otwiera szczegóły."],
  [helpKeys("Alt", "←"), "„Wstecz” na górze każdej strony wraca do poprzedniej strony programu z tym samym przewinięciem i filtrami; po wejściu z linku, e-maila albo powiadomienia prowadzi do strony nadrzędnej."],
  [helpKeys("u"), "Przechodzi do strony nadrzędnej."],
  [helpKeys("r"), "Odświeża bieżącą stronę (jak przycisk ⟳ w jej prawym górnym rogu)."],
  [helpKeys("[", "]"), "Przełączają karty strony."],
  [helpKeys("Ctrl", "K"), "Paleta: szuka we wszystkich stronach programu; to droga do stron bez skrótu."],
  [helpKeys("?"), "Otwiera listę skrótów z rejestru stron; z niej przejdziesz do tej pomocy."],
  [helpKeys("Esc"), "Zamyka okno, panel stron albo podpowiedź."],
  [helpKeys("Ctrl", "Shift", "Spacja"), "Włącza i kończy rozmowę głosową z asystentem (zwinięty asystent otwiera okno głosowe). Skróty działają też w polu pytania, ale nie w terminalu, bo te klawisze trafiają tam do powłoki."],
  [helpKeys("Ctrl", "Alt", "Spacja"), "W trakcie rozmowy wycisza mikrofon i włącza go z powrotem. Esc w czasie czytania odpowiedzi przerywa czytanie, a rozmowa trwa dalej; w edytorze plików Esc nie przerywa czytania."],
  [helpKeys("Ctrl", "Alt", "P"), "Otwiera i zamyka pasek na wierzchu: małe okno rozmowy głosowej, które zostaje nad innymi programami (Edge i Chrome na komputerze). W pasku działają te same skróty rozmowy, a przycisk ze strzałką wraca do karty programu."],
].map(([keys, text], index) => ({ id: "key-" + index, label: keys, value: text }));

function helpReading() {
  const states = FRESHNESS_STATES;
  return [
    ...helpParagraphs(
      "Strona pokazuje stan serwerów Danaco. Zaczynasz od pulpitu ze wszystkimi serwerami i listą tego, co wymaga uwagi. Kafelek serwera prowadzi do jego strony, a stamtąd wchodzisz w obszary: alarmy, procesor, pamięć, dyski, usługi i pozostałe. Nazwa procesu, usługi, kontenera czy sesji na liście prowadzi do jej szczegółów.",
      "Ścieżka nad tytułem pokazuje, gdzie jesteś, i pozwala wrócić wyżej. Działa też przycisk „wstecz” przeglądarki: przywraca przewinięcie, filtry i rozwinięte listy.",
      "Przy tytule każdej strony widać świeżość odczytu. Gdy strona łączy się z usługą diagnostyki, jest tam „" + states.current + "”, a dane odświeżają się co 5 sekund. Bez połączenia widać „" + states.offline + "”: strona pokazuje ostatnie pobrane dane, a naprawy są wyłączone.",
      "Najedź kursorem na przycisk, kolumnę, kolor albo liczbę, żeby zobaczyć opis: co to jest, co zrobi i jakie ma skutki. Na telefonie dotknij elementu, żeby zobaczyć opis; dotknij ponownie, żeby go schować."),
    factList({ key: "stany-odczytu", label: "Stany odczytu", items: [
      { id: "current", label: states.current, value: "Dane z usługi, pobrane przed chwilą i odświeżane samoczynnie." },
      { id: "manual", label: states.manual, value: "Odczyt na żądanie: strona pobiera go przyciskiem ⟳, a nie sama." },
      { id: "stale", label: states.stale, value: "Odczyt starszy niż 3 minuty; zbieranie danych mogło się zatrzymać." },
      { id: "offline", label: states.offline, value: "Strona nie łączy się z usługą; widać ostatnie pobrane dane." },
    ] }),
  ];
}

function helpColors() {
  const states = [
    ["ok", "W normie", OPISY.stany.ocena.ok], ["uwaga", "Uwaga", OPISY.stany.ocena.uwaga], ["krytyczne", "Krytyczne", OPISY.stany.ocena.krytyczne],
    ["info", "Informacja", "Informacja bez pilności."], ["neutralna", "Neutralne", "Stan neutralny, bez oceny, np. wyłączona maszyna."],
  ];
  return [
    factList({ key: "kolory", label: "Kolory i znaczki", items: states.map(([level, text, hint]) => ({ id: level, label: text, value: hint, state: { level, text } })) }),
    ...helpParagraphs(
      "Zielony oznacza stan prawidłowy, bursztynowy wymaga uwagi, czerwony wymaga reakcji, niebieski to zwykła informacja, a szary stan neutralny. Kolor nigdy nie jest jedyną informacją — zawsze towarzyszy mu słowo i kształt znaczka (kółko z haczykiem, trójkąt, ośmiokąt).",
      "Żółty z logo Danaco Group jest tylko akcentem wyglądu i nigdy nie oznacza stanu."),
  ];
}

/* Stany pozycji kolejki napraw: te same nazwy i poziomy co w Centrum napraw (`repair-queue-model.js`; zgodność sprawdza test modelu). */
export const HELP_QUEUE_STATES = [
  ["ready", "Gotowa", "info", "Naprawa jest przygotowana i czeka na Twoje zatwierdzenie. Nic nie zostało zmienione na serwerze."],
  ["approved", "Zatwierdzona", "uwaga", "Naprawa jest zatwierdzona; usługa ponownie sprawdza cel i ją wykonuje."],
  ["running", "W toku", "uwaga", "Naprawa została wykonana; usługa sprawdza, czy przyniosła skutek."],
  ["verified", "Zweryfikowana", "ok", "Naprawa została wykonana i skutek potwierdziły wszystkie kontrole."],
  ["failed", "Nieudana", "krytyczne", "Naprawa nie przyniosła skutku albo się nie udała. Powód jest w szczegółach pozycji."],
  ["reverted", "Cofnięta", "neutralna", "Naprawa została cofnięta."],
  ["withdrawn", "Wycofana", "neutralna", "Naprawa została wycofana: problem zniknął, minął czas przygotowania, cel się zmienił albo ją odrzucono."],
];

function helpQueue() {
  return section({ key: "pomoc-kolejka", level: "h3", title: "Kolejka napraw za zgodą", collapsible: true },
    h("div", { klasa: "help-akapity", klucz: "akapity" }, helpParagraphs(
      "Na serwerze z włączoną kolejką system sam wykrywa problem i przygotowuje naprawę, ale żadnej nie wykonuje bez Twojej zgody. Przygotowane naprawy są w Centrum napraw, w tabeli „Do zatwierdzenia”; Pulpit pokazuje ich liczbę. Każda ma polecenie, kontrole skutku, sposób cofnięcia i ryzyko. Do zatwierdzenia nic nie zmienia się na serwerze.",
      "„Zatwierdź” otwiera okno skutków z poleceniem, kontrolami, cofnięciem i ryzykiem. „Zatwierdź zaznaczone” zatwierdza kilka napraw jednym oknem; naprawy o wysokim ryzyku zatwierdza się tylko osobno. „Odrzuć” wycofuje przygotowaną naprawę.",
      "Po wykonaniu usługa sprawdza skutek: naprawa jest „W toku”, dopóki kontrole nie potwierdzą skutku, potem „Zweryfikowana” albo „Nieudana”. Nieudana naprawa daje alarm krytyczny. Wynik kontroli jest w kolumnie „Weryfikacja” tabeli „W toku i ostatnie”. „Cofnij” przy naprawie zweryfikowanej albo nieudanej wykonuje cofnięcie z planu, o ile naprawa je ma.",
      "Blok „Wymaga decyzji” wymienia problemy, dla których nie ma bezpiecznej naprawy, z powodem: brak uprawnień, brak procesu, który wolno zakończyć, ta sama przyczyna po nieudanej naprawie, wdrożenie dotyczące innego serwera albo odmowa przy zatwierdzaniu. Nie ma tam przycisków, bo to nie naprawa. Sekcja „Co jest przygotowywane” włącza i wyłącza poszczególne przygotowania na serwerze; wyłączenie niczego nie wykonuje.")),
    section({ key: "pomoc-stany-kolejki", level: "h3", title: "Stany naprawy w kolejce", collapsible: true, collapsed: true },
      factList({ key: "stany-kolejki", label: "Stany naprawy w kolejce", items: HELP_QUEUE_STATES.map(([id, text, level, hint]) => ({ id, label: text, value: hint, state: { level, text } })) })));
}

function helpRepairs() {
  const table = dataTable({
    key: "pomoc-naprawy", label: "Naprawy i ryzyko", rows: HELP_REPAIRS, rowLabel: (row) => row.name, emptyText: "Brak napraw.",
    columns: [
      { id: "name", label: HELP_LABELS.repair, priority: 1, main: true, sortable: true, value: (row) => row.name },
      { id: "risk", label: HELP_LABELS.risk, priority: 1, value: (row) => row.risk, render: (row) => ryzykoPlakietka(row.risk, HELP_RISK_NAMES[row.risk]) },
      { id: "what", label: HELP_LABELS.what, priority: 2, value: (row) => row.what },
      { id: "undo", label: HELP_LABELS.undo, priority: 3, value: (row) => row.undo },
    ],
  });
  return [
    section({ key: "pomoc-logowanie", level: "h3", title: "Logowanie i potwierdzanie napraw", collapsible: true, collapsed: true }, ...helpParagraphs("Logowanie ma dwa kroki: hasło właściciela, a potem twarz lub odcisk palca (Windows Hello) albo kod z e-maila. Po zalogowaniu działa wszystko, także naprawy, bez kolejnych haseł. Po godzinie bez żadnego kliknięcia albo po zamknięciu karty trzeba zalogować się ponownie; kłódka u góry strony wylogowuje od razu. Każdą naprawę potwierdzasz w oknie, w którym zobaczysz, co się stanie, jakie jest ryzyko i czy da się to cofnąć. Hasło jest sprawdzane na serwerze naprawczym (tym, który wydaje polecenia), nie jest zapisywane i nie trafia do dziennika. Po pięciu błędnych hasłach z rzędu logowanie hasłem blokuje się do czasu ustawienia nowego hasła linkiem z e-maila albo przez „Nie pamiętam hasła”. Każda naprawa trafia do dziennika.")),
    helpQueue(),
    section({ key: "pomoc-czynnosci", level: "h3", title: "Czynności i ryzyko", subtitle: "Naprawy wykonywane z kart alarmów i stron obszarów oraz przygotowywane w kolejce." }, table),
    section({ key: "pomoc-poziomy-ryzyka", level: "h3", title: "Poziomy ryzyka", collapsible: true, collapsed: true },
      factList({ key: "poziomy-ryzyka", label: "Poziomy ryzyka", items: ["niskie", "srednie", "wysokie"].map((level) => ({ id: level, label: ryzykoPlakietka(level), value: OPISY.ryzyko[level] })) })),
  ];
}

function helpKeyboard() {
  const topics = helpShortcutTopics();
  const pages = helpShortcutPages();
  return [
    factList({ key: "klawisze", label: "Klawiatura", items: HELP_KEYBOARD }),
    section({ key: "pomoc-skroty-g", level: "h3", title: "Skróty „g”",
      subtitle: "Klawisz g, a po nim cyfra 1–9 albo 0 przechodzi do zakładki; po nim litera przechodzi do jednej z " + pages.length + " najczęstszych stron. Nie działają w polach tekstowych." },
    factList({ key: "skroty-zakladki", label: "Zakładki: g i cyfra", items: topics }),
    factList({ key: "skroty-strony", label: "Strony: g i litera", items: pages })),
  ];
}

const HELP_CONTENT = {
  czytanie: helpReading, kolory: helpColors, naprawy: helpRepairs,
  slowniczek: () => [factList({ key: "slowniczek", label: "Słowniczek", items: HELP_GLOSSARY })],
  klawiatura: helpKeyboard,
};

function helpTabs(active) {
  const items = [{ id: "wszystkie", label: HELP_LABELS.all, address: adresPomocy(null) }].concat(ROZDZIALY_POMOCY.map((chapter) => ({ id: chapter.id, label: chapter.tytul, address: adresPomocy(chapter.id) })));
  return { label: HELP_LABELS.tabs, active: active || "wszystkie", items };
}

export function widokPomoc(t) {
  const chapters = t.rozdzial ? ROZDZIALY_POMOCY.filter((chapter) => chapter.id === t.rozdzial) : ROZDZIALY_POMOCY;
  return {
    tytul: HELP_LABELS.title, freshness: false, refresh: false, kicker: HELP_LABELS.kicker, h1: HELP_LABELS.title, lead: HELP_LEAD,
    tabs: helpTabs(t.rozdzial),
    tresc: [h("div", { klasa: "help-content", klucz: "pomoc|" + (t.rozdzial || "wszystkie"), "data-widok": "help" },
      // Widok „Wszystkie”: rozdziały są zwijanymi sekcjami (otwarty tylko pierwszy), a każdy rozdział ma własną kartę z pełną treścią.
      chapters.map((chapter, index) => section({ key: "pomoc-" + chapter.id, title: chapter.tytul, collapsible: !t.rozdzial, collapsed: !t.rozdzial && index > 0 },
        h("div", { klasa: "help-tresc", klucz: "tresc|" + chapter.id }, HELP_CONTENT[chapter.id]()))))],
  };
}
