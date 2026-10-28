import { h } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zadaniePodkartyZasobow } from "../../common/config-model.js";
import { trescHistoriiZasobow, ustawRodzajHistorii } from "../config-resources-history/config-resources-history.js";
import { trescInstrukcji } from "../config-system-prompt/config-system-prompt.js";
import { trescMcp } from "../config-mcp/config-mcp.js";
import { trescNowegoMiejsca } from "../config-new-profile/config-new-profile.js";
import { trescPodagentow } from "../config-subagents/config-subagents.js";
import { trescPolityki } from "../config-managed-settings/config-managed-settings.js";
import { trescPublikacji } from "../config-publication/config-publication.js";
import { trescZmiennychDanaco } from "../config-danaco-variables/config-danaco-variables.js";
import { komunikat } from "../message/message.js";

/* ---------- Karta „Instrukcje i polityka”: powłoka z podkartami edytorów treści instrukcji, narzędzi MCP, polityki serwera, podagentów w tle, nowych miejsc, historii i wysyłania zmian ---------- */
const PODKARTY = [
  { id: "instrukcja", tekst: "Instrukcje", opis: "Treść instrukcji miejsca, dopisek właściciela i bloki wspólne.", tresc: trescInstrukcji },
  { id: "mcp", tekst: "Narzędzia MCP", opis: "Serwery MCP, ich narzędzia i programy dostępne w sesji miejsca.", tresc: trescMcp },
  { id: "polityka", tekst: "Polityka serwera", opis: "Zmienne, język i hooki polityki zarządzanej serwera.", tresc: trescPolityki },
  { id: "podagenci", tekst: "Podagenci w tle", opis: "Modele i limity podagentów uruchamianych w tle przez serwer MCP danaco-agents.", tresc: trescPodagentow },
  { id: "zmienne-danaco", tekst: "Zmienne Danaco", opis: "Zmienne DANACO_CODE_CLI_* programów Code CLI, proxy kont modelu i przestrzeni sesji oraz zamrożenie wersji.", tresc: trescZmiennychDanaco },
  { id: "nowe", tekst: "Nowe miejsce", opis: "Założenie miejsca Code CLI z szablonu.", tresc: trescNowegoMiejsca },
  { id: "historia", tekst: "Historia", opis: "Zmiany instrukcji, narzędzi, polityki i nowych miejsc z cofaniem.", tresc: trescHistoriiZasobow },
  { id: "publikacja", tekst: "Wysyłanie na drugi serwer", opis: "Czy zmiany z panelu mogą dotrzeć na drugi serwer.", tresc: trescPublikacji },
];

const stanZasobow = { podkarta: "instrukcja" };

function nawigacja() {
  return h("div", { klasa: "config-resources-karty", klucz: "zasoby|karty", rola: "group", "aria-label": "Rodzaj konfiguracji" }, PODKARTY.map((k) => h("button", {
    type: "button", klasa: ["button window-przycisk button-maly", stanZasobow.podkarta === k.id ? null : "button-obrys"], klucz: "zasoby|karta|" + k.id, "aria-pressed": stanZasobow.podkarta === k.id ? "true" : "false",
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
    h("div", { klasa: "config-resources-tresc", klucz: "zasoby|tresc|" + podkarta.id }, podkarta.tresc(raport)),
  ];
}
