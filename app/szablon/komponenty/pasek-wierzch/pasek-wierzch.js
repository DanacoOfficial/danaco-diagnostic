import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { oglos, powiadom } from "../powiadomienia/powiadomienia.js";
import { AKTUALIZACJA } from "../nowa-wersja/nowa-wersja.js";
import {
  ASYST,
  asystDostepny,
  asystMikrofonMozliwy,
  asystPrzelaczRozmoweGlosowa,
  asystPrzelaczWyciszenie,
  asystPrzerwijCzytanie,
  asystSkrotyKlawiatury,
  asystTekstFazy,
  asystZakonczRozmoweGlosowa,
} from "../asystent/asystent.js";

/* ---------- Pasek na wierzchu: rozmowa głosowa w osobnym oknie zawsze na wierzchu (Document Picture-in-Picture, Edge i Chrome na komputerze) ----------
   Okno pokazuje stan rozmowy, czytane zdanie i przyciski sterowania. Arkusz stylów i symbole ikon są kopiowane ze strony (jedno źródło; ten sam element <style>
   ma ten sam skrót w polityce treści). Zamknięcie okna nie kończy rozmowy: sterowanie wraca do paska asystenta na stronie. Bez Document PiP rozmowa trwa w tle,
   a stan widać w powiadomieniu systemowym, jeśli ta przeglądarka ma już zgodę na powiadomienia (strona o nią nie pyta).
   Etap 16 (komponenty): ten blok przechodzi do modułu „pasek-wierzch”, a reguły „.pasek-wierzch-*” do jego pliku stylu; z resztą programu łączą go tylko
   pasekWierzchUruchom, pasekWierzchOdswiez, pasekWierzchUstawZdanie, pasekWierzchKomunikat, pasekWierzchPrzelacz, pasekWierzchZamknij i PASEK_WIERZCH.okno. */
const PASEK_WIERZCH_ROZMIAR = { width: 460, height: 64 };

const PASEK_WIERZCH_TAG_POWIADOMIENIA = "danaco-asystent-rozmowa";

export const PASEK_WIERZCH_OPIS = "Otwiera małe okno rozmowy głosowej, które zostaje nad innymi programami: słychać odpowiedzi, widać stan i można sterować rozmową, pracując w innym oknie. Przeglądarka zapamiętuje jego położenie i rozmiar. Skrót: Ctrl+Alt+P.";

const PASEK_WIERZCH_NIEDOSTEPNY = "Pasek na wierzchu działa w Edge i Chrome na komputerze. Tutaj rozmowa głosowa trwa w tle także wtedy, gdy pracujesz w innym oknie: odpowiedzi są czytane, a gdy przeglądarka ma zgodę na powiadomienia, stan rozmowy pokazuje się w powiadomieniu.";

export const PASEK_WIERZCH = { okno: null, elementy: null, otwieranie: false, zdanie: "", komunikat: "", stanPowiadomienia: "", powiadomienie: null };

export function pasekWierzchDostepny() {
  return !!(window.isSecureContext && window.documentPictureInPicture && typeof window.documentPictureInPicture.requestWindow === "function");
}

export function pasekWierzchPrzelacz() {
  if (PASEK_WIERZCH.okno) pasekWierzchZamknij(); else pasekWierzchOtworz(false);
}

/* Otwarcie wymaga kliknięcia albo skrótu; bez gestu przeglądarka pozwala na nie tylko z działania „enterpictureinpicture” (automatycznie = true). */
export async function pasekWierzchOtworz(automatycznie) {
  if (PASEK_WIERZCH.okno || PASEK_WIERZCH.otwieranie || !asystDostepny()) return;
  if (!pasekWierzchDostepny()) {
    if (!automatycznie) powiadom(PASEK_WIERZCH_NIEDOSTEPNY, "info");
    return;
  }
  PASEK_WIERZCH.otwieranie = true;
  let okno = null;
  try {
    okno = await window.documentPictureInPicture.requestWindow(PASEK_WIERZCH_ROZMIAR);
  } catch (_) {
    if (!automatycznie) powiadom("Przeglądarka nie otworzyła paska na wierzchu. Kliknij przycisk jeszcze raz albo użyj skrótu Ctrl+Alt+P.", "blad");
  } finally {
    PASEK_WIERZCH.otwieranie = false;
  }
  if (!okno) return;
  pasekWierzchZbuduj(okno);
  oglos("Pasek rozmowy jest na wierzchu.");
}

