// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { bajty, godzina, liczba, liczbaLub, pobierz, procent, tablica, zakres } from "../../common/formatting.js";
import { h, s } from "../../common/dom-tree.js";
import { dymek, pokazDymek, ukryjDymek } from "../tooltip/tooltip.js";
import { OPISY } from "../../common/descriptions.js";
import { blok } from "../block/block.js";
import { pustyKomunikat } from "../message/message.js";
import { adresObszaru } from "../../common/routes.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";

/* ---------- Ostatnia godzina (wykresy) ---------- */
export function ladnyMaks(wartosc, minimum, krok) {
  const m = Math.max(minimum, wartosc);
  return Math.ceil(m / krok) * krok;
}

export function wykres(o) {
  const czasy = o.czasy;
  const n = czasy.length;
  const W = 300;
  const H = 80;
  const x = (i) => (n > 1 ? (i / (n - 1)) * W : W / 2);
  const y = (v) => H - 2 - (zakres(liczbaLub(v, 0) / o.maks, 0, 1) * (H - 6));
  const wszystkie = o.serie.flatMap((seria) => seria.wartosci.filter((v) => Number.isFinite(v)));
  const najwyzej = wszystkie.length ? Math.max(...wszystkie) : null;
  const najnizej = wszystkie.length ? Math.min(...wszystkie) : null;
  const ostatnie = o.serie[0].wartosci[n - 1];
  /* Brak wartości (np. nieudane sprawdzenie) przerywa linię: kolejne odcinki rysujemy osobno, a pojedynczy punkt jako kropkę. */
  const odcinki = (wartosci) => {
    const wynik = [];
    let biezacy = [];
    wartosci.forEach((v, i) => {
      if (Number.isFinite(v)) biezacy.push(i);
      else if (biezacy.length) { wynik.push(biezacy); biezacy = []; }
    });
    if (biezacy.length) wynik.push(biezacy);
    return wynik;
  };
  const linie = o.serie.flatMap((seria, idx) => odcinki(seria.wartosci).map((indeksy) => {
    const klasa = "chart-linia" + (idx === 1 ? " chart-linia-2" : (idx === 2 ? " chart-linia-3" : ""));
    if (indeksy.length === 1) {
      const i = indeksy[0];
      return s("line", { class: klasa + " wykres-linia-kropka", x1: x(i).toFixed(1), x2: x(i).toFixed(1), y1: y(seria.wartosci[i]).toFixed(1), y2: y(seria.wartosci[i]).toFixed(1) });
    }
    return s("polyline", { class: klasa, points: indeksy.map((i) => x(i).toFixed(1) + "," + y(seria.wartosci[i]).toFixed(1)).join(" ") });
  }));
  const awarie = tablica(o.awarie).map((a, i) => (a ? s("line", { class: "chart-awaria", x1: x(i).toFixed(1), x2: x(i).toFixed(1), y1: 0, y2: H }) : null));
  const pole = o.serie.length === 1 && n > 1 && o.serie[0].wartosci.every((v) => Number.isFinite(v))
    ? s("polygon", { class: "chart-pole", points: "0," + H + " " + o.serie[0].wartosci.map((v, i) => x(i).toFixed(1) + "," + y(v).toFixed(1)).join(" ") + " " + W + "," + H })
    : null;
  const znacznik = s("line", { class: "chart-znacznik", x1: 0, x2: 0, y1: 0, y2: H, visibility: "hidden" });
  const opisPunktu = (i) => {
    const czesci = o.serie.map((seria) => (o.serie.length > 1 ? seria.nazwa + " " : "") + (o.format(seria.wartosci[i]) || o.opisBraku || "brak danych"));
    return godzina(czasy[i]) + ": " + (o.serie.length > 1 ? czesci.join(", ") : o.nazwaWartosci + " " + czesci[0]) + ".";
  };
  const pokaz = (svg, i, xPointer) => {
    const znak = svg.querySelector("line.chart-znacznik");
    znak.setAttribute("x1", x(i).toFixed(1));
    znak.setAttribute("x2", x(i).toFixed(1));
    znak.setAttribute("visibility", "visible");
    pokazDymek(znak, opisPunktu(i), xPointer === undefined ? null : xPointer);
  };
  const svg = s("svg", {
    viewBox: "0 0 " + W + " " + H, preserveAspectRatio: "none", rola: "group", tabindex: "0", "data-wykres": "", "data-klucz": o.klucz,
    "aria-label": o.tytul + ": teraz " + (o.format(ostatnie) || o.opisBraku || "brak danych") + ", najwyżej " + (o.format(najwyzej) || "brak danych") + ", najniżej " + (o.format(najnizej) || "brak danych") + " " + (o.okres || "w ostatniej godzinie") + ". Strzałki przeglądają kolejne punkty.",
    "data-opis": o.opis,
  },
    [0, 0.5, 1].map((u) => s("line", { class: "chart-siatka", x1: 0, x2: W, y1: (H - 2 - u * (H - 6)).toFixed(1), y2: (H - 2 - u * (H - 6)).toFixed(1) })),
    o.prog && o.prog <= o.maks ? s("line", { class: "chart-prog", x1: 0, x2: W, y1: y(o.prog).toFixed(1), y2: y(o.prog).toFixed(1) }) : null,
    pole, awarie, linie, znacznik);
  svg.daneWykresu = { n, pokaz, ukryj: (el) => el.querySelector("line.chart-znacznik").setAttribute("visibility", "hidden") };
  svg.onpointermove = (e) => {
    if (e.pointerType !== "mouse" || n < 1) return;
    const r = svg.getBoundingClientRect();
    const i = Math.round(zakres((e.clientX - r.left) / r.width, 0, 1) * (n - 1));
    dymek.zFokusa = false;
    clearTimeout(dymek.czasUkryj);
    pokaz(svg, i, e.clientX);
    app.ui.wykresy.set(o.klucz, i);
  };
  svg.onpointerleave = (e) => {
    if (e.pointerType !== "mouse") return;
    svg.daneWykresu.ukryj(svg);
    ukryjDymek();
  };
  svg.onkeydown = (e) => {
    if (n < 1) return;
    const biezacy = app.ui.wykresy.has(o.klucz) ? app.ui.wykresy.get(o.klucz) : n;
    let nowy;
    if (e.key === "ArrowLeft") nowy = Math.max(0, Math.min(biezacy, n) - 1);
    else if (e.key === "ArrowRight") nowy = Math.min(n - 1, (biezacy >= n ? n - 1 : biezacy + 1));
    else if (e.key === "Home") nowy = 0;
    else if (e.key === "End") nowy = n - 1;
    else return;
    e.preventDefault();
    app.ui.wykresy.set(o.klucz, nowy);
    dymek.zFokusa = true;
    pokaz(svg, nowy, null);
  };
  svg.onblur = () => {
    app.ui.wykresy.delete(o.klucz);
    svg.daneWykresu.ukryj(svg);
  };
  const probka = (klasa) => s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: klasa, x1: 0, x2: 22, y1: 3, y2: 3 }));
  return h("figure", { klasa: "chart", klucz: o.klucz + "|figura", "data-klucz": o.klucz + "|figura" },
    h("figcaption", { klasa: "chart-tytul" }, h("span", { klasa: "k-etykieta" }, o.tytul), h("span", { klasa: "chart-teraz", opis: "Ostatnia zmierzona wartość." }, o.format(ostatnie) || o.opisBraku || "—")),
    svg,
    h("div", { klasa: "chart-os" }, h("span", null, godzina(czasy[0]) || "—"), h("span", null, "teraz")),
    h("div", { klasa: "chart-legenda" },
      o.serie.length > 1 ? o.serie.map((seria, idx) => h("span", { klucz: o.klucz + "|l" + idx }, probka("chart-legenda-l" + (idx + 1)), seria.nazwa)) : null,
      h("span", { opis: "Najwyższa i najniższa wartość " + (o.okres ? o.okres : "z ostatniej godziny") + "." }, "najwyżej " + (o.format(najwyzej) || "—") + ", najniżej " + (o.format(najnizej) || "—")),
      o.awarie && o.awarie.some(Boolean) ? h("span", { opis: "Czerwona kreska oznacza sprawdzenie, na które nie było odpowiedzi." }, s("svg", { viewBox: "0 0 22 6", "aria-hidden": "true", focusable: "false" }, s("line", { class: "chart-legenda-lk", x1: 11, x2: 11, y1: 0, y2: 6 })), "brak odpowiedzi") : null,
      o.prog && o.prog <= o.maks ? h("span", { opis: o.opisProgu || null }, probka("wykres-legenda-lp"), o.nazwaProgu || "próg") : null));
}

