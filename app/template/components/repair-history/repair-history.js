// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { dataGodzina, ilosc, liczbaLub, ms, tablica, tekstLub, wiek } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { dataTable } from "../data-table/data-table.js";
import { entryView } from "../alerts/area-entry.js";
import { OPISY } from "../../common/descriptions.js";
import {
  adresKontenera,
  adresMaszyny,
  adresObszaru,
  adresPlikow,
  adresPoczty,
  adresSerwera,
  adresUslugi,
  sciezkaPoprawna,
} from "../../common/routes.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { pustyKomunikat } from "../message/message.js";
import { OBSZARY_ALARMOW } from "../../common/for-areas.js";
import { adresZadania } from "../tasks/tasks.js";
import { CZASY_WYCISZENIA_ALARMU } from "../alert-actions/alert-actions.js";
import { obszarPoId } from "../../common/areas-registry.js";
import { kolejnoscSerwerow } from "../../common/servers.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { polaczSciezke, rodzicSciezki } from "../explorer/explorer.js";
import { adresTerminala } from "../terminal/terminal.js";
import { dataKopii } from "../backup-point-restore/backup-point-restore.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { zadanieJson } from "../../common/communication.js";
import { obszarZPakietuLubBrak } from "../alerts/area-load.js";

/* ---------- Nazwy akcji, cel z przejściem do elementu i pobieranie historii napraw, przedrostek klas „historia-napraw-” ----------
   Historię daje /api/akcje/dziennik: usługa wybiera wpisy napraw dla serwera (albo wszystkich serwerów), a serie operacji kosza łączy w jeden wpis z listą elementów.
   Strona pokazuje czytelną nazwę każdej akcji (identyfikator techniczny nie trafia na stronę) i cel z przejściem do elementu (element ścieżki, eksplorator, strona usługi, zadania, kontenera,
   maszyny albo obszaru). Widok strony „Naprawy” (`data-table` z filtrami, panelem wpisu i eksportem CSV) jest w pakiecie „obszary” (`repair-history-view.js`); tu zostaje tabela dla Pulpitu. */
