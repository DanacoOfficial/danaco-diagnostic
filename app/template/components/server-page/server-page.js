// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { bajty, bajtyCzesci, godzina, liczba, liczbaLub, pierwszaWielka, pobierz, tekstLub, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, idAlarmu } from "../../common/routes.js";
import { ETYKIETY_STOPNI, progi, stopien } from "../../common/ratings.js";
import { plakietka } from "../badge/badge.js";
import { wstega } from "../ribbon/ribbon.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { pustyKomunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { ETYKIETY_ALARMOW, adresElementuAlarmu, alarmyPosortowane } from "../alarm/alarm.js";
import { alarmyDzialaniaKarty, plakietkaWyciszenia, wyciszenieAlarmu } from "../alert-actions/alert-actions.js";
import { POZIOM_PLAKIETKI } from "../../common/for-areas.js";
import { ocenaProcesora } from "../processor/processor.js";
import { ocenaPamieci, ocenaSwapu } from "../memory/memory.js";
import { dyskiPosortowane } from "../disks/disks.js";
import { punktyGodziny } from "../chart/chart.js";
import { OBSZARY, ocenyObszarow } from "../../common/areas-registry.js";
import { kontekstSerwera, uwagiOStanieSerwera, werdykt } from "../../common/servers.js";
import { akcjeSerwera } from "../server-addition/server-addition.js";
import { tileGroup } from "../tile-group/tile-group.js";
import { danePanelu } from "../details/details.js";
import { OBSZARY_GRUPY, kafelkiObszarowSerwera } from "../areas/areas-model.js";
import { topicLabelOfState } from "../../common/route-registry.js";

/* ---------- Strona serwera: metryki (lista faktów), ostatnia godzina, alarmy (lista z rozwijaniem i panelem), obszary w grupach menu ---------- */
function zdanieWerdyktu(w, ctx) {
  if (ctx.niedostepny) return tekstLub(ctx.wpis && ctx.wpis.powod, "Serwer nie odpowiada.");
  const najwazniejszy = alarmyPosortowane(ctx.st)[0];
  if (w.poziom === "ok") return "Wszystko działa, jak powinno. Nie ma żadnych alarmów.";
  return (najwazniejszy && najwazniejszy.poziom !== "informacja" ? tekstLub(najwazniejszy.tekst, "") + " " : "") + pierwszaWielka(w.opis) + ".";
}

/* Metryka jako wiersz listy faktów: wartość z jednostką, stan (tylko gdy nie „w normie”), kontekst i przejście do obszaru. */
function metrykaSerwera(id, etykieta, wartosc, jednostka, kontekst, poziom, adres, opis) {
  const pusty = wartosc === null || wartosc === undefined || wartosc === "";
  return {
    id, label: etykieta, tooltip: opis, value: pusty ? null : wartosc + (jednostka ? " " + jednostka : ""), hint: kontekst || null,
    state: poziom && poziom !== "ok" ? { level: poziom, text: ETYKIETY_STOPNI[poziom] || "Uwaga" } : null, href: adres, linkLabel: "Szczegóły",
  };
}

function metrykiSerwera(serwer, st) {
  const pr = progi();
  const pam = st.pamiec && typeof st.pamiec === "object" ? st.pamiec : {};
  const dysk = dyskiPosortowane(st)[0] || null;
  const czDost = bajtyCzesci(pam.dostepne_b);
  const czSwap = bajtyCzesci(pam.swap_uzyte_b);
  const swap = liczbaLub(pam.swap_razem_b, 0) > 0
    ? metrykaSerwera("swap", "Swap zajęty", czSwap && czSwap.wartosc, czSwap && czSwap.jednostka, "z " + bajty(pam.swap_razem_b), ocenaSwapu(st) || "ok", adresObszaru(serwer, "pamiec", "swap"), OPISY.karta.swap)
    : metrykaSerwera("swap", "Swap", "Brak", null, "Ten serwer nie ma pamięci zapasowej na dysku (swap).", null, adresObszaru(serwer, "pamiec"), OPISY.karta.swap);
  return [
    metrykaSerwera("procesor", "Procesor", liczba(pobierz(st, "procesor", "uzycie_proc"), 0), "%", "zajęte", ocenaProcesora(st) || "ok", adresObszaru(serwer, "procesor"), OPISY.karta.procesor),
    metrykaSerwera("pamiec", "Pamięć dostępna", czDost && czDost.wartosc, czDost && czDost.jednostka, "z " + (bajty(pam.razem_b) || "—"), ocenaPamieci(pam) || "ok", adresObszaru(serwer, "pamiec"), OPISY.zasoby.ramDostepna),
    swap,
    metrykaSerwera("dysk", "Najpełniejszy dysk", dysk ? liczba(dysk.uzycie_proc, 0) : null, dysk ? "%" : null, dysk ? tekstLub(dysk.punkt, "") : null, dysk ? (stopien(dysk.uzycie_proc, pr.dysk_proc) || "ok") : "ok", adresObszaru(serwer, "dyski"), OPISY.karta.dysk),
  ];
}

