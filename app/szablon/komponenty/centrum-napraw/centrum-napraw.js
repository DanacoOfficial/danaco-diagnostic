import { procent, tekstLub } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { adresObszaru } from "../../wspolne/trasy.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { plakietka } from "../plakietka/plakietka.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { notatkaNapraw, ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { bulkConfirm } from "../alarmy/area-bulk.js";
import { dyskiZajete } from "../../wspolne/oceny.js";
import { propozycjeNapraw, sekcjaKolejki } from "./centrum-napraw-ladowanie.js";
import { kolejnoscSerwerow } from "../../wspolne/serwery.js";
import { stanSerweraPoNazwie } from "../../wspolne/dla-obszarow.js";
import { trescKolejkiNapraw } from "../repair-queue/repair-queue.js";
import { decyzjeSekcji } from "../repair-queue/repair-queue-model.js";

/* ---------- Centrum napraw (pakiet na żądanie „obszary”; propozycje i ocena kafla są w centrum-napraw-ladowanie.js): problemy wykryte w stanie serwera z gotową naprawą z zamkniętej listy (przycisk „Napraw” albo hurtem „Napraw zaznaczone”).
   Każda naprawa idzie zwykłą drogą (przygotuj → token → wykonaj): uprawnienia sesji, dziennik akcji, okno skutków; wynik i historia — obszar Naprawy. Widok stoi na klockach `section`, `data-table` i `confirm`. ---------- */
/* Problemy bez automatycznej naprawy: przejście do obszaru, w którym decyduje właściciel (np. co usunąć z pełnego dysku); dochodzą decyzje z kolejki napraw
   (powód, dla którego naprawa nie została przygotowana: brak uprawnień, brak procesu do zakończenia, odmowa przy zatwierdzaniu). */
function bezAutomatu(nazwa, st) {
  const wynik = [];
  for (const d of dyskiZajete(st)) {
    wynik.push({ problem: "Dysk " + tekstLub(d.punkt, "?") + " jest zapełniony w " + procent(d.uzycie_proc) + ".", rada: "Wybierz, co usunąć: największe katalogi w obszarze Dyski, kosz, stare sesje (Sesje Claude, zaznaczanie hurtowe).", adres: adresObszaru(nazwa, "dyski") });
  }
  for (const d of decyzjeSekcji(st && st.repair_queue)) wynik.push({ problem: d.problem, rada: d.powod, adres: adresObszaru(nazwa, d.obszar) });
  return wynik;
}

const POZIOMY_PROBLEMU = { krytyczne: ["krytyczne", "Pilne", 0], uwaga: ["uwaga", "Uwaga", 1] };

function kontekstPropozycji(p) {
  return {
    serwer: p.serwer, akcja: p.akcja, cel: p.cel, kicker: "Centrum napraw", tytul: p.naprawa + "?", przycisk: p.naprawa,
    fakty: [["Serwer", p.serwer], ["Problem", p.problem]], coSieStanie: [p.problem, "Naprawa: " + p.naprawa + "."],
    ryzyko: { poziom: p.ryzyko, powod: p.problem }, cofniecie: p.cofniecie, ostrzezenia: [],
  };
}

function blokBezAutomatu(inne) {
  return inne.length ? section({ key: "centrum-napraw-inne", title: "Wymaga decyzji", subtitle: "Problemy bez automatycznej naprawy." },
    h("ul", { klasa: "centrum-napraw-lista", klucz: "centrum-napraw|inne" }, inne.map((x, i) => h("li", { klucz: "cni|" + i }, h("strong", null, x.problem), " ", x.rada, " ", linkStrzalka("Przejdź", x.adres))))) : null;
}

const OPIS_BEZ_AUTOMATU = "Problemy, w których decyzja należy do właściciela (np. co usunąć z pełnego dysku).";

/* Hurtem „Napraw zaznaczone”: jedno okno `confirm`, naprawy po kolei, każda z tą samą kontrolą celu co z okna pojedynczego. */
function naprawZaznaczone(rows) {
  const lista = rows.map((r) => r.p);
  bulkConfirm({
    verb: "Napraw", title: "Wykonać zaznaczone naprawy?", noun: "napraw", danger: true, concurrency: 1,
    items: lista.map((p) => ({ id: p.id, label: p.etykieta + " — " + p.naprawa, change: { before: p.problem, after: p.naprawa }, run: () => wykonajNaprawe(p.serwer, p.akcja, p.cel) })),
    effects: ["Każda naprawa przechodzi tę samą kontrolę co z okna pojedynczego: usługa sprawdza, czy problem nadal jest i czy wolno ją wykonać.", "Wynik każdej naprawy jest w obszarze Naprawy."],
    risk: { level: lista.some((p) => p.ryzyko === "wysokie") ? "wysokie" : (lista.some((p) => p.ryzyko === "srednie") ? "srednie" : "niskie"), reason: "Najwyższe ryzyko wśród zaznaczonych napraw." },
    reversible: { value: "partly", note: "Zależnie od naprawy — opis przy każdej pozycji w tabeli." },
  });
}

function tabelaPropozycji(lista, ctx) {
  const rows = lista.map((p) => ({ id: p.id, p }));
  return dataTable({
    key: "centrum-napraw", label: "Naprawy do wykonania na serwerze " + ctx.nazwa, rows, select: true, rowLabel: (x) => x.p.etykieta, emptyText: "Nic nie wymaga naprawy.",
    columns: [
      { id: "problem", label: "Problem", priority: 1, main: true, render: (x) => [h("strong", { klucz: "problem" }, x.p.problem), h("span", { klasa: "centrum-napraw-obszar", klucz: "obszar" }, linkStrzalka("Obszar", adresObszaru(ctx.nazwa, x.p.obszar)))] },
      { id: "pilnosc", label: "Pilność", priority: 1, sortable: true, value: (x) => (POZIOMY_PROBLEMU[x.p.poziom] || POZIOMY_PROBLEMU.uwaga)[2], render: (x) => { const [poziom, tekst] = POZIOMY_PROBLEMU[x.p.poziom] || POZIOMY_PROBLEMU.uwaga; return plakietka(poziom, tekst); } },
      { id: "naprawa", label: "Naprawa", priority: 2, render: (x) => x.p.naprawa },
      { id: "ryzyko", label: "Ryzyko", priority: 2, render: (x) => ryzykoPlakietka(x.p.ryzyko) },
      { id: "cofniecie", label: "Cofnięcie", priority: 4, render: (x) => h("span", { klasa: "centrum-napraw-cofniecie", klucz: "cofniecie" }, x.p.cofniecie) },
    ],
    actions: (x) => (ctx.blokada ? {} : { main: { label: "Napraw", icon: "ok", attrs: { "data-akcja": "centrum-napraw", opis: "Otwiera okno skutków tej naprawy; nic nie dzieje się bez potwierdzenia." }, onclick: () => otworzOknoAkcji(kontekstPropozycji(x.p)) } }),
    bulk: (wybrane) => [h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-niebezpieczny", klucz: "centrum-napraw|napraw-zaznaczone", "data-akcja": "centrum-napraw-zaznaczone",
      opis: "Wykonuje zaznaczone naprawy po jednym potwierdzeniu.", onclick: () => naprawZaznaczone(wybrane) }, "Napraw zaznaczone")],
  });
}

