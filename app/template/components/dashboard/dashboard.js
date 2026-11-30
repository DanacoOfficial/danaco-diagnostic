// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { godzina, liczbaLub, ms, pobierz, procent, tekstLub, wiekOd } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresDodawaniaSerwera, adresObszaru, adresSerwera, zmienParametryAdresu } from "../../common/routes.js";
import { progi, stopien } from "../../common/ratings.js";
import { parseListState } from "../../common/list-state.js";
import { routeAddress } from "../../common/route-registry.js";
import { pakietNaZadanieGotowy, zaladujPakietNaZadanie } from "../../common/on-demand-package.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { plakietka } from "../badge/badge.js";
import { miernik, poziomMiernika } from "../gauge/gauge.js";
import { wstega } from "../ribbon/ribbon.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { powiadom } from "../notification/notification.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { pustyKomunikat } from "../message/message.js";
import { KOLEJNOSC_ALARMOW, adresElementuAlarmu, alarmyPosortowane, liczbaAlarmow } from "../alarm/alarm.js";
import { stanSerweraPoNazwie } from "../../common/for-areas.js";
import { ocenaProcesora } from "../processor/processor.js";
import { ocenaPamieci } from "../memory/memory.js";
import { dyskiPosortowane } from "../disks/disks.js";
import { liczbaZadanZBledem, sekcjaZadanDostepna } from "../tasks/tasks.js";
import { punktyGodziny } from "../chart/chart.js";
import { CZASY_WYCISZENIA_ALARMU, plakietkaWyciszenia, wyciszenieAlarmu } from "../alert-actions/alert-actions.js";
import { liczbaDoZatwierdzenia, sekcjaKolejki } from "../repair-center/repair-center-loading.js";
import { stanHistoriiNapraw, tabelaNapraw } from "../repair-history/repair-history.js";
import { danePanelu } from "../details/details.js";
import { kolejnoscSerwerow, kontekstSerwera, opisSystemu, werdykt } from "../../common/servers.js";
import { kafelekStron } from "../pages/pages.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import {
  PULPIT_GRUPY_UWAGI, pulpitDoWyciszenia, pulpitDoZatwierdzenia, pulpitGrupaPoziomu, pulpitIdPanelu, pulpitUkladGrup,
} from "./dashboard-model.js";

/* ---------- Pulpit: karty serwerów, „Co wymaga uwagi” (grupy, filtry, zaznaczanie, panel), ostatnie naprawy ---------- */
function miniMiernik(nazwa, wartoscTekst, wartosc, poziom, opis) {
  return h("span", { klasa: "tile-mini-miernik", opis },
    h("span", { klasa: "tile-mini-miernik-gora" }, h("span", { klasa: "k-etykieta" }, nazwa), h("span", { klasa: "tile-mini-miernik-wartosc" }, wartoscTekst || "—")),
    miernik({ wartosc: liczbaLub(wartosc, 0), poziom: poziomMiernika(poziom), etykieta: nazwa + " " + (wartoscTekst || "brak danych") }));
}