export const NAZWY_AKCJI = {
  "zakoncz-proces": "Zakończenie procesu", "restart-uslugi": "Ponowne uruchomienie usługi", "zwolnij-pamiec-podreczna": "Zwolnienie pamięci podręcznej",
  "zatrzymaj-maszyne": "Zatrzymanie maszyny", "restart-serwera": "Ponowne uruchomienie serwera",
  "sprawdz-aktualizacje": "Sprawdzenie aktualizacji", "aktualizuj-bezpieczenstwa": "Instalacja poprawek bezpieczeństwa", "aktualizuj-wszystkie": "Instalacja wszystkich aktualizacji",
  "dodanie-serwera": "Dodanie serwera", "usuniecie-serwera": "Usunięcie serwera", "wylaczenie-serwera": "Oznaczenie serwera jako wyłączonego", "wlaczenie-serwera": "Przywrócenie kontroli serwera",
  "pliki-zapisz": "Zapis pliku", "pliki-katalog": "Nowy katalog", "pliki-nazwa": "Zmiana nazwy", "pliki-usun": "Usunięcie do kosza",
  "pliki-wyslij": "Wysłanie pliku", "pliki-pobierz": "Pobranie pliku", "pliki-uprawnienia-ustaw": "Zmiana uprawnień",
  "kopie-punkt-montuj": "Zamontowanie punktu kopii", "kopie-punkt-odmontuj": "Odmontowanie punktu kopii", "pliki-punkt-przywroc": "Przywrócenie z kopii", "przywroc-z-kopii": "Przywrócenie z kopii",
  "terminal-otwarcie": "Otwarcie terminala", "terminal-zamkniecie": "Zamknięcie terminala", "close-terminal": "Zamknięcie terminala z listy",
  "zapamietaj-wzorzec-dostepu": "Zapamiętanie wzorca dostępu", "przywroc-dostep": "Przywrócenie dostępu", "przywroc-klucze-ssh": "Przywrócenie kluczy SSH",
  "uruchom-ponownie-tunel": "Ponowne uruchomienie tunelu", "usun-obcy-klucz": "Usunięcie obcego klucza",
  "testuj-polaczenia": "Test połączeń", "napraw-polaczenia": "Naprawa połączeń", "synchronizuj-konfiguracje": "Synchronizacja konfiguracji",
  "utworz-konto": "Założenie konta", "zablokuj-konto": "Zablokowanie konta", "odblokuj-konto": "Odblokowanie konta", "dodaj-konto-do-grupy": "Dodanie konta do grupy", "usun-konto-z-grupy": "Usunięcie konta z grupy",
  "przeladuj-caddy": "Przeładowanie Caddy", "pomiar-katalogu": "Pomiar katalogu", "uruchom-kontener": "Uruchomienie kontenera", "zatrzymaj-kontener": "Zatrzymanie kontenera", "restartuj-kontener": "Ponowne uruchomienie kontenera",
  "dodaj-regule-zapory": "Dodanie reguły zapory", "usun-regule-zapory": "Usunięcie reguły zapory",
  "uruchom-zadanie-teraz": "Uruchomienie zadania", "wlacz-zadanie": "Włączenie zadania", "wylacz-zadanie": "Wyłączenie zadania",
  "zakoncz-pozostalosci": "Zakończenie pozostałości po sesjach", "usun-sesje-claude": "Usunięcie sesji Claude do kosza", "zakoncz-sesje-claude": "Zakończenie sesji Claude", "kosz-przywroc": "Przywrócenie z kosza", "kosz-usun": "Usunięcie z kosza na stałe",
  "poczta-konto-utworz": "Utworzenie konta pocztowego", "poczta-konto-haslo": "Zmiana hasła konta pocztowego", "poczta-konto-limit": "Zmiana limitu skrzynki",
  "poczta-alias-dodaj": "Dodanie aliasu", "poczta-alias-usun": "Usunięcie aliasu", "poczta-konto-wlacz": "Włączenie lub wyłączenie konta pocztowego",
  "poczta-konto-usun": "Usunięcie konta pocztowego", "poczta-domena-dodaj": "Dodanie domeny pocztowej", "poczta-domena-usun": "Usunięcie domeny pocztowej",
  "poczta-zalacznik": "Pobranie załącznika", "poczta-cloudflare-regula-dodaj": "Dodanie reguły przekazywania poczty", "poczta-cloudflare-regula-usun": "Usunięcie reguły przekazywania poczty",
  "poczta-cloudflare-adres-dodaj": "Dodanie adresu docelowego poczty", "poczta-cloudflare-adres-usun": "Usunięcie adresu docelowego poczty",
  "uruchom-usluge": "Uruchomienie usługi", "zatrzymaj-usluge": "Zatrzymanie usługi", "wlacz-usluge-przy-starcie": "Włączenie usługi przy starcie serwera", "wylacz-usluge-przy-starcie": "Wyłączenie usługi przy starcie serwera",
  "sprawdz-dostep": "Sprawdzenie dostępu", "porzadek-procesow": "Przegląd porządku procesów",
  "pliki-kopiuj": "Kopiowanie", "pliki-przenies": "Przeniesienie", "pliki-spakuj": "Spakowanie do ZIP",
  "poczta-foldery": "Odczyt folderów skrzynki", "poczta-wiadomosci": "Odczyt listy wiadomości", "poczta-wiadomosc": "Odczyt wiadomości",
  "asystent-polecenie": "Polecenie asystenta", "asystent-program": "Program uruchomiony przez asystenta", "asystent-zapis": "Zapis pliku przez asystenta",
  "asystent-ustawienia": "Zmiana ustawień asystenta", "asystent-rozmowa-usun": "Usunięcie rozmowy z asystentem", "asystent-rozmowy-usun": "Usunięcie wszystkich rozmów z asystentem",
  "asystent-instrukcja": "Zmiana instrukcji asystenta", "asystent-instrukcja-przywroc": "Przywrócenie instrukcji asystenta",
  "kosz-oproznij": "Opróżnienie kosza", "odswiez-stan-kosza": "Odświeżenie stanu kosza", "wstrzymaj-pakiet": "Wstrzymanie aktualizacji pakietu", "zdejmij-wstrzymanie-pakietu": "Zdjęcie wstrzymania aktualizacji pakietu",
  "usun-katalog": "Usunięcie katalogu do kosza",
  "printer.backup.create": "Kopia konfiguracji drukarki", "printer.backup.restore": "Przywrócenie konfiguracji drukarki",
  "printer.backup.delete": "Usunięcie kopii konfiguracji drukarki", "printer.backup.import": "Dopisanie kopii konfiguracji drukarki",
  "printer.print": "Wydruk", "printer.config.apply": "Zmiana konfiguracji drukarki", "printer.config.revert": "Cofnięcie zmiany konfiguracji drukarki",
  "printer.password.change": "Zmiana hasła administratora drukarki", "printer.scan.start": "Skanowanie na drukarce", "printer.scan.delete": "Skany do kosza serwera",
  "cloud.object.upload": "Wysłanie pliku do chmury", "cloud.object.delete": "Usunięcie obiektu z chmury", "cloud.object.download": "Pobranie obiektu z chmury",
  "cloud.dns.create": "Dodanie rekordu DNS", "cloud.dns.update": "Zmiana rekordu DNS", "cloud.dns.delete": "Usunięcie rekordu DNS", "cloud.dns.proxy-toggle": "Przełączenie proxy rekordu DNS",
  "git-commit": "Commit w klonie Git", "git-merge": "Scalenie w klonie Git", "git-push": "Push gałęzi Git", "git-revert": "Cofnięcie commitu Git",
  "git-reset": "Cofnięcie czynności Git", "git-reject": "Odrzucenie gałęzi Git", "git-unreject": "Cofnięcie odrzucenia Git", "git-fetch": "Pobranie zmian Git",
  "usun-kontener": "Usunięcie kontenera", "wstrzymaj-kontener": "Wstrzymanie kontenera", "wznow-kontener": "Wznowienie kontenera", "uruchom-maszyne": "Uruchomienie maszyny", "pobierz-wyniki-maszyny": "Pobranie wyników z maszyny",
  "wycisz-alarm": "Wyciszenie alarmu", "zdejmij-wyciszenie-alarmu": "Zdjęcie wyciszenia alarmu",
  "repair-dismiss": "Odrzucenie naprawy z kolejki", "repair-undo": "Cofnięcie naprawy z kolejki", "repair-preparer-toggle": "Przygotowywanie napraw (włącznik)",
  "run-order": "Zlecenie w kolejce zespołu", "pause-order": "Wstrzymanie zlecenia", "resume-order": "Wznowienie zlecenia", "stop-order": "Zatrzymanie zlecenia", "takeover-order": "Przejęcie zlecenia",
  "message-agent": "Wiadomość do agenta", "stop-all-agents": "Zatrzymanie agentów",
  "release-prepare": "Przygotowanie wersji do wydania", "release-run": "Wydanie wersji na produkcję", "release-rollback": "Cofnięcie produkcji do poprzedniej wersji", "push-main": "Push main do GitHuba", "releases-check": "Kontrola gotowości wydania",
  "zablokuj-adres-w-zaporze": "Zablokowanie adresu w zaporze", "zdejmij-blokade-fail2ban": "Zdjęcie blokady Fail2ban", "dodaj-klucz-ssh": "Dodanie klucza SSH",
  "usun-konto": "Usunięcie konta", "ustaw-haslo-konta": "Ustawienie hasła konta",
  "config-podglad": "Podgląd konfiguracji miejsca", "zapisz-konfiguracje-miejsca": "Zapis konfiguracji miejsca", "cofnij-zmiane-konfiguracji": "Cofnięcie zmiany konfiguracji",
  "opublikuj-konfiguracje": "Publikacja konfiguracji", "wdroz-konfiguracje-miejsca": "Wdrożenie konfiguracji miejsca",
  "config-podglad-zasobu": "Podgląd zmiany instrukcji, narzędzi albo polityki", "zapisz-zasob-konfiguracji": "Zapis zmiany instrukcji, narzędzi, polityki albo nowego miejsca", "wdroz-polityke-serwera": "Wdrożenie polityki serwera", "zastosuj-zmienne-danaco": "Zastosowanie zmiennych Danaco (pobranie i proxy kont modelu)",
  "model-account-reveal": "Odsłonięcie tokenu konta modelu (akcja wycofana, wpisy historyczne)", "model-account-token-set": "Zapis nowego tokenu konta modelu (magazyn bramy API na obu serwerach)", "model-account-check": "Pomiar kont modelu na żądanie", "model-account-oauth-start": "Rozpoczęcie logowania OAuth po nowy token konta modelu", "model-account-oauth-finish": "Nowy token konta modelu przez logowanie OAuth (magazyn bramy API na obu serwerach)",
  "rules-kill-switch": "Wyłącznik awaryjny reguł hooków", "rule-resume": "Wznowienie reguły hooków", "config-hooki-validate": "Walidacja reguł hooków", "config-hooki-trial": "Próba reguły hooków na zdarzeniu", "config-hooki-trial-24h": "Próba reguły hooków na transkryptach 24 h",
  "wroc-wersje-code-cli": "Powrót do poprzedniej wersji Code CLI", "przypnij-wersje-code-cli": "Przypięcie wersji Code CLI", "api-direct-on": "Włączenie połączenia bezpośredniego z silnikiem (poza bramą API)", "api-direct-off": "Wyłączenie połączenia bezpośredniego (tylko brama API)",
  "zapisz-dostepy": "Zapis konfiguracji dostępów (konta, klucze, terminal, asystent)", "wdroz-dostepy": "Wdrożenie dostępów na serwerze", "zastosuj-dostepy": "Zastosowanie dostępów (zapis i wdrożenie na serwerach po kolei)", "dostepy-klucze": "Przygotowanie kluczy SSH dostępów",
  "veeam-job-start": "Uruchomienie kopii zapasowej", "veeam-difference-storage-create": "Założenie katalogu migawek kopii", "veeam-difference-storage-remove": "Usunięcie katalogu migawek kopii", "zombie-reap": "Odebranie zakończonego procesu",
  "io-throttle": "Ograniczenie zapisu na dysk", "io-throttle-restore": "Cofnięcie ograniczenia zapisu", "disk-cleanup-run": "Sprzątanie pamięci podręcznych", "disk-cleanup-restore": "Cofnięcie sprzątania", "trash-empty": "Opróżnienie kosza (próg dysku)",
  "config-deploy-area": "Wdrożenie obszaru konfiguracji", "config-deploy-restore": "Cofnięcie wdrożenia konfiguracji",
};