export function wykresyGodziny(ctx, punkty) {
  const czasy = punkty.map((p) => p.t);
  const kol = (nazwa) => punkty.map((p) => (Number.isFinite(p[nazwa]) ? p[nazwa] : null));
  const maksOd = (wartosci, minimum, krok) => ladnyMaks(Math.max(0, ...wartosci.filter((v) => Number.isFinite(v))) * 1.15, minimum, krok);
  const cpu = kol("cpu_proc");
  const ram = kol("pamiec_uzyta_proc");
  const swap = kol("swap_uzyte_b");
  const obc = kol("obciazenie");
  const watki = liczbaLub(pobierz(ctx.st, "procesor", "watki"), null);
  const swapRazem = liczbaLub(pobierz(ctx.st, "pamiec", "swap_razem_b"), 0);
  const pcpu = kol("psi_cpu");
  const ppam = kol("psi_pamiec");
  const pio = kol("psi_io");
  return [
    wykres({ klucz: "wykres|cpu", tytul: "Procesor", opis: OPISY.wykresy.procesor, czasy, serie: [{ nazwa: "Procesor", wartosci: cpu }], maks: maksOd(cpu, 10, 10), format: (v) => procent(v), nazwaWartosci: "zajętość procesora" }),
    wykres({ klucz: "wykres|ram", tytul: "Pamięć używana", opis: OPISY.wykresy.pamiec, czasy, serie: [{ nazwa: "Pamięć", wartosci: ram }], maks: maksOd(ram, 10, 10), format: (v) => procent(v), nazwaWartosci: "pamięć zajęta przez programy" }),
    wykres({ klucz: "wykres|swap", tytul: "Pamięć zapasowa (swap)", opis: OPISY.wykresy.swap, czasy, serie: [{ nazwa: "Swap", wartosci: swap }], maks: swapRazem > 0 ? swapRazem : Math.max(1, ...swap.filter((v) => Number.isFinite(v))), format: (v) => bajty(v), nazwaWartosci: "zajęta pamięć zapasowa" }),
    wykres({ klucz: "wykres|obc", tytul: "Obciążenie", opis: OPISY.wykresy.obciazenie, czasy, serie: [{ nazwa: "Obciążenie", wartosci: obc }], maks: maksOd(obc, 1, 1), prog: watki, nazwaProgu: "liczba wątków: " + watki, opisProgu: "Liczba wątków procesora, czyli granica pełnego wykorzystania.", format: (v) => liczba(v, 2), nazwaWartosci: "obciążenie" }),
    wykres({ klucz: "wykres|psi", tytul: "Oczekiwanie na zasoby", opis: OPISY.wykresy.oczekiwanie, czasy, serie: [{ nazwa: "procesor", wartosci: pcpu }, { nazwa: "pamięć", wartosci: ppam }, { nazwa: "dysk", wartosci: pio }], maks: maksOd([...pcpu, ...ppam, ...pio], 5, 5), format: (v) => procent(v), nazwaWartosci: "oczekiwanie" }),
  ];
}

