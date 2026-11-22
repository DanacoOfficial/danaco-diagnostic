// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { zadanieJson } from "../../common/communication.js";
import { bladZOdpowiedzi } from "../repair-window/repair-window.js";

/* ---------- Git: klient odczytów (`POST /api/zarzadzanie/odczyt` z odczytami `git-*`) i nazwy akcji ----------
   Odczyt idzie na serwer klonu: usługa wykonuje go u siebie albo przez SSH na drugim serwerze. Zmiany wyłącznie przez okno potwierdzenia
   (`/api/akcje/przygotuj` → `/api/akcje/wykonaj`) z akcjami z `GIT_ACTIONS`. */
export const GIT_READS = {
  list: "git-repozytoria", status: "git-status", queue: "git-kolejka", diff: "git-diff", history: "git-historia", commit: "git-commit",
  branches: "git-galezie", compare: "git-porownanie", journal: "git-czynnosci",
};
export const GIT_ACTIONS = {
  commit: "git-commit", merge: "git-merge", push: "git-push", revert: "git-revert", reset: "git-reset", reject: "git-reject", unreject: "git-unreject", fetch: "git-fetch",
};
const GIT_READ_LIMIT_MS = 90000;

export async function gitRead(server, read, parameters) {
  const odp = await zadanieJson(app.adres, "/api/zarzadzanie/odczyt", { metoda: "POST", cialo: { serwer: server, odczyt: read, parametry: parameters || {} }, limit: GIT_READ_LIMIT_MS });
  if (odp.siec && odp.dane && odp.dane.ok === true) return { ok: true, data: odp.dane };
  const b = bladZOdpowiedzi(odp);
  return { ok: false, error: { code: b.kod || null, text: b.komunikat + (b.pomoc ? " " + b.pomoc : "") } };
}
