import { app } from "../../wspolne/stale.js";
import { ilosc } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresPomocy, adresPulpitu, adresSerwera, adresStron } from "../../wspolne/trasy.js";
import { SERVER_GROUPS, TOPICS, menuRoutes, routeAddress, routeChain, topicHome, topicOfState } from "../../wspolne/route-registry.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { przygotujSzukanie } from "../szukaj/szukaj.js";
import { kolejnoscSerwerow, znacznikSerwera } from "../../wspolne/serwery.js";
import { znacznikStron } from "../strony/strony.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import {
  panelOtwarty,
  przygotujPanelNawigacji,
  rysujPanel,
  serwerPanelu,
  terminalDlaPanelu,
} from "../panel-nawigacji/panel-nawigacji.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";
import { asystDostepny } from "../asystent/asystent.js";
import { ustawieniaAsystentaOtworz } from "../ustawienia-asystenta/ustawienia-asystenta.js";

/* ---------- Nawigacja główna, panel ze wszystkimi stronami, stopka ---------- */
/* Tematy, ich strony i grupy pochodzą z rejestru tras (`wspolne/route-registry.js`): każda trasa ma dokładnie jeden temat, który ją podświetla i w którym stoi w menu. */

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

export function modelNawigacji() {
  const t = app.trasa || {};
  const biezacy = topicOfState(t);
  const serwer = serwerPanelu();
  const naSerwerze = !!serwer && t.serwer === serwer;
  const chain = routeChain(t);
  const poz = (tekst, opis, adres, biezaca, znacznik) => ({ tekst, opis, adres, biezaca: !!biezaca, znacznik: znacznik || null });
  // Pozycja jest bieżąca, gdy bieżąca strona to ona sama albo jej potomek (szczegóły usługi podświetlają „Usługi”); pozycje serwera tylko dla serwera z panelu.
  const isCurrent = (entry) => chain.some((w) => w.route.id === entry.route.id && (!entry.tab || w.tab === entry.tab) && (entry.route.menu.scope !== "server" || naSerwerze));
  const itemFromRegistry = (entry) => {
    if (entry.route.menu.special === "terminal") return serwer ? terminalDlaPanelu(serwer, poz, isCurrent(entry)) : null;
    if (entry.route.menu.special === "add-server" && !moznaZmieniacSerwery()) return null;
    const serverScoped = entry.route.menu.scope === "server";
    if (serverScoped && !serwer) return null;
    const address = routeAddress(entry.route.id, serverScoped ? { server: serwer } : {}, entry.tab);
    return poz(entry.label, entry.description, address, isCurrent(entry), entry.route.id === "sites" ? znacznikStron() : null);
  };
  const topicItems = (topicId, group) => menuRoutes(topicId, group).map(itemFromRegistry).filter(Boolean);
  const model = {};
  for (const topic of TOPICS) model[topic.id] = { adres: topicHome(topic.id, serwer), znacznik: null };
  // Tematy bez stron albo z jedną stroną pokazują sam opis (Pulpit, Poczta, Urządzenia).
  for (const topic of TOPICS) if (menuRoutes(topic.id).length <= 1) model[topic.id].opis = topic.description;
  model.serwery = {
    adres: serwer ? adresSerwera(serwer) : adresPulpitu(), znacznik: znacznikSerwerow(),
    wybor: kolejnoscSerwerow().map((n) => ({ nazwa: n, znacznik: znacznikSerwera(n), wybrany: n === serwer })),
    przeglad: serwer ? poz("Przegląd serwera", "Stan i alarmy tego serwera.", adresSerwera(serwer), naSerwerze && t.widok === "serwer") : null,
    grupy: serwer ? SERVER_GROUPS.map((g) => ({ tytul: g.label, pozycje: topicItems("serwery", g.id) })).filter((g) => g.pozycje.length) : [],
  };
  model.witryny.adres = adresStron();
  model.witryny.znacznik = znacznikStron();
  model.witryny.grupy = [{ tytul: null, pozycje: topicItems("witryny") }];
  model.agents.grupy = [{ tytul: null, pozycje: topicItems("agents") }];
  model.statistics.grupy = [{ tytul: null, pozycje: topicItems("statistics") }];
  model.program.grupy = [{ tytul: null, pozycje: [
    ...topicItems("program"),
    // Okno, nie strona: adres prowadzi do Pomocy tylko przy otwarciu w nowej karcie, a kliknięcie otwiera okno ustawień.
    ...(asystDostepny() ? [Object.assign(poz("Ustawienia asystenta", "Historia rozmów, głos i instrukcja.", adresPomocy() + "?ustawienia-asystenta", false), { akcja: () => ustawieniaAsystentaOtworz(null, id("przycisk-panelu")) })] : [])] }];
  return TOPICS.map((topic) => Object.assign({ grupy: [], znacznik: null, podpis: null, opis: null }, { id: topic.id, tekst: topic.label, krotki: topic.short || null }, model[topic.id], { biezaca: biezacy === topic.id }));
}

export function wezelZnacznika(z) {
  return z ? h("span", { klasa: ["naglowek-znacznik-liczby", z.poziom && "naglowek-znacznik-liczby-" + z.poziom], etykieta: z.etykieta }, z.tekst) : null;
}

export function rysujNawigacje() {
  const model = modelNawigacji();
  uzgodnijZawartosc(id("nawigacja-glowna"), [h("ul", { klucz: "nawigacja" }, model.map((tm) => h("li", { klucz: "nav|" + tm.id },
    h("a", { klasa: "naglowek-nawigacja-link", href: tm.adres, "data-temat": tm.id, "aria-current": tm.biezaca ? "page" : null },
      tm.krotki ? [h("span", { klasa: "naglowek-temat-pelny" }, tm.tekst), h("span", { klasa: "naglowek-temat-krotki" }, tm.krotki)] : tm.tekst, wezelZnacznika(tm.znacznik)))))]);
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
