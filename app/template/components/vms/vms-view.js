// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { dataGodzina, ilosc, liczba, liczbaLub, ms, tekstLub, wiek, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresMaszyny, sciezkaPoprawna } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { STANY_MASZYN, kontekstUruchomMaszyne, maszynyStrefy, otworzOknoWynikow, ryzykoMaszyny, strefy, zatrzymajMaszyne } from "./vms.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { plakietka } from "../badge/badge.js";
import { factList } from "../fact-list/fact-list.js";
import { section } from "../section/section.js";
import { elementSciezki } from "../path-element/path-element.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { areaBulkButton, areaExpand, areaKey, areaList, areaMaxRisk, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "../services/area-list.js";

/* ---------- Obszar „Maszyny wirtualne”: strefy jako fakty z przyciskiem „Uruchom maszynę”, jedna lista maszyn wszystkich stref (problemy najpierw), wiersz rozwijany,
   „Pobierz wyniki” przy wierszu i zatrzymanie (menu „⋯” albo zbiorczo jednym oknem potwierdzenia) ---------- */
function vmsRow(zone, machine) {
  const known = STANY_MASZYN[machine.stan] || ["info", String(machine.stan)];
  const level = machine.podejrzenie_zawieszenia ? "krytyczne" : known[0];
  const text = machine.podejrzenie_zawieszenia ? "Nie odpowiada" : known[1];
  return { id: zone.strefa + ":" + machine.gniazdo, name: zone.strefa + " · gniazdo " + machine.gniazdo, zone, machine, level, text, rank: areaRank(level) };
}

function vmsName(ctx, row) {
  return [h("a", { klasa: "table-nazwa-wiersza", href: adresMaszyny(ctx.nazwa, row.zone.strefa, row.machine.gniazdo) }, "Gniazdo " + row.machine.gniazdo),
    h("span", { klasa: "table-druga-linia" }, "strefa " + row.zone.strefa)];
}

function vmsState(row) {
  const m = row.machine;
  const known = STANY_MASZYN[m.stan] || ["info", String(m.stan)];
  return [plakietka(row.level, row.text, row.machine.podejrzenie_zawieszenia ? tekstLub(m.powod_podejrzenia, null) : (OPISY.stany.maszyna[m.stan] || OPISY.stany.maszyna.inny)),
    m.podejrzenie_zawieszenia ? h("span", { klasa: "table-druga-linia", opis: m.powod_podejrzenia }, tekstLub(m.powod_podejrzenia, "")) : (known && m.stan !== "zatrzymana" && Number.isFinite(m.bezczynna_s) ? h("span", { klasa: "table-pod-wartoscia" }, "bezczynna " + wiek(m.bezczynna_s)) : null)];
}

function vmsActions(ctx) {
  return (row) => {
    const m = row.machine;
    const items = [];
    const canStop = Array.isArray(m.akcje) && m.akcje.includes("zatrzymaj-maszyne");
    if (canStop) items.push({ id: "vms-stop", label: "Zatrzymaj maszynę", danger: true, disabled: !!ctx.blokada, reason: ctx.blokada, opis: "Wymusi zatrzymanie maszyny. Sesja i wszystko, co w niej zostało, zniknie. Wymaga potwierdzenia.", onclick: () => zatrzymajMaszyne(row.zone, m, ctx.nazwa) });
    else items.push({ id: "vms-nostop", label: "Nic do zatrzymania", disabled: true, reason: m.stan === "zatrzymana" ? "Maszyna jest już zatrzymana, więc nie ma czego zatrzymywać." : tekstLub(m.powod_podejrzenia, "Tej maszyny nie da się zatrzymać z tej strony: nie ma sesji, którą można zakończyć.") });
    items.push({ id: "vms-page", label: "Strona maszyny", href: adresMaszyny(ctx.nazwa, row.zone.strefa, m.gniazdo) });
    return {
      main: m.mozna_pobrac_wyniki ? { label: "Pobierz", icon: "strzalka", opis: OPISY.zarzadzanie.przyciski.pobierzWynikiMaszyny, onclick: () => otworzOknoWynikow(row.zone, m, ctx.nazwa, false), attrs: { "data-akcja-maszyny": "wyniki" } } : null,
      more: items,
    };
  };
}