export function punktyGodziny(st) {
  return tablica(pobierz(st, "trend", "punkty")).filter((p) => p && typeof p === "object" && typeof p.t === "string");
}

function maksimum(punkty, pole) {
  const w = punkty.map((p) => p[pole]).filter((v) => Number.isFinite(v));
  return w.length ? Math.max(...w) : null;
}

export function ocenaObszaruTrend(ctx) {
  const p = punktyGodziny(ctx.st);
  if (p.length < 2) return { poziom: "neutralna", fakt: "Dane dopiero się zbierają" };
  const psi = Math.max(liczbaLub(maksimum(p, "psi_io"), 0), liczbaLub(maksimum(p, "psi_cpu"), 0), liczbaLub(maksimum(p, "psi_pamiec"), 0));
  return { poziom: "info", fakt: "Procesor najwyżej " + (procent(maksimum(p, "cpu_proc"), 0) || "—") + ", oczekiwanie do " + (procent(psi, 0) || "0%") };
}

/* Wykresy tylko pokazują pomiary; zarządza się tym, co je powoduje: procesami, usługami i kontenerami tego serwera. */
function zarzadzanieTrendem(ctx) {
  return blok({ klucz: "wykresy-zarzadzanie", tytul: "Co z tym zrobić", klasaTytulu: "k-tytul-karty", podtytul: "Wykresy niczego nie zmieniają. Przyczynę wysokiego zużycia znajdziesz i usuniesz w tych obszarach (z oknem ze skutkami przed każdą zmianą)." },
      h("p", { klasa: "button-rzad", klucz: "wykresy|linki" },
        linkStrzalka("Procesy: zakończ proces", adresObszaru(ctx.nazwa, "procesy"), "wykresy|link-procesy"),
        linkStrzalka("Usługi: zatrzymaj lub uruchom ponownie", adresObszaru(ctx.nazwa, "uslugi"), "wykresy|link-uslugi"),
        linkStrzalka("Kontenery: zatrzymaj lub wstrzymaj", adresObszaru(ctx.nazwa, "kontenery"), "wykresy|link-kontenery")));
}