export function pasekWierzchZamknij() {
  if (PASEK_WIERZCH.okno) PASEK_WIERZCH.okno.close();
}

function pasekWierzchPrzycisk(nazwaIkony, etykieta, opis, akcja, atrybuty) {
  // W oknie na wierzchu nie ma dymka strony, więc opis trafia do podpowiedzi przeglądarki.
  return h("button", Object.assign({ type: "button", klasa: "pasek-wierzch-przycisk", etykieta, title: opis, onclick: akcja }, atrybuty || {}), ikona(nazwaIkony));
}

function pasekWierzchZbuduj(okno) {
  const dok = okno.document;
  dok.documentElement.lang = "pl";
  dok.title = "Asystent — rozmowa głosowa";
  dok.head.append(document.querySelector("style").cloneNode(true));
  const elementy = {
    wskaznik: h("span", { klasa: "pasek-wierzch-wskaznik asystent-glos", "aria-hidden": "true" }, ikona("fala")),
    stan: h("p", { klasa: "pasek-wierzch-stan", "aria-live": "polite" }),
    zdanie: h("p", { klasa: "pasek-wierzch-zdanie" }, h("span", { klasa: "pasek-wierzch-zdanie-tekst" })),
    rozmowa: pasekWierzchPrzycisk("fala", "Zacznij rozmowę głosową", "", () => pasekWierzchPrzyciskRozmowy(), { "aria-pressed": "false", "aria-keyshortcuts": "Control+Shift+Space" }),
    wycisz: pasekWierzchPrzycisk("mikrofon-wyciszony", "Wycisz mikrofon", "Wycisza mikrofon: rozmowa trwa, ale asystent nic nie słyszy. Skrót: Ctrl+Alt+Spacja.",
      () => { if (ASYST.glos.aktywna) asystPrzelaczWyciszenie(); }, { "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", "data-pasek-wierzch-wycisz": "" }),
    przerwij: pasekWierzchPrzycisk("stop", "Przerwij czytanie", "Przerywa czytanie odpowiedzi; rozmowa trwa i mikrofon słucha dalej. Skrót: Esc.", asystPrzerwijCzytanie, { "aria-keyshortcuts": "Escape" }),
    wroc: pasekWierzchPrzycisk("strzalka-wstecz", "Wróć do programu", "Przełącza na kartę z programem diagnostyki; pasek zostaje na wierzchu.", pasekWierzchWrocDoProgramu),
  };
  const pasek = h("div", { klasa: "pasek-wierzch", rola: "group", etykieta: "Rozmowa głosowa z asystentem" },
    elementy.wskaznik,
    h("div", { klasa: "pasek-wierzch-teksty" }, elementy.stan, elementy.zdanie),
    elementy.rozmowa, elementy.wycisz, elementy.przerwij,
    h("span", { klasa: "pasek-wierzch-linia", "aria-hidden": "true" }),
    elementy.wroc);
  dok.body.className = "pasek-wierzch-dokument";
  dok.body.replaceChildren(document.querySelector("svg.symbole").cloneNode(true), pasek);
  dok.addEventListener("keydown", asystSkrotyKlawiatury, true);
  okno.addEventListener("pagehide", () => pasekWierzchPoZamknieciu(okno), { once: true });
  okno.addEventListener("resize", () => pasekWierzchPrzewijanie());
  PASEK_WIERZCH.okno = okno;
  PASEK_WIERZCH.elementy = elementy;
  pasekWierzchOdswiez();
}

function pasekWierzchPoZamknieciu(okno) {
  if (PASEK_WIERZCH.okno !== okno) return;
  PASEK_WIERZCH.okno = null;
  PASEK_WIERZCH.elementy = null;
  pasekWierzchOdswiez();
  oglos(ASYST.glos.aktywna ? "Pasek na wierzchu zamknięty. Rozmowa głosowa trwa na stronie." : "Pasek na wierzchu zamknięty.");
}

function pasekWierzchPrzyciskRozmowy() {
  const g = ASYST.glos;
  if (g.aktywna) { asystZakonczRozmoweGlosowa(); oglos("Rozmowa głosowa zakończona."); return; }
  if (!asystMikrofonMozliwy() || ASYST.dyktowanie.stan !== "bezczynne") return;
  asystPrzelaczRozmoweGlosowa();
}

