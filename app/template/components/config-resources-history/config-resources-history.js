// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { dataGodzina, tablica } from "../../common/formatting.js";
import { zadanieJson } from "../../common/communication.js";
import { app } from "../../common/stale.js";
import { pobierzZasob, wpisZasobu } from "../../common/config-resources-data.js";
import { kontekstCofnieciaZasobu } from "../../common/config-resources-actions.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { potwierdzAkcje, stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { wylogujLokalnie } from "../login/login.js";

/* ---------- Historia zmian instrukcji, bloków, narzędzi MCP, polityki serwera i nowych miejsc: data-table z filter-list (rodzaj zmiany jako chip), różnice w wierszu rozwijanym, „Cofnij” przez confirm ---------- */
const SCIEZKA_HISTORII_ZASOBOW = "/api/danaco-config/historia-zasobow?limit=60";
const AUTORZY = { danaco_official: "Danaco Official", agent: "agent", "poza-panelem": "poza panelem" };
// Rodzaj zmiany to przedrostek zakresu zatwierdzenia (np. „hook-rules/hooki”); karta „Hooki” otwiera historię z filtrem „Reguły hooków” przez `ustawRodzajHistorii`.
const RODZAJE_HISTORII = [["hook-rules", "Reguły hooków"], ["instrukcja", "Instrukcje"], ["blok", "Bloki wspólne"], ["blok-warstwy", "Bloki warstwy"], ["mcp", "Narzędzia MCP"],
  ["polityka-serwera", "Polityka serwera"], ["podagenci", "Podagenci"], ["limits", "Limity pracy"], ["timeout-accounts", "Konta modelu"], ["dostepy", "Dostępy"], ["zmienne-danaco", "Zmienne Danaco"], ["nowe-miejsce", "Nowe miejsca"]];
const filtrHistorii = { rodzaj: null };

export function ustawRodzajHistorii(rodzaj) {
  filtrHistorii.rodzaj = RODZAJE_HISTORII.some(([id]) => id === rodzaj) ? rodzaj : null;
}

const rodzajZmiany = (z) => String(z.zakres || "").split("/")[0] || "poza-panelem";

async function odczytajRoznice(commit) {
  const r = await zadanieJson(app.adres, "/api/danaco-config/zmiana-zasobu?commit=" + encodeURIComponent(commit), { limit: 20000 });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  throw new Error(b.komunikat + (b.pomoc ? " " + b.pomoc : ""));
}

export function trescHistoriiZasobow(raport) {
  const wpis = wpisZasobu(SCIEZKA_HISTORII_ZASOBOW);
  pobierzZasob(SCIEZKA_HISTORII_ZASOBOW, false);
  if (!wpis.dane) return [stanOdczytu(wpis, () => pobierzZasob(SCIEZKA_HISTORII_ZASOBOW, true), "historię zmian", "historia-zasobow")];
  const zmiany = tablica(wpis.dane.zmiany).map((z) => Object.assign({ id: z.pelny }, z, { rodzaj: rodzajZmiany(z) }));
  const serwerZapisu = raport.serwer_zapisu;
  const rodzaje = RODZAJE_HISTORII.filter(([id]) => zmiany.some((z) => z.rodzaj === id));
  // Wejście z karty „Hooki” (Historia i cofanie) zaznacza chip „Reguły hooków” w adresie, raz.
  if (filtrHistorii.rodzaj && !/[?&]f=rodzaj\./.test(location.hash)) {
    const hash = location.hash.split("?")[0] + "?f=rodzaj." + filtrHistorii.rodzaj;
    history.replaceState(history.state, "", hash);
    if (app.trasa) app.trasa.parametry = Object.assign({}, app.trasa.parametry, { f: "rodzaj." + filtrHistorii.rodzaj });
    filtrHistorii.rodzaj = null;
  }
  return [section({ key: "config-historia-zasobow", title: "Historia zmian instrukcji, narzędzi, polityki, reguł hooków i nowych miejsc",
    subtitle: "Zmiany miejsc są w osobnej karcie „Historia zmian”. Cofnięcie jest nowym zatwierdzeniem i przechodzi te same kontrole co zapis (walidacja, złożenie miejsc, hasło dla straży krytycznych)." },
  filterList({
    key: "config-historia-zasobow", items: zmiany, label: "Filtry historii", step: 20, emptyText: "Nie ma jeszcze zapisanych zmian tego rodzaju.", text: (z) => [z.commit, z.temat, z.zakres].join(" "),
    dimensions: [{ id: "rodzaj", label: "Rodzaj", value: (z) => z.rodzaj, options: rodzaje.map(([value, label]) => ({ value, label })) }],
    render: (widoczne) => dataTable({
      key: "config-historia-zasobow-tabela", label: "Historia zmian zasobów", rows: widoczne, rowLabel: (z) => "Zmiana " + z.commit, emptyText: "Nie ma jeszcze zapisanych zmian tego rodzaju.",
      columns: [
        { id: "temat", label: "Zmiana", priority: 1, main: true, value: (z) => z.temat, render: (z) => [h("code", null, z.commit), " ", z.temat, h("br", null), h("span", { klasa: "przyciszone k-maly" }, tablica(z.pliki).join(", "))] },
        { id: "czas", label: "Kiedy", priority: 2, sortable: true, value: (z) => z.czas || "", render: (z) => dataGodzina(z.czas) },
        { id: "autor", label: "Autor", priority: 2, value: (z) => z.autor, render: (z) => plakietka("neutralna", AUTORZY[z.autor] || z.autor, null) },
        { id: "zakres", label: "Zakres", priority: 3, value: (z) => z.zakres || "", render: (z) => [z.zakres ? plakietka("info", z.zakres, null) : plakietka("neutralna", "poza panelem", "Zmiana zrobiona poza panelem."), z.cofniete ? plakietka("neutralna", "cofnięta", null) : null] },
      ],
      actions: (z) => (!z.mozna_cofnac ? {} : (serwerZapisu ? { main: { label: "Cofnij", icon: "szewron", opis: "Otwiera okno potwierdzenia cofnięcia tej zmiany.", onclick: () => potwierdzAkcje(kontekstCofnieciaZasobu(serwerZapisu, z)) } } : { more: [{ id: "revert", label: "Cofnij", disabled: true, reason: "Brak serwera zapisu konfiguracji.", opis: "Otwiera okno potwierdzenia cofnięcia tej zmiany." }] })),
      expand: { what: "różnice zmiany", height: 160, load: (z) => odczytajRoznice(z.pelny), render: (z, dane) => [h("pre", { klasa: "config-resources-history-roznice", "data-roznice": "zapis", tabindex: "0", "aria-label": "Różnice zmiany " + z.commit }, dane.roznice || ""),
        dane.przyciete ? h("p", { klasa: "przyciszone" }, "Różnice zostały przycięte do 64 KB.") : null, z.mozna_cofnac ? null : h("p", { klasa: "przyciszone" }, z.powod_blokady || "")] },
    }),
  }))];
}
