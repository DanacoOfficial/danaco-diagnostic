import { h } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zadaniePodkartyZasobow } from "../../wspolne/config-model.js";
import { trescHistoriiZasobow, ustawRodzajHistorii } from "../config-historia-zasobow/config-historia-zasobow.js";
import { trescInstrukcji } from "../config-instrukcja/config-instrukcja.js";
import { trescMcp } from "../config-mcp/config-mcp.js";
import { trescNowegoMiejsca } from "../config-nowe-miejsce/config-nowe-miejsce.js";
import { trescPodagentow } from "../config-podagenci/config-podagenci.js";
import { trescPolityki } from "../config-polityka/config-polityka.js";
import { trescPublikacji } from "../config-publikacja/config-publikacja.js";
import { trescZmiennychDanaco } from "../config-zmienne-danaco/config-zmienne-danaco.js";
import { komunikat } from "../komunikat/komunikat.js";

/* ---------- Karta „Instrukcje i polityka”: powłoka z podkartami edytorów treści instrukcji, narzędzi Danaco, polityki serwera, podagentów w tle, nowych miejsc, historii i wysyłania zmian ---------- */
const PODKARTY = [
  { id: "instrukcja", tekst: "Instrukcje", opis: "Treść instrukcji miejsca, dopisek właściciela i bloki wspólne.", tresc: trescInstrukcji },
  { id: "mcp", tekst: "Narzędzia Danaco", opis: "Narzędzia Danaco (serwery MCP) i programy dostępne w sesji miejsca.", tresc: trescMcp },
  { id: "polityka", tekst: "Polityka serwera", opis: "Ustawienia środowiska, język, wykluczenia i hooki polityki serwera (hooki to programy, które Code CLI uruchamia przy zdarzeniach).", tresc: trescPolityki },
  { id: "podagenci", tekst: "Podagenci w tle", opis: "Modele i limity podagentów uruchamianych w tle przez usługę podagentów (danaco-agents).", tresc: trescPodagentow },
  { id: "zmienne-danaco", tekst: "Zmienne Danaco", opis: "Zmienne Danaco (DANACO_CODE_CLI_*): ustawienia Code CLI, usługi kont modelu i przestrzeni sesji oraz zamrożenie wersji.", tresc: trescZmiennychDanaco },
  { id: "nowe", tekst: "Nowe miejsce", opis: "Założenie miejsca Code CLI z szablonu.", tresc: trescNowegoMiejsca },
  { id: "historia", tekst: "Historia", opis: "Zmiany instrukcji, narzędzi, polityki i nowych miejsc z cofaniem.", tresc: trescHistoriiZasobow },
  { id: "publikacja", tekst: "Wysyłanie na inny serwer", opis: "Czy zmiany z panelu mogą dotrzeć na GitHub i na inny serwer Danaco.", tresc: trescPublikacji },
];

const stanZasobow = { podkarta: "instrukcja" };

function nawigacja() {
  return h("div", { klasa: "config-zasoby-karty", klucz: "zasoby|karty", rola: "group", "aria-label": "Rodzaj konfiguracji" }, PODKARTY.map((k) => h("button", {
    type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", stanZasobow.podkarta === k.id ? null : "przycisk-obrys"], klucz: "zasoby|karta|" + k.id, "aria-pressed": stanZasobow.podkarta === k.id ? "true" : "false",
    opis: k.opis, onclick: () => { stanZasobow.podkarta = k.id; odswiezWidok(); } }, k.tekst)));
}

export function trescZasobow(raport) {
  if (zadaniePodkartyZasobow.id) {
    stanZasobow.podkarta = zadaniePodkartyZasobow.id;
    zadaniePodkartyZasobow.id = null;
    if (zadaniePodkartyZasobow.rodzaj) ustawRodzajHistorii(zadaniePodkartyZasobow.rodzaj);
    zadaniePodkartyZasobow.rodzaj = null;
  }
  const podkarta = PODKARTY.find((k) => k.id === stanZasobow.podkarta) || PODKARTY[0];
  return [
    !raport.serwer_zapisu ? komunikat("uwaga", "Raport nie wskazał serwera zapisu konfiguracji, więc zapis jest wyłączony.", null) : null,
    nawigacja(),
    h("div", { klasa: "config-zasoby-tresc", klucz: "zasoby|tresc|" + podkarta.id }, podkarta.tresc(raport)),
  ];
}