/* Karta serwera: stała budowa (nazwa i system, werdykt, cztery mierniki, wstęga godziny, zadania, stopka), więc karty obok siebie są tej samej wysokości i układają się w równe wiersze. */
function kafelekSerwera(nazwa) {
  const ctx = kontekstSerwera(nazwa);
  const st = ctx.st;
  const w = werdykt(ctx.wpis, st);
  const pr = progi();
  let mierniki = null;
  let wstegaWezel = null;
  let zadaniaWezel = null;
  if (st) {
    const pam = st.pamiec && typeof st.pamiec === "object" ? st.pamiec : {};
    const razem = liczbaLub(pam.razem_b, 0);
    const uzycie = razem > 0 && Number.isFinite(pam.uzyte_b) ? (pam.uzyte_b / razem) * 100 : null;
    const swapProc = liczbaLub(pam.swap_razem_b, 0) > 0 ? (liczbaLub(pam.swap_uzyte_b, 0) / pam.swap_razem_b) * 100 : null;
    const swapNieznany = pam.dostepne === false || !Number.isFinite(pam.swap_razem_b);
    const dysk = dyskiPosortowane(st)[0] || null;
    mierniki = h("div", { klasa: "tile-mierniki" },
      miniMiernik("Procesor", procent(pobierz(st, "procesor", "uzycie_proc"), 0), pobierz(st, "procesor", "uzycie_proc"), ocenaProcesora(st), OPISY.karta.procesor),
      miniMiernik("Pamięć", procent(uzycie, 0), uzycie, ocenaPamieci(pam), OPISY.karta.pamiec),
      miniMiernik("Swap", swapProc === null ? (swapNieznany ? null : "brak") : procent(swapProc, 0), swapProc, swapProc === null ? null : stopien(swapProc, pr.swap_proc), swapProc === null && !swapNieznany ? "Ten serwer nie ma pamięci zapasowej na dysku (swap)." : OPISY.karta.swap),
      miniMiernik("Dysk", dysk ? procent(dysk.uzycie_proc, 0) : null, dysk && dysk.uzycie_proc, dysk ? stopien(dysk.uzycie_proc, pr.dysk_proc) : null, dysk ? "Najbardziej zapełniony dysk: " + dysk.punkt + ". " + OPISY.karta.dysk : OPISY.karta.dysk));
    const punkty = punktyGodziny(st);
    wstegaWezel = punkty.length ? h("div", null, wstega(punkty, nazwa, "wstega-mala|" + nazwa, true), h("span", { klasa: "ribbon-podpis" }, h("span", null, "Ostatnia godzina"), h("span", null, "teraz"))) : null;
    if (sekcjaZadanDostepna(st)) {
      const zBledem = liczbaZadanZBledem(st);
      zadaniaWezel = h("p", { klasa: ["k-maly", zBledem ? "tekst-krytyczne" : null], klucz: "kafelek-zadania|" + nazwa, opis: OPISY.zadania.kafelek }, "Zadania z błędem: " + zBledem);
    }
  }
  return h("a", {
    klasa: ["tile", "tile-serwera", w.poziom && "tile-" + w.poziom], href: adresSerwera(nazwa), klucz: "kafelek-serwera|" + nazwa, "data-serwer": nazwa,
    "aria-label": "Serwer " + nazwa + ": " + w.tekst + (w.opis ? ", " + w.opis : "") + ". Otwórz serwer.",
  },
    h("div", { klasa: "tile-gora" },
      h("div", null, h("h2", { klasa: "k-tytul-karty tile-nazwa-serwera" }, ikona("serwer"), nazwa), h("p", { klasa: "k-maly" }, opisSystemu(st) || "Brak danych o systemie"))),
    h("div", null, h("p", { klasa: ["tile-werdykt", "tekst-" + w.poziom] }, ikona(w.ikona), w.tekst), h("p", { klasa: "k-maly" }, w.opis)),
    st && ctx.niedostepny ? h("p", { klasa: "tile-nieaktualny" }, "Ostatni znany stan z " + (godzina(st.zebrano) || "nieznanej chwili") + ":") : null,
    mierniki, wstegaWezel, zadaniaWezel,
    h("div", { klasa: "tile-stopka" }, h("span", { klasa: "tile-link-tekst" }, "Otwórz serwer"), ikona("szewron-podwojny", "szewron kafelek-szewron")));
}

/* ---------- Wiersze „Co wymaga uwagi”: alarmy wszystkich serwerów i brak łączności ---------- */
function pulpitWierszeUwagi() {
  const wiersze = [];
  for (const nazwa of kolejnoscSerwerow()) {
    const ctx = kontekstSerwera(nazwa);
    if (ctx.wylaczony) continue;
    if (ctx.niedostepny) {
      wiersze.push({ id: pulpitIdPanelu(nazwa, "brak"), serwer: nazwa, poziom: "krytyczny", tekst: tekstLub(ctx.wpis && ctx.wpis.powod, "Serwer " + nazwa + " nie odpowiada."),
        rada: "Sprawdź, czy serwer działa i czy działa na nim usługa danaco-diagnostic.", od: null, alarm: null, wyciszony: null, naprawa: null, brak: true });
      continue;
    }
    const kolejka = sekcjaKolejki(ctx.st);
    for (const a of alarmyPosortowane(ctx.st)) {
      const n = a.naprawa;
      wiersze.push({
        id: pulpitIdPanelu(nazwa, a.id || a.obszar + ":" + a.poziom), serwer: nazwa, poziom: KOLEJNOSC_ALARMOW[a.poziom] === undefined ? "ostrzezenie" : a.poziom, tekst: tekstLub(a.tekst, "Alarm bez opisu."),
        rada: typeof a.rada === "string" && a.rada ? a.rada : null, od: ms(a.od), alarm: a, wyciszony: wyciszenieAlarmu(a), brak: false,
        naprawa: n && kolejka && n.state === "ready" ? kolejka.ready.find((x) => x.id === n.id) || null : null,
      });
    }
  }
  return wiersze;
}

