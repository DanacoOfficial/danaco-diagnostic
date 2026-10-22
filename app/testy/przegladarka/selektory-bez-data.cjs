// Selektory elementów, których komponent nie ma jeszcze atrybutu `data-*` (zasada etapu D: testy przeglądarkowe szukają po `data-*`, nie po klasach).
// Każdy wpis to selektor `:is([<proponowany atrybut>], .<dotychczasowa klasa>)`: test działa przed dodaniem atrybutu (klasa) i po nim (atrybut).
// Zgłoszenia do właścicieli komponentów (plik, element, atrybut) są w `robocze/etap-d/d6/wynik.md`; po dodaniu atrybutu wpis zastępuje się samym `[atrybut]`.
// Testy odwołują się do wpisów przez `BEZ_DATA.<klucz>`; w stronie (`page.evaluate`, `waitForFunction`) ten sam obiekt jest dostępny jako `window.BEZ_DATA` (`wstrzyknijBezData`).
// Klasy bibliotek zewnętrznych (CodeMirror: `.cm-*`) i klasy narzędziowe stylu (`.tylko-czytnik`, `.mono`, `.przycisk-niebezpieczny`) są kontraktem, nie zgłoszeniem.
"use strict";

/* [klucz, część, plik:wiersz komponentu, element, atrybut (z wartością, gdy potrzebna), dotychczasowe klasy] */
const DEFINICJE = [
  ["stronaAkcje", "D-1", "komponenty/page-header/page-header.js:60", "div z akcjami strony (przycisk główny i „Więcej”)", "data-strona-akcje", ["naglowek-strony-akcje"]],
  ["okruszki", "D-1", "komponenty/page-header/page-header.js:16", "nav okruszków", "data-okruszki", ["naglowek-strony-okruszki"]],
  ["skrot", "D-1", "komponenty/page-header/page-header.js:24", "aside „W skrócie”", "data-skrot", ["naglowek-strony-skrot"]],
  ["stronaNaglowek", "D-1", "komponenty/page-header/page-header.js:76", "div pasma nagłówka strony", "data-strona-naglowek", ["naglowek-strony"]],
  ["kicker", "D-1", "komponenty/page-header/page-header.js:69", "p nadtytułu", "data-kicker", ["k-kicker"]],
  ["opakowanie", "D-1", "komponenty/page-header/page-header.js:77", "div wnętrza pasma nagłówka (wyznacza lewą krawędź treści)", "data-opakowanie", ["opakowanie"]],
  ["panelAkcji", "D-1", "komponenty/panel-akcji/panel-akcji.js:11", "section „Co możesz zrobić”", "data-panel-akcji", ["panel-akcji"]],
  ["uwagaNaprawy", "D-1", "komponenty/panel-akcji/panel-akcji.js:21; wspolne/dla-obszarow.js:44", "komunikat o wyłączonych naprawach", "data-uwaga-naprawy", ["komunikat-uwaga-naprawy"]],
  ["naprawaOcena", "D-1", "komponenty/okno-naprawy/okno-naprawy.js:222", "blok oceny akcji w oknie naprawy", "data-ocena-akcji", ["okno-naprawy-ocena-akcji"]],
  ["naprawaRyzyko", "D-1", "wspolne/dla-obszarow.js:39", "plakietka ryzyka w ocenie akcji", "data-ryzyko-naprawy", ["okno-naprawy-ryzyko"]],
  ["dziennikBledu", "D-1", "komponenty/okno-naprawy/okno-naprawy.js:264", "blok dziennika błędu w oknie naprawy", "data-dziennik-bledu", ["dziennik-bledu"]],
  ["plakietka", "D-1", "komponenty/plakietka/plakietka.js:8", "span plakietki", "data-plakietka", ["plakietka"]],
  ["plakietkaOk", "D-1", "komponenty/plakietka/plakietka.js:8", "span plakietki, poziom ok", 'data-plakietka="ok"', ["plakietka-ok"]],
  ["plakietkaUwaga", "D-1", "komponenty/plakietka/plakietka.js:8", "span plakietki, poziom uwaga", 'data-plakietka="uwaga"', ["plakietka-uwaga"]],
  ["plakietkaKrytyczne", "D-1", "komponenty/plakietka/plakietka.js:8", "span plakietki, poziom krytyczne", 'data-plakietka="krytyczne"', ["plakietka-krytyczne"]],
  ["stanTekst", "D-1", "komponenty/stan-polaczenia/stan-polaczenia.js:48", "span z napisem stanu połączenia", "data-stan-tekst", ["plakietka-tekst"]],
  ["znacznikLiczby", "D-1", "komponenty/naglowek/naglowek.js:76", "span znacznika liczby (zakładki i panel stron)", "data-znacznik", ["naglowek-znacznik-liczby"]],
  ["panelLink", "D-1", "komponenty/panel-nawigacji/panel-nawigacji.js:55", "a pozycji panelu stron", "data-panel-link", ["panel-nawigacji-link"]],
  ["panelLinkGora", "D-1", "komponenty/panel-nawigacji/panel-nawigacji.js:56", "span z nazwą pozycji panelu", "data-panel-link-nazwa", ["panel-nawigacji-link-gora"]],
  ["panelLinkOpis", "D-1", "komponenty/panel-nawigacji/panel-nawigacji.js:57", "span z opisem pozycji panelu", "data-panel-link-opis", ["panel-nawigacji-link-opis"]],
  ["panelSerwerNazwa", "D-1", "komponenty/panel-nawigacji/panel-nawigacji.js:74", "span z nazwą serwera w wyborze serwera", "data-serwer-nazwa", ["panel-nawigacji-serwer-nazwa"]],
  ["panelTematLink", "D-1", "komponenty/panel-nawigacji/panel-nawigacji.js:108", "a nagłówka zakładki w panelu", "data-temat-link", ["panel-nawigacji-temat-link"]],
  ["panelTematPrzycisk", "D-1", "komponenty/panel-nawigacji/panel-nawigacji.js:106", "button nagłówka zakładki (akordeon na telefonie)", "data-temat-przycisk", ["panel-nawigacji-temat-przycisk"]],
  ["faktTekst", "D-1", "komponenty/fact-list/fact-list.js:17", "span z wartością faktu", "data-fact-text", ["fact-text"]],
  ["faktPodpowiedz", "D-1", "komponenty/fact-list/fact-list.js:21", "span z podpowiedzią faktu", "data-fact-hint", ["fact-hint"]],
  ["filtrPusty", "D-1", "komponenty/filter-list/filter-list.js:63", "p stanu „nic nie pasuje”", "data-filter-empty", ["filter-list-empty"]],
  ["filtrWidoczne", "D-1", "komponenty/filter-list/filter-list.js:58", "p „Widoczne N z M”", "data-filter-shown", ["filter-list-shown"]],
  ["panelTytul", "D-1", "komponenty/detail-panel/detail-panel.js:66", "tytuł panelu szczegółów", "data-panel-title", ["detail-panel-title"]],
  ["sekcjaTytul", "D-1", "komponenty/section/section.js:24", "tytuł sekcji", "data-section-title", ["section-title"]],
  ["sekcjaNaglowek", "D-1", "komponenty/section/section.js:47", "nagłówek sekcji (tytuł i narzędzia)", "data-section-header", ["section-header", "section-heading"]],
  ["pageTabs", "D-1", "komponenty/page-tabs/page-tabs.js:10", "nav kart strony", "data-page-tabs", ["page-tabs"]],
  ["nazwaWiersza", "D-1", "komponenty/tabela/tabela.js:235", "a nazwy wiersza", "data-nazwa-wiersza", ["tabela-nazwa-wiersza"]],
  ["wierszPusty", "D-1", "komponenty/tabela/tabela.js:185", "tr stanu pustego tabeli", "data-wiersz-pusty", ["tabela-wiersz-pusty"]],
  ["komorkaGlowna", "D-1", "komponenty/tabela/tabela.js:116", "th/td kolumny głównej", "data-glowna", ["tabela-komorka-glowna"]],
  ["kolAkcja", "D-1", "komponenty/tabela/tabela.js:116", "th/td kolumny działań", "data-kol-akcja", ["tabela-kol-akcja"]],
  ["tabelaOpakowanie", "D-1", "komponenty/tabela/tabela.js:187", "div opakowania tabeli", "data-tabela-opakowanie", ["tabela-opakowanie"]],
  ["przyciskBlokada", "D-1", "komponenty/przycisk/przycisk.js:48", "przycisk wyłączony z powodem", "data-blokada", ["przycisk-blokada"]],
  ["ladowanie", "D-1", "komponenty/ladowanie/ladowanie.css (klasa nadawana w komponentach widoków)", "wskaźnik ładowania", "data-ladowanie", ["ladowanie"]],
  ["komunikat", "D-1", "komponenty/komunikat/komunikat.js:5", "div komunikatu", "data-komunikat", ["komunikat"]],
  ["komunikatKrytyczne", "D-1", "komponenty/komunikat/komunikat.js:5", "div komunikatu, poziom krytyczne", 'data-komunikat="krytyczne"', ["komunikat-krytyczne"]],
  ["wykresLinia3", "D-1", "komponenty/wykres/wykres.js:40", "polyline trzeciej serii wykresu", "data-seria=\"3\"", ["wykres-linia-3"]],
  ["wykresLegenda", "D-1", "komponenty/wykres/wykres.js:109", "div legendy wykresu", "data-legenda", ["wykres-legenda"]],
  ["wykresAwaria", "D-1", "komponenty/wykres/wykres.js:47", "line sprawdzenia bez odpowiedzi", "data-awaria", ["wykres-awaria"]],
  ["oknoTresc", "D-1", "komponenty/confirm/confirm.js:79 (też edytor/edytor.js:196, kosz/trash-view.js:261 w D-2, maszyny/maszyny.js:224 w D-4)", "div treści okna", "data-okno-tresc", ["okno-tresc"]],
  ["oknoStopka", "D-1", "komponenty/confirm/confirm.js:84 (też edytor/edytor.js:197, kosz/trash-view.js:265 w D-2, maszyny/maszyny.js:227 w D-4)", "div stopki okna", "data-okno-stopka", ["okno-stopka"]],
  ["oknoSukces", "D-2", "komponenty/eksplorator/eksplorator-widok.js:415; komponenty/file-editor/file-editor.js:559,582; komponenty/kosz/trash-view.js:381", "p komunikatu o powodzeniu (przy błędzie ta sama klasa ma `[role=alert]`)", 'data-komunikat="ok"', ["okno-sukces"]],
  ["poleBlad", "D-2", "komponenty/cloud/cloud.js:487,786; komponenty/eksplorator/eksplorator-widok.js:415; komponenty/file-editor/file-editor.js:559,582; komponenty/kosz/trash-view.js:381; komponenty/uprawnienia/uprawnienia.js (okno właściwości); komponenty/confirm/confirm.js:83 (D-1, ma już data-confirm=\"error\")", "p/span komunikatu błędu operacji (nie zawsze z role=alert)", "data-pole-blad", ["pole-blad"]],
  ["plikNazwa", "D-2", "komponenty/kosz/trash-view.js:291-293; komponenty/backup-restore/backup-restore.js:403-404,548 (D-4)", "a/span z nazwą pliku w wierszu", "data-nazwa-pliku", ["tabela-plikow-nazwa"]],
  ["uprawnieniaTabela", "D-2", "komponenty/uprawnienia/uprawnienia.js:235", "table wpisów ACL", "data-uprawnienia-tabela", ["uprawnienia-tabela"]],
  ["uprawnieniaKarta", "D-2", "komponenty/uprawnienia/uprawnienia.js:323,349", "section podglądu i wyniku zmiany", "data-uprawnienia-karta", ["uprawnienia-karta"]],
  ["uprawnieniaPytanie", "D-2", "komponenty/uprawnienia/uprawnienia.js:152; komponenty/wlasciwosci/wlasciwosci.js:135", "div pytania o zamknięcie okna", "data-pytanie-zamkniecia", ["uprawnienia-pytanie"]],
  ["roznica", "D-2", "komponenty/przywracanie-kopii/przywracanie-kopii.js:399", "pre z różnicą plików", "data-roznica", ["przywracanie-kopii-roznica"]],
  ["roznicaUsunieto", "D-2", "komponenty/przywracanie-kopii/przywracanie-kopii.js:300", "wiersz różnicy: usunięto", 'data-roznica-wiersz="usunieto"', ["przywracanie-kopii-roznica-usunieto"]],
  ["kopiaZamontowana", "D-2", "komponenty/przywracanie-kopii/przywracanie-kopii.js:128", "div panelu zamontowanej kopii", "data-kopia-zamontowana", ["przywracanie-kopii-panel-zamontowanej-kopii"]],
  ["edytorStan", "D-2", "edytor/zrodlo/wejscie.js:331", "pasek stanu edytora", "data-edytor-stan", ["edytor-stan"]],
  ["edytorMiejsce", "D-2", "edytor/zrodlo/wejscie.js:329", "host pola edycji (otwarty cień DOM)", "data-edytor-miejsce", ["edytor-miejsce"]],
  ["edytorNiezapisane", "D-2", "komponenty/file-editor/file-editor.js:703", "span „niezapisane zmiany”", "data-niezapisane", ["edytor-niezapisane"]],
  ["obrazPodglad", "D-2", "komponenty/file-editor/file-editor.js:661", "img podglądu obrazu", "data-podglad-obrazu", ["eksplorator-podglad-obrazu"]],
  ["pocztaNieprzeczytana", "D-2", "komponenty/poczta/mail-mailbox.js:86", "wiersz nieprzeczytanej wiadomości", "data-nieprzeczytana", ["poczta-unread"]],
  ["pocztaRamka", "D-2", "komponenty/poczta/mail-mailbox.js:41", "iframe treści HTML wiadomości", "data-wiadomosc-ramka", ["poczta-message-frame"]],
  ["pocztaTekst", "D-2", "komponenty/poczta/mail-mailbox.js:59", "pre treści tekstowej wiadomości", "data-wiadomosc-tekst", ["poczta-message-text"]],
  ["pocztaTresc", "D-2", "komponenty/poczta/mail-mailbox.js:51", "div treści wiadomości na stronie", "data-wiadomosc-tresc", ["poczta-message-body"]],
  ["pocztaZalaczniki", "D-2", "komponenty/poczta/mail-mailbox.js:75", "lista załączników wiadomości", "data-zalaczniki", ["poczta-attachments"]],
  ["zaznaczanieLink", "D-1", "komponenty/zaznaczanie-hurtowe/zaznaczanie-hurtowe.js:171-173", "button działania zbiorczego („Zaznacz wszystkie”, „Odwróć”, „Wyczyść”)", "data-zaznaczanie-akcja", ["zaznaczanie-hurtowe-link"]],
  ["zaznaczaniePasekAktywny", "D-1", "komponenty/zaznaczanie-hurtowe/zaznaczanie-hurtowe.js:167", "pasek zaznaczania, gdy zaznaczono co najmniej jedną pozycję", 'data-aktywny="true"', ["zaznaczanie-hurtowe-pasek-aktywny"]],
  ["wdrozenieWynik", "D-2", "komponenty/konfiguracja-wdrozenie/konfiguracja-wdrozenie.js:32,45", "div wyniku wdrożenia", "data-wdrozenie-wynik", ["konfiguracja-wdrozenie-wynik"]],
  ["configHooks", "D-5", "komponenty/config-hooks/config-hooks.js:664", "div korzenia widoku Hooki", "data-widok=\"config-hooks\"", ["config-hooks"]],
  ["kafelekStron", "D-3", "komponenty/strony/strony.js:119", "kafelek stron na Pulpicie", "data-kafelek-stron", ["kafelek-stron"]],
  ["metryki", "D-3", "komponenty/odwiedziny/odwiedziny-zasoby.js:39", "div metryk (klasa przekazana z odwiedziny.js:983,996)", "data-metryki", ["odwiedziny-metryki"]],
  ["odwiedzinyStronyStan", "D-3", "komponenty/odwiedziny/odwiedziny.js:867", "p zakresu wizyt „Wizyty 1–25 z 60”", "data-strony-stan", ["odwiedziny-strony-stan"]],
  ["odwiedzinyFiltryZwijane", "D-3", "komponenty/odwiedziny/odwiedziny.js:268", "details filtrów zwijanych", "data-filtry-zwijane", ["odwiedziny-filtry-zwijane"]],
  ["odwiedzinyEksport", "D-3", "komponenty/odwiedziny/odwiedziny.js:321 (komunikat po eksporcie)", "p statusu po pobraniu pliku z wizytami", 'data-status="eksport"', [".k-maly[role=status]"]],
  ["wykresSlupek", "D-3", "komponenty/odwiedziny/odwiedziny.js:375; komponenty/sales/sales.js:156", "rect słupka wykresu", "data-slupek", ["wykres-slupek"]],
  ["telefonKroki", "D-3", "komponenty/telefon/phone-view.js:48", "ol kroków dodania do ekranu początkowego", "data-telefon-kroki", ["telefon-kroki"]],
  ["kontaGrupaWrazliwa", "D-4", "komponenty/konta/konta.js:115", "span grupy o szerokich uprawnieniach", "data-grupa-wrazliwa", ["konta-grupa-wrazliwa"]],
  ["szczegolyPowiazane", "D-4", "komponenty/szczegoly/szczegoly.js:35; komponenty/szczegoly/szczegoly-widoki.js:230", "nav powiązanych stron", "data-powiazane", ["szczegoly-powiazane"]],
  ["przyciskRzad", "D-4", "komponenty/aktualizacje/updates-view.js:131,203", "div rzędu przycisków strony Aktualizacje", "data-przyciski", ["przycisk-rzad"]],
  ["dziennikZadania", "D-4", "komponenty/aktualizacje/updates-view.js:145; komponenty/kontenery/kontenery.js:241; komponenty/kopie/backups-view.js:89 (D-2)", "pre dziennika zadania", "data-dziennik", ["dziennik-zadania"]],
  ["dziennikBlad", "D-4", "komponenty/zadania/zadania.js:207; komponenty/uslugi/uslugi.js:206", "wiersz dziennika z poziomem błąd", 'data-poziom="blad"', ["tekst-krytyczne"]],
  ["dziennikUwaga", "D-4", "komponenty/zadania/zadania.js:207; komponenty/uslugi/uslugi.js:206", "wiersz dziennika z poziomem uwaga", 'data-poziom="uwaga"', ["tekst-uwaga"]],
  ["statystyki", "D-4", "komponenty/statystyki/statystyki.js:22", "kontener statystyk", "data-statystyki", ["statystyki"]],
  ["statystyka", "D-4", "komponenty/statystyki/statystyki.js:15,19", "kafel jednej statystyki", "data-statystyka", ["statystyki-statystyka"]],
  ["statystykaLiczba", "D-4", "komponenty/statystyki/statystyki.js:7", "span z liczbą statystyki", "data-statystyka-liczba", ["k-liczba"]],
  ["statystykaEtykieta", "D-4", "komponenty/statystyki/statystyki.js:8", "span z etykietą statystyki", "data-statystyka-etykieta", ["k-etykieta"]],
];

const wpis = (atrybut, klasy) => ":is([" + atrybut + "]" + klasy.map((k) => ", " + (k.startsWith(".") ? k : "." + k)).join("") + ")";
const BEZ_DATA = Object.fromEntries(DEFINICJE.map(([klucz, , , , atrybut, klasy]) => [klucz, wpis(atrybut, klasy)]));

/* Ten sam obiekt w stronie: `page.evaluate` i `waitForFunction` czytają go jako `BEZ_DATA`. Wywołać przed pierwszym wczytaniem strony kontekstu. */
async function wstrzyknijBezData(kontekst) {
  await kontekst.addInitScript((selektory) => { window.BEZ_DATA = selektory; }, BEZ_DATA);
}

module.exports = { BEZ_DATA, DEFINICJE, wstrzyknijBezData };