const POWODY_ZAMKNIECIA_TERMINALA = {
  uzytkownik: "zamknięty przyciskiem", zakonczony: "powłoka zakończona", bezczynnosc: "bezczynność", wylogowanie: "wylogowanie", "limit-czasu": "limit czasu",
  rozlaczenie: "utrata połączenia ze stroną", "zatrzymanie-uslugi": "zatrzymanie usługi", blad: "błąd",
};

const NAZWA_AKCJI_NIEZNANEJ = "Inne działanie";

const HISTORIA_NAPRAW = { otwarte: new Set(), limit: 300, limitPulpitu: 5, maksPolecenia: 120 };

const OPISY_ODMOW_NAPRAW = { "zle-haslo": "złe hasło", "za-duzo-prob": "za dużo prób", "token-niewazny": "minął czas", "cel-zmienil-sie": "stan się zmienił", "proces-zakonczony": "proces już zakończony", "numer-przejety": "numer procesu przejął inny program", "brak-skutku": "bez skutku", "blad-wykonania": "nie udało się", "potwierdzenie-niezgodne": "dawne potwierdzenie wpisem (już niewymagane)" };

// Akcje plików, których cel jest na pewno plikiem albo katalogiem: tylko dla nich element ścieżki proponuje podgląd albo terminal.
const RODZAJE_SCIEZEK_AKCJI = { "pliki-zapisz": "plik", "pliki-wyslij": "plik", "pliki-spakuj": "plik", "pliki-pobierz": "plik", "pliki-katalog": "katalog" };

