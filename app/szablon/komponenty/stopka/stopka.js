import { app } from "../../wspolne/stale.js";
import { dataGodzina, pobierz } from "../../wspolne/formatowanie.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";

export function rysujStopke() {
  const kontener = id("stopka-teksty");
  if (!app.stan) { uzgodnijZawartosc(kontener, []); return; }
  const s0 = app.stan;
  const zrodlo = app.tryb === "na-zywo" ? "Dane pobrane na żywo z usługi na serwerze " + (app.serwerUslugi || s0.zrodlo || "—") + "." : "Dane zapisane w pliku przez usługę na serwerze " + (s0.zrodlo || "—") + ".";
  const wersje = [];
  const wn = pobierz(s0, "serwery", s0.zrodlo, "wersja_programu");
  if (typeof wn === "string") wersje.push("wersja programu " + wn);
  wersje.push("wersja formatu danych " + (s0.wersja_kontraktu === undefined ? "—" : s0.wersja_kontraktu));
  uzgodnijZawartosc(kontener, [h("p", { klucz: "stopka|1", opis: zrodlo + " " + wersje.join(", ") + "." }, "Stan z " + (dataGodzina(s0.wygenerowano) || "nieznanej chwili") + " (czas polski).")]);
}