/* Kolejka przygotowanych napraw (komponent repair-queue) zastępuje listę propozycji na serwerze z włączoną kolejką; gdzie kolejki nie ma, zostaje lista propozycji. */
export function trescCentrumNapraw(ctx) {
  const kolejka = kolejnoscSerwerow().some((n) => sekcjaKolejki(stanSerweraPoNazwie(n))) ? trescKolejkiNapraw(ctx) : null;
  if (kolejka && sekcjaKolejki(ctx.st)) {
    const bez = bezAutomatu(ctx.nazwa, ctx.st);
    return { statystyki: [...kolejka.statystyki, { etykieta: "Bez automatu", wartosc: String(bez.length), opis: OPIS_BEZ_AUTOMATU }], tresc: [...kolejka.bloki, blokBezAutomatu(bez)] };
  }
  const lista = propozycjeNapraw(ctx.nazwa, ctx.st);
  const inne = bezAutomatu(ctx.nazwa, ctx.st);
  return {
    statystyki: [
      { etykieta: "Do naprawy", wartosc: String(lista.length), opis: "Problemy wykryte w stanie serwera, dla których jest gotowa naprawa z zamkniętej listy." },
      { etykieta: "Pilne", wartosc: String(lista.filter((p) => p.poziom === "krytyczne").length) },
      { etykieta: "Bez automatu", wartosc: String(inne.length), opis: OPIS_BEZ_AUTOMATU },
    ],
    tresc: [notatkaNapraw(ctx),
      section({ key: "centrum-napraw", title: "Naprawy do wykonania",
        subtitle: "Każda naprawa przechodzi przez okno skutków i trafia do dziennika napraw. Hurtem: zaznacz pozycje i „Napraw zaznaczone” — wykonują się po kolei, z podsumowaniem." },
      lista.length ? tabelaPropozycji(lista, ctx) : pustyKomunikat("Nic nie wymaga naprawy: usługi i zadania działają, nie ma pozostałości po sesjach.", "ok"),
      h("p", { klasa: "naglowek-strony-akcje-pasma", klucz: "centrum-napraw|historia" }, linkStrzalka("Historia wykonanych napraw", adresObszaru(ctx.nazwa, "naprawy")))),
      blokBezAutomatu(inne), ...(kolejka ? kolejka.bloki.slice(1) : [])],
  };
}
