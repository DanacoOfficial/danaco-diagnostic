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