const AKCJE_ZADAN_HISTORII = ["uruchom-zadanie-teraz", "wlacz-zadanie", "wylacz-zadanie"];

const AKCJE_SERWERA_HISTORII = ["dodanie-serwera", "wylaczenie-serwera", "wlaczenie-serwera"];

const OBSZARY_AKCJI = {
  "zakoncz-proces": "procesy", "zakoncz-pozostalosci": "procesy", "porzadek-procesow": "procesy", "pomiar-katalogu": "dyski",
  "sprawdz-dostep": "dostep", "zapamietaj-wzorzec-dostepu": "dostep", "przywroc-dostep": "dostep", "przywroc-klucze-ssh": "dostep", "uruchom-ponownie-tunel": "dostep", "usun-obcy-klucz": "dostep", "testuj-polaczenia": "polaczenia", "napraw-polaczenia": "polaczenia", "synchronizuj-konfiguracje": "automatyzacje",
  "sprawdz-aktualizacje": "aktualizacje", "aktualizuj-bezpieczenstwa": "aktualizacje", "aktualizuj-wszystkie": "aktualizacje",
  "utworz-konto": "konta", "zablokuj-konto": "konta", "odblokuj-konto": "konta", "dodaj-konto-do-grupy": "konta", "usun-konto-z-grupy": "konta",
  "dodaj-regule-zapory": "zapora", "usun-regule-zapory": "zapora", "zablokuj-adres-w-zaporze": "zapora", "zdejmij-blokade-fail2ban": "zapora", "dodaj-klucz-ssh": "dostep",
  "usun-konto": "konta", "ustaw-haslo-konta": "konta", "przeladuj-caddy": "witryny", "zatrzymaj-maszyne": "maszyny",
  "usun-sesje-claude": "sesje", "zakoncz-sesje-claude": "sesje", "kopie-punkt-montuj": "kopie", "kopie-punkt-odmontuj": "kopie", "przywroc-z-kopii": "kopie", "kosz-usun": "kosz", "kosz-przywroc": "kosz",
  "kosz-oproznij": "kosz", "odswiez-stan-kosza": "kosz", "wstrzymaj-pakiet": "aktualizacje", "zdejmij-wstrzymanie-pakietu": "aktualizacje",
  "usun-katalog": "dyski",
  "usun-kontener": "kontenery", "wstrzymaj-kontener": "kontenery", "wznow-kontener": "kontenery", "uruchom-maszyne": "maszyny", "pobierz-wyniki-maszyny": "maszyny",
  "wycisz-alarm": "alarmy", "zdejmij-wyciszenie-alarmu": "alarmy",
  "run-order": "sesje", "pause-order": "sesje", "resume-order": "sesje", "stop-order": "sesje", "takeover-order": "sesje", "message-agent": "sesje", "stop-all-agents": "sesje",
  "release-prepare": "aktualizacje", "release-run": "aktualizacje", "release-rollback": "aktualizacje", "push-main": "aktualizacje", "releases-check": "aktualizacje",
};

Object.assign(OPISY, {
  historiaNapraw: {
    csv: "Zapisuje widoczną historię napraw w pliku CSV do otwarcia w arkuszu kalkulacyjnym.",
    ponow: "Pobiera historię napraw jeszcze raz.",
    elementy: "Pokazuje elementy, których dotyczyła ta operacja kosza.",
  },
});

OPISY.kolumny.naprawy.cel = "Czego dotyczyła naprawa: proces, usługa, plik, maszyna albo cały serwer. Odnośnik prowadzi do tego elementu.";

OPISY.kolumny.naprawy.weryfikacja = "Czy usługa potwierdziła skutek naprawy z kolejki.";
OPISY.kolumny.naprawy.zrodlo = "Adres komputera, z którego wysłano naprawę, albo asystent, gdy polecenie wykonał asystent.";

export function nazwaAkcji(w) {
  const akcja = w ? w.akcja : null;
  if (akcja === "pliki-usun" && w.cel && w.cel.trwale === true) return "Usunięcie na stałe";
  if (typeof akcja === "string" && Object.prototype.hasOwnProperty.call(NAZWY_AKCJI, akcja)) return NAZWY_AKCJI[akcja];
  return akcja ? NAZWA_AKCJI_NIEZNANEJ : "Odrzucone żądanie";
}

