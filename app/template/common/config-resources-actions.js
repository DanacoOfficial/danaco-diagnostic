// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { uniewaznijZasoby } from "./config-resources-data.js";
import { uniewaznijDaneConfig } from "./config-data.js";
import { kontekstWdrozenia } from "./config-actions.js";
import { otworzOknoAkcji } from "../components/repair-window/repair-window.js";

/* ---------- Danaco Config: konteksty okna potwierdzenia dla zapisu, cofnięcia i wdrożenia zmian spoza katalogu miejsca ---------- */
const KICKER_ZASOBOW = "Danaco Config";
const ETYKIETY_RODZAJOW = { instrukcja: "instrukcji miejsca", blok: "bloku wspólnego", "blok-warstwy": "bloku warstwy konta", mcp: "narzędzi MCP i programów", "polityka-serwera": "polityki serwera", "nowe-miejsce": "nowego miejsca", podagenci: "podagentów w tle", "hook-rules": "reguł hooków", limits: "limitów pracy", dostepy: "dostępów", "zmienne-danaco": "zmiennych Danaco" };

function poZmianie() {
  uniewaznijZasoby();
  uniewaznijDaneConfig();
}

export function kontekstWdrozeniaPolityki(serwer) {
  return {
    serwer, akcja: "wdroz-polityke-serwera", tytulSukcesu: "Polityka wdrożona", tytulBledu: "Nie wykonano zmiany", cel: { serwer }, kicker: KICKER_ZASOBOW, tytul: "Wdrożyć politykę serwera?", przycisk: "Wdróż politykę",
    fakty: [["Serwer", serwer]],
    coSieStanie: ["Zatwierdzona polityka trafi do /etc/claude-code po sprawdzeniu przez skrypt wdrożenia i zostanie porównana z repozytorium."],
    ryzyko: { poziom: "wysokie", powod: "Polityka dotyczy wszystkich sesji na serwerze." }, cofniecie: "Cofnięcie zmiany w historii i ponowne wdrożenie.", ostrzezenia: [], poSukcesie: poZmianie,
  };
}

/* Ponowienie kroku zastosowania zmiennych dla serwera; `przez` (serwer zapisu) przekazuje je drugiemu serwerowi kanałem panelu i zapisuje wynik (alarm). */
export function kontekstZastosowaniaZmiennych(serwer, przez) {
  const kanal = typeof przez === "string" && przez ? przez : serwer;
  return {
    serwer: kanal, akcja: "zastosuj-zmienne-danaco", tytulSukcesu: "Zmienne zastosowane", tytulBledu: "Nie wykonano zmiany", cel: { serwer }, kicker: KICKER_ZASOBOW, tytul: "Zastosować zmienne Danaco?", przycisk: "Zastosuj zmienne",
    fakty: [["Serwer", serwer]],
    coSieStanie: ["Serwer pobierze zatwierdzone zmienne i uruchomi danaco-code-cli apply-variables: włączenie i harmonogram jednostek oraz ponowne uruchomienia wskazane w polu „wykonanie”."],
    ryzyko: { poziom: "srednie", powod: "Ponowne uruchomienie jednostki (np. proxy kont modelu) na kilka sekund wstrzymuje jej pracę." }, cofniecie: "Cofnięcie zmiany w historii (zastosuje się samo).", ostrzezenia: [], poSukcesie: poZmianie,
  };
}

