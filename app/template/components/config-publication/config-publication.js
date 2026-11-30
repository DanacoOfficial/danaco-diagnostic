// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { pobierzZasob, wpisZasobu } from "../../common/config-resources-data.js";
import { kontekstPublikacji } from "../../common/config-actions.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { potwierdzAkcje, stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { section } from "../section/section.js";

/* ---------- Wysyłanie zmian na drugi serwer: czy publikacja jest włączona, czy klony konfiguracji są zgodne z repozytorium zdalnym i co blokuje wysłanie (sekcja na serwer, fact-list, confirm) ---------- */
const SCIEZKA_PUBLIKACJI = "/api/danaco-config/publikacja";

function liczbaPublikacji(n) {
  return n === null || n === undefined ? "brak danych" : String(n);
}

function sekcjaSerweraPublikacji(serwer, s) {
  return section({ key: "publikacja-" + serwer, title: serwer, level: "h3", actions: [s.gotowa ? plakietka("ok", "gotowy do wysyłania", null) : plakietka("uwaga", "wysyłanie zablokowane", null),
    s.ten_serwer_zapisuje ? plakietka("info", "tu zapisuje panel", "Zapis, cofnięcie i wysłanie zmian działają na tym serwerze.", null) : null] },
  factList({ key: "publikacja-" + serwer, label: "Stan wysyłania zmian na " + serwer, items: [
    { id: "wlaczona", label: "Publikacja w ustawieniach", value: s.wlaczona ? "włączona" : "wyłączona" }, { id: "poswiadczenia", label: "Poświadczenia do wysyłania", value: s.poswiadczenia ? "skonfigurowane" : "brak" },
    { id: "galaz", label: "Gałąź zdalna", value: s.zdalne + "/" + s.galaz }, { id: "przed", label: "Zatwierdzenia przed repozytorium zdalnym", value: liczbaPublikacji(s.przed) },
    { id: "za", label: "Zatwierdzenia za repozytorium zdalnym", value: liczbaPublikacji(s.za) }, { id: "cudze", label: "Niewysłane zatwierdzenia spoza panelu", value: String(s.cudze_niewyslane) },
  ] }),
  tablica(s.powody).length ? h("ul", { klasa: "config-publication-powody" }, s.powody.map((p, i) => h("li", { klucz: "publikacja|powod|" + serwer + "|" + i }, p))) : null,
  s.ten_serwer_zapisuje ? h("button", { type: "button", klasa: "button button-obrys", "aria-disabled": s.gotowa ? null : "true", klucz: "publikacja|wyslij|" + serwer, "data-akcja": "publish-" + serwer,
    opis: "Otwiera okno potwierdzenia wysłania zatwierdzeń konfiguracji do repozytorium zdalnego.", onclick: () => { if (s.gotowa) potwierdzAkcje(kontekstPublikacji(serwer)); } }, "Wyślij zmiany do repozytorium zdalnego…") : null);
}

export function trescPublikacji() {
  const wpis = wpisZasobu(SCIEZKA_PUBLIKACJI);
  pobierzZasob(SCIEZKA_PUBLIKACJI, false);
  if (!wpis.dane) return [stanOdczytu(wpis, () => pobierzZasob(SCIEZKA_PUBLIKACJI, true), "stan wysyłania zmian na obu serwerach", "publikacja")];
  const serwery = Object.entries(wpis.dane.serwery || {});
  const niedostepne = Object.entries(wpis.dane.niedostepne || {});
  return [section({ key: "config-publikacja", title: "Wysyłanie zmian na drugi serwer",
    subtitle: "Zmiana zapisana w panelu trafia na drugi serwer w dwóch krokach: wysłanie do repozytorium zdalnego z serwera zapisu i pobranie na drugim serwerze (przycisk „Wdróż” po zapisie)." },
  niedostepne.map(([s, p]) => komunikat("uwaga", "Serwer " + s + " nie przekazał stanu: " + p, null)),
  h("div", { klasa: "config-publication-lista", klucz: "publikacja|lista" }, serwery.map(([serwer, s]) => sekcjaSerweraPublikacji(serwer, s))))];
}