function pulpitDanePanelu(wiersz) {
  if (wiersz.alarm) return danePanelu("alarm", wiersz.serwer, wiersz.alarm);
  return {
    title: "Brak łączności", kicker: "Serwer " + wiersz.serwer, pageHref: adresSerwera(wiersz.serwer), actions: [],
    facts: [{ id: "powod", label: "Powód", value: wiersz.tekst }, { id: "rada", label: "Co zrobić", value: wiersz.rada }],
    related: [{ label: "Serwer " + wiersz.serwer, href: adresSerwera(wiersz.serwer) }],
  };
}

/* ---------- Działania zbiorcze: jedno okno potwierdzenia dla wszystkich zaznaczonych ---------- */
export function pulpitSkroc(tekst, maks) {
  return tekst.length > maks ? tekst.slice(0, maks - 1) + "…" : tekst;
}

/* Okna działań zbiorczych (potwierdzenie, seria wywołań usługi) są w pakiecie „szczegoly” (`dashboard-actions.js`), ładowanym razem z widokami szczegółów, gdy na Pulpicie są alarmy. */
function pulpitAkcjaZbiorcza(nazwa, ...argumenty) {
  const api = pakietNaZadanieGotowy("szczegoly");
  if (api) api[nazwa](...argumenty);
  else { zaladujPakietNaZadanie("szczegoly"); powiadom("Wczytuję okno działania — spróbuj za chwilę.", "info"); }
}

function pulpitPrzyciskiZbiorcze(grupa) {
  return (zaznaczone) => {
    const wyciszenie = pulpitDoWyciszenia(zaznaczone).length > 0;
    const naprawy = pulpitDoZatwierdzenia(zaznaczone).length > 0;
    return [
      naprawy ? h("button", { type: "button", klasa: "button button-maly", klucz: "zatwierdz", "data-akcja": "uwaga-zatwierdz", opis: "Otwiera jedno okno z naprawami zaznaczonych alarmów; nic nie wykona się bez potwierdzenia.", onclick: () => pulpitAkcjaZbiorcza("pulpitAkcjaZatwierdz", zaznaczone, grupa) }, "Zatwierdź naprawy") : null,
      ...CZASY_WYCISZENIA_ALARMU.filter((c) => c.na === "4h" || c.na === "24h").map((c) => wyciszenie
        ? h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "wycisz|" + c.na, "data-akcja": "uwaga-wycisz-" + c.na, opis: "Otwiera jedno okno wyciszenia zaznaczonych krytycznych alarmów na " + c.opis + ".", onclick: () => pulpitAkcjaZbiorcza("pulpitAkcjaWycisz", zaznaczone, c, grupa) }, "Wycisz " + c.tekst)
        : null),
    ];
  };
}

/* ---------- Tabela jednej grupy ---------- */
function pulpitWierszTabeli(w) {
  return h("div", { klasa: "dashboard-uwaga-wiersz", klucz: "uwaga|" + w.id },
    h("span", { klasa: "dashboard-uwaga-tekst" }, w.tekst),
    w.rada ? h("span", { klasa: "dashboard-uwaga-rada k-maly" }, h("strong", null, "Co zrobić: "), w.rada) : null,
    w.wyciszony || w.naprawa ? h("span", { klasa: "dashboard-uwaga-znaczniki" }, w.wyciszony ? plakietkaWyciszenia(w.wyciszony, "wyciszenie|" + w.id) : null, w.naprawa ? plakietka("info", "Naprawa gotowa", "System przygotował naprawę; czeka na zatwierdzenie.", "naprawa|" + w.id) : null) : null);
}

