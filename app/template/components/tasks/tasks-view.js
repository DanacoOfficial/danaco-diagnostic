// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { dataGodzina, ilosc, ms, tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresUslugi } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { OPIS_ZADANIA_BEZ_URUCHOMIENIA, STANY_WYNIKU_ZADANIA, adresZadania, bladZadania, czasTrwaniaZadania, kontekstUruchomZadanie, kontekstZmianyZadania, nazwaZadania, opisWyniku, zadaniaZStanu } from "./tasks.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { plakietka } from "../badge/badge.js";
import { factList } from "../fact-list/fact-list.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { areaBulkButton, areaExpand, areaKey, areaList, areaMaxRisk, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "../services/area-list.js";

/* ---------- Obszar „Zadania”: zadania zaplanowane (timery systemd) w jednej liście — zadania Danaco przed systemowymi, problemy najpierw; uruchom teraz, włącz i wyłącz zbiorczo jednym oknem ---------- */
const TSK_GROUPS = { danaco: "Danaco", systemowe: "Systemowe" };

export function tskRow(task) {
  let level = "ok";
  let text = "Działa";
  if (bladZadania(task)) { level = "krytyczne"; text = "Błąd"; }
  else if (task.timer_awaria) { level = "krytyczne"; text = "Timer stoi"; }
  else if (task.zalegle === true) { level = "uwaga"; text = "Spóźnione"; }
  else if (task.dziala_teraz) { level = "info"; text = "Trwa teraz"; }
  else if (!task.wlaczone) { level = "neutralna"; text = "Wyłączone"; }
  const group = task.grupa === "danaco" ? "danaco" : "systemowe";
  return { id: task.zadanie, name: nazwaZadania(task), task, level, text, group, rank: (group === "danaco" ? 0 : 10) + areaRank(level) };
}

function tskName(ctx, row) {
  const t = row.task;
  return [h("a", { klasa: "table-nazwa-wiersza", href: adresZadania(ctx.nazwa, t.zadanie) }, row.name), t.opis ? h("span", { klasa: "table-druga-linia", opis: t.opis }, t.opis) : null];
}

function tskState(row) {
  const t = row.task;
  const result = STANY_WYNIKU_ZADANIA[t.wynik] || ["neutralna", String(t.wynik)];
  const hint = row.level === "krytyczne" && t.timer_awaria ? OPISY.zadania.stany.timer : (row.text === "Wyłączone" ? OPISY.zadania.stany.wylaczone : opisWyniku(t));
  return [plakietka(row.level, row.text, hint),
    t.zalegle && row.text !== "Spóźnione" ? plakietka("uwaga", "Spóźnione", OPISY.zadania.stany.zalegle) : null,
    t.wynik && t.wynik !== "sukces" && row.text !== "Błąd" ? h("span", { klasa: "table-pod-wartoscia", opis: opisWyniku(t) }, "ostatnio: " + result[1].toLowerCase()) : null,
    t.wynik === "blad" && t.komunikat ? h("span", { klasa: "table-druga-linia", opis: t.komunikat }, t.komunikat) : null];
}

function tskOpen(ctx, task, action) {
  otworzOknoAkcji(action === "uruchom-zadanie-teraz" ? kontekstUruchomZadanie(task, ctx.nazwa) : kontekstZmianyZadania(task, ctx.nazwa, action));
}

export function tskActions(ctx) {
  return (row) => {
    const t = row.task;
    const items = [];
    if (t.zmiana_mozliwa) {
      const action = t.wlaczone ? "wylacz-zadanie" : "wlacz-zadanie";
      items.push({ id: "tsk-" + action, label: t.wlaczone ? "Wyłącz zadanie" : "Włącz zadanie", danger: t.wlaczone, disabled: !!ctx.blokada, reason: ctx.blokada, opis: OPISY.zadania[t.wlaczone ? "wylacz" : "wlacz"], onclick: () => tskOpen(ctx, t, action) });
    }
    items.push({ id: "tsk-page", label: "Strona zadania", href: adresZadania(ctx.nazwa, t.zadanie) });
    const run = t.uruchom_mozliwe && !t.dziala_teraz;
    return {
      main: run ? { label: "Uruchom", icon: "start", opis: OPISY.zadania.uruchom, onclick: () => tskOpen(ctx, t, "uruchom-zadanie-teraz"), attrs: { "aria-disabled": ctx.blokada ? "true" : null } } : null,
      more: items.concat(!t.uruchom_mozliwe ? [{ id: "tsk-blocked", label: "Uruchomienie niedostępne", disabled: true, reason: OPIS_ZADANIA_BEZ_URUCHOMIENIA }] : []),
    };
  };
}