/* Fokus na karcie programu: okno na wierzchu może przenieść fokus na stronę, która je otworzyła (kliknięcie w oknie liczy się jako gest dla strony). */
function pasekWierzchWrocDoProgramu() {
  window.focus();
}

export function pasekWierzchUstawZdanie(tekst) {
  PASEK_WIERZCH.zdanie = String(tekst || "").replace(/\s+/g, " ").trim();
  PASEK_WIERZCH.komunikat = "";
  pasekWierzchOdswiez();
}

export function pasekWierzchKomunikat(tekst) {
  PASEK_WIERZCH.komunikat = tekst;
  pasekWierzchOdswiez();
}

function pasekWierzchTekstZdania() {
  if (PASEK_WIERZCH.komunikat) return PASEK_WIERZCH.komunikat;
  if (!asystMikrofonMozliwy()) return "Rozmowa głosowa jest niedostępna na tym serwerze.";
  if (!ASYST.glos.aktywna) return "Rozmowa głosowa jest wyłączona. Przycisk z falą ją zaczyna.";
  return PASEK_WIERZCH.zdanie || "Tu pojawi się czytane zdanie odpowiedzi.";
}

/* Stan okna i przycisków, które je otwierają; wołane przy każdej zmianie rozmowy (asystRysujSterowanie) i zdania. */
export function pasekWierzchOdswiez() {
  const dostepny = pasekWierzchDostepny();
  const otwarty = !!PASEK_WIERZCH.okno;
  for (const przycisk of document.querySelectorAll("[data-pasek-wierzch-przycisk]")) {
    przycisk.setAttribute("aria-pressed", otwarty ? "true" : "false");
    przycisk.setAttribute("aria-disabled", dostepny ? "false" : "true");
    przycisk.setAttribute("aria-label", otwarty ? "Zamknij pasek na wierzchu" : "Pasek na wierzchu");
    przycisk.setAttribute("data-opis", !dostepny ? "Niedostępne w tej przeglądarce. " + PASEK_WIERZCH_NIEDOSTEPNY : (otwarty ? "Zamyka okno na wierzchu; rozmowa głosowa trwa na stronie. Skrót: Ctrl+Alt+P." : PASEK_WIERZCH_OPIS));
  }
  for (const pozycja of document.querySelectorAll("[data-pasek-wierzch-menu]")) {
    pozycja.disabled = !dostepny;
    pozycja.setAttribute("data-opis", !dostepny ? "Niedostępne w tej przeglądarce. " + PASEK_WIERZCH_NIEDOSTEPNY : (otwarty ? "Okno jest otwarte; wybranie go zamyka. Rozmowa głosowa trwa na stronie." : PASEK_WIERZCH_OPIS));
  }
  pasekWierzchPowiadomienie();
  const e = PASEK_WIERZCH.elementy;
  if (!e) return;
  const g = ASYST.glos;
  const moze = asystMikrofonMozliwy();
  if (g.faza) e.wskaznik.setAttribute("data-faza", g.faza); else e.wskaznik.removeAttribute("data-faza");
  const stan = g.aktywna ? asystTekstFazy(g.faza) : "Rozmowa wyłączona";
  if (e.stan.textContent !== stan) e.stan.textContent = stan;
  const zdanie = pasekWierzchTekstZdania();
  const tekst = e.zdanie.firstChild;
  if (tekst.textContent !== zdanie) {
    tekst.textContent = zdanie;
    e.zdanie.title = zdanie;
    pasekWierzchPrzewijanie();
  }
  e.rozmowa.setAttribute("aria-pressed", g.aktywna ? "true" : "false");
  e.rozmowa.setAttribute("aria-label", g.aktywna ? "Zakończ rozmowę głosową" : "Zacznij rozmowę głosową");
  e.rozmowa.setAttribute("aria-disabled", !g.aktywna && (!moze || ASYST.dyktowanie.stan !== "bezczynne") ? "true" : "false");
  e.rozmowa.title = g.aktywna ? "Kończy rozmowę głosową i wyłącza mikrofon. Skrót: Ctrl+Shift+Spacja." : "Zaczyna rozmowę głosową; przeglądarka może poprosić o zgodę na mikrofon. Skrót: Ctrl+Shift+Spacja.";
  e.wycisz.setAttribute("aria-pressed", g.aktywna && g.wyciszony ? "true" : "false");
  e.wycisz.setAttribute("aria-disabled", g.aktywna ? "false" : "true");
  e.wycisz.setAttribute("aria-label", g.wyciszony ? "Włącz mikrofon" : "Wycisz mikrofon");
  e.przerwij.setAttribute("aria-disabled", g.aktywna && g.faza === "mowi" ? "false" : "true");
}

