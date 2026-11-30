// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { ilosc } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { uzgodnijZawartosc } from "../../common/negotiation.js";
import { OPISY } from "../../common/descriptions.js";
import { adresPomocy } from "../../common/routes.js";
import { SERVER_GROUPS, TOPICS, menuRoutes, routeAddress, routeChain, topicHome, topicOfState } from "../../common/route-registry.js";
import { powiadom } from "../notification/notification.js";
import { przygotujSzukanie } from "../search/search.js";
import { kolejnoscSerwerow, znacznikSerwera } from "../../common/servers.js";
import { znacznikStron } from "../pages/pages.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import {
  panelOtwarty,
  przygotujPanelNawigacji,
  rysujPanel,
  serwerPanelu,
  terminalDlaPanelu,
} from "../navigation-panel/navigation-panel.js";
import { cyklTeraz } from "../../common/communication.js";
import { asystDostepny } from "../assistant/assistant.js";
import { ustawieniaAsystentaOtworz } from "../assistant-settings/assistant-settings.js";

/* Nawigacja główna i panel ze wszystkimi stronami; zakładki, strony i grupy z rejestru tras (jedna trasa = jedna zakładka). */

function znacznikSerwerow() {
  let alarmy = 0;
  let krytyczne = false;
  for (const n of kolejnoscSerwerow()) {
    const z = znacznikSerwera(n);
    if (!z) continue;
    alarmy += z.tekst === "!" ? 1 : Number(z.tekst);
    if (z.poziom === "krytyczne") krytyczne = true;
  }
  if (!alarmy) return null;
  return { tekst: String(alarmy), poziom: krytyczne ? "krytyczne" : "uwaga", etykieta: ilosc(alarmy, "alarm na serwerach", "alarmy na serwerach", "alarmów na serwerach") };
}

/* Model menu z rejestru tras: zakładki, ich pozycje, grupy Serwerów i wybór serwera. */
export function modelNawigacji() {
  const t = app.trasa || {};
  const biezacy = topicOfState(t);
  const serwer = serwerPanelu();
  const naSerwerze = !!serwer && t.serwer === serwer;
  const chain = routeChain(t);
  const poz = (tekst, opis, adres, biezaca, znacznik) => ({ tekst, opis, adres, biezaca: !!biezaca, znacznik: znacznik || null });
  // Bieżąca: sama strona, jej potomek (szczegóły usługi → „Usługi”) albo strona scalona (Naprawy, Sesje); pozycje serwera tylko dla serwera z panelu.
  const isCurrent = (entry) => chain.some((w) => (w.route.id === entry.route.id || (entry.route.menu.covers || []).includes(w.route.id)) && (!entry.tab || w.tab === entry.tab)
    && (entry.route.menu.scope !== "server" || naSerwerze));
  const itemFromRegistry = (entry) => {
    if (entry.route.menu.special === "terminal") return serwer ? terminalDlaPanelu(serwer, poz, isCurrent(entry)) : null;
    if (entry.route.menu.special === "add-server" && !moznaZmieniacSerwery()) return null;
    const serverScoped = entry.route.menu.scope === "server";
    if (serverScoped && !serwer) return null;
    const address = routeAddress(entry.route.id, serverScoped ? { server: serwer } : {}, entry.tab);
    return poz(entry.label, entry.description, address, isCurrent(entry), entry.route.id === "sites" ? znacznikStron() : null);
  };
  const topicItems = (topicId, group) => menuRoutes(topicId, group).map(itemFromRegistry).filter(Boolean);
  const grupy = serwer ? SERVER_GROUPS.map((g) => ({ id: g.id, tytul: g.label, pozycje: topicItems("serwery", g.id) })).filter((g) => g.pozycje.length) : [];
  return TOPICS.map((topic) => {
    const wpisy = menuRoutes(topic.id);
    const pozycje = topicItems(topic.id);
    // Okno, nie strona: adres działa tylko w nowej karcie, kliknięcie otwiera okno.
    if (topic.id === "settings" && asystDostepny()) pozycje.splice(1, 0, Object.assign(poz("Asystent", "Historia rozmów, głos i instrukcja.", adresPomocy() + "?ustawienia-asystenta"), { akcja: () => ustawieniaAsystentaOtworz(null, id("przycisk-panelu")) }));
    const serwery = topic.id === "serwery";
    return {
      id: topic.id, tekst: topic.label, biezaca: biezacy === topic.id, adres: topicHome(topic.id, serwer), znacznik: serwery ? znacznikSerwerow() : topic.id === "witryny" ? znacznikStron() : null,
      grupy: serwery ? grupy : [{ pozycje }], wybor: serwery ? kolejnoscSerwerow().map((n) => ({ nazwa: n, znacznik: znacznikSerwera(n), wybrany: n === serwer })) : null,
      // Zakładka z jedną pozycją (Pulpit) ma tylko opis; zakładka z pozycjami serwera podpisuje serwer.
      opis: wpisy.length <= 1 ? wpisy[0].description : null, serwerPodpis: !serwery && wpisy.some((e) => e.route.menu.scope === "server") ? serwer : null,
    };
  });
}

export function wezelZnacznika(z) {
  return z ? h("span", { klasa: ["header-znacznik-liczby", z.poziom && "header-znacznik-liczby-" + z.poziom], etykieta: z.etykieta }, z.tekst) : null;
}

export function rysujNawigacje() {
  const model = modelNawigacji();
  uzgodnijZawartosc(id("nawigacja-glowna"), [h("ul", { klucz: "nawigacja" }, model.map((tm) => h("li", { klucz: "nav|" + tm.id },
    h("a", { klasa: "header-nawigacja-link", href: tm.adres, "data-temat": tm.id, "aria-current": tm.biezaca ? "page" : null },
      tm.tekst, wezelZnacznika(tm.znacznik)))))]);
  if (panelOtwarty()) rysujPanel(model);
}

export function przygotujPrzyciskiGorne() {
  const odswiez = id("przycisk-odswiez");
  odswiez.replaceChildren(ikona("odswiez"));
  odswiez.setAttribute("aria-label", "Odśwież");
  odswiez.setAttribute("data-opis", OPISY.przyciski.odswiez);
  odswiez.onclick = () => { powiadom("Pobieram najnowszy stan…", "info"); app.dziennik.pobrano = 0; cyklTeraz(); };
  przygotujPanelNawigacji();
  przygotujSzukanie();
}
