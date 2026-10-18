import { ilosc, liczba, liczbaLub, pobierz, procent, tablica } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru } from "../../wspolne/trasy.js";
import { gorszy, progi, stopien } from "../../wspolne/oceny.js";
import { plakietkaOceny } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { ETYKIETY_OCENY_OBSZARU, notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { wierszProcesu } from "../procesy/procesy.js";
import { wykresyGodziny } from "../wykres/wykres.js";

/* ---------- Procesor ---------- */
export function ocenaProcesora(st) {
  const pr = progi();
  const psi = pobierz(st, "procesor", "psi") || {};
  const watki = liczbaLub(pobierz(st, "procesor", "watki"), 1) || 1;
  const obc1 = pobierz(st, "procesor", "obciazenie", 0);
  return gorszy(stopien(psi.cpu_some10, pr.psi_cpu_some10), stopien(Number.isFinite(obc1) ? obc1 / watki : null, pr.obciazenie_na_watek));
}

function oczekiwanie(st) {
  const pr = progi();
  const psi = pobierz(st, "procesor", "psi") || {};
  return [
    { id: "procesor", nazwa: "procesor", wartosc: psi.cpu_some10, poziom: stopien(psi.cpu_some10, pr.psi_cpu_some10), opis: OPISY.zasoby.oczekiwanieProcesor },
    { id: "pamiec", nazwa: "pamięć", wartosc: psi.pamiec_full10, poziom: stopien(psi.pamiec_full10, pr.psi_pamiec_full10), opis: OPISY.zasoby.oczekiwaniePamiec },
    { id: "dysk", nazwa: "dysk", wartosc: psi.io_full10, poziom: stopien(psi.io_full10, pr.psi_io_full10), opis: OPISY.zasoby.oczekiwanieDysk },
  ];
}

function ocenaOczekiwania(st) {
  return oczekiwanie(st).reduce((a, x) => gorszy(a, x.poziom), null);
}

const ZDANIA_PROCESORA = {
  ok: "Procesor pracuje spokojnie.", uwaga: "Procesor pracuje intensywnie: programy zaczynają czekać na swoją kolej.",
  krytyczne: "Procesor jest przeciążony: programy długo czekają na swoją kolej.",
};

export function ocenaObszaruProcesor(ctx) {
  const cpu = ctx.st.procesor;
  if (!cpu || typeof cpu !== "object" || cpu.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o procesorze" };
  const poziom = gorszy(ocenaProcesora(ctx.st), ocenaOczekiwania(ctx.st)) || "ok";
  const obc = liczba(pobierz(cpu, "obciazenie", 0), 1);
  // Fragmenty o obciążeniu i wątkach tylko przy znanych wartościach: bez pola `watki` zdanie „na 0 wątków” byłoby nieprawdą (A08-32).
  const watki = Number.isFinite(cpu.watki) ? " na " + ilosc(cpu.watki, "wątek", "wątki", "wątków") : "";
  return {
    poziom, fakt: (procent(cpu.uzycie_proc, 0) || "—") + " zajęte" + (obc ? ", obciążenie " + obc + watki : ""),
    znacznik: poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] },
  };
}

/* „na N wątków; 5 i 15 min: a i b” — każdy fragment tylko wtedy, gdy dane są znane (A08-32). */
function kontekstObciazenia(cpu) {
  const obciazenie = tablica(cpu.obciazenie);
  return [
    Number.isFinite(cpu.watki) ? "na " + ilosc(cpu.watki, "wątek", "wątki", "wątków") : null,
    obciazenie.length === 3 ? "5 i 15 min: " + obciazenie.slice(1).map((x) => liczba(x, 2) || "—").join(" i ") : null,
  ].filter(Boolean).join("; ") || null;
}

export function trescProcesor(ctx) {
  const st = ctx.st;
  const cpu = st.procesor;
  const brak = niedostepna(cpu);
  if (brak || !cpu || typeof cpu !== "object") return { statystyki: [], tresc: [brak || komunikat("uwaga", "Brak danych o procesorze.")] };
  const pr = progi();
  const psi = cpu.psi || {};
  const poziom = ocenaProcesora(st) || "ok";
  const czekanie = oczekiwanie(st);
  const statyst = [
    { etykieta: "Zajętość", wartosc: liczba(cpu.uzycie_proc, 0), jednostka: Number.isFinite(cpu.uzycie_proc) ? "%" : null, plakietka: poziom === "ok" ? null : plakietkaOceny(poziom), opis: OPISY.zasoby.procesorWartosc },
    { etykieta: "Obciążenie 1 min", wartosc: liczba(pobierz(cpu, "obciazenie", 0), 2), kontekst: kontekstObciazenia(cpu), opis: OPISY.zasoby.obciazenie },
  ].concat(czekanie.map((c) => ({
    etykieta: "Oczekiwanie: " + c.nazwa, wartosc: liczba(c.wartosc, 1), jednostka: Number.isFinite(c.wartosc) ? "%" : null,
    plakietka: c.poziom && c.poziom !== "ok" ? plakietkaOceny(c.poziom) : null, opis: c.opis,
  }))).concat([{ etykieta: "Wątki procesów", wartosc: liczba(pobierz(st, "procesy", "watki"), 0), opis: OPISY.zasoby.watkiProcesow }]);
  const trend = tablica(pobierz(st, "trend", "punkty")).filter((p) => p && typeof p === "object");
  const wykresy = trend.length >= 2 ? h("div", { klasa: "wykres-lista", klucz: "wykresy-procesora" }, wykresyGodziny(ctx, trend).filter((w) => ["wykres|cpu", "wykres|psi"].includes(w.getAttribute("data-klucz").replace(/\|figura$/, "")))) : pustyKomunikat("Usługa zbiera dane do wykresów. Pierwsze wykresy pojawią się po kilku minutach pracy.", "info");
  const najwiecej = tablica(cpu.najwiecej).filter((p) => p && typeof p === "object");
  return {
    statystyki: statyst,
    tresc: [
      h("p", { klasa: "k-lead", klucz: "ocena-procesora" }, ZDANIA_PROCESORA[poziom] + " " + (stopien(psi.cpu_some10, pr.psi_cpu_some10) === "ok" || !Number.isFinite(psi.cpu_some10) ? "" : "Programy czekają na wolny procesor przez " + procent(psi.cpu_some10) + " czasu.")),
      blok({ klucz: "godzina-procesora", kicker: "Ostatnia godzina", tytul: "Zajętość i oczekiwanie", link: { tekst: "Wszystkie wykresy", adres: adresObszaru(ctx.nazwa, "trend") } }, wykresy),
      blok({ klucz: "najwiecej-cpu", kicker: "Procesy", tytul: "Najbardziej zajęte procesy", opis: OPISY.procesy.cpu },
        notatkaNapraw(ctx),
        tabela({
          id: "tabela-cpu", rejestr: "procesy", etykieta: "Procesy najbardziej obciążające procesor",
          kolumny: [
            { id: "proces", naglowek: "Proces", glowna: true }, { id: "cpu", naglowek: "Procesor", liczba: true }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 2 },
            { id: "grupa", naglowek: "Należy do", priorytet: 3, klasa: "tabela-kol-grupa" }, { id: "od", naglowek: "Działa od", priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true },
          ],
          wiersze: najwiecej.map((p) => wierszProcesu(p, ctx, "tabela-cpu")), pusty: "Brak danych o procesach.",
        })),
    ],
  };
}
