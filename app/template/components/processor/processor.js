// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { ilosc, liczba, liczbaLub, pobierz, procent } from "../../common/formatting.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { OPISY } from "../../common/descriptions.js";
import { gorszy, progi, stopien } from "../../common/ratings.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../common/for-areas.js";

/* ---------- Procesor ---------- */
export function ocenaProcesora(st) {
  const pr = progi();
  const psi = pobierz(st, "procesor", "psi") || {};
  const watki = liczbaLub(pobierz(st, "procesor", "watki"), 1) || 1;
  const obc1 = pobierz(st, "procesor", "obciazenie", 0);
  return gorszy(stopien(psi.cpu_some10, pr.psi_cpu_some10), stopien(Number.isFinite(obc1) ? obc1 / watki : null, pr.obciazenie_na_watek));
}

export function oczekiwanie(st) {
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

export const ZDANIA_PROCESORA = {
  ok: "Procesor pracuje spokojnie.", uwaga: "Procesor pracuje intensywnie: programy zaczynają czekać na swoją kolej.",
  krytyczne: "Procesor jest przeciążony: programy długo czekają na swoją kolej.",
};

export function ocenaObszaruProcesor(ctx) {
  const cpu = ctx.st.procesor;
  if (!cpu || typeof cpu !== "object" || cpu.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o procesorze" };
  const poziom = gorszy(ocenaProcesora(ctx.st), ocenaOczekiwania(ctx.st)) || "ok";
  const obc = liczba(pobierz(cpu, "obciazenie", 0), 1);
  return {
    poziom, fakt: (procent(cpu.uzycie_proc, 0) || "—") + " zajęte, obciążenie " + (obc || "—") + " na " + ilosc(liczbaLub(cpu.watki, 0), "wątek", "wątki", "wątków"),
    znacznik: poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] },
  };
}

/* Treść obszaru jest w pakiecie „obszary” (`cpu-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescProcesor(ctx) { return trescObszaruZPakietu(ctx, "trescProcesorWidok", "Procesor", "procesor"); }