export function skroconyTekst(tekst, maks) {
  const t = String(tekst);
  return t.length > maks ? t.slice(0, maks - 1) + "…" : t;
}

function opisCeluTerminala(cel) {
  const czesci = ["terminal " + cel.terminal];
  if (Number.isFinite(cel.czas_s)) czesci.push("trwał " + wiek(cel.czas_s));
  if (cel.powod) czesci.push(POWODY_ZAMKNIECIA_TERMINALA[cel.powod] || "inny powód");
  if (typeof cel.urzadzenie === "string" && cel.urzadzenie) czesci.push(cel.urzadzenie);
  return czesci.join(", ");
}

function opisPaczkiNapraw(cel) {
  const nieudane = liczbaLub(cel.nieudane, 0);
  return ilosc(liczbaLub(cel.liczba, tablica(cel.elementy).length), "element", "elementy", "elementów") + (nieudane ? ", nieudane: " + nieudane : "");
}

/* Ścieżka, której dotyczyła akcja plików: miejsce po zmianie (kopia, nowa nazwa), plik wysłany do katalogu albo ścieżka z żądania. */
function sciezkaCeluNaprawy(cel) {
  if (!cel || typeof cel !== "object") return null;
  if (sciezkaPoprawna(cel.do)) return cel.do;
  if (sciezkaPoprawna(cel.katalog) && typeof cel.nazwa === "string" && cel.nazwa && !cel.nazwa.includes("/")) return polaczSciezke(cel.katalog, cel.nazwa);
  return sciezkaPoprawna(cel.sciezka) ? cel.sciezka : null;
}

/* Identyfikator alarmu to „rodzaj:element:poziom” (zadanie i kontrola mają jeszcze człon rodzaju); w historii napraw zostaje rodzaj, element i czas wyciszenia. */
function opisAlarmuZIdentyfikatora(identyfikator, czas) {
  const czesci = identyfikator.split(":");
  const rodzaj = OBSZARY_ALARMOW[czesci[0]] || "Alarm";
  const element = czesci.slice(1, ["zadanie", "kontrola"].includes(czesci[0]) ? 2 : -1).join(":").replace(/\.timer$/, "");
  const na = CZASY_WYCISZENIA_ALARMU.find((c) => c.na === czas);
  return rodzaj + (element ? " " + element : "") + (na ? ", na " + na.opis : "");
}

export function opisCelu(cel) {
  if (!cel || typeof cel !== "object") return null;
  if (Array.isArray(cel.elementy)) return opisPaczkiNapraw(cel);
  if (Number.isFinite(cel.wpisy)) return ilosc(cel.wpisy, "wpis kosza", "wpisy kosza", "wpisów kosza");
  if (cel.punkt && typeof cel.punkt === "object" && typeof cel.do === "string") return cel.do + " (z kopii z " + (dataKopii(cel.punkt.utworzono) || "nieznanej daty") + ")";
  if (cel.punkt !== undefined && !cel.sciezka) return "kopia z " + (dataKopii(cel.utworzono) || "nieznanej daty") + ({ bezczynnosc: ", po bezczynności", "zatrzymanie-uslugi": ", przy zatrzymaniu usługi" }[cel.powod] || "");
  if (typeof cel.terminal === "string") return opisCeluTerminala(cel);
  const sciezka = sciezkaCeluNaprawy(cel);
  if (sciezka) return sciezkaPoprawna(cel.sciezka) && sciezka !== cel.sciezka ? cel.sciezka + " → " + sciezka : sciezka;
  if (typeof cel.polecenie === "string") return skroconyTekst(cel.polecenie, HISTORIA_NAPRAW.maksPolecenia);
  if (typeof cel.program === "string") return skroconyTekst(cel.program, HISTORIA_NAPRAW.maksPolecenia);
  if (typeof cel.plik === "string") return cel.plik;
  if (typeof cel.alarm === "string") return opisAlarmuZIdentyfikatora(cel.alarm, cel.na);
  if (cel.jednostka) return String(cel.jednostka);
  if (typeof cel.wiezienie === "string" && typeof cel.adres === "string") return cel.adres + " (więzienie " + cel.wiezienie + ")";
  if (typeof cel.adres === "string") return cel.alias ? cel.adres + " (alias " + cel.alias + ")" : cel.adres;
  if (typeof cel.nazwa === "string") return cel.nazwa;
  if (cel.pid !== undefined) return "PID " + cel.pid;
  if (cel.wszystkie === true) return "wszystkie pozostałości";
  if (cel.grupa !== undefined && cel.konto !== undefined) return "konto " + cel.konto + ", grupa " + cel.grupa;
  if (cel.grupa !== undefined) return "grupa " + cel.grupa;
  if (cel.wpis !== undefined) return String(cel.do || cel.zrodlo || cel.wpis);
  if (cel.strefa !== undefined) return cel.gniazdo === undefined || cel.gniazdo === null ? "strefa " + cel.strefa : "maszyna " + cel.strefa + ", gniazdo " + cel.gniazdo;
  if (cel.kontener !== undefined) return "kontener " + cel.kontener;
  if (typeof cel.pakiet === "string") return "pakiet " + cel.pakiet;
  if (cel.regula !== undefined) return String(cel.regula).split(" | ")[0];
  if (cel.port !== undefined) return "port " + cel.port + (cel.protokol && cel.protokol !== "dowolny" ? "/" + cel.protokol : "");
  if (cel.konto !== undefined) return "konto " + cel.konto;
  return Object.keys(cel).length ? null : "cały serwer";
}