/* Kroki wskazane przez usługę po udanym zapisie: wdrożenie miejsca na drugim serwerze albo wdrożenie polityki; każdy przechodzi okno potwierdzenia. */
export function nastepneZasobu(dane) {
  const lista = dane && dane.szczegoly && Array.isArray(dane.szczegoly.nastepne) ? dane.szczegoly.nastepne : [];
  return lista.filter((n) => n && typeof n.serwer === "string" && n.cel).map((n) => {
    if (n.akcja === "wdroz-polityke-serwera") {
      return { tekst: "Wdróż politykę na " + n.serwer, opis: "Pokazuje okno potwierdzenia wdrożenia polityki do /etc/claude-code.", dziala: () => otworzOknoAkcji(kontekstWdrozeniaPolityki(n.serwer)) };
    }
    if (n.akcja === "zastosuj-zmienne-danaco") {
      return { tekst: typeof n.tekst === "string" ? n.tekst : "Zastosuj zmienne na " + n.serwer, opis: "Zastosowanie po zapisie nie udało się na tym serwerze: pokazuje okno ponowienia (pobranie zmiany i apply-variables).", dziala: () => otworzOknoAkcji(kontekstZastosowaniaZmiennych(n.serwer, n.przez)) };
    }
    if (n.akcja === "wdroz-konfiguracje-miejsca" && typeof n.cel.miejsce === "string") {
      return { tekst: typeof n.tekst === "string" ? n.tekst : "Wdróż " + n.cel.miejsce + " na " + n.serwer, opis: "Przygotowuje pobranie zmiany na drugim serwerze i pokazuje okno potwierdzenia.", dziala: () => otworzOknoAkcji(kontekstWdrozenia(n.serwer, n.cel.miejsce)) };
    }
    return null;
  }).filter(Boolean);
}

export function kontekstZapisuZasobu(serwer, podglad, poSukcesie) {
  const fakty = [["Zakres", podglad.rodzaj + ": " + podglad.zakres], ["Autor zmiany", podglad.autor === "agent" ? "agent" : "Danaco Official"]]
    .concat((podglad.roznice || []).slice(0, 12).map((r) => [r.etykieta, pokaz(r.bylo) + " → " + pokaz(r.jest)]));
  return {
    serwer, akcja: "zapisz-zasob-konfiguracji", tytulSukcesu: "Zmiana zapisana", tytulBledu: "Nie wykonano zmiany", cel: { zakres: podglad.rodzaj + "/" + podglad.zakres, propozycja: podglad.propozycja },
    kicker: KICKER_ZASOBOW, tytul: "Zapisać zmianę " + (ETYKIETY_RODZAJOW[podglad.rodzaj] || "konfiguracji") + "?", przycisk: "Zapisz zmianę", fakty,
    coSieStanie: ["Zmiana zostanie zatwierdzona w repozytorium konfiguracji i od razu sprawdzona złożeniem dotkniętych miejsc z próbą Code CLI."],
    ryzyko: podglad.ryzyko, cofniecie: podglad.rodzaj === "nowe-miejsce" ? "Założenia miejsca panel nie cofa." : "Tak: w zakładce Historia zmian przycisk „Cofnij” przy tej zmianie.", ostrzezenia: [],
    poSukcesie: () => { poZmianie(); if (poSukcesie) poSukcesie(); }, nastepne: nastepneZasobu,
  };
}

export function kontekstCofnieciaZasobu(serwer, zmiana) {
  return {
    serwer, akcja: "cofnij-zmiane-konfiguracji", tytulSukcesu: "Zmiana cofnięta", tytulBledu: "Nie wykonano zmiany", cel: { commit: zmiana.pelny }, kicker: KICKER_ZASOBOW, tytul: "Cofnąć zmianę?", przycisk: "Cofnij zmianę",
    fakty: [["Zakres", zmiana.zakres || ""], ["Cofana zmiana", zmiana.commit + ": " + zmiana.temat]],
    coSieStanie: ["Pliki wrócą do stanu sprzed tej zmiany, a dotknięte miejsca zostaną złożone z próbą Code CLI. Cofnięcie jest nowym zatwierdzeniem w historii."],
    ryzyko: { poziom: "srednie", powod: "Cofnięcie zmienia działanie dotkniętych miejsc od następnego uruchomienia." }, cofniecie: "Tak: zapisz zmianę ponownie.", ostrzezenia: [],
    poSukcesie: poZmianie, nastepne: nastepneZasobu,
  };
}

function pokaz(w) {
  if (w === null || w === undefined || w === "") return "(brak)";
  if (typeof w === "boolean") return w ? "tak" : "nie";
  const t = Array.isArray(w) ? w.join(", ") : String(w);
  return t.length > 80 ? t.slice(0, 79) + "…" : t;
}
