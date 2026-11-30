// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { dataGodzina, pobierz } from "../../common/formatting.js";
import { h, id } from "../../common/dom-tree.js";
import { uzgodnijZawartosc } from "../../common/negotiation.js";
import { FRESHNESS_STATES } from "../../common/labels.js";

/* Stan źródła danych nazywa się tak samo jak świeżość odczytu na stronach („bieżący odczyt”, „brak połączenia”), z wielką literą na początku zdania. */
function stopkaStan(stan) {
  const tekst = FRESHNESS_STATES[stan];
  return tekst.charAt(0).toUpperCase() + tekst.slice(1);
}

export function rysujStopke() {
  const kontener = id("stopka-teksty");
  if (!app.stan) { uzgodnijZawartosc(kontener, []); return; }
  const s0 = app.stan;
  const zrodlo = app.tryb === "na-zywo" ? stopkaStan("current") + " z usługi na serwerze " + (app.serwerUslugi || s0.zrodlo || "—") + "." : stopkaStan("offline") + ": dane zapisane w pliku przez usługę na serwerze " + (s0.zrodlo || "—") + ".";
  const wersje = [];
  const wn = pobierz(s0, "serwery", s0.zrodlo, "wersja_programu");
  if (typeof wn === "string") wersje.push("wersja programu " + wn);
  wersje.push("wersja formatu danych " + (s0.wersja_kontraktu === undefined ? "—" : s0.wersja_kontraktu));
  uzgodnijZawartosc(kontener, [h("p", { klucz: "stopka|1", opis: zrodlo + " " + wersje.join(", ") + "." }, "Stan z " + (dataGodzina(s0.wygenerowano) || "nieznanej chwili") + " (czas polski).")]);
}