function vmsDetails(ctx, row) {
  const m = row.machine;
  return [factList({
    key: "maszyna-" + row.id, label: "Szczegóły maszyny " + row.name,
    items: [
      { id: "stan", label: "Stan", value: row.text, state: { level: row.level, text: row.text }, hint: m.powod_podejrzenia || null },
      { id: "odpowiada", label: "Czy odpowiada", value: m.stan === "zatrzymana" ? null : (m.podejrzenie_zawieszenia ? "Nie" : "Tak"), hint: Number.isFinite(m.bezczynna_s) && m.stan !== "zatrzymana" ? "bezczynna " + wiek(m.bezczynna_s) : null },
      { id: "wlasciciel", label: "Uruchomił", value: m.wlasciciel },
      { id: "rola", label: "Rola", value: m.rola },
      { id: "sesja", label: "Sesja", value: m.sesja, mono: true, copy: true },
      { id: "od", label: "Działa od", value: m.od ? dataGodzina(m.od) + " (" + (wiekOd(m.od) || "krótko") + ")" : null },
      { id: "ryzyko", label: "Ryzyko zatrzymania", value: Array.isArray(m.akcje) && m.akcje.includes("zatrzymaj-maszyne") ? (ryzykoMaszyny(m).poziom === "niskie" ? "niskie" : "średnie") : null, hint: Array.isArray(m.akcje) && m.akcje.includes("zatrzymaj-maszyne") ? ryzykoMaszyny(m).powod : null },
    ],
  })];
}

function vmsStopBulk(ctx, key, chosen) {
  return [areaBulkButton({
    id: "zatrzymaj-maszyne", label: "Zatrzymaj", verb: "Zatrzymaj", what: "maszyn", ctx, tableKey: key, danger: true, parallel: 2,
    title: (n) => "Zatrzymać " + ilosc(n, "maszynę", "maszyny", "maszyn") + "?", name: (row) => row.name,
    effects: ["Każda maszyna zostanie zatrzymana siłą; sesja i wszystko, co w niej zostało, zniknie.", "Pobierz wyniki pracy przed zatrzymaniem: przycisk „Pobierz” przy wierszu."],
    risk: (picked) => ({ level: areaMaxRisk(picked.map((row) => ryzykoMaszyny(row.machine).poziom)), reason: "Ktoś może w tych maszynach właśnie pracować." }),
    reversible: { value: "no", note: "Zawartości zatrzymanej maszyny nie da się odzyskać. Nową maszynę można uruchomić od początku." },
    eligible: (row) => (Array.isArray(row.machine.akcje) && row.machine.akcje.includes("zatrzymaj-maszyne") ? true : (row.machine.stan === "zatrzymana" ? "Maszyna jest już zatrzymana." : "Tej maszyny nie da się zatrzymać z tej strony.")),
    run: (row) => wykonajNaprawe(ctx.nazwa, "zatrzymaj-maszyne", { strefa: row.zone.strefa, gniazdo: row.machine.gniazdo }), doneText: (n) => "Zatrzymano " + ilosc(n, "maszynę", "maszyny", "maszyn"),
  }, chosen)];
}

function vmsZoneFacts(ctx, zones) {
  return zones.map((zone) => {
    const canStart = Array.isArray(zone.akcje) && zone.akcje.includes("uruchom-maszyne");
    const why = liczbaLub(zone.wolne_gniazda, 0) > 0 ? "W tej strefie działa już maszyna uruchomiona z tej strony." : "Wszystkie gniazda tej strefy są zajęte.";
    const button = zone.akcje === undefined ? null : (canStart
      ? h("button", {
        type: "button", klasa: "button button-obrys button-maly", "data-akcja": "vms-start", "data-strefa": zone.strefa, klucz: "maszyny|" + zone.strefa + "|uruchom", "aria-disabled": ctx.blokada ? "true" : null,
        opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.uruchomMaszyne, onclick: () => otworzOknoAkcji(kontekstUruchomMaszyne(zone, ctx.nazwa)),
      }, "Uruchom maszynę")
      : h("span", { klasa: "przyciszone", klucz: "maszyny|" + zone.strefa + "|brak-startu", opis: why }, "Nie można teraz uruchomić maszyny"));
    return {
      id: "strefa-" + zone.strefa, label: "Strefa " + zone.strefa, tooltip: OPISY.maszynyStrefa.strefa,
      value: [ilosc(liczbaLub(zone.gniazda, 0), "gniazdo", "gniazda", "gniazd") + " · " + (Number.isFinite(zone.wolne_gb) ? liczba(zone.wolne_gb, 1) + " GB wolnego miejsca" : "wolne miejsce nieznane") + " · w kolejce: " + liczbaLub(zone.kolejka, 0), " ", button],
      hint: sciezkaPoprawna(zone.katalog) ? null : null,
    };
  });
}