function pulpitTabelaGrupy(grupa, st) {
  const element = (w) => (w.alarm ? adresElementuAlarmu(w.serwer, w.alarm, stanSerweraPoNazwie(w.serwer)) : null);
  return dataTable({
    key: "uwaga-" + grupa.id, label: "Alarmy: " + grupa.label, rowLabel: (w) => pulpitSkroc(w.serwer + ": " + w.tekst, 90), select: true, emptyText: "Brak alarmów.",
    columns: [
      { id: "alarm", label: "Alarm", priority: 1, main: true, render: pulpitWierszTabeli },
      { id: "serwer", label: "Serwer", priority: 2, sortable: true, value: (w) => w.serwer, render: (w) => h("a", { href: adresSerwera(w.serwer), klasa: "badge-rola" }, w.serwer) },
      { id: "element", label: "Dotyczy", priority: 3, render: (w) => (element(w) ? h("a", { href: element(w).adres }, element(w).tekst) : "—") },
      { id: "od", label: "Od kiedy", priority: 2, sortable: true, value: (w) => w.od, render: (w) => (w.alarm && w.alarm.od ? "od " + (wiekOd(w.alarm.od) || "chwili") : "—") },
    ],
    rows: grupa.wiersze,
    actions: (w) => ({ main: { label: "Szczegóły", rowClick: true, icon: "arrow", onclick: () => openDetailPanel(w.id), attrs: { "data-panel-opener": w.id } } }),
    bulk: pulpitPrzyciskiZbiorcze(grupa.id),
  });
}

function pulpitPrzelaczGrupe(stan, grupa) {
  const biezace = Array.isArray(stan.more) ? stan.more : [];
  const nowe = grupa.rozwinieta ? biezace.filter((id) => id !== grupa.id) : biezace.concat(grupa.id);
  zmienParametryAdresu({ more: nowe.length ? nowe.join(",") : null });
  odswiezWidok();
}

function pulpitSekcjaGrupy(grupa, stan) {
  const wiecej = grupa.ukryte > 0 || (grupa.rozwinieta && grupa.razem > grupa.limit)
    ? h("button", { type: "button", klasa: "button button-obrys button-maly dashboard-uwaga-wiecej", klucz: "wiecej", "data-akcja": "uwaga-more", "aria-expanded": grupa.rozwinieta ? "true" : "false", onclick: () => pulpitPrzelaczGrupe(stan, grupa) },
      grupa.rozwinieta ? "Pokaż mniej" : "Pokaż jeszcze " + grupa.ukryte)
    : null;
  return section({ key: "uwaga-grupa-" + grupa.id, level: "h3", title: grupa.label + " (" + grupa.razem + ")", collapsible: true, collapsed: grupa.id === "informacje" && !grupa.rozwinieta },
    pulpitTabelaGrupy(grupa), wiecej);
}

function pulpitCoWymagaUwagi() {
  const wiersze = pulpitWierszeUwagi();
  if (wiersze.length && app.tryb === "na-zywo") zaladujPakietNaZadanie("szczegoly");
  const nazwy = kolejnoscSerwerow();
  const stan = parseListState(app.trasa ? app.trasa.parametry : {}, {});
  const bezPowaznych = !wiersze.some((w) => pulpitGrupaPoziomu(w.poziom) !== "informacje");
  const serwery = [...new Set(wiersze.map((w) => w.serwer))];
  const wymiary = [{ id: "poziom", label: "Poziom", options: PULPIT_GRUPY_UWAGI.map((g) => ({ value: g.id, label: g.label })), value: (w) => pulpitGrupaPoziomu(w.poziom) }]
    .concat(serwery.length > 1 ? [{ id: "serwer", label: "Serwer", options: serwery.map((n) => ({ value: n, label: n })), value: (w) => w.serwer }] : []);
  const lista = wiersze.length ? filterList({
    key: "uwaga-pulpit", label: "Filtry alarmów", items: wiersze, text: (w) => w.tekst + " " + w.serwer + " " + (w.rada || ""), dimensions: wymiary, step: 1000, emptyText: "Brak alarmów.",
    render: (widoczne) => pulpitUkladGrup(widoczne, stan).map((g) => pulpitSekcjaGrupy(g, stan)),
  }) : null;
  const panel = detailPanel({ key: "pulpit-uwaga", items: wiersze, getId: (w) => w.id, render: pulpitDanePanelu });
  const brakProblemow = pustyKomunikat((nazwy.length === 2 ? "Na obu serwerach" : "Na wszystkich serwerach") + " wszystko w porządku. Ostatni pomiar: " + (godzina(app.stan.wygenerowano) || "—") + ".");
  const alarmyLink = nazwy.length === 1 ? { actions: linkStrzalka("Wszystkie alarmy", adresObszaru(nazwy[0], "alarmy"), "alarmy|" + nazwy[0]) } : {};
  return section(Object.assign({ key: "uwaga-pulpit", title: "Co wymaga uwagi", subtitle: "Alarmy wszystkich serwerów: krytyczne, ostrzeżenia i informacje. Zaznacz kilka, żeby zatwierdzić naprawy albo wyciszyć." }, alarmyLink),
    bezPowaznych ? brakProblemow : null, lista ? detailLayout(lista, panel) : null);
}