export function etykietaWynikuNaprawy(w) {
  const t = String(w.wynik || "");
  if (t === "ok") return { poziom: "ok", tekst: "Wykonano", opis: tekstLub(w.komunikat, null) };
  if (t === "czesciowo") return { poziom: "uwaga", tekst: "Wykonano częściowo", opis: tekstLub(w.komunikat, "Części elementów nie udało się zmienić.") };
  const kod = t.replace(/^(odmowa|blad):?/, "");
  // Naprawa, która się wykonała i nie udała, to „Błąd”; starsze wpisy zapisywały ją jako „odmowa:blad-wykonania”.
  const blad = t.startsWith("blad") || kod === "blad-wykonania";
  const opis = OPISY_ODMOW_NAPRAW[kod];
  return { poziom: kod === "zle-haslo" || kod === "za-duzo-prob" ? "uwaga" : "krytyczne", tekst: (blad ? "Błąd" : "Odmowa") + (opis ? ": " + opis : ""), opis: tekstLub(w.komunikat, KOMUNIKATY_BLEDOW[kod] || null) };
}

export function wynikNaprawy(w) {
  const e = etykietaWynikuNaprawy(w);
  return plakietka(e.poziom, e.tekst, e.opis);
}

export function zrodloNaprawy(w) {
  return w.zrodlo === "asystent" ? "Asystent" : tekstLub(w.zrodlo, "—");
}

export function serwerHistorii(n) {
  return typeof n === "string" && kolejnoscSerwerow().includes(n) ? n : null;
}

function adresWKatalogu(n, sciezka) {
  return adresPlikow(n, rodzicSciezki(sciezka), { plik: sciezka.slice(sciezka.lastIndexOf("/") + 1) });
}

/* Przejścia z wpisu do elementu: strona usługi, zadania, kontenera albo maszyny, katalog w eksploratorze albo obszar serwera.
   Elementy plików i eksploratora wymagają możliwości zmian na serwerach (jak w elemencie ścieżki). */
export function przejsciaNaprawy(w) {
  const n = serwerHistorii(w.serwer);
  const cel = w.cel && typeof w.cel === "object" ? w.cel : {};
  const akcja = typeof w.akcja === "string" ? w.akcja : "";
  if (akcja.startsWith("poczta-")) return [{ tekst: "Otwórz Pocztę", adres: adresPoczty() }];
  if (!n) return [];
  if (typeof cel.jednostka === "string" && cel.jednostka) {
    return [AKCJE_ZADAN_HISTORII.includes(akcja) ? { tekst: "Pokaż zadanie", adres: adresZadania(n, cel.jednostka) } : { tekst: "Pokaż usługę", adres: adresUslugi(n, cel.jednostka) }];
  }
  if (typeof cel.kontener === "string" && cel.kontener) return [{ tekst: "Pokaż kontener", adres: adresKontenera(n, cel.kontener) }];
  if (cel.strefa !== undefined && Number.isInteger(cel.gniazdo)) return [{ tekst: "Pokaż maszynę", adres: adresMaszyny(n, cel.strefa, cel.gniazdo) }];
  if (typeof cel.terminal === "string") return [{ tekst: "Otwórz terminal", adres: adresTerminala(n) }];
  if (AKCJE_SERWERA_HISTORII.includes(akcja)) return [{ tekst: "Pokaż serwer", adres: adresSerwera(n) }];
  if (akcja.startsWith("pliki-")) {
    const sciezka = sciezkaCeluNaprawy(cel);
    if (!sciezka || !moznaZmieniacSerwery() || RODZAJE_SCIEZEK_AKCJI[akcja]) return [];
    if (akcja !== "pliki-usun") return [{ tekst: "Pokaż w katalogu", adres: adresWKatalogu(n, sciezka) }];
    const lista = [{ tekst: "Otwórz katalog", adres: adresPlikow(n, rodzicSciezki(sciezka)) }];
    if (cel.trwale !== true) lista.push({ tekst: "Otwórz: " + obszarPoId("kosz").tytul, adres: adresObszaru(n, "kosz") });
    return lista;
  }
  const obszar = obszarPoId(OBSZARY_AKCJI[akcja]);
  return obszar ? [{ tekst: "Otwórz: " + obszar.tytul, adres: adresObszaru(n, obszar.id) }] : [];
}

function linkiPrzejsc(przejscia, etykieta) {
  if (!przejscia.length) return null;
  return h("span", { klasa: "repair-history-linki", klucz: "linki" }, przejscia.map((p) => h("a", {
    klasa: "repair-history-link", href: p.adres, klucz: "link|" + p.tekst, "aria-label": etykieta ? p.tekst + ": " + etykieta : null,
  }, p.tekst)));
}

export function kluczWpisuNaprawy(w) {
  return [w.czas, w.akcja, w.serwer, w.zrodlo].map((x) => String(x === undefined || x === null ? "" : x)).join("|");
}

