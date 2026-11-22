// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { godzina, ilosc, liczbaLub, procent, tablica, zakres } from "../../common/formatting.js";
import { s } from "../../common/dom-tree.js";
import { dymek, pokazDymek } from "../tooltip/tooltip.js";
import { OPISY } from "../../common/descriptions.js";
import { gorszy, progi, stopien } from "../../common/ratings.js";

/* ---------- Wstęga ostatniej godziny ---------- */
function opisMinuty(p, poziom) {
  const czesci = [godzina(p.t) + ": procesor " + (procent(p.cpu_proc) || "brak danych") + ", pamięć " + (procent(p.pamiec_uzyta_proc) || "brak danych") + "."];
  const czeka = [];
  if (Number(p.psi_cpu) > 0.5) czeka.push("procesor " + procent(p.psi_cpu));
  if (Number(p.psi_pamiec) > 0.5) czeka.push("pamięć " + procent(p.psi_pamiec));
  if (Number(p.psi_io) > 0.5) czeka.push("dysk " + procent(p.psi_io));
  if (czeka.length) czesci.push("Programy czekały na: " + czeka.join(", ") + (poziom === "ok" ? " (niewiele)." : "."));
  else czesci.push("Programy nie musiały na nic czekać.");
  return czesci.join(" ");
}

export function wstega(punkty, nazwaSerwera, klucz, mala) {
  const pr = progi();
  const wybrana = app.ui.wstega.get(klucz);
  const ile = 60;
  const ostatnie = tablica(punkty).filter((p) => p && typeof p === "object").slice(-ile);
  const przesuniecie = ile - ostatnie.length;
  const prostokaty = [];
  for (let i = 0; i < ile; i += 1) {
    const p = i >= przesuniecie ? ostatnie[i - przesuniecie] : null;
    if (!p) {
      prostokaty.push(s("rect", { class: "ribbon-s-brak", x: i * 2, y: 22, width: 1.6, height: 2 }));
      continue;
    }
    const cpu = zakres(liczbaLub(p.cpu_proc, 0), 0, 100);
    const wys = Math.max(2, (cpu / 100) * 24);
    const poziom = gorszy(gorszy(stopien(p.psi_cpu, pr.psi_cpu_some10), stopien(p.psi_pamiec, pr.psi_pamiec_full10)), stopien(p.psi_io, pr.psi_io_full10)) || "ok";
    prostokaty.push(s("rect", {
      class: "ribbon-s-" + poziom + (wybrana === i - przesuniecie ? " ribbon-wybrana" : ""), x: i * 2, y: (24 - wys).toFixed(2), width: 1.6, height: wys.toFixed(2),
      "data-minuta": i - przesuniecie, "data-opis": opisMinuty(p, poziom),
    }));
  }
  if (mala) {
    return s("svg", { class: "ribbon ribbon-mala", viewBox: "0 0 120 24", preserveAspectRatio: "none", rola: "img", "aria-label": "Ostatnia godzina serwera " + nazwaSerwera + ": " + ilosc(ostatnie.length, "minuta", "minuty", "minut") + " danych" }, prostokaty);
  }
  return s("svg", {
    class: "ribbon", viewBox: "0 0 120 24", preserveAspectRatio: "none", rola: "group", tabindex: "0", "data-wstega": "",
    "aria-label": "Ostatnia godzina serwera " + nazwaSerwera + ", " + ilosc(ostatnie.length, "minuta", "minuty", "minut") + " danych. Strzałki przeglądają minuty.",
    "data-opis": OPISY.karta.ostatniaGodzina, "data-klucz": klucz,
  }, prostokaty);
}

document.addEventListener("keydown", (e) => {
  const cel = e.target;
  if (!cel || !cel.matches || !cel.matches("[data-wstega]")) return;
  const slupki = Array.from(cel.querySelectorAll("rect[data-minuta]"));
  if (!slupki.length) return;
  const biezacy = slupki.findIndex((r) => r.classList.contains("ribbon-wybrana"));
  let nowy = biezacy;
  if (e.key === "ArrowLeft") nowy = biezacy < 0 ? slupki.length - 1 : Math.max(0, biezacy - 1);
  else if (e.key === "ArrowRight") nowy = biezacy < 0 ? slupki.length - 1 : Math.min(slupki.length - 1, biezacy + 1);
  else if (e.key === "Home") nowy = 0;
  else if (e.key === "End") nowy = slupki.length - 1;
  else return;
  e.preventDefault();
  slupki.forEach((r) => r.classList.remove("ribbon-wybrana"));
  slupki[nowy].classList.add("ribbon-wybrana");
  app.ui.wstega.set(cel.getAttribute("data-klucz"), nowy);
  dymek.zFokusa = true;
  pokazDymek(slupki[nowy], slupki[nowy].getAttribute("data-opis"), null);
});

document.addEventListener("focusout", (e) => {
  if (e.target && e.target.matches && e.target.matches("[data-wstega]")) {
    e.target.querySelectorAll("rect.ribbon-wybrana").forEach((r) => r.classList.remove("ribbon-wybrana"));
    app.ui.wstega.delete(e.target.getAttribute("data-klucz"));
  }
});