/* ---------- Alarmy: wiersze z rozwijaniem (co zrobić, element, czynności) i panel szczegółów ---------- */
function wierszeAlarmow(alarmy) {
  return alarmy.map((a, i) => ({ id: (idAlarmu(a).replace(/[^A-Za-z0-9_.:@/+-]/g, "_").slice(0, 190) + "." + i), alarm: a, panel: idAlarmu(a), poziom: a.poziom, od: a.od || null }));
}

function rozwinieteAlarmu(serwer, st, wiersz) {
  const a = wiersz.alarm;
  const element = adresElementuAlarmu(serwer, a, st);
  return [
    typeof a.rada === "string" && a.rada ? h("p", { klucz: "rada" }, h("strong", null, "Co zrobić: "), a.rada) : null,
    h("p", { klasa: "alarm-pigulki", klucz: "pigulki" }, element ? h("a", { href: element.adres }, element.tekst) : h("span", { klasa: "przyciszone", opis: OPISY.stany.alarmObszar }, "Dotyczy: " + tekstLub(a.obszar, "—")),
      wyciszenieAlarmu(a) ? plakietkaWyciszenia(wyciszenieAlarmu(a), "wyciszenie") : null),
    alarmyDzialaniaKarty(a, serwer, st),
  ];
}

function tabelaAlarmow(serwer, st, wiersze) {
  return dataTable({
    key: "serwer-alarmy", label: "Alarmy serwera " + serwer, rowLabel: (w) => tekstLub(w.alarm.tekst, "Alarm bez opisu."), emptyText: "Brak alarmów.",
    columns: [
      { id: "poziom", label: "Poziom", priority: 1, render: (w) => plakietka(POZIOM_PLAKIETKI[w.poziom] || "neutralna", ETYKIETY_ALARMOW[w.poziom] || "Alarm", OPISY.stany.alarm[w.poziom] || null) },
      { id: "alarm", label: "Alarm", priority: 1, main: true, render: (w) => tekstLub(w.alarm.tekst, "Alarm bez opisu.") },
      { id: "od", label: "Od kiedy", priority: 2, render: (w) => (w.od ? "od " + (wiekOd(w.od) || "chwili") : "—") },
    ],
    rows: wiersze,
    actions: (w) => ({ main: { label: "Szczegóły", rowClick: true, icon: "strzalka", onclick: () => openDetailPanel(w.panel), attrs: { "data-panel-opener": w.panel } } }),
    expand: { what: "szczegóły alarmu", height: 96, load: (w) => Promise.resolve(w), render: (w) => rozwinieteAlarmu(serwer, st, w) },
  });
}

