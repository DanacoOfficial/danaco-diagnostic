// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { app } from "../../common/stale.js";
import { adresDanacoConfig, zmienParametryAdresu } from "../../common/routes.js";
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
import { queryTabs } from "../page-tabs/page-tabs.js";

/* ---------- Karta „Instrukcje i polityka”: podkarty edytorów treści instrukcji, narzędzi MCP, polityki serwera, podagentów w tle, nowych miejsc, historii i wysyłania zmian
   jako karty `page-tabs` w adresie (`?karta=`), więc „wstecz” przeglądarki i link prowadzą do podkarty. ---------- */
const PODKARTY = [
  { id: "instrukcja", label: "Instrukcje", opis: "Treść instrukcji miejsca, dopisek właściciela i bloki wspólne.", tresc: trescInstrukcji },
  { id: "mcp", label: "Narzędzia MCP", opis: "Serwery MCP, ich narzędzia i programy dostępne w sesji miejsca.", tresc: trescMcp },
  { id: "polityka", label: "Polityka serwera", opis: "Zmienne, język i hooki polityki zarządzanej serwera.", tresc: trescPolityki },
  { id: "podagenci", label: "Podagenci w tle", opis: "Modele i limity podagentów uruchamianych w tle przez serwer MCP danaco-agents.", tresc: trescPodagentow },
  { id: "zmienne-danaco", label: "Zmienne Danaco", opis: "Zmienne DANACO_CODE_CLI_* programów Code CLI, proxy kont modelu i przestrzeni sesji oraz zamrożenie wersji.", tresc: trescZmiennychDanaco },
  { id: "nowe", label: "Nowe miejsce", opis: "Założenie miejsca Code CLI z szablonu.", tresc: trescNowegoMiejsca },
  { id: "historia", label: "Historia", opis: "Zmiany instrukcji, narzędzi, polityki i nowych miejsc z cofaniem.", tresc: trescHistoriiZasobow },
  { id: "publikacja", label: "Wysyłanie na drugi serwer", opis: "Czy zmiany z panelu mogą dotrzeć na drugi serwer.", tresc: trescPublikacji },
];

export function trescZasobow(raport) {
  // Przejście z innej karty (np. „Historia i cofanie” z karty Hooki) żąda podkarty przez `zadaniePodkartyZasobow`; wchodzi ona do adresu.
  if (zadaniePodkartyZasobow.id) {
    const id = zadaniePodkartyZasobow.id;
    if (zadaniePodkartyZasobow.rodzaj) ustawRodzajHistorii(zadaniePodkartyZasobow.rodzaj);
    zadaniePodkartyZasobow.id = null;
    zadaniePodkartyZasobow.rodzaj = null;
    zmienParametryAdresu({ karta: id === "instrukcja" ? null : id });
  }
  const parametry = app.trasa ? app.trasa.parametry : {};
  const tabs = queryTabs({ base: adresDanacoConfig("zasoby"), tabs: PODKARTY.map((k) => ({ id: k.id, label: k.label, opis: k.opis })), defaultId: "instrukcja", params: parametry, label: "Rodzaj konfiguracji", key: "zasoby-podkarty" });
  const podkarta = PODKARTY.find((k) => k.id === tabs.active) || PODKARTY[0];
  return [
    !raport.serwer_zapisu ? komunikat("uwaga", "Raport nie wskazał serwera zapisu konfiguracji, więc zapis jest wyłączony.", null) : null,
    tabs.node,
    h("div", { klasa: "config-resources-tresc", klucz: "zasoby|tresc|" + podkarta.id, "data-podkarta": podkarta.id }, podkarta.tresc(raport)),
  ];
}
