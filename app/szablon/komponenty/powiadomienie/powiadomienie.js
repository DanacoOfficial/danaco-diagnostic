import { h, id, ikona } from "../../wspolne/drzewo-dom.js";

/* ---------- Powiadomienia i ogłoszenia dla czytników ekranu ---------- */
export function powiadom(tekst, rodzaj) {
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