export function trescMaszynWidok(ctx) {
  const problem = areaUnavailable(ctx.st.maszyny);
  if (problem) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać maszyn wirtualnych: " + problem + ".")] };
  const zones = strefy(ctx.st);
  if (!zones.length) return { statystyki: [], tresc: [pustyKomunikat("Ten serwer nie ma maszyn wirtualnych.", "info")] };
  const machines = zones.flatMap((z) => maszynyStrefy(z).map((m) => vmsRow(z, m)));
  const key = areaKey(ctx, "maszyny");
  const resource = areaResource(ctx, machines, null);
  const slots = zones.reduce((a, z) => a + liczbaLub(z.gniazda, 0), 0);
  const running = machines.filter((r) => r.machine.stan !== "zatrzymana").length;
  const stuck = machines.filter((r) => r.machine.podejrzenie_zawieszenia).length;
  const columns = [
    { id: "maszyna", label: "Maszyna", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => vmsName(ctx, r) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: vmsState },
    { id: "wlasciciel", label: "Uruchomił", priority: 2, sortable: true, value: (r) => r.machine.wlasciciel || "", render: (r) => r.machine.wlasciciel || "—" },
    { id: "od", label: "Od kiedy", priority: 3, sortable: true, value: (r) => ms(r.machine.od), render: (r) => wiekOd(r.machine.od) || "—" },
    { id: "rola", label: "Rola", priority: 4, sortable: true, value: (r) => r.machine.rola || "", render: (r) => r.machine.rola || "—" },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.text), options: areaStateOptions(machines, (r) => r.level, (r) => r.text) },
    { id: "strefa", label: "Strefa", value: (r) => areaToken(r.zone.strefa), options: areaOptions(machines, (r) => r.zone.strefa, (v) => v) },
  ];
  const list = () => areaList({
    key, ctx, items: machines, label: "Maszyny wirtualne serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Strefy nie mają gniazd.", step: 20,
    text: (r) => r.name + " " + (r.machine.wlasciciel || "") + " " + (r.machine.rola || "") + " " + (r.machine.sesja || ""), rowLabel: (r) => r.name, select: true,
    bulk: (chosen) => vmsStopBulk(ctx, key, chosen), actions: vmsActions(ctx), expand: areaExpand("szczegóły maszyny", (r) => vmsDetails(ctx, r), 200),
  });
  const zoneKatalog = zones.filter((z) => sciezkaPoprawna(z.katalog));
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      areaSummary("maszyny", [
        { id: "dzialaja", label: "Działają", value: running },
        { id: "nieodpowiadaja", label: "Nie odpowiadają", value: stuck, state: stuck ? { level: "krytyczne", text: "Wymaga reakcji" } : { level: "ok", text: "Brak" } },
        { id: "wolne", label: "Wolne gniazda", value: Math.max(0, slots - running) + " z " + slots, hint: OPISY.maszynyStrefa.gniazda },
        { id: "kolejka", label: "W kolejce", value: zones.reduce((a, z) => a + liczbaLub(z.kolejka, 0), 0), hint: OPISY.maszynyStrefa.kolejka },
      ], "Stan maszyn", [running + " działa", stuck ? stuck + " nie odpowiada" : null, "wolne gniazda: " + Math.max(0, slots - running)].filter(Boolean).join(" · ")),
      section({ key: "maszyny-strefy", title: "Strefy", subtitle: "Każda strefa ma własne gniazda; maszyna zajmuje jedno z nich." },
        factList({ key: "strefy", label: "Strefy maszyn wirtualnych", items: vmsZoneFacts(ctx, zones).concat(zoneKatalog.map((z) => ({ id: "katalog-" + z.strefa, label: "Katalog strefy " + z.strefa, value: elementSciezki(ctx.nazwa, z.katalog, { zwarty: true, etykieta: "katalog strefy " + z.strefa, klucz: "strefa-" + z.strefa }), tooltip: OPISY.maszynyStrefa.katalog }))) })),
      areaSection({ key: "maszyny", title: "Maszyny", subtitle: "Najpierw maszyny, które nie odpowiadają. „Pobierz” zbiera wyniki przed zatrzymaniem; zatrzymanie jest w menu „⋯” albo zbiorczo po zaznaczeniu." },
        resource, { what: "listę maszyn", emptyWhat: "maszyn", height: 200 }, list),
    ],
  };
}
