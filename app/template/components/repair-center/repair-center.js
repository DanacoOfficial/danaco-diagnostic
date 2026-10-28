import { procent, tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { adresObszaru } from "../../common/routes.js";
import { blok } from "../block/block.js";
import { tabela } from "../table/table.js";
import { plakietka } from "../badge/badge.js";
import { pustyKomunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { przyciskAkcji } from "../button/button.js";
import { notatkaNapraw, ryzykoPlakietka } from "../../common/for-areas.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe, zaznaczanie } from "../bulk-selection/bulk-selection.js";
import { dyskiZajete } from "../../common/ratings.js";
import { propozycjeNapraw, sekcjaKolejki } from "./repair-center-loading.js";
import { kolejnoscSerwerow } from "../../common/servers.js";
import { stanSerweraPoNazwie } from "../../common/for-areas.js";
import { trescKolejkiNapraw } from "../repair-queue/repair-queue.js";

/* ---------- Centrum napraw (pakiet na żądanie „obszary”; propozycje i ocena kafla są w repair-center-loading.js): problemy wykryte w stanie serwera z gotową naprawą z zamkniętej listy (przycisk „Napraw” albo hurtem „Napraw zaznaczone”).
   Każda naprawa idzie zwykłą drogą (przygotuj → token → wykonaj): uprawnienia sesji, dziennik akcji, okno skutków; wynik i historia — obszar Naprawy. ---------- */
/* Problemy bez automatycznej naprawy: przejście do obszaru, w którym decyduje właściciel (np. co usunąć z pełnego dysku). */
function bezAutomatu(nazwa, st) {
  const wynik = [];
  for (const d of dyskiZajete(st)) {
    wynik.push({ problem: "Dysk " + tekstLub(d.punkt, "?") + " jest zapełniony w " + procent(d.uzycie_proc) + ".", rada: "Wybierz, co usunąć: największe katalogi w obszarze Dyski, kosz, stare sesje (Sesje Claude, zaznaczanie hurtowe).", adres: adresObszaru(nazwa, "dyski") });
  }
  return wynik;
}

const POZIOMY_PROBLEMU = { krytyczne: ["krytyczne", "Pilne"], uwaga: ["uwaga", "Uwaga"] };

function kontekstPropozycji(p) {
  return {
    serwer: p.serwer, akcja: p.akcja, cel: p.cel, kicker: "Centrum napraw", tytul: p.naprawa + "?", przycisk: p.naprawa,
    fakty: [["Serwer", p.serwer], ["Problem", p.problem]], coSieStanie: [p.problem, "Naprawa: " + p.naprawa + "."],
    ryzyko: { poziom: p.ryzyko, powod: p.problem }, cofniecie: p.cofniecie, ostrzezenia: [],
  };
}

function blokBezAutomatu(inne) {
  return inne.length ? blok({ klucz: "centrum-napraw-inne", tytul: "Wymaga decyzji", klasaTytulu: "k-tytul-karty", podtytul: "Problemy bez automatycznej naprawy." },
    h("ul", { klasa: "repair-center-lista", klucz: "centrum-napraw|inne" }, inne.map((x, i) => h("li", { klucz: "cni|" + i }, h("strong", null, x.problem), " ", x.rada, " ", linkStrzalka("Przejdź", x.adres))))) : null;
}

const OPIS_BEZ_AUTOMATU = "Problemy, w których decyzja należy do właściciela (np. co usunąć z pełnego dysku).";

/* Kolejka przygotowanych napraw (komponent repair-queue) zastępuje listę propozycji na serwerze z włączoną kolejką; gdzie kolejki nie ma, zostaje lista propozycji. */
export function trescCentrumNapraw(ctx) {
  const kolejka = kolejnoscSerwerow().some((n) => sekcjaKolejki(stanSerweraPoNazwie(n))) ? trescKolejkiNapraw(ctx) : null;
  if (kolejka && sekcjaKolejki(ctx.st)) {
    const bez = bezAutomatu(ctx.nazwa, ctx.st);
    return { statystyki: [...kolejka.statystyki, { etykieta: "Bez automatu", wartosc: String(bez.length), opis: OPIS_BEZ_AUTOMATU }], tresc: [...kolejka.bloki, blokBezAutomatu(bez)] };
  }
  const lista = propozycjeNapraw(ctx.nazwa, ctx.st);
  const inne = bezAutomatu(ctx.nazwa, ctx.st);
  const elementy = lista.map((p) => ({ id: p.id, etykieta: p.etykieta + " — " + p.naprawa, dane: p }));
  const z = zaznaczanie(ctx.nazwa + "|centrum-napraw", {
    etykieta: "naprawy", elementy,
    akcje: [{
      id: "napraw", tekst: "Napraw zaznaczone", niszczaca: true, rownolegle: 1, tytul: "Wykonać zaznaczone naprawy?", przycisk: "Napraw",
      pytanie: "Naprawy na serwerze " + ctx.nazwa, opis: "Wykonuje zaznaczone naprawy po kolei; każda trafia do dziennika napraw.",
      ryzyko: (poz) => (poz.some((e) => e.dane.ryzyko === "wysokie") ? "wysokie" : (poz.some((e) => e.dane.ryzyko === "srednie") ? "srednie" : "niskie")),
      coSieStanie: ["Każda naprawa przechodzi tę samą kontrolę co z okna pojedynczego: usługa sprawdza, czy problem nadal jest i czy wolno ją wykonać.", "Wynik każdej naprawy jest w podsumowaniu i w obszarze Naprawy."],
      cofniecie: "Zależnie od naprawy — opis przy każdej pozycji w tabeli.",
      podglad: (poz) => h("ul", { klasa: "repair-center-lista" }, poz.map((e, i) => h("li", { klucz: "cn|" + i }, e.dane.problem + " → " + e.dane.naprawa))),
      wykonaj: (el) => wykonajNaprawe(el.dane.serwer, el.dane.akcja, el.dane.cel),
    }],
  });
  const wiersze = lista.map((p) => {
    const [poziom, tekst] = POZIOMY_PROBLEMU[p.poziom] || POZIOMY_PROBLEMU.uwaga;
    return {
      klucz: p.id, dane: p,
      komorki: {
        wybor: z.komorka({ id: p.id, etykieta: p.etykieta }),
        problem: { tresc: [h("span", { klasa: "table-nazwa-wiersza" }, p.problem), h("span", { klasa: "repair-center-obszar" }, linkStrzalka("Obszar", adresObszaru(ctx.nazwa, p.obszar)))] },
        pilnosc: { tresc: plakietka(poziom, tekst) },
        naprawa: p.naprawa,
        ryzyko: { tresc: ryzykoPlakietka(p.ryzyko) },
        cofniecie: { tresc: h("span", { klasa: "repair-center-cofniecie" }, p.cofniecie) },
        akcja: przyciskAkcji({
          klucz: "centrum-napraw|" + p.id, tekst: "Napraw", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
          etykietaDostepna: p.naprawa + ": " + p.etykieta, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Otwiera okno skutków tej naprawy; nic nie dzieje się bez potwierdzenia.",
          dziala: () => otworzOknoAkcji(kontekstPropozycji(p)),
        }),
      },
    };
  });
  return {
    statystyki: [
      { etykieta: "Do naprawy", wartosc: String(lista.length), opis: "Problemy wykryte w stanie serwera, dla których jest gotowa naprawa z zamkniętej listy." },
      { etykieta: "Pilne", wartosc: String(lista.filter((p) => p.poziom === "krytyczne").length) },
      { etykieta: "Bez automatu", wartosc: String(inne.length), opis: OPIS_BEZ_AUTOMATU },
    ],
    tresc: [notatkaNapraw(ctx),
      blok({ klucz: "centrum-napraw", tytul: "Naprawy do wykonania", klasaTytulu: "k-tytul-karty",
        podtytul: "Każda naprawa przechodzi przez okno skutków i trafia do dziennika napraw. Hurtem: zaznacz pozycje i „Napraw zaznaczone” — wykonują się po kolei, z podsumowaniem." },
      lista.length ? [z.pasek(), tabela({
        id: "tabela-centrum-napraw", rejestr: "centrumNapraw", etykieta: "Naprawy do wykonania na serwerze " + ctx.nazwa,
        kolumny: [z.kolumna, { id: "problem", naglowek: "Problem", glowna: true }, { id: "pilnosc", naglowek: "Pilność" }, { id: "naprawa", naglowek: "Naprawa", priorytet: 2 },
          { id: "ryzyko", naglowek: "Ryzyko", priorytet: 2 }, { id: "cofniecie", naglowek: "Cofnięcie", priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
        wiersze, pusty: "Nic nie wymaga naprawy.",
      })] : pustyKomunikat("Nic nie wymaga naprawy: usługi i zadania działają, nie ma pozostałości po sesjach.", "ok"),
      h("p", { klasa: "header-strony-akcje-pasma", klucz: "centrum-napraw|historia" }, linkStrzalka("Historia wykonanych napraw", adresObszaru(ctx.nazwa, "naprawy")))),
      blokBezAutomatu(inne), ...(kolejka ? kolejka.bloki.slice(1) : [])],
  };
}