function sekcjaAlarmow(serwer, st) {
  const alarmy = alarmyPosortowane(st);
  const wiersze = wierszeAlarmow(alarmy);
  const link = alarmy.length ? linkStrzalka("Wszystkie alarmy (" + alarmy.length + ")", adresObszaru(serwer, "alarmy"), "alarmy|wszystkie") : null;
  if (!alarmy.length) return section({ key: "alarmy-serwera", title: "Alarmy" }, pustyKomunikat("Brak alarmów. Diagnostyka nie widzi żadnego problemu na tym serwerze."));
  const poziomy = [...new Set(alarmy.map((a) => a.poziom))];
  const tabela = alarmy.length > 5 ? filterList({
    key: "serwer-alarmy", label: "Filtry alarmów", items: wiersze, step: 5, text: (w) => tekstLub(w.alarm.tekst, "") + " " + tekstLub(w.alarm.rada, ""),
    dimensions: [{ id: "poziom", label: "Poziom", options: poziomy.map((p) => ({ value: p, label: ETYKIETY_ALARMOW[p] || p })), value: (w) => w.poziom }],
    render: (widoczne) => tabelaAlarmow(serwer, st, widoczne),
  }) : tabelaAlarmow(serwer, st, wiersze);
  const panel = detailPanel({ key: "serwer-alarmy", items: wiersze, getId: (w) => w.panel, render: (w) => danePanelu("alarm", serwer, w.alarm) });
  return section({ key: "alarmy-serwera", title: "Alarmy", subtitle: "Od najważniejszych. Rozwiń wiersz, żeby zobaczyć, co zrobić.", actions: link }, detailLayout(tabela, panel));
}

/* ---------- Obszary: kafelki w grupach menu ---------- */
function sekcjaObszarow(serwer, ctx) {
  const oceny = ocenyObszarow(ctx);
  return section({ key: "obszary-serwera", title: "Co sprawdzić na serwerze", subtitle: "Obszary w grupach jak w menu. Problemy są na wierzchu; pozostałe rozwiniesz przyciskiem „Pokaż jeszcze”." },
    h("div", { klasa: "strona-serwera-obszary", klucz: "obszary-siatka" },
      tileGroup({ key: "obszary-" + serwer, label: "Obszary serwera " + serwer, groups: OBSZARY_GRUPY, tiles: kafelkiObszarowSerwera(OBSZARY, oceny, (id) => adresObszaru(serwer, id)) })));
}

export function widokSerwer(t) {
  const ctx = kontekstSerwera(t.serwer);
  const w = werdykt(ctx.wpis, ctx.st);
  const st = ctx.st;
  const akcje = akcjeSerwera(t.serwer);
  const baza = {
    tytul: t.serwer, kicker: topicLabelOfState(t), h1: t.serwer, plakietka: plakietka(w.poziom, w.tekst), lead: zdanieWerdyktu(w, ctx),
    actions: akcje.actions,
    skrot: kartaSkrotu([
      ["System", st && typeof st.system === "string" ? st.system : null],
      ["Jądro", st && typeof st.jadro === "string" ? st.jadro : null],
      ["Działa od", st && st.rozruch ? (wiekOd(st.rozruch) || "krótko") : null],
      [ctx.niedostepny ? "Ostatni pomiar" : "Pomiar z", st && st.zebrano ? godzina(st.zebrano, true) : null],
    ]),
  };
  if (!st) return Object.assign(baza, { tresc: [akcje.notice, h("div", { klasa: "block", klucz: "uwagi" }, uwagiOStanieSerwera(ctx))] });
  const punkty = punktyGodziny(st);
  return Object.assign(baza, {
    tresc: [
      akcje.notice,
      h("div", { klasa: "block", klucz: "uwagi" }, uwagiOStanieSerwera(ctx)),
      section({ key: "metryki-serwera", title: "Metryki" }, h("div", { klasa: "strona-serwera-metryki" }, factList({ key: "metryki|" + t.serwer, label: "Metryki serwera " + t.serwer, items: metrykiSerwera(t.serwer, st) }))),
      section({ key: "godzina", title: "Ostatnia godzina", subtitle: "Procesor minuta po minucie.", actions: linkStrzalka("Cała ostatnia godzina", adresObszaru(t.serwer, "trend"), "godzina|trend") },
        punkty.length ? h("div", null, wstega(punkty, t.serwer, "wstega|" + t.serwer), h("span", { klasa: "ribbon-podpis" }, h("span", null, godzina(punkty[0].t) || "—"), h("span", null, "słupek to minuta, wysokość to zajęcie procesora"), h("span", null, "teraz")))
          : pustyKomunikat("Usługa zbiera dane. Wstęga pojawi się po kilku minutach pracy.", "info")),
      sekcjaAlarmow(t.serwer, st),
      sekcjaObszarow(t.serwer, ctx),
    ],
  });
}
