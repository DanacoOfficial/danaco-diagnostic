import { h, id, ikona } from "../../wspolne/drzewo-dom.js";

/* ---------- Powiadomienia i ogłoszenia dla czytników ekranu ---------- */
/* Na wąskim ekranie komunikaty programu (nowa wersja, propozycja powiadomień) i powiadomienia stoją w dolnych rogach, ale każde z nich zajmuje całą szerokość,
   więc powiadomienia stają nad komunikatami: wysokość komunikatów (z odstępem) trafia do zmiennej CSS `--komunikaty-wysokosc`, którą czyta `powiadomienie.css`. */
let sledzenieKomunikatow = false;

function sledzWysokoscKomunikatow() {
  const komunikaty = id("komunikaty-aplikacji");
  if (sledzenieKomunikatow || !komunikaty || typeof ResizeObserver === "undefined") return;
  sledzenieKomunikatow = true;
  new ResizeObserver(() => {
    const wysokosc = Math.ceil(komunikaty.getBoundingClientRect().height);
    document.documentElement.style.setProperty("--komunikaty-wysokosc", wysokosc > 0 ? wysokosc + 8 + "px" : "0px");
  }).observe(komunikaty);
}

export function powiadom(tekst, rodzaj) {
  sledzWysokoscKomunikatow();
  const kontener = id("powiadomienia");
  const rodzajKlasy = rodzaj === "blad" ? "blad" : (rodzaj === "ok" ? "ok" : "info");
  const el = h("div", { klasa: ["powiadomienie", "powiadomienie-" + rodzajKlasy] }, ikona(rodzaj === "blad" ? "krytyczne" : (rodzaj === "ok" ? "ok" : "info")), h("span", null, tekst));
  kontener.appendChild(el);
  setTimeout(() => el.remove(), rodzaj === "blad" ? 12000 : 7000);
}

export function oglos(tekst) {
  const el = id("ogloszenie");
  el.textContent = "";
  setTimeout(() => { el.textContent = tekst; }, 60);
}