export function trescTrend(ctx) {
  const punkty = punktyGodziny(ctx.st);
  if (punkty.length < 2) return { statystyki: [], tresc: [pustyKomunikat("Usługa zbiera dane do wykresów. Pierwsze wykresy pojawią się po kilku minutach pracy.", "info"), zarzadzanieTrendem(ctx)] };
  const ram = punkty.map((p) => p.pamiec_uzyta_proc).filter((v) => Number.isFinite(v));
  const zmiana = ram.length >= 2 ? ram[ram.length - 1] - ram[0] : null;
  const psi = ["psi_cpu", "psi_pamiec", "psi_io"].map((k) => maksimum(punkty, k)).filter((v) => v !== null);
  return {
    statystyki: [
      { etykieta: "Procesor najwyżej", wartosc: liczba(maksimum(punkty, "cpu_proc"), 0), jednostka: "%", opis: OPISY.wykresy.procesor },
      { etykieta: "Pamięć: zmiana", wartosc: zmiana === null ? null : (zmiana > 0 ? "+" : "") + liczba(zmiana, 1), jednostka: "pkt proc.", kontekst: "od pierwszego do ostatniego pomiaru", opis: OPISY.wykresy.pamiec },
      { etykieta: "Swap najwyżej", wartosc: bajty(maksimum(punkty, "swap_uzyte_b")), slowna: true, opis: OPISY.wykresy.swap },
      { etykieta: "Obciążenie najwyżej", wartosc: liczba(maksimum(punkty, "obciazenie"), 2), opis: OPISY.wykresy.obciazenie },
      { etykieta: "Oczekiwanie najwyżej", wartosc: psi.length ? liczba(Math.max(...psi), 1) : null, jednostka: "%", opis: OPISY.wykresy.oczekiwanie },
    ],
    tresc: [blok({ klucz: "wykresy", podtytul: "Jeden punkt na minutę. Najedź na wykres albo zaznacz go klawiszem Tab i użyj strzałek, żeby zobaczyć wartości z konkretnej minuty." },
      h("div", { klasa: "chart-lista", klucz: "wykresy" }, wykresyGodziny(ctx, punkty))),
    zarzadzanieTrendem(ctx)],
  };
}
