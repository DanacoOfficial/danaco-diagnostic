import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { ROZDZIALY_POMOCY, adresPomocy } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";

/* ---------- Pomoc i brak strony ---------- */
function trescPomocy(rozdzial) {
  const naprawa = (nazwa, opis, ryzyko, cofniecie) => [h("dt", null, nazwa), h("dd", null, opis + " " + cofniecie + " ", ryzykoPlakietka(ryzyko))];
  const czesci = {
    czytanie: [
      h("p", null, "Strona pokazuje stan serwerów Danaco. Zaczynasz od pulpitu ze wszystkimi serwerami i listą tego, co wymaga uwagi. Kafelek serwera prowadzi do jego strony, a stamtąd wchodzisz w obszary: alarmy, procesor, pamięć, dyski, usługi i pozostałe. Nazwa procesu, usługi, kontenera czy sesji na liście prowadzi do jej szczegółów."),
      h("p", null, "Ścieżka nad tytułem pokazuje, gdzie jesteś, i pozwala wrócić wyżej. Działa też przycisk „wstecz” przeglądarki: przywraca przewinięcie, filtry i rozwinięte listy."),
      h("p", null, "Gdy strona łączy się z usługą diagnostyki, u góry widać „Na żywo”, a dane odświeżają się co 5 sekund. Bez połączenia strona pokazuje ostatnie pobrane dane, a naprawy są wyłączone."),
      h("p", null, "Najedź kursorem na przycisk, kolumnę, kolor albo liczbę, żeby zobaczyć opis: co to jest, co zrobi i jakie ma skutki. Na telefonie dotknij elementu, żeby zobaczyć opis; dotknij ponownie, żeby go schować."),
    ],
    kolory: [
      h("div", { klasa: "plakietka-probki" }, plakietka("ok", "W normie", OPISY.stany.ocena.ok), plakietka("uwaga", "Uwaga", OPISY.stany.ocena.uwaga), plakietka("krytyczne", "Krytyczne", OPISY.stany.ocena.krytyczne), plakietka("info", "Informacja", "Informacja bez pilności."), plakietka("neutralna", "Neutralne", "Stan neutralny, bez oceny, np. wyłączona maszyna.")),
      h("p", null, "Zielony oznacza stan prawidłowy, bursztynowy wymaga uwagi, czerwony wymaga reakcji, niebieski to zwykła informacja, a szary stan neutralny. Kolor nigdy nie jest jedyną informacją — zawsze towarzyszy mu słowo i kształt znaczka (kółko z haczykiem, trójkąt, ośmiokąt)."),
      h("p", null, "Żółty z logo Danaco Group jest tylko akcentem wyglądu i nigdy nie oznacza stanu."),
    ],
    naprawy: [
      h("p", null, "Logowanie ma dwa kroki: hasło właściciela, a potem twarz lub odcisk palca (Windows Hello) albo kod z e-maila. Po zalogowaniu działa wszystko, także naprawy, bez kolejnych haseł. Po godzinie bez żadnego kliknięcia albo po zamknięciu karty trzeba zalogować się ponownie; kłódka u góry strony wylogowuje od razu. Każdą naprawę potwierdzasz w oknie, w którym zobaczysz, co się stanie, jakie jest ryzyko i czy da się to cofnąć. Hasło jest sprawdzane na serwerze naprawczym (tym, który wydaje polecenia), nie jest zapisywane i nie trafia do dziennika. Po pięciu błędnych hasłach z rzędu logowanie hasłem blokuje się do czasu ustawienia nowego hasła linkiem z e-maila albo przez „Nie pamiętam hasła”. Każda naprawa trafia do dziennika."),
      h("dl", { klasa: "pomoc-slownik" },
        naprawa("Zakończ proces", "Kończy jeden proces: najpierw prosi go o zamknięcie, po 10 sekundach wymusza.", "niskie", "Nie da się cofnąć. Ryzyko zależy od procesu: niskie dla zbędnych, średnie dla zwykłych, wysokie dla głównych procesów usług, kontenerów i maszyn."),
        naprawa("Uruchom ponownie (usługa)", "Zatrzymuje usługę i uruchamia ją od nowa; na kilka sekund przestaje odpowiadać.", "srednie", "Usługa wraca do pracy sama."),
        naprawa("Zwolnij pamięć podręczną", "Opróżnia pamięć podręczną plików; programy nie są przerywane.", "niskie", "Nie ma czego cofać."),
        naprawa("Uruchom zadanie teraz", "Uruchamia zadanie zaplanowane od razu, poza harmonogramem; działa pod nadzorem systemu i kończy się, nawet gdy zamkniesz stronę.", "niskie", "Nie da się go zatrzymać z tej strony. Ryzyko jest średnie dla kopii zapasowych i czyszczenia kosza."),
        naprawa("Włącz albo wyłącz zadanie", "Włącza albo wyłącza timer zadania zaplanowanego: wyłączone zadanie nie uruchamia się samo.", "srednie", "Można je włączyć z powrotem. Wyłączenie zadania krytycznego (kosz, kopie, certyfikaty, system, kontrole) ma w oknie potwierdzenia opis skutku."),
        naprawa("Zatrzymaj maszynę", "Wymusza zatrzymanie maszyny wirtualnej; jej sesja i zawartość znikają.", "srednie", "Nie da się cofnąć. Ryzyko jest niskie, gdy maszyna się zawiesiła."),
        naprawa("Przywróć dostęp", "W obszarze Dostęp: naprawia tylko różnice z zapamiętanym wzorcem (brakujące klucze logowania, pliki ustawień SSH, tunel). Obcych kluczy nie usuwa.", "srednie", "Przy błędzie wracają poprzednie pliki."),
        naprawa("Zainstaluj poprawki bezpieczeństwa", "W obszarze Aktualizacje instaluje w tle poprawki bezpieczeństwa; usługi nie są przy tym uruchamiane ponownie.", "niskie", "Nie da się cofnąć."),
        naprawa("Zainstaluj wszystkie", "W obszarze Aktualizacje instaluje w tle wszystkie czekające aktualizacje; niczego nie usuwa.", "srednie", "Nie da się cofnąć."),
        naprawa("Wycisz alarm", "Wyłącza na wybrany czas (1 godzinę, 4 godziny, 24 godziny albo do jutra rana) e-maile i powiadomienia na telefon o jednym alarmie krytycznym. Alarm zostaje na liście z dopiskiem „wyciszony” i czasem końca; w jego karcie można zdjąć wyciszenie.", "srednie", "Dopóki wyciszenie trwa, o krytycznym problemie nie przyjdzie wiadomość. Wygasa samo albo można je zdjąć w każdej chwili."),
        naprawa("Uruchom serwer ponownie", "Uruchamia cały serwer ponownie; wszystko, co działa, zostaje przerwane na kilka minut.", "wysokie", "Nie da się cofnąć.")),
      h("div", { klasa: "plakietka-probki" }, ryzykoPlakietka("niskie"), ryzykoPlakietka("srednie"), ryzykoPlakietka("wysokie")),
      h("p", null, OPISY.ryzyko.niskie), h("p", null, OPISY.ryzyko.srednie), h("p", null, OPISY.ryzyko.wysokie),
    ],
    slowniczek: [h("dl", { klasa: "pomoc-slownik" },
      h("dt", null, "Proces"), h("dd", null, "Uruchomiony program. Jeden program może składać się z wielu procesów."),
      h("dt", null, "Proces zakończony, nieodebrany (zombie)"), h("dd", null, OPISY.procesy.zombie),
      h("dt", null, "Proces pozostawiony po sesji"), h("dd", null, OPISY.procesy.sieroty),
      h("dt", null, "Proces czekający na dysk"), h("dd", null, OPISY.procesy.wiszace),
      h("dt", null, "Proces bezczynny po próbach"), h("dd", null, OPISY.procesy.zapomniane),
      h("dt", null, "Proces wstrzymany"), h("dd", null, OPISY.procesy.zatrzymane),
      h("dt", null, "Pozostałość po sesji"), h("dd", null, OPISY.stanyGrup.pozostalosc),
      h("dt", null, "Ważność usługi"), h("dd", null, OPISY.kolumny.uslugi.waznosc),
      h("dt", null, "Program nadrzędny"), h("dd", null, OPISY.procesy.nadrzedny),
      h("dt", null, "Pamięć podręczna"), h("dd", null, OPISY.zasoby.ramPodreczna),
      h("dt", null, "Pamięć zapasowa (swap)"), h("dd", null, OPISY.zasoby.swapZajety),
      h("dt", null, "Obciążenie"), h("dd", null, OPISY.zasoby.obciazenie),
      h("dt", null, "Oczekiwanie programów"), h("dd", null, OPISY.zasoby.oczekiwanie),
      h("dt", null, "Usługa"), h("dd", null, OPISY.sekcje.uslugi),
      h("dt", null, "Zadanie zaplanowane (timer)"), h("dd", null, OPISY.zadania.sekcja),
      h("dt", null, "Kontener"), h("dd", null, OPISY.sekcje.kontenery),
      h("dt", null, "Kontrola działania kontenera"), h("dd", null, OPISY.kolumny.kontenery.zdrowie),
      h("dt", null, "Limit liczby plików (i-węzły)"), h("dd", null, OPISY.kolumny.dyski.pliki),
      h("dt", null, "Maszyna wirtualna"), h("dd", null, OPISY.sekcje.maszyny),
      h("dt", null, "vRack OVH i tunel danaco-vrack"), h("dd", null, OPISY.sekcje.siec),
      h("dt", null, "GiB, MiB"), h("dd", null, "Jednostki pamięci i dysków: 1 GiB to 1024 MiB, czyli około 1,07 GB."))],
    klawiatura: [h("ul", { klasa: "pomoc-proste" },
      h("li", null, "Tab przechodzi między linkami, przyciskami i tabelami; Shift+Tab wraca."),
      h("li", null, "Strzałki, Home i End poruszają się po tabelach, wykresach, wstędze ostatniej godziny i liczbach na górze strony; PageUp i PageDown przewijają tabelę o 10 wierszy."),
      h("li", null, "Enter na nazwie w tabeli otwiera szczegóły."),
      h("li", null, "Przycisk „Wstecz” na górze każdej strony (skrót Alt+strzałka w lewo) wraca do poprzedniej strony programu z tym samym przewinięciem i filtrami; po wejściu z linku, e-maila albo powiadomienia prowadzi do strony nadrzędnej. Klawisz u przechodzi do strony nadrzędnej."),
      h("li", null, "Klawisz r odświeża bieżącą stronę (jak przycisk ⟳ w jej prawym górnym rogu), a [ i ] przełączają karty strony. Klawisz g, a po nim cyfra 1–7 albo litera, przechodzi do tematu albo strony (pełna lista: znak zapytania)."),
      h("li", null, "W górnym pasku strzałka w dół na temacie otwiera panel ze wszystkimi stronami, a Enter przechodzi do głównej strony tematu. Przycisk z trzema kreskami też otwiera panel, a Tab przechodzi po jego pozycjach."),
      h("li", null, "Znak zapytania (?) otwiera tę pomoc, a Esc zamyka okno, panel stron albo podpowiedź."),
      h("li", null, "Ctrl+Shift+Spacja włącza i kończy rozmowę głosową z asystentem (zwinięty asystent otwiera okno głosowe), a Ctrl+Alt+Spacja w trakcie rozmowy wycisza mikrofon i włącza go z powrotem. Esc w czasie czytania odpowiedzi przerywa czytanie, a rozmowa trwa dalej. Skróty działają też w polu pytania, ale nie w terminalu, bo te klawisze trafiają tam do powłoki; w edytorze plików Esc nie przerywa czytania."),
      h("li", null, "Ctrl+Alt+P otwiera i zamyka pasek na wierzchu: małe okno rozmowy głosowej, które zostaje nad innymi programami (Edge i Chrome na komputerze). W pasku działają te same skróty rozmowy, a przycisk ze strzałką wraca do karty programu."))],
  };
  const lista = rozdzial ? ROZDZIALY_POMOCY.filter((r) => r.id === rozdzial) : ROZDZIALY_POMOCY;
  return lista.map((r) => blok({ klucz: "pomoc-" + r.id, tytul: r.tytul, klasaTytulu: "k-h2" }, h("div", { klasa: "pomoc-tresc" }, czesci[r.id])));
}

export function widokPomoc(t) {
  const rozdzial = ROZDZIALY_POMOCY.find((r) => r.id === t.rozdzial);
  return {
    tytul: "Pomoc", freshness: false, refresh: false,
    kicker: "Pomoc", h1: rozdzial ? rozdzial.tytul : "Jak czytać tę stronę", lead: "Objaśnienie kolorów, poziomów ryzyka, napraw, pojęć i obsługi z klawiatury.",
    uklad: "pomoc",
    panel: h("nav", { klasa: "obszary pomoc-obszary", "aria-label": "Rozdziały pomocy", klucz: "rozdzialy" },
      h("ul", { klasa: "obszary-lista obszary-lista-pomocy" }, [{ id: null, tytul: "Wszystkie rozdziały" }].concat(ROZDZIALY_POMOCY).map((r) => h("li", { klucz: "rozdzial|" + r.id },
        h("a", { klasa: "obszary-link", href: adresPomocy(r.id), "aria-current": (t.rozdzial || null) === r.id ? "page" : null }, r.tytul))))),
    tresc: trescPomocy(t.rozdzial),
  };
}