function elementPaczkiNaprawy(w, e, i, n) {
  const przywrocony = w.akcja === "kosz-przywroc" && e.wynik === "ok" && sciezkaPoprawna(e.do);
  return h("li", { klasa: "repair-history-element", klucz: "element|" + i },
    h("span", { klasa: "repair-history-sciezka mono table-mono" }, tekstLub(e.zrodlo, "—")),
    przywrocony && e.do !== e.zrodlo ? h("span", { klasa: "repair-history-sciezka mono table-mono", klucz: "do" }, "przywrócono jako " + e.do) : null,
    e.wynik && e.wynik !== "ok" ? wynikNaprawy({ wynik: e.wynik, komunikat: e.komunikat }) : null,
    przywrocony && n && moznaZmieniacSerwery() ? linkiPrzejsc([{ tekst: "Pokaż w katalogu", adres: adresWKatalogu(n, e.do) }], e.do) : null);
}

/* Seria operacji kosza: liczba elementów, rozwijana lista (usługa oddaje najwyżej 50 elementów wpisu) i przejście do kosza. */
function celPaczkiNaprawy(w) {
  const n = serwerHistorii(w.serwer);
  const elementy = tablica(w.cel.elementy).filter((e) => e && typeof e === "object");
  const liczba = liczbaLub(w.cel.liczba, elementy.length);
  const opis = opisCelu(w.cel);
  const klucz = kluczWpisuNaprawy(w);
  const przejscia = linkiPrzejsc(przejsciaNaprawy(w), opis);
  if (!elementy.length) return h("div", { klasa: "repair-history-cel" }, h("span", { klasa: "repair-history-tekst" }, opis), przejscia);
  return h("div", { klasa: "repair-history-cel" },
    h("details", {
      klasa: "repair-history-elementy", klucz: "elementy", open: HISTORIA_NAPRAW.otwarte.has(klucz) ? true : null,
      ontoggle: (e) => { if (e.currentTarget.open) HISTORIA_NAPRAW.otwarte.add(klucz); else HISTORIA_NAPRAW.otwarte.delete(klucz); },
    },
    h("summary", { klasa: "repair-history-przelacznik", opis: OPISY.historiaNapraw.elementy, "aria-label": "Pokaż elementy: " + opis }, h("span", null, opis), ikona("szewron", "historia-napraw-szewron")),
    h("ul", { klasa: "repair-history-lista", klucz: "lista", tabindex: "0", "aria-label": "Elementy serii: " + opis }, elementy.map((e, i) => elementPaczkiNaprawy(w, e, i, n))),
    liczba > elementy.length ? h("p", { klasa: "repair-history-dopisek", klucz: "reszta" }, "Pokazano " + elementy.length + " z " + liczba + ". Pełna lista jest w dzienniku akcji usługi diagnostyki.") : null),
  przejscia);
}

export function celNaprawy(w) {
  const cel = w.cel && typeof w.cel === "object" ? w.cel : null;
  if (cel && Array.isArray(cel.elementy)) return celPaczkiNaprawy(w);
  const opis = opisCelu(cel);
  const n = serwerHistorii(w.serwer);
  const rodzaj = RODZAJE_SCIEZEK_AKCJI[w.akcja];
  const sciezka = sciezkaCeluNaprawy(cel);
  if (rodzaj && sciezka && n) return h("div", { klasa: "repair-history-cel" }, elementSciezki(n, sciezka, { rodzaj, zwarty: true, klucz: "naprawy|" + kluczWpisuNaprawy(w) }));
  const przejscia = linkiPrzejsc(przejsciaNaprawy(w), opis);
  if (!przejscia) return opis;
  const tekst = cel && typeof cel.polecenie === "string" ? cel.polecenie : opis;
  return h("div", { klasa: "repair-history-cel" }, opis ? h("span", { klasa: ["repair-history-tekst", sciezka && "mono table-mono"], opis: tekst !== opis ? tekst : null }, opis) : null, przejscia);
}

/* Zapytanie do /api/akcje/dziennik dla widoku: Pulpit — kilka najnowszych wpisów wszystkich serwerów, Naprawy — wpisy bieżącego serwera albo wszystkich (`?serwer=wszystkie`);
   rodzaj, wynik i pochodzenie z kolejki zawęża widok po stronie przeglądarki (`filter-list`), więc zmiana tych filtrów nie wymaga nowego zapytania. */
function zapytanieHistoriiNapraw(t) {
  if (t.widok === "pulpit") return "?limit=" + HISTORIA_NAPRAW.limitPulpitu;
  if (t.widok !== "obszar" || t.obszar !== "naprawy") return null;
  const p = new URLSearchParams();
  if (!t.parametry || t.parametry.serwer !== "wszystkie") p.set("serwer", t.serwer);
  p.set("limit", String(HISTORIA_NAPRAW.limit));
  return "?" + p.toString();
}

/* Wpisy pobrane dla bieżącego widoku i filtra; po zmianie widoku albo filtra (zanim przyjdzie odpowiedź) — null, czyli ładowanie. */
export function wpisyHistoriiNapraw() {
  const d = app.dziennik;
  return app.tryb === "na-zywo" && app.trasa && d.zapytanie === zapytanieHistoriiNapraw(app.trasa) ? d.wpisy : null;
}