/* ---------- Ostatnie naprawy: pięć najnowszych wpisów i przejście do Historii czynności ---------- */
function pulpitOstatnieNaprawy() {
  if (app.tryb !== "na-zywo") return null;
  return section({ key: "ostatnie-naprawy", title: "Ostatnie naprawy", subtitle: "Pięć ostatnich napraw na serwerach.", actions: linkStrzalka("Historia czynności", routeAddress("activity-log"), "historia-czynnosci") },
    stanHistoriiNapraw() || tabelaNapraw({ id: "ostatnie-naprawy", zSerwerem: true, pusty: "W dzienniku nie ma jeszcze żadnych napraw." }));
}

export function widokPulpit() {
  const nazwy = kolejnoscSerwerow();
  const werdykty = nazwy.map((n) => ({ n, w: werdykt(pobierz(app.stan, "serwery", n), stanSerweraPoNazwie(n)) }));
  const zle = werdykty.filter((x) => x.w.poziom !== "ok" && x.w.poziom !== "neutralna");
  let lead;
  if (!nazwy.length) lead = "Stan nie zawiera żadnego serwera.";
  else if (!zle.length) {
    const wylaczone = werdykty.filter((x) => x.w.poziom === "neutralna").map((x) => x.n);
    const aktywne = nazwy.length - wylaczone.length;
    const poczatek = aktywne === 1 ? "Serwer działa" : aktywne === 2 ? "Oba serwery działają" : "Wszystkie serwery działają";
    lead = aktywne === 0 ? "Wszystkie serwery są wyłączone." : poczatek + " bez zastrzeżeń." + (wylaczone.length ? " Wyłączone: " + wylaczone.join(", ") + "." : "");
  }
  else lead = zle.map((x) => (x.w.tekst === "Brak łączności" ? "Brak łączności z " + x.n + "." : x.n + " " + x.w.tekst.toLowerCase() + ": " + x.w.opis + ".")).join(" ");
  const kryt = nazwy.reduce((a, n) => a + liczbaAlarmow(stanSerweraPoNazwie(n), "krytyczny"), 0);
  const ost = nazwy.reduce((a, n) => a + liczbaAlarmow(stanSerweraPoNazwie(n), "ostrzezenie"), 0);
  const doZatwierdzenia = liczbaDoZatwierdzenia(nazwy);
  const serwerKolejki = nazwy.find((n) => sekcjaKolejki(stanSerweraPoNazwie(n)));
  return {
    tytul: null, kicker: topicLabelOfRoute("dashboard"), h1: "Stan serwerów", lead, znakWodny: true,
    akcjePasma: moznaZmieniacSerwery() ? [h("a", { klasa: "button button-obrys button-maly", href: adresDodawaniaSerwera(), klucz: "dodaj-serwer" }, ikona("plus"), "Dodaj serwer")] : null,
    skrot: kartaSkrotu([
      ["Stan z", godzina(app.stan.wygenerowano, true)],
      ["Źródło", app.tryb === "na-zywo" ? "bieżący odczyt z usługi" : "plik zapisany przez usługę"],
      ["Alarmy krytyczne", String(kryt)],
      ["Ostrzeżenia", String(ost)],
      ["Zadania z błędem", String(nazwy.reduce((suma, n) => suma + liczbaZadanZBledem(stanSerweraPoNazwie(n)), 0))],
      ["Do zatwierdzenia", doZatwierdzenia === null ? null : h("a", { href: adresObszaru(serwerKolejki, "repair-napraw"), "data-akcja": "do-zatwierdzenia", opis: "Naprawy przygotowane przez system, które czekają na Twoje zatwierdzenie. Otwiera Centrum napraw." }, doZatwierdzenia)],
    ]),
    tresc: [
      h("div", { klasa: "tile-lista-serwerow", klucz: "kafelki-serwerow" }, nazwy.map(kafelekSerwera), kafelekStron()),
      pulpitCoWymagaUwagi(),
      pulpitOstatnieNaprawy(),
    ],
  };
}