/* Zdanie dłuższe niż okno przesuwa się w poziomie; przesunięcie i czas zależą od nadmiaru tekstu (ok. 40 px na sekundę). */
function pasekWierzchPrzewijanie() {
  const e = PASEK_WIERZCH.elementy;
  if (!e) return;
  e.zdanie.removeAttribute("data-przewijane");
  const nadmiar = Math.ceil(e.zdanie.scrollWidth - e.zdanie.clientWidth);
  if (nadmiar <= 4) return;
  e.zdanie.style.setProperty("--pasek-wierzch-przesuniecie", -nadmiar + "px");
  e.zdanie.style.setProperty("--pasek-wierzch-czas", Math.max(4, Math.round(nadmiar / 40)) + "s");
  e.zdanie.setAttribute("data-przewijane", "");
}

/* Bez okna na wierzchu: przy rozmowie w tle stan pokazuje jedno ciche powiadomienie (ten sam znacznik, więc kolejne zastępuje poprzednie),
   tylko gdy zgoda już jest; „Przetwarzam…” nie jest pokazywane, żeby nie mrugać przy każdej wypowiedzi. Powrót na stronę je zamyka. */
function pasekWierzchPowiadomienie() {
  const g = ASYST.glos;
  const potrzebne = g.aktywna && document.visibilityState === "hidden" && !PASEK_WIERZCH.okno && "Notification" in window && Notification.permission === "granted";
  if (!potrzebne) {
    pasekWierzchZamknijPowiadomienie();
    return;
  }
  if (!["slucha", "mowi", "wyciszony"].includes(g.faza)) return;
  const stan = asystTekstFazy(g.faza);
  const tresc = g.faza === "mowi" && PASEK_WIERZCH.zdanie ? PASEK_WIERZCH.zdanie : (g.faza === "wyciszony" ? "Mikrofon jest wyciszony. Kliknij, żeby wrócić do programu." : "Możesz mówić. Kliknij, żeby wrócić do programu.");
  if (stan === PASEK_WIERZCH.stanPowiadomienia) return;
  PASEK_WIERZCH.stanPowiadomienia = stan;
  const opcje = { body: tresc, tag: PASEK_WIERZCH_TAG_POWIADOMIENIA, silent: true, data: { adres: location.hash || "#/" } };
  try {
    const powiadomienie = new Notification("Asystent: " + stan, opcje);
    powiadomienie.onclick = () => { window.focus(); powiadomienie.close(); };
    PASEK_WIERZCH.powiadomienie = powiadomienie;
  } catch (_) {
    // Android pozwala na powiadomienia tylko przez service workera.
    if (AKTUALIZACJA.rejestracja) AKTUALIZACJA.rejestracja.showNotification("Asystent: " + stan, opcje).catch(() => undefined);
  }
}

function pasekWierzchZamknijPowiadomienie() {
  if (!PASEK_WIERZCH.stanPowiadomienia) return;
  PASEK_WIERZCH.stanPowiadomienia = "";
  if (PASEK_WIERZCH.powiadomienie) PASEK_WIERZCH.powiadomienie.close();
  PASEK_WIERZCH.powiadomienie = null;
  const rejestracja = AKTUALIZACJA.rejestracja;
  if (rejestracja && rejestracja.getNotifications) rejestracja.getNotifications({ tag: PASEK_WIERZCH_TAG_POWIADOMIENIA }).then((lista) => lista.forEach((p) => p.close())).catch(() => undefined);
}

export function pasekWierzchUruchom() {
  document.addEventListener("visibilitychange", pasekWierzchOdswiez);
  // Przeładowanie strony zamyka okno na wierzchu razem z nią; zamknięcie z góry porządkuje stan i powiadomienia.
  window.addEventListener("pagehide", () => { pasekWierzchZamknij(); pasekWierzchZamknijPowiadomienie(); });
  pasekWierzchOdswiez();
}
