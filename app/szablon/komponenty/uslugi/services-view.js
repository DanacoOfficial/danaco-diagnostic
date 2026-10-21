import { bajty, dataGodzina, ilosc, liczbaLub, ms, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresUslugi, zParametrami } from "../../wspolne/trasy.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { komorkaProjektu, plakietkaWaznosci, nazwaProjektu, STANY_USLUG, WAZNOSCI, ETYKIETY_PLIKU_USLUGI, DZIALANIA_USLUG, KOLEJNOSC_DZIALAN_USLUG, akcjeUslugi, blokadyUslugi, ryzykoUslugi, uslugi } from "./uslugi.js";
import { kontekstAkcjiUslugi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { factList } from "../fact-list/fact-list.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { areaBadge, areaBulkButton, areaExpand, areaKey, areaList, areaMaxRisk, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken, areaUnavailable } from "./area-list.js";

/* ---------- Obszar „Usługi” (etap C3a): podsumowanie, lista z filtrami i tabelą (problemy najpierw), wiersz rozwijany, działania zbiorcze jednym oknem ----------
   Widok jest w pakiecie „obszary”; w programie głównym zostają ocena kafla, opisy i konteksty napraw (`uslugi.js`). Usługi niewczytane i dodatkowe są w tej samej liście
   (filtr „Grupa”), po usługach głównych. Pojedyncze czynności otwierają okno naprawy (przygotuj → wykonaj), zbiorcze — jedno okno potwierdzenia. */
const SVC_ACTION_ICONS = { "uruchom-usluge": "start", "restart-uslugi": "odswiez" };
const SVC_ROW_ACTIONS = ["restart-uslugi", "uruchom-usluge", "zatrzymaj-usluge", "wlacz-usluge-przy-starcie", "wylacz-usluge-przy-starcie"];
const SVC_BULK_COPY = {
  "uruchom-usluge": { effects: ["Każda usługa zostanie uruchomiona; przy błędzie startu jej wynik pokaże przyczynę."], reversible: { value: "yes", note: "Usługi można zatrzymać z powrotem." } },
  "restart-uslugi": { effects: ["Każda usługa zostanie zatrzymana i uruchomiona od nowa; przez kilka sekund nie odpowiada, a trwające połączenia zostaną przerwane."], reversible: { value: "no", note: "Restartu nie da się wycofać; usługi wracają do pracy same." } },
  "zatrzymaj-usluge": { effects: ["Każda usługa zostanie zatrzymana do ręcznego uruchomienia; trwające połączenia zostaną przerwane."], reversible: { value: "yes", note: "Przycisk „Uruchom” (także zbiorczo)." } },
  "wlacz-usluge-przy-starcie": { effects: ["Usługi będą uruchamiać się same po każdym uruchomieniu serwera. To, czy działają teraz, się nie zmienia."], reversible: { value: "yes", note: "„Wyłącz przy starcie”." } },
  "wylacz-usluge-przy-starcie": { effects: ["Usługi nie wstaną po uruchomieniu serwera. To, czy działają teraz, się nie zmienia."], reversible: { value: "yes", note: "„Włącz przy starcie”." } },
};
const SVC_SHORT = { "restart-uslugi": "Restart", "uruchom-usluge": "Start" };
const SVC_GROUPS = { glowne: "Główne", dodatkowe: "Dodatkowe", niewczytane: "Niewczytane" };

function svcRow(unit) {
  const loaded = !unit.niewczytana;
  const known = STANY_USLUG[unit.stan] || ["neutralna", String(unit.stan)];
  const frequent = loaded && !unit.dodatkowa && unit.stan === "dziala" && liczbaLub(unit.restarty, 0) >= 3;
  const level = loaded ? (frequent ? "uwaga" : known[0]) : "neutralna";
  const stateText = loaded ? (frequent ? "Częste restarty" : known[1]) : "Niewczytana";
  const group = unit.niewczytana ? "niewczytane" : (unit.dodatkowa ? "dodatkowe" : "glowne");
  const weightRank = WAZNOSCI[unit.waznosc] ? ["system", "projekt", "narzedzie", "pozostalosc"].indexOf(unit.waznosc) : 9;
  return {
    id: unit.jednostka, name: unit.jednostka, unit, level, stateText, group, weightRank,
    rank: (group === "niewczytane" ? 20 : (group === "dodatkowe" ? 10 : 0)) + areaRank(level),
  };
}

function svcDescription(unit) {
  return tekstLub(unit.opis_prosty || unit.opis, null);
}

function svcName(ctx, row) {
  const description = svcDescription(row.unit);
  return [h("a", { klasa: "tabela-nazwa-wiersza", href: adresUslugi(ctx.nazwa, row.unit.jednostka) }, row.unit.jednostka),
    description ? h("span", { klasa: "tabela-druga-linia", opis: description }, description) : null];
}

function svcState(row) {
  const unit = row.unit;
  const hint = unit.niewczytana ? "System nie trzyma tej usługi w pamięci, bo od uruchomienia serwera nic jej nie uruchomiło." : (OPISY.stany.usluga[unit.stan] || null);
  return [areaBadge(row.level, row.stateText, hint), unit.uwaga ? h("span", { klasa: "tylko-czytnik" }, " " + unit.uwaga) : null];
}

function svcOpen(ctx, unit, action) {
  otworzOknoAkcji(kontekstAkcjiUslugi(action, unit, ctx.nazwa));
}

function svcActions(ctx, row) {
  const unit = row.unit;
  const allowed = akcjeUslugi(unit);
  const primary = allowed.includes("restart-uslugi") && unit.stan === "dziala" ? "restart-uslugi" : (allowed.includes("uruchom-usluge") ? "uruchom-usluge" : null);
  const blocks = blokadyUslugi(unit);
  const items = SVC_ROW_ACTIONS.filter((action) => action !== primary && allowed.includes(action)).map((action) => ({
    id: "svc-" + action, label: DZIALANIA_USLUG[action].tekst, danger: action === "zatrzymaj-usluge", disabled: !!ctx.blokada, reason: ctx.blokada, opis: DZIALANIA_USLUG[action].opis(unit),
    onclick: () => svcOpen(ctx, unit, action),
  }));
  if (!allowed.length) items.push({ id: "svc-blocked", label: "Zmiany niedostępne", disabled: true, reason: blocks["restart-uslugi"] || blocks["zatrzymaj-usluge"] || "Usługi nie można zmieniać z tej strony." });
  items.push({ id: "svc-journal", label: "Dziennik usługi", href: zParametrami(adresObszaru(ctx.nazwa, "dzienniki"), { jednostka: unit.jednostka }) });
  return {
    main: primary ? { label: SVC_SHORT[primary], icon: SVC_ACTION_ICONS[primary], opis: DZIALANIA_USLUG[primary].opis(unit), onclick: () => svcOpen(ctx, unit, primary), attrs: { "aria-disabled": ctx.blokada ? "true" : null } } : null,
    more: items,
  };
}

function svcDetails(ctx, row) {
  const unit = row.unit;
  const levelOfWeight = WAZNOSCI[unit.waznosc];
  const triggers = Array.isArray(unit.wyzwalacze) ? unit.wyzwalacze.filter((x) => typeof x === "string") : [];
  const startup = unit.plik_jednostki ? (ETYKIETY_PLIKU_USLUGI[unit.plik_jednostki] || unit.plik_jednostki) : null;
  return [
    factList({
      key: "usluga-" + unit.jednostka, label: "Szczegóły usługi " + unit.jednostka,
      items: [
        { id: "opis", label: "Opis", value: svcDescription(unit) },
        { id: "stan", label: "Stan", value: unit.pod_stan ? row.stateText + " (" + unit.pod_stan + ")" : row.stateText, state: { level: row.level, text: row.stateText }, hint: unit.uwaga || null },
        { id: "od", label: "W tym stanie od", value: unit.od ? dataGodzina(unit.od) + " (" + (wiekOd(unit.od) || "krótko") + ")" : null },
        { id: "projekt", label: "Projekt", value: nazwaProjektu(unit.projekt) },
        { id: "waznosc", label: "Ważność", value: levelOfWeight ? levelOfWeight.haslo : null },
        { id: "pamiec", label: "Pamięć", value: unit.pamiec_b === null || unit.pamiec_b === undefined ? null : bajty(unit.pamiec_b) },
        { id: "restarty", label: "Samoczynne restarty", value: liczbaLub(unit.restarty, 0) },
        { id: "start", label: "Uruchamia się przy starcie", value: startup },
        { id: "wyzwalacze", label: "Uruchamiana przez", value: triggers.length ? triggers.join(", ") : "stale albo przy starcie serwera", mono: triggers.length > 0 },
        { id: "plik", label: "Plik jednostki", value: unit.sciezka_jednostki, mono: true, copy: true },
      ],
    }),
    h("p", { klasa: "area-links", klucz: "uslugi|linki|" + unit.jednostka },
      linkStrzalka("Otwórz stronę usługi", adresUslugi(ctx.nazwa, unit.jednostka)), " ", linkStrzalka("Dziennik usługi", zParametrami(adresObszaru(ctx.nazwa, "dzienniki"), { jednostka: unit.jednostka }))),
  ];
}

function svcBulkEligible(row, action) {
  const unit = row.unit;
  if (!akcjeUslugi(unit).includes(action)) return blokadyUslugi(unit)[action] || "Ta czynność nie dotyczy usługi w jej obecnym stanie.";
  const destructive = action === "restart-uslugi" || action === "zatrzymaj-usluge" || action === "wylacz-usluge-przy-starcie";
  if (destructive && unit.jednostka === "danaco-diagnostic.service") return "To usługa tej strony — tylko pojedynczo.";
  if (destructive && unit.krytyczna === true) return "Usługa krytyczna dla serwera — tylko pojedynczo, z pełnym opisem skutku.";
  return true;
}

function svcBulkButton(ctx, key, action, chosen) {
  const copy = SVC_BULK_COPY[action];
  const label = DZIALANIA_USLUG[action].tekst;
  return areaBulkButton({
    id: action, label, verb: label, what: "usług", ctx, tableKey: key, danger: action === "zatrzymaj-usluge" || action === "wylacz-usluge-przy-starcie", parallel: 3,
    title: (n) => label + ": " + ilosc(n, "usługa", "usługi", "usług") + "?", name: (row) => row.unit.jednostka, effects: copy.effects, reversible: copy.reversible,
    risk: (picked) => ({ level: areaMaxRisk(picked.map((row) => ryzykoUslugi(row.unit, action).poziom)), reason: "Usługi krytyczne są pomijane przy zatrzymaniu, restarcie i wyłączeniu przy starcie." }),
    eligible: (row) => svcBulkEligible(row, action),
    run: (row) => wykonajNaprawe(ctx.nazwa, action, { jednostka: row.unit.jednostka }),
    doneText: (n) => label + ": " + ilosc(n, "usługa", "usługi", "usług"),
  }, chosen);
}

function svcBulk(ctx, key, chosen) {
  return KOLEJNOSC_DZIALAN_USLUG.map((action) => svcBulkButton(ctx, key, action, chosen));
}

function svcSummary(units) {
  const main = units.filter((u) => !u.dodatkowa && !u.niewczytana);
  const errors = main.filter((u) => u.stan === "awaria").length;
  const running = main.filter((u) => u.stan === "dziala").length;
  const other = main.length - errors - running;
  const frequent = main.filter((u) => liczbaLub(u.restarty, 0) >= 3).length;
  const forClients = units.filter((u) => u.waznosc === "projekt" && u.stan === "dziala").length;
  return [
    { id: "dziala", label: "Działa", value: running + " z " + main.length, hint: "Usługi główne w stanie „Działa”." },
    { id: "blad", label: "Zakończone błędem", value: errors, state: errors ? { level: "krytyczne", text: "Wymaga reakcji" } : { level: "ok", text: "Brak" } },
    { id: "inne", label: "W innym stanie", value: other, state: other ? { level: "uwaga", text: "Do sprawdzenia" } : null },
    { id: "restarty", label: "Częste restarty", value: frequent, hint: "Co najmniej 3 samoczynne restarty.", state: frequent ? { level: "uwaga", text: "Do sprawdzenia" } : null },
    { id: "klienci", label: "Działają dla klientów", value: forClients, hint: WAZNOSCI.projekt.opis },
    { id: "dodatkowe", label: "Dodatkowe i niewczytane", value: units.length - main.length },
  ];
}

function svcHeadline(units) {
  const main = units.filter((u) => !u.dodatkowa && !u.niewczytana);
  const errors = main.filter((u) => u.stan === "awaria").length;
  const running = main.filter((u) => u.stan === "dziala").length;
  const other = main.length - errors - running;
  return [running + " z " + main.length + " działa", errors ? errors + " z błędem" : null, other ? other + " w innym stanie" : null].filter(Boolean).join(" · ");
}

export function trescUslugiWidok(ctx) {
  const key = areaKey(ctx, "uslugi");
  const problem = areaUnavailable(ctx.st.uslugi);
  const units = problem ? [] : uslugi(ctx.st);
  const rows = units.map(svcRow);
  const resource = areaResource(ctx, rows, problem ? "Nie udało się odczytać usług: " + problem : null);
  const groupOptions = Object.keys(SVC_GROUPS).filter((id) => rows.some((r) => r.group === id)).map((id) => ({ value: id, label: SVC_GROUPS[id] }));
  const columns = [
    { id: "usluga", label: "Usługa", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => svcName(ctx, r) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: svcState },
    { id: "waznosc", label: "Ważność", priority: 2, sortable: true, value: (r) => r.weightRank, render: (r) => plakietkaWaznosci(r.unit.waznosc) },
    { id: "od", label: "Od kiedy", priority: 3, sortable: true, value: (r) => ms(r.unit.od), render: (r) => wiekOd(r.unit.od) || "—" },
    { id: "projekt", label: "Projekt", priority: 4, sortable: true, value: (r) => nazwaProjektu(r.unit.projekt) || "", render: (r) => komorkaProjektu(r.unit.projekt) },
    { id: "pamiec", label: "Pamięć", priority: 4, sortable: true, numeric: true, value: (r) => r.unit.pamiec_b, render: (r) => bajty(r.unit.pamiec_b) },
    { id: "restarty", label: "Restarty", priority: 4, sortable: true, numeric: true, value: (r) => liczbaLub(r.unit.restarty, 0), render: (r) => (liczbaLub(r.unit.restarty, 0) > 0 ? h("span", { klasa: "tekst-uwaga" }, String(r.unit.restarty)) : "0") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.stateText), options: areaStateOptions(rows, (r) => r.level, (r) => r.stateText) },
    { id: "grupa", label: "Grupa", value: (r) => r.group, options: groupOptions },
    { id: "waznosc", label: "Ważność", value: (r) => areaToken(WAZNOSCI[r.unit.waznosc] ? r.unit.waznosc : "brak"), options: areaOptions(rows, (r) => (WAZNOSCI[r.unit.waznosc] ? r.unit.waznosc : "brak"), (v) => (WAZNOSCI[v] ? WAZNOSCI[v].tekst : "Bez oceny")) },
    { id: "projekt", label: "Projekt", value: (r) => areaToken(r.unit.projekt || "brak"), options: areaOptions(rows, (r) => r.unit.projekt || "brak", (v) => (v === "brak" ? "Bez projektu" : nazwaProjektu(v))) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Usługi serwera " + ctx.nazwa, defaultSort: "stan", columns, dimensions, emptyText: "Brak usług.", step: 20,
    text: (r) => r.name + " " + (svcDescription(r.unit) || "") + " " + (nazwaProjektu(r.unit.projekt) || "") + " " + r.stateText,
    rowLabel: (r) => r.name, select: true, bulk: (chosen) => svcBulk(ctx, key, chosen), actions: (r) => svcActions(ctx, r),
    expand: areaExpand("szczegóły usługi", (r) => svcDetails(ctx, r), 240),
  });
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      problem ? null : areaSummary("uslugi", svcSummary(units), "Stan usług", svcHeadline(units)),
      areaSection({ key: "uslugi", title: "Usługi systemowe", subtitle: "Najpierw usługi z błędem, potem pozostałe; zaznacz kilka, żeby uruchomić je, zatrzymać albo uruchomić ponownie jednym potwierdzeniem." },
        resource, { what: "listę usług", emptyWhat: "usług", height: 320, onRetry: resource.reload }, list),
    ],
  };
}