export function stanHistoriiNapraw() {
  if (app.tryb !== "na-zywo") return pustyKomunikat("Historia napraw jest dostępna, gdy strona ma połączenie z usługą diagnostyki.", "info");
  const d = app.dziennik;
  if (wpisyHistoriiNapraw() !== null) return null;
  const failed = d.blad && d.zapytanie === zapytanieHistoriiNapraw(app.trasa);
  return entryView("historia-napraw", { dane: null, blad: failed ? d.blad : null, trwa: true, pobrano: 0 }, {
    what: "historię napraw", height: 160, reload: () => { app.dziennik.pobrano = 0; app.dziennik.blad = null; odswiezWidok(); },
  });
}

/* Najnowsze naprawy (Pulpit): `data-table` bez zaznaczania; pustą kolumnę „Weryfikacja” (naprawy spoza kolejki nie mają wyniku kontroli) ukrywa klocek. */
export function tabelaNapraw(o) {
  const wpisy = tablica(wpisyHistoriiNapraw()).filter((w) => w && typeof w === "object");
  const wiersze = wpisy.map((w, i) => ({ id: "n" + i, w, czas: ms(w.czas) }));
  const kolumny = [
    { id: "czas", label: "Czas", priority: 1, main: true, render: (x) => {
      const n = o.zSerwerem ? serwerHistorii(x.w.serwer) : null;
      return [h("span", { klucz: "czas" }, dataGodzina(x.w.czas) || "—"),
        n ? h("a", { klasa: "repair-history-serwer", klucz: "serwer", href: adresObszaru(n, "naprawy"), opis: "Historia napraw serwera " + n }, n) : (o.zSerwerem && x.w.serwer ? h("span", { klasa: "repair-history-serwer", klucz: "serwer" }, x.w.serwer) : null)];
    } },
    { id: "akcja", label: "Naprawa", priority: 1, render: (x) => nazwaAkcji(x.w) },
    { id: "wynik", label: "Wynik", priority: 1, render: (x) => wynikNaprawy(x.w) },
  ];
  kolumny.push({ id: "weryfikacja", label: "Weryfikacja", priority: 2, render: (x) => (x.w.przebieg && x.w.przebieg.podsumowanie ? plakietka(x.w.przebieg.podsumowanie.poziom, x.w.przebieg.podsumowanie.tekst, x.w.przebieg.podsumowanie.opis) : "—") });
  kolumny.push({ id: "cel", label: "Cel", priority: 2, render: (x) => celNaprawy(x.w) || "—" });
  kolumny.push({ id: "zrodlo", label: "Źródło", priority: 4, render: (x) => h("span", { klasa: x.w.zrodlo === "asystent" ? null : "mono" }, zrodloNaprawy(x.w)) });
  return dataTable({
    key: o.id, label: "Historia napraw", columns: kolumny, rows: wiersze, emptyText: o.pusty,
    rowLabel: (x) => nazwaAkcji(x.w) + " z " + (dataGodzina(x.w.czas) || "nieznanego czasu"),
  });
}

export function ocenaObszaruNaprawy(ctx) {
  return { poziom: "neutralna", fakt: "Zwolnienie pamięci podręcznej, ponowne uruchomienie serwera" };
}

export function trescNaprawy(ctx) { return obszarZPakietuLubBrak(ctx, "repairHistoryAreaContent", "Naprawy", "naprawy", "Historia napraw jest dostępna, gdy strona ma połączenie z usługą diagnostyki."); }

/* ---------- Historia napraw z dziennika usługi ---------- */
export function pobierzDziennikGdyPotrzebny(t) {
  const zapytanie = zapytanieHistoriiNapraw(t);
  if (zapytanie === null || app.tryb !== "na-zywo" || !app.adres) return;
  const d = app.dziennik;
  // Inny filtr albo inny widok: dotychczasowe wpisy nie pasują, więc widok pokazuje ładowanie zamiast nieaktualnej listy.
  if (d.zapytanie !== zapytanie) Object.assign(d, { zapytanie, wpisy: null, blad: null, pobrano: 0, wiecej: false, niepelna: false, akcje: {}, serwery: [] });
  if (d.trwa || Date.now() - d.pobrano < CZAS.dziennikMs) return;
  d.trwa = true;
  zadanieJson(app.adres, "/api/akcje/dziennik" + zapytanie, { limit: CZAS.limitStan }).then((r) => {
    if (app.dziennik !== d) return;
    d.trwa = false;
    if (d.zapytanie !== zapytanie) { odswiezWidok(); return; }
    d.pobrano = Date.now();
    if (r.status === 200 && r.dane && Array.isArray(r.dane.wpisy)) {
      Object.assign(d, {
        wpisy: r.dane.wpisy, blad: null, wiecej: r.dane.wiecej === true, niepelna: r.dane.niepelna === true,
        akcje: r.dane.akcje && typeof r.dane.akcje === "object" ? r.dane.akcje : {}, serwery: tablica(r.dane.serwery),
      });
    } else {
      d.blad = "Nie udało się pobrać historii napraw. Strona spróbuje ponownie za minutę.";
    }
    odswiezWidok();
  });
}
