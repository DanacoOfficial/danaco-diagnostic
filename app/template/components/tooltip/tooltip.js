// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, id } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";

/* ---------- Podpowiedzi (dymki): po najechaniu i po zaznaczeniu z klawiatury ---------- */
const dymekEl = id("dymek");

export const dymek = { cel: null, czasPokaz: 0, czasUkryj: 0, zFokusa: false, x: null };

export function opisZRejestru(ref) {
  if (!ref) return null;
  let w = OPISY;
  for (const k of ref.split(".")) {
    if (w === null || typeof w !== "object" || !(k in w)) return null;
    w = w[k];
  }
  return typeof w === "string" ? w : null;
}

function opisZElementu(el) {
  const w = el && el.closest ? el.closest("[data-opis],[data-opis-ref]") : null;
  if (!w) return null;
  const tekst = w.hasAttribute("data-opis") ? w.getAttribute("data-opis") : opisZRejestru(w.getAttribute("data-opis-ref"));
  return tekst ? { el: w, tekst } : null;
}

function dodajOpisanie(el) {
  const t = (el.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
  if (!t.includes("dymek")) t.push("dymek");
  el.setAttribute("aria-describedby", t.join(" "));
}

function usunOpisanie(el) {
  const t = (el.getAttribute("aria-describedby") || "").split(/\s+/).filter((x) => x && x !== "dymek");
  if (t.length) el.setAttribute("aria-describedby", t.join(" ")); else el.removeAttribute("aria-describedby");
}

/* Dymek wskazany w otwartym oknie leży wewnątrz tego okna (inaczej okno modalne go zasłania). Gdy okno zamyka się albo przerysowuje treść (`replaceChildren`),
   element dymka wypada z dokumentu razem z jego zawartością (zgłoszenie #33): ta funkcja wraca z nim do `document.body`, kiedy nie leży w otwartym oknie. */
export function przywrocDymek() {
  const rodzic = dymekEl.parentNode;
  if (rodzic === document.body) return;
  if (rodzic && dymekEl.isConnected && rodzic.nodeName === "DIALOG" && rodzic.open) return;
  if (dymek.cel && !dymek.cel.isConnected) ukryjDymek();
  document.body.appendChild(dymekEl);
}

function ustawDymek() {
  przywrocDymek();
  const cel = dymek.cel;
  if (!cel || dymekEl.hidden) return;
  if (!cel.isConnected) { ukryjDymek(); return; }
  const r = cel.getBoundingClientRect();
  dymekEl.style.left = "0px";
  dymekEl.style.top = "0px";
  const d = dymekEl.getBoundingClientRect();
  let lewy = dymek.x !== null ? dymek.x - 16 : r.left;
  lewy = Math.max(8, Math.min(lewy, window.innerWidth - d.width - 8));
  let gora = r.bottom + 8;
  if (gora + d.height > window.innerHeight - 8) gora = Math.max(8, r.top - d.height - 8);
  dymekEl.style.left = Math.round(lewy) + "px";
  dymekEl.style.top = Math.round(gora) + "px";
}

export function pokazDymek(cel, tekst, x) {
  // Okienko otwarte przyciskiem leży zwykle tam, gdzie dymek, i dymek zasłaniałby jego przyciski.
  if (cel.getAttribute && cel.getAttribute("aria-expanded") === "true") return;
  clearTimeout(dymek.czasUkryj);
  const rodzic = document.querySelector("dialog[open]") || document.body;
  if (dymekEl.parentNode !== rodzic) rodzic.appendChild(dymekEl);
  dymekEl.replaceChildren(...tekst.split("\n").map((a) => h("p", null, a)));
  dymekEl.hidden = false;
  if (dymek.cel && dymek.cel !== cel) usunOpisanie(dymek.cel);
  dymek.cel = cel;
  dymek.x = x === undefined ? null : x;
  dodajOpisanie(cel);
  ustawDymek();
}

export function ukryjDymek() {
  if (dymekEl.parentNode !== document.body && !dymekEl.isConnected) document.body.appendChild(dymekEl);
  clearTimeout(dymek.czasPokaz);
  clearTimeout(dymek.czasUkryj);
  if (dymek.cel) {
    usunOpisanie(dymek.cel);
    dymek.cel = null;
  }
  dymekEl.hidden = true;
}

function zaplanujUkrycie() {
  clearTimeout(dymek.czasUkryj);
  dymek.czasUkryj = setTimeout(ukryjDymek, 200);
}

export function odswiezDymek() {
  przywrocDymek();
  if (!dymek.cel || dymekEl.hidden) return;
  if (!dymek.cel.isConnected) { ukryjDymek(); return; }
  if (dymek.cel.classList && dymek.cel.classList.contains("chart-znacznik")) return;
  const o = opisZElementu(dymek.cel);
  if (!o) { ukryjDymek(); return; }
  const biezacy = Array.from(dymekEl.children).map((p) => p.textContent).join("\n");
  if (biezacy !== o.tekst) pokazDymek(o.el, o.tekst, dymek.x);
}

document.addEventListener("pointerover", (e) => {
  if (e.pointerType !== "mouse") return;
  const o = opisZElementu(e.target);
  if (!o) {
    clearTimeout(dymek.czasPokaz);
    if (dymek.cel) zaplanujUkrycie();
    return;
  }
  clearTimeout(dymek.czasUkryj);
  // Wykres z punktami sam pokazuje w dymku wartość punktu pod kursorem; jego ogólny opis zastąpiłby ją po chwili.
  if (o.el.daneWykresu && o.el.daneWykresu.n > 0) { clearTimeout(dymek.czasPokaz); return; }
  if (o.el === dymek.cel) return;
  clearTimeout(dymek.czasPokaz);
  const x = e.clientX;
  dymek.czasPokaz = setTimeout(() => {
    dymek.zFokusa = false;
    pokazDymek(o.el, o.tekst, x);
  }, dymek.cel ? 60 : 350);
});

document.addEventListener("pointerout", (e) => {
  if (e.pointerType !== "mouse" || e.relatedTarget) return;
  clearTimeout(dymek.czasPokaz);
  if (dymek.cel) zaplanujUkrycie();
});

document.addEventListener("focusin", (e) => {
  const o = opisZElementu(e.target);
  if (!o) { ukryjDymek(); return; }
  if (e.target.matches && !e.target.matches(":focus-visible")) return;
  dymek.zFokusa = true;
  pokazDymek(o.el, o.tekst, null);
});

document.addEventListener("focusout", () => {
  if (dymek.zFokusa) ukryjDymek();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !dymekEl.hidden) ukryjDymek();
}, true);

document.addEventListener("click", (e) => {
  if (e.pointerType !== "touch" && e.pointerType !== "pen") return;
  const o = opisZElementu(e.target);
  if (!o || (e.target.closest && e.target.closest("button, a, input, summary"))) { ukryjDymek(); return; }
  if (dymek.cel === o.el) { ukryjDymek(); return; }
  dymek.zFokusa = false;
  pokazDymek(o.el, o.tekst, e.clientX);
});

// Zamknięcie okna (zdarzenie „close” nie bąbelkuje, więc nasłuch w fazie przechwytywania): dymek wraca do dokumentu, a dymek wskazujący element okna znika.
document.addEventListener("close", (e) => {
  if (e.target && e.target.nodeName === "DIALOG" && dymek.cel && e.target.contains(dymek.cel)) ukryjDymek();
  przywrocDymek();
}, true);

window.addEventListener("scroll", ustawDymek, true);

window.addEventListener("resize", ustawDymek);
