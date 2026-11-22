// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Wybór filtra listy w zwartym pasku filtrów (listy rozwijane `.filters select.filters-lista`, opcje „Tekst (liczba)”): obiekt z metodami lokalizatora,
// których używały scenariusze przy dawnych przyciskach filtra (click, count, first, waitFor, getAttribute("aria-pressed")).
// `wzorzec`: tekst (cały tekst opcji, tekst bez liczby albo jego fragment) albo wyrażenie regularne; `grupa`: etykieta paska `.filters` (aria-label), gdy na stronie jest kilka.
function opcjaFiltra(strona, wzorzec, grupa) {
  const d = wzorzec instanceof RegExp ? { re: wzorzec.source, flagi: wzorzec.flags } : { tekst: String(wzorzec) };
  const wykonaj = (tryb) => strona.evaluate(([d, grupa, tryb]) => {
    const paski = [...document.querySelectorAll(".filters")];
    const zakres = grupa && paski.some((f) => f.getAttribute("aria-label") === grupa) ? paski.filter((f) => f.getAttribute("aria-label") === grupa) : [document];
    const listy = zakres.flatMap((z) => [...z.querySelectorAll("select.filters-lista")]);
    const czysty = (t) => t.replace(/\s*\(\d+\)$/, "").trim();
    const pasujace = (dokladnie) => listy.flatMap((s) => [...s.options].filter((o) => {
      const t = o.textContent.trim();
      if (d.re) return new RegExp(d.re, d.flagi).test(t);
      return dokladnie ? t === d.tekst || czysty(t) === d.tekst : t.includes(d.tekst);
    }).map((o) => [s, o]));
    const trafienia = d.re ? pasujace(false) : (pasujace(true).length ? pasujace(true) : pasujace(false));
    if (tryb === "count") return trafienia.length;
    if (!trafienia.length) return null;
    const [s, o] = trafienia[0];
    if (tryb === "pressed") return s.value === o.value ? "true" : "false";
    s.value = o.value;
    s.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }, [d, grupa || null, tryb]);
  const obiekt = {
    async click() {
      const koniec = Date.now() + 30000;
      for (;;) {
        if (await wykonaj("click")) return;
        if (Date.now() > koniec) throw new Error("Brak opcji filtra: " + String(wzorzec) + (grupa ? " (" + grupa + ")" : ""));
        await strona.waitForTimeout(200);
      }
    },
    count: () => wykonaj("count"),
    first: () => obiekt,
    async waitFor(opcje) {
      const koniec = Date.now() + ((opcje && opcje.timeout) || 30000);
      while (!(await wykonaj("count"))) {
        if (Date.now() > koniec) throw new Error("Brak opcji filtra: " + String(wzorzec));
        await strona.waitForTimeout(200);
      }
    },
    getAttribute: (nazwa) => (nazwa === "aria-pressed" ? wykonaj("pressed") : Promise.resolve(null)),
  };
  return obiekt;
}

module.exports = { opcjaFiltra };
