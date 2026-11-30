// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Polityka treści strony blokuje elementy <style> xterm.js, więc jego style trafiają do arkuszy konstruowanych w korzeniu cienia.

let korzen = null;

export function ustawKorzen(nowyKorzen) {
  korzen = nowyKorzen;
}

export function utworzStyl() {
  if (!korzen) throw new Error("Brak korzenia cienia dla arkusza terminala.");
  const cel = korzen;
  const zastepnik = document.createElement("span");
  zastepnik.hidden = true;
  const arkusz = new CSSStyleSheet();
  let tresc = "";
  cel.adoptedStyleSheets = [...cel.adoptedStyleSheets, arkusz];
  Object.defineProperty(zastepnik, "textContent", {
    configurable: true,
    get: () => tresc,
    set: (nowa) => {
      tresc = String(nowa);
      arkusz.replaceSync(tresc);
    },
  });
  const usunElement = zastepnik.remove.bind(zastepnik);
  zastepnik.remove = () => {
    cel.adoptedStyleSheets = cel.adoptedStyleSheets.filter((a) => a !== arkusz);
    usunElement();
  };
  return zastepnik;
}