export function tskDetails(ctx, row) {
  const t = row.task;
  const result = STANY_WYNIKU_ZADANIA[t.wynik] || ["neutralna", String(t.wynik)];
  return [
    factList({
      key: "zadanie-" + t.zadanie, label: "Szczegóły zadania " + row.name,
      items: [
        { id: "opis", label: "Opis", value: tekstLub(t.opis, null) },
        { id: "harmonogram", label: "Harmonogram", value: tekstLub(t.harmonogram, null) },
        { id: "wynik", label: "Wynik ostatniego przebiegu", value: result[1], state: { level: result[0], text: result[1] }, hint: opisWyniku(t) },
        { id: "ostatnie", label: "Ostatnie uruchomienie", value: t.ostatnie ? dataGodzina(t.ostatnie) + (Number.isFinite(t.czas_trwania_s) ? " (trwało " + czasTrwaniaZadania(t.czas_trwania_s) + ")" : "") : null },
        { id: "nastepne", label: "Następne uruchomienie", value: t.nastepne ? dataGodzina(t.nastepne) : null },
        { id: "timer", label: "Timer", value: t.zadanie, mono: true, copy: true, state: t.timer_awaria ? { level: "krytyczne", text: "Stoi" } : (t.wlaczone ? { level: "ok", text: "Włączony" } : { level: "neutralna", text: "Wyłączony" }) },
        { id: "usluga", label: "Usługa uruchamiana przez timer", value: t.usluga, mono: true, href: t.usluga ? adresUslugi(ctx.nazwa, t.usluga) : null, linkLabel: "Strona usługi" },
        { id: "autostart", label: "Uruchamiane przy starcie serwera", value: t.autostart === true ? "tak" : (t.autostart === false ? "nie" : null) },
      ],
    }),
    h("p", { klasa: "area-links", klucz: "zadania|linki|" + t.zadanie }, linkStrzalka("Historia przebiegów i dziennik", adresZadania(ctx.nazwa, t.zadanie))),
  ];
}

const TSK_BULK = {
  "uruchom-zadanie-teraz": {
    label: "Uruchom teraz", effects: ["Każde zadanie ruszy od razu pod nadzorem systemu; dłuższe zostaną w tle, a wynik pojawi się na ich stronach.", "Harmonogramy się nie zmieniają."],
    reversible: { value: "no", note: "Uruchomionego zadania nie da się zatrzymać z tej strony." }, parallel: 2,
    eligible: (t) => (t.dziala_teraz ? "Zadanie właśnie trwa." : (t.uruchom_mozliwe ? true : OPIS_ZADANIA_BEZ_URUCHOMIENIA)),
    risk: (rows) => ({ level: areaMaxRisk(rows.map((r) => (r.task.kopia ? "srednie" : "niskie"))), reason: rows.some((r) => r.task.kopia) ? "Kopia zapasowa obciąży dysk." : "Zadania robią to samo, co i tak robią według harmonogramu." }),
  },
  "wlacz-zadanie": {
    label: "Włącz", effects: ["Zadania zaczną uruchamiać się według harmonogramu i będą włączane razem z serwerem."], reversible: { value: "yes", note: "„Wyłącz”." }, parallel: 3,
    eligible: (t) => (!t.zmiana_mozliwa ? "Zadania nie da się przełączyć." : (t.wlaczone ? "Zadanie jest już włączone." : true)), risk: () => ({ level: "niskie", reason: "Zadania wrócą do swojego zwykłego rytmu." }),
  },
  "wylacz-zadanie": {
    label: "Wyłącz", danger: true, effects: ["Zadania przestaną uruchamiać się same, dopóki ich nie włączysz.", "Przebiegi, które właśnie trwają, dokończą się normalnie."], reversible: { value: "yes", note: "„Włącz”." }, parallel: 3,
    eligible: (t) => (!t.zmiana_mozliwa ? "Zadania nie da się przełączyć." : (!t.wlaczone ? "Zadanie jest już wyłączone." : true)), risk: () => ({ level: "srednie", reason: "To, co zadania robiły automatycznie, przestanie się wykonywać." }),
  },
};

export function tskBulk(ctx, key, chosen) {
  return Object.keys(TSK_BULK).map((action) => {
    const spec = TSK_BULK[action];
    return areaBulkButton({
      id: action, label: spec.label, verb: spec.label, what: "zadań", ctx, tableKey: key, danger: spec.danger === true, parallel: spec.parallel,
      title: (n) => spec.label + ": " + ilosc(n, "zadanie", "zadania", "zadań") + "?", name: (row) => row.name, effects: spec.effects, reversible: spec.reversible, risk: spec.risk,
      eligible: (row) => spec.eligible(row.task), run: (row) => wykonajNaprawe(ctx.nazwa, action, { jednostka: row.task.zadanie }), doneText: (n) => spec.label + ": " + ilosc(n, "zadanie", "zadania", "zadań"),
    }, chosen);
  });
}

export function trescZadanWidok(ctx) {
  const st = ctx.st;
  if (!st.zadania || typeof st.zadania !== "object") return { statystyki: [], tresc: [pustyKomunikat("Ten serwer nie przekazał danych o zadaniach. Wymaga nowszej wersji diagnostyki.", "info")] };
  const problem = areaUnavailable(st.zadania);
  const tasks = problem ? [] : zadaniaZStanu(st);
  const rows = tasks.map(tskRow);
  const key = areaKey(ctx, "zadania");
  const resource = areaResource(ctx, rows, problem ? "Nie udało się odczytać zadań: " + problem : null);
  const errors = tasks.filter(bladZadania).length;
  const late = tasks.filter((z) => z.zalegle === true).length;
  const columns = [
    { id: "zadanie", label: "Zadanie", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => tskName(ctx, r) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: tskState },
    { id: "harmonogram", label: "Harmonogram", priority: 2, sortable: true, value: (r) => r.task.harmonogram || "", render: (r) => tekstLub(r.task.harmonogram, "—") },
    { id: "ostatnie", label: "Ostatnio", priority: 3, sortable: true, value: (r) => ms(r.task.ostatnie), render: (r) => [r.task.ostatnie ? dataGodzina(r.task.ostatnie) : "—", Number.isFinite(r.task.czas_trwania_s) ? h("span", { klasa: "table-pod-wartoscia" }, "trwało " + czasTrwaniaZadania(r.task.czas_trwania_s)) : null] },
    { id: "nastepne", label: "Następne", priority: 4, sortable: true, value: (r) => ms(r.task.nastepne), render: (r) => (r.task.nastepne ? dataGodzina(r.task.nastepne) : "—") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.text), options: areaStateOptions(rows, (r) => r.level, (r) => r.text) },
    { id: "grupa", label: "Grupa", value: (r) => r.group, options: Object.keys(TSK_GROUPS).filter((id) => rows.some((r) => r.group === id)).map((id) => ({ value: id, label: TSK_GROUPS[id] })) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Zadania zaplanowane serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Na tym serwerze nie ma zadań.", step: 20,
    text: (r) => r.name + " " + (r.task.opis || "") + " " + (r.task.harmonogram || ""), rowLabel: (r) => r.name, select: true,
    bulk: (chosen) => tskBulk(ctx, key, chosen), actions: tskActions(ctx), expand: areaExpand("szczegóły zadania", (r) => tskDetails(ctx, r), 240),
  });
  const headline = [ilosc(tasks.length, "zadanie", "zadania", "zadań"), errors ? errors + " z błędem" : null, late ? ilosc(late, "spóźnione", "spóźnione", "spóźnionych") : null].filter(Boolean).join(" · ");
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      problem ? komunikat("uwaga", "Nie udało się odczytać zadań: " + problem + ".") : areaSummary("zadania", [
        { id: "razem", label: "Zadania", value: tasks.length + " (Danaco: " + tasks.filter((z) => z.grupa === "danaco").length + ")", hint: OPISY.zadania.sekcja },
        { id: "bledy", label: "Z błędem", value: errors, state: errors ? { level: "krytyczne", text: "Wymaga reakcji" } : { level: "ok", text: "Brak" }, hint: OPISY.zadania.stany.blad },
        { id: "spoznione", label: "Spóźnione", value: late, state: late ? { level: "uwaga", text: "Do sprawdzenia" } : null, hint: OPISY.zadania.stany.zalegle },
        { id: "trwaja", label: "Trwają teraz", value: tasks.filter((z) => z.dziala_teraz).length, hint: OPISY.zadania.stany.trwa },
        { id: "wylaczone", label: "Wyłączone", value: tasks.filter((z) => !z.wlaczone).length, hint: OPISY.zadania.stany.wylaczone },
      ], "Stan zadań", headline),
      areaSection({ key: "zadania", title: "Zadania zaplanowane", subtitle: "Najpierw zadania z błędem lub spóźnione, zadania Danaco przed systemowymi. Nazwa prowadzi do historii przebiegów i dziennika." },
        resource, { what: "listę zadań", emptyWhat: "zadań", height: 240 }, list),
    ],
  };
}
