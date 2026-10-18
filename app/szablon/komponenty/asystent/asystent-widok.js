import { zakres } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { ASYST_GLOS } from "../../wspolne/asystent-stale.js";
import { PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz } from "../pasek-wierzch/pasek-wierzch.js";
import { ustawieniaAsystentaAudio, ustawieniaAsystentaOtworz } from "../ustawienia-asystenta/ustawienia-asystenta.js";
import {
  ASYST,
  ASYST_BLEDY,
  ASYST_DYKTOWANIE_MIN_B,
  ASYST_KROK_PRZESUNIECIA,
  ASYST_LIMITY,
  ASYST_SZEROKOSC,
  ASYST_ZALACZNIKI,
  asystBlad,
  asystBladMikrofonu,
  asystMikrofonMozliwy,
  asystMoznaWyslac,
  asystNowaRozmowa,
  asystOdswiezPrzyciskWyslij,
  asystPelnaSzerokosc,
  asystPlanujKontekst,
  asystPolozenieBiezace,
  asystPrzelaczRozmoweGlosowa,
  asystPrzelaczSzczegolyPaska,
  asystPrzelaczZapisDuzy,
  asystPrzelaczTryb,
  asystPrzelaczWyciszenie,
  asystPrzesunOkno,
  asystPrzypnijWRogu,
  asystRozpoznaj,
  asystRysujSterowanie,
  asystRysujSzczegolyPaska,
  asystRysujTranskrypcje,
  asystSkroc,
  asystTypNagrania,
  asystUmiescOkno,
  asystWyslij,
  asystZacznijPoGescie,
  asystZadanie,
  asystZapamietajGlos,
  asystZapamietajRozmowe,
  asystZapiszUstawienia,
  asystZatrzymajOdpowiedz,
  asystZatrzymajRozmowe,
  asystZmienWidok,
  asystZwinPasek,
  zamaskujTekst,
} from "./asystent.js";

/* ---------- Asystent: budowa widoków. Panel boczny (`asystBudujPanel`), pływający pasek i okno głosowe (`asystBudujOkno`), menu „+”,
   załączniki, dyktowanie do pola, przeciąganie i przesuwanie z klawiatury, zmiana szerokości panelu, śledzenie kontekstu ekranu.
   Stan rozmowy (`ASYST`) i logika odpowiedzi są w `asystent.js`; okno ustawień w `ustawienia-asystenta`. ---------- */

/* --- dyktowanie do pola: nagranie, rozpoznanie tą samą usługą co rozmowa (Google albo model lokalny), tekst do poprawienia przed wysłaniem --- */
function asystUstawDyktowanie(stan) {
  ASYST.dyktowanie.stan = stan;
  asystRysujSterowanie();
}

function asystZwolnijDyktowanie() {
  const d = ASYST.dyktowanie;
  if (d.strumien) d.strumien.getTracks().forEach((sciezka) => sciezka.stop());
  d.strumien = null;
  d.nagrywarka = null;
}

async function asystPrzelaczDyktowanie(pole) {
  const d = ASYST.dyktowanie;
  if (d.stan === "nagrywanie") { d.nagrywarka.stop(); return; }
  if (d.stan !== "bezczynne" || ASYST.glos.aktywna || !asystMikrofonMozliwy()) return;
  d.pole = pole;
  // Do chwili zgody na mikrofon stan nie jest „bezczynne”: drugie kliknięcie nie otwiera drugiego strumienia, którego nikt by nie zwolnił.
  asystUstawDyktowanie("start");
  let strumien;
  try {
    strumien = await navigator.mediaDevices.getUserMedia({ audio: ustawieniaAsystentaAudio({ echoCancellation: true, noiseSuppression: true }) });
  } catch (blad) {
    if (d.stan === "start") asystUstawDyktowanie("bezczynne");
    powiadom(asystBladMikrofonu(blad), "blad");
    return;
  }
  // Dyktowanie anulowano (zmiana strony, wylogowanie), zanim przeglądarka oddała mikrofon.
  if (d.stan !== "start") { strumien.getTracks().forEach((sciezka) => sciezka.stop()); return; }
  d.strumien = strumien;
  const typ = asystTypNagrania();
  const nagrywarka = new MediaRecorder(d.strumien, typ ? { mimeType: typ } : undefined);
  d.kawalki = [];
  nagrywarka.ondataavailable = (e) => { if (e.data && e.data.size) d.kawalki.push(e.data); };
  nagrywarka.onstop = async () => {
    const nagranie = new Blob(d.kawalki, { type: typ || "audio/webm" });
    asystZwolnijDyktowanie();
    // Stuknięcie zamiast wypowiedzi: nie ma czego rozpoznawać.
    if (nagranie.size < ASYST_DYKTOWANIE_MIN_B) { asystUstawDyktowanie("bezczynne"); return; }
    asystUstawDyktowanie("rozpoznawanie");
    d.kontroler = new AbortController();
    try {
      const tekst = await asystRozpoznaj(nagranie, d.kontroler);
      if (tekst) asystWstawTekst(d.pole, tekst);
      else powiadom("Nic nie usłyszałem — spróbuj jeszcze raz.", "info");
    } catch (blad) {
      if (!(blad && blad.name === "AbortError")) powiadom(blad && blad.komunikatAsystenta ? blad.message : "Nie udało się rozpoznać wypowiedzi.", "blad");
    }
    d.kontroler = null;
    asystUstawDyktowanie("bezczynne");
  };
  d.nagrywarka = nagrywarka;
  nagrywarka.start();
  asystUstawDyktowanie("nagrywanie");
}

export function asystAnulujDyktowanie() {
  const d = ASYST.dyktowanie;
  if (d.kontroler) d.kontroler.abort();
  if (d.nagrywarka && d.nagrywarka.state !== "inactive") { d.nagrywarka.onstop = null; try { d.nagrywarka.stop(); } catch (_) { /* już zatrzymana */ } }
  asystZwolnijDyktowanie();
  if (d.stan !== "bezczynne") asystUstawDyktowanie("bezczynne");
}

/* Tekst z dyktowania i zaznaczenia ekranu dopisuje się do tego, co już jest w polu. */
function asystWstawTekst(pole, tekst) {
  if (!pole) return;
  pole.value = (pole.value.trim() ? pole.value.replace(/\s*$/, " ") : "") + tekst;
  pole.dispatchEvent(new Event("input"));
  pole.focus();
}

/* --- załączniki: pliki wysyłane do katalogu rozmowy na serwerze, asystent czyta je narzędziem Read --- */
function asystRozszerzenie(nazwa) {
  const kropka = nazwa.lastIndexOf(".");
  return kropka > 0 ? nazwa.slice(kropka + 1).toLowerCase() : "";
}

function asystSprawdzPlik(plik) {
  const rozszerzenie = asystRozszerzenie(plik.name);
  const obraz = ASYST_ZALACZNIKI.obrazy.includes(rozszerzenie);
  if (!obraz && !ASYST_ZALACZNIKI.tekst.includes(rozszerzenie)) return ASYST_BLEDY["zalacznik-niedozwolony"];
  if (plik.size === 0) return "Plik „" + plik.name + "” jest pusty.";
  if (plik.size > (obraz ? ASYST_ZALACZNIKI.obrazMaksB : ASYST_ZALACZNIKI.tekstMaksB)) return ASYST_BLEDY["zalacznik-za-duzy"];
  return "";
}

async function asystDolaczPliki(pliki) {
  for (const plik of Array.from(pliki)) {
    if (ASYST.zalaczniki.length >= ASYST_ZALACZNIKI.maksSztuk) { powiadom("Do jednego pytania można dołączyć najwyżej " + ASYST_ZALACZNIKI.maksSztuk + " plików.", "info"); break; }
    const blad = asystSprawdzPlik(plik);
    if (blad) { powiadom(blad, "blad"); continue; }
    const wpis = { nazwa: plik.name, stan: "wysyla", serwerowa: "" };
    ASYST.zalaczniki.push(wpis);
    asystRysujZalaczniki();
    try {
      const adres = "/api/asystent/plik?nazwa=" + encodeURIComponent(plik.name) + (ASYST.rozmowa ? "&rozmowa=" + ASYST.rozmowa : "");
      const odp = await asystZadanie(adres, undefined, { surowe: plik, naglowki: { "Content-Type": plik.type || "application/octet-stream" } });
      if (!odp.ok) { const b = await asystBlad(odp); throw Object.assign(new Error(b.komunikat), { komunikatAsystenta: true }); }
      const dane = await odp.json();
      asystZapamietajRozmowe(dane.rozmowa);
      Object.assign(wpis, { stan: "gotowy", serwerowa: dane.nazwa });
    } catch (b) {
      ASYST.zalaczniki = ASYST.zalaczniki.filter((z) => z !== wpis);
      powiadom(b && b.komunikatAsystenta ? b.message : "Nie udało się wysłać pliku „" + plik.name + "”. Sprawdź połączenie i spróbuj jeszcze raz.", "blad");
    }
    asystRysujZalaczniki();
  }
}

function asystUsunZalacznik(wpis) {
  ASYST.zalaczniki = ASYST.zalaczniki.filter((z) => z !== wpis);
  asystRysujZalaczniki();
}

export function asystRysujZalaczniki() {
  for (const miejsce of document.querySelectorAll("[data-asystent-zalaczniki]")) {
    miejsce.hidden = ASYST.zalaczniki.length === 0;
    miejsce.replaceChildren(...ASYST.zalaczniki.map((z) => h("span", { klasa: "asystent-zalacznik", "data-stan": z.stan },
      h("span", { klasa: "asystent-zalacznik-nazwa" }, z.stan === "wysyla" ? z.nazwa + " (wysyłam…)" : z.nazwa),
      h("button", { type: "button", etykieta: "Usuń załącznik " + z.nazwa, opis: "Usuwa plik z tego pytania.", onclick: () => asystUsunZalacznik(z) }, ikona("zamknij")))));
  }
  asystOdswiezPrzyciskWyslij();
}

/* --- pasek i okno: przeciąganie, menu „+”, klawiatura --- */

/* Przeciąganie okna za dowolne miejsce uchwytu poza elementami z `pomin`; ruch dalej niż kilka pikseli to przeciąganie i wtedy kliknięcie na końcu jest połykane. */
function asystPrzygotujPrzeciaganie(uchwyt, opcje) {
  const okno = id("asystent-okno");
  let stan = null;
  const ruch = (e) => {
    if (!stan || e.pointerId !== stan.wskaznik) return;
    const dx = e.clientX - stan.x0;
    const dy = e.clientY - stan.y0;
    if (!stan.przesuniety && Math.hypot(dx, dy) > ASYST_GLOS.ruchPx) {
      stan.przesuniety = true;
      okno.classList.add("asystent-przeciaganie");
    }
    if (stan.przesuniety) asystPrzesunOkno({ x: stan.poz0.x + dx, y: stan.poz0.y + dy }, false);
  };
  const zakoncz = (e) => {
    if (!stan || e.pointerId !== stan.wskaznik) return;
    const s = stan;
    stan = null;
    document.removeEventListener("pointermove", ruch);
    document.removeEventListener("pointerup", zakoncz);
    document.removeEventListener("pointercancel", zakoncz);
    okno.classList.remove("asystent-przeciaganie");
    if (!s.przesuniety) return;
    // Puszczenie po przeciągnięciu nie jest kliknięciem przycisku, za który chwycono.
    const pomin = (zdarzenie) => { zdarzenie.preventDefault(); zdarzenie.stopPropagation(); };
    document.addEventListener("click", pomin, { capture: true, once: true });
    setTimeout(() => document.removeEventListener("click", pomin, true), 0);
    asystZapiszUstawienia();
  };
  uchwyt.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || (opcje.pomin && e.target.closest(opcje.pomin)) || asystPelnaSzerokosc()) return;
    stan = { x0: e.clientX, y0: e.clientY, poz0: asystPolozenieBiezace(), przesuniety: false, wskaznik: e.pointerId };
    document.addEventListener("pointermove", ruch);
    document.addEventListener("pointerup", zakoncz);
    document.addEventListener("pointercancel", zakoncz);
  });
}

/* Przesuwanie z klawiatury: Shift ze strzałkami na pasku, pigułce i przycisku „Przesuń”; w polu tekstowym Shift ze strzałkami zaznacza tekst, więc tam nie działa. */
function asystPrzesunKlawiatura(e) {
  if (e.target.closest && e.target.closest("textarea, select")) return false;
  const krok = ASYST_KROK_PRZESUNIECIA;
  const kroki = { ArrowLeft: [-krok, 0], ArrowRight: [krok, 0], ArrowUp: [0, -krok], ArrowDown: [0, krok] }[e.key];
  if (!kroki || !e.shiftKey) return false;
  e.preventDefault();
  const p = asystPolozenieBiezace();
  asystPrzesunOkno({ x: p.x + kroki[0], y: p.y + kroki[1] }, true);
  return true;
}

export function asystZamknijMenu() {
  if (!ASYST.menuPole) return;
  ASYST.menuPole = null;
  for (const menu of document.querySelectorAll("[data-asystent-menu]")) menu.hidden = true;
  for (const przycisk of document.querySelectorAll("[data-asystent-plus]")) przycisk.setAttribute("aria-expanded", "false");
}

function asystZaznaczenieEkranu() {
  return (window.getSelection ? String(window.getSelection()).trim() : "") || ASYST.zaznaczenie;
}

function asystWstawZaznaczenie(pole) {
  const zaznaczenie = asystZaznaczenieEkranu();
  if (!zaznaczenie) return;
  const cytat = asystSkroc(zamaskujTekst(zaznaczenie), ASYST_LIMITY.zaznaczenie).split("\n").map((w) => "> " + w).join("\n");
  asystWstawTekst(pole, (pole.value.trim() ? "\n" : "") + cytat + "\n");
}

function asystOtworzMenu(przycisk, nazwaPola) {
  const otwarte = ASYST.menuPole === nazwaPola;
  asystZamknijMenu();
  if (otwarte) return;
  const menu = przycisk.parentElement.querySelector("[data-asystent-menu]");
  menu.hidden = false;
  przycisk.setAttribute("aria-expanded", "true");
  ASYST.menuPole = nazwaPola;
  const zaznaczenie = menu.querySelector("[data-asystent-menu-zaznaczenie]");
  if (zaznaczenie) zaznaczenie.disabled = !asystZaznaczenieEkranu();
  const pierwszy = menu.querySelector("button:not(:disabled)");
  if (pierwszy) pierwszy.focus();
}

/* Przycisk „+” z menu funkcji dodatkowych: w pasku komplet, w panelu tylko załączniki. */
function asystBudujPlus(nazwaPola, pole, pelne) {
  const przycisk = h("button", { type: "button", klasa: nazwaPola === "pasek" ? "asystent-pasek-przycisk" : "przycisk-ikona asystent-przycisk-ikona asystent-ikona", "data-asystent-plus": "",
    "aria-haspopup": "menu", "aria-expanded": "false", etykieta: "Dodatkowe funkcje", opis: "Menu: dołącz plik albo zaznaczenie z ekranu" + (pelne ? ", nowa rozmowa, panel boczny, zwinięcie paska, pasek na wierzchu i ustawienia asystenta." : "."),
    onclick: () => asystOtworzMenu(przycisk, nazwaPola) }, ikona("plus"));
  const pozycje = [
    ["zalacznik", "Dołącz plik", "Wysyła obraz albo plik tekstowy (np. log, JSON, YAML) do tej rozmowy; asystent przeczyta go przy następnym pytaniu.", () => id("asystent-plik-wejscie").click(), {}],
    ["zaznaczenie", "Dołącz zaznaczenie z ekranu", "Wstawia do pola jako cytat tekst, który zaznaczyłeś na stronie.", () => asystWstawZaznaczenie(pole()), { "data-asystent-menu-zaznaczenie": "" }],
  ];
  if (pelne) {
    pozycje.push(
      ["nowa", "Nowa rozmowa", "Czyści rozmowę i załączniki; asystent nie pamięta wtedy wcześniejszych pytań.", asystNowaRozmowa, {}],
      ["panel", "Otwórz panel", "Otwiera panel boczny z pełną historią rozmowy.", () => asystZmienWidok("panel", true), {}],
      ["szewron", "Zwiń pasek", "Zostawia małą pigułkę z przyciskiem pola i rozmowy głosowej.", () => asystZwinPasek(true, true), {}],
      ["na-wierzchu", "Pasek na wierzchu", PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz, { "data-pasek-wierzch-menu": "", "aria-keyshortcuts": "Control+Alt+P" }],
      ["ustawienia", "Ustawienia asystenta", "Historia rozmów i pamięć, głos, mikrofon i instrukcja systemowa asystenta.", () => ustawieniaAsystentaOtworz(null, przycisk), { "aria-haspopup": "dialog" }],
    );
  }
  const menu = h("div", { klasa: "asystent-menu", rola: "menu", "data-asystent-menu": "", "aria-label": "Dodatkowe funkcje asystenta", hidden: true,
    onkeydown: (e) => {
      const aktywne = Array.from(menu.querySelectorAll("button:not(:disabled)"));
      const i = aktywne.indexOf(document.activeElement);
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); asystZamknijMenu(); przycisk.focus(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); aktywne[(i + 1) % aktywne.length].focus(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); aktywne[(i - 1 + aktywne.length) % aktywne.length].focus(); }
      else if (e.key === "Tab") asystZamknijMenu();
    } },
  pozycje.map(([ikonka, etykieta, opis, akcja, atrybuty]) => h("button", Object.assign({ type: "button", rola: "menuitem", opis, onclick: () => { asystZamknijMenu(); akcja(); } }, atrybuty), ikona(ikonka), etykieta)));
  return h("div", { klasa: "asystent-menu-opakowanie" }, przycisk, menu);
}

function asystPrzygotujPole(pole, wyslij) {
  const dopasuj = () => { pole.style.height = "auto"; pole.style.height = Math.min(pole.scrollHeight, 140) + "px"; asystOdswiezPrzyciskWyslij(); };
  pole.addEventListener("input", dopasuj);
  pole.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); wyslij(); }
  });
}

/* Wysłanie z paska: odpowiedź płynie do panelu bocznego (ma historię, kroki pracy i przyciski napraw), więc panel otwiera się sam. */
async function asystWyslijZPaska() {
  const pole = id("asystent-pole-pasek");
  const tresc = pole.value.trim();
  if (!asystMoznaWyslac(tresc)) return;
  pole.value = "";
  pole.style.height = "auto";
  asystZmienWidok("panel", true);
  await asystWyslij(tresc, { glos: false });
}

async function asystWyslijZPanelu() {
  const pole = id("asystent-pole");
  const tresc = pole.value.trim();
  if (!asystMoznaWyslac(tresc)) return;
  pole.value = "";
  pole.style.height = "auto";
  await asystWyslij(tresc, { glos: false });
}

/* --- panel: zmiana szerokości i budowa --- */
export function asystUstawSzerokosc(szerokosc, zapisz) {
  const maks = Math.min(ASYST_SZEROKOSC.max, Math.round(window.innerWidth * 0.6));
  ASYST.szerokosc = zakres(Math.round(szerokosc), ASYST_SZEROKOSC.min, Math.max(ASYST_SZEROKOSC.min, maks));
  document.documentElement.style.setProperty("--asystent-szerokosc", ASYST.szerokosc + "px");
  const uchwyt = id("asystent-uchwyt");
  uchwyt.setAttribute("aria-valuenow", String(ASYST.szerokosc));
  uchwyt.setAttribute("aria-valuemax", String(Math.max(ASYST_SZEROKOSC.min, maks)));
  if (zapisz) asystZapiszUstawienia();
}

function asystPrzygotujUchwyt() {
  const uchwyt = id("asystent-uchwyt");
  uchwyt.setAttribute("aria-valuemin", String(ASYST_SZEROKOSC.min));
  let start = null;
  uchwyt.addEventListener("pointerdown", (e) => {
    start = { x: e.clientX, szerokosc: ASYST.szerokosc };
    uchwyt.setPointerCapture(e.pointerId);
    document.body.classList.add("asystent-zmiana-szerokosci");
  });
  uchwyt.addEventListener("pointermove", (e) => { if (start) asystUstawSzerokosc(start.szerokosc + (start.x - e.clientX), false); });
  const koniec = () => { if (!start) return; start = null; document.body.classList.remove("asystent-zmiana-szerokosci"); asystZapiszUstawienia(); };
  uchwyt.addEventListener("pointerup", koniec);
  uchwyt.addEventListener("pointercancel", koniec);
  uchwyt.addEventListener("keydown", (e) => {
    const zmiana = { ArrowLeft: 24, ArrowRight: -24, Home: ASYST_SZEROKOSC.min - ASYST.szerokosc, End: ASYST_SZEROKOSC.max - ASYST.szerokosc }[e.key];
    if (zmiana === undefined) return;
    e.preventDefault();
    asystUstawSzerokosc(ASYST.szerokosc + zmiana, true);
  });
}

function asystPrzyciskIkona(nazwa, etykieta, opis, onclick, atrybuty) {
  return h("button", Object.assign({ type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-ikona", etykieta, opis, onclick }, atrybuty || {}), ikona(nazwa));
}

export function asystBudujPanel() {
  const panel = id("asystent-panel");
  const pole = h("textarea", { id: "asystent-pole", rows: "1", maxlength: String(ASYST_LIMITY.pytanie), placeholder: "Zapytaj o stan serwerów…", enterkeyhint: "send", "aria-label": "Pytanie do asystenta" });
  panel.replaceChildren(
    h("div", { klasa: "asystent-uchwyt", id: "asystent-uchwyt", rola: "separator", "aria-orientation": "vertical", tabindex: "0", etykieta: "Szerokość panelu asystenta",
      "aria-valuenow": String(ASYST.szerokosc), opis: "Przeciągnij, żeby zmienić szerokość panelu. Na klawiaturze użyj strzałek w lewo i w prawo." }),
    h("div", { klasa: "asystent-naglowek" },
      h("div", { klasa: "asystent-tytuly" }, h("h2", { id: "asystent-tytul" }, "Asystent"), h("p", { klasa: "asystent-konto", id: "asystent-konto", tabindex: "0" })),
      h("div", { klasa: "asystent-narzedzia" },
        asystPrzyciskIkona("nowa", "Nowa rozmowa", "Czyści rozmowę i zaczyna od początku. Asystent nie pamięta wtedy wcześniejszych pytań.", asystNowaRozmowa),
        asystPrzyciskIkona("fala", "Rozmowa głosowa", "Chowa panel, otwiera małe okno z rozmową głosową i podglądem tego, co asystent widzi na ekranie, i od razu włącza mikrofon. Historia zostaje w panelu.", asystPrzelaczRozmoweGlosowa, { "data-asystent-tryb-glosowy": "", hidden: true }),
        asystPrzyciskIkona("zamknij", "Zamknij panel", "Chowa panel i zostawia pływający pasek asystenta. Rozmowa zostaje do wylogowania.", () => asystZmienWidok("pasek", true)))),
    h("div", { klasa: "asystent-rozmowa", id: "asystent-rozmowa", rola: "log", "aria-live": "polite", "aria-label": "Rozmowa z asystentem", tabindex: "0" }),
    h("form", { klasa: "asystent-formularz", id: "asystent-formularz", novalidate: true, autocomplete: "off" },
      h("div", { klasa: "asystent-zalaczniki", "data-asystent-zalaczniki": "", hidden: true }),
      h("div", { klasa: "asystent-pole-wiersz" }, asystBudujPlus("panel", () => pole, false), pole),
      h("div", { klasa: "asystent-przyciski" },
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-ikona", "data-asystent-dyktuj": "", etykieta: "Dyktuj pytanie", hidden: true, onclick: () => asystPrzelaczDyktowanie(pole) }, ikona("mikrofon")),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", "data-asystent-zatrzymaj": "", hidden: true, "aria-disabled": "true", onclick: asystZatrzymajOdpowiedz, opis: "Przerywa odpowiedź asystenta. To, co zdążył napisać, zostaje." }, ikona("stop"), "Zatrzymaj"),
        h("button", { type: "submit", klasa: "przycisk okno-przycisk", "data-asystent-wyslij": "", opis: "Wysyła pytanie razem z opisem tego, co masz teraz na ekranie. Enter wysyła, Shift+Enter dodaje nowy wiersz." }, ikona("wyslij"), "Wyślij"))));
  asystPrzygotujPole(pole, asystWyslijZPanelu);
  id("asystent-formularz").addEventListener("submit", (e) => { e.preventDefault(); asystWyslijZPanelu(); });
  asystPrzygotujUchwyt();
  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !ASYST.menuPole && !document.querySelector("dialog[open]")) { e.preventDefault(); asystZmienWidok("pasek", true); }
  });
}

/* Pasek: jedna pływająca forma (ciemna pigułka). Rozwinięty ma uchwyt, menu „+”, pole pytania, dyktowanie, wysłanie i rozmowę głosową; zwinięty to pigułka z przyciskiem pola i rozmowy głosowej. */
function asystBudujPasek() {
  const pole = h("textarea", { id: "asystent-pole-pasek", rows: "1", maxlength: String(ASYST_LIMITY.pytanie), placeholder: "Napisz do asystenta…", enterkeyhint: "send", "aria-label": "Pytanie do asystenta" });
  const przyciskGlosu = (atrybuty) => h("button", Object.assign({ type: "button", klasa: "asystent-pasek-przycisk asystent-glos", "data-asystent-glos": "", etykieta: "Rozmowa głosowa", "aria-keyshortcuts": "Control+Shift+Space", hidden: true, onclick: asystPrzelaczRozmoweGlosowa }, atrybuty || {}), ikona("fala"));
  const przyciskWyciszenia = () => h("button", { type: "button", klasa: "asystent-pasek-przycisk", "data-asystent-wycisz": "", etykieta: "Wycisz mikrofon", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", hidden: true, onclick: asystPrzelaczWyciszenie }, ikona("mikrofon-wyciszony"));
  const pasek = h("div", { klasa: "asystent-pasek", id: "asystent-pasek", rola: "group", "aria-label": "Pasek asystenta", hidden: true },
    h("div", { klasa: "asystent-zalaczniki", "data-asystent-zalaczniki": "", hidden: true }),
    h("div", { klasa: "asystent-pasek-wiersz" },
      h("button", { type: "button", klasa: "asystent-pasek-przycisk", "data-asystent-przesun": "", etykieta: "Przesuń pasek", opis: "Przeciągnij pasek albo naciśnij Shift ze strzałkami, żeby go przesunąć.", "aria-keyshortcuts": "Shift+ArrowLeft Shift+ArrowRight Shift+ArrowUp Shift+ArrowDown" }, ikona("przesun")),
      asystBudujPlus("pasek", () => pole, true),
      pole,
      h("button", { type: "button", klasa: "asystent-pasek-przycisk", "data-asystent-dyktuj": "", etykieta: "Dyktuj pytanie", hidden: true, onclick: () => asystPrzelaczDyktowanie(pole) }, ikona("mikrofon")),
      h("button", { type: "button", klasa: "asystent-pasek-przycisk", id: "asystent-wyslij-pasek", "data-asystent-wyslij-pasek": "", etykieta: "Wyślij pytanie", opis: "Wysyła pytanie razem z opisem ekranu; odpowiedź pojawia się w panelu bocznym. Enter wysyła, Shift+Enter dodaje nowy wiersz.", hidden: true, onclick: asystWyslijZPaska }, ikona("wyslij")),
      h("span", { klasa: "asystent-pasek-linia", "aria-hidden": "true" }),
      przyciskGlosu(),
      przyciskWyciszenia()));
  const zwiniety = h("div", { klasa: "asystent-pasek-zwiniety", id: "asystent-pasek-zwiniety", rola: "group", "aria-label": "Asystent", hidden: true },
    h("button", { type: "button", klasa: "asystent-pasek-przycisk", id: "asystent-pasek-rozwin", etykieta: "Napisz do asystenta", opis: "Rozwija pasek z polem pytania. Przeciągnij, żeby przesunąć pigułkę.", onclick: () => asystZwinPasek(false, true) }, ikona("nowa")),
    h("span", { klasa: "asystent-pasek-linia", "aria-hidden": "true" }),
    przyciskGlosu(),
    przyciskWyciszenia());
  asystPrzygotujPole(pole, asystWyslijZPaska);
  for (const element of [pasek, zwiniety]) {
    asystPrzygotujPrzeciaganie(element, { pomin: "textarea, .asystent-menu" });
    element.addEventListener("keydown", asystPrzesunKlawiatura);
  }
  pasek.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && ASYST.menuPole) { e.preventDefault(); const plus = pasek.querySelector("[data-asystent-plus]"); asystZamknijMenu(); plus.focus(); }
  });
  return [pasek, zwiniety];
}

export function asystBudujOkno() {
  const okno = id("asystent-okno");
  const [pasek, zwiniety] = asystBudujPasek();
  const przesun = h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", "data-asystent-przesun": "", etykieta: "Przesuń okno",
    opis: "Przeciągnij nagłówek okna albo naciśnij Shift ze strzałkami, żeby je przesunąć. „Przypnij w rogu” przenosi okno do rogu ekranu.",
    onkeydown: (e) => { asystPrzesunKlawiatura(e); } }, ikona("przesun"));
  const naglowekKarty = h("div", { klasa: "asystent-karta-naglowek", id: "asystent-karta-naglowek" },
    przesun,
    h("h2", { id: "asystent-okno-tytul" }, "Asystent głosowy"),
    asystPrzyciskIkona("przypnij", "Przypnij w rogu", "Przenosi okno do kolejnego rogu ekranu: prawy dolny, lewy dolny, lewy górny, prawy górny.", asystPrzypnijWRogu, { "data-asystent-przypnij": "" }),
    asystPrzyciskIkona("na-wierzchu", "Pasek na wierzchu", PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz, { "data-pasek-wierzch-przycisk": "", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+P" }),
    asystPrzyciskIkona("szewron", "Pokaż szczegóły", "", asystPrzelaczSzczegolyPaska, { id: "asystent-przelacznik-szczegolow", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-ikona asystent-przelacznik-szczegolow", "aria-expanded": "false", "aria-controls": "asystent-szczegoly" }),
    asystPrzyciskIkona("szewron-podwojny", "Powiększ zapis rozmowy", "Rozciąga okno i zapis rozmowy na większą część ekranu, żeby wygodnie czytać odpowiedzi; drugie kliknięcie wraca do zwykłego rozmiaru.", asystPrzelaczZapisDuzy, { id: "asystent-przelacznik-zapisu", "aria-pressed": "false" }),
    asystPrzyciskIkona("panel", "Panel boczny", "Wraca do panelu z rozmową tekstową i pełną historią.", asystPrzelaczTryb),
    asystPrzyciskIkona("zamknij", "Zwiń do paska", "Chowa okno i zostawia pływający pasek; rozmowa głosowa trwa dalej. Escape robi to samo (w czasie czytania odpowiedzi najpierw je przerywa).", () => asystZmienWidok("pasek", true)));
  okno.replaceChildren(
    pasek,
    zwiniety,
    h("div", { klasa: "asystent-karta", id: "asystent-karta", rola: "dialog", "aria-modal": "false", "aria-labelledby": "asystent-okno-tytul", tabindex: "-1", hidden: true },
      naglowekKarty,
      h("div", { klasa: "asystent-sterowanie" },
        h("div", { klasa: "asystent-wskaznik asystent-glos", id: "asystent-wskaznik", "aria-hidden": "true" }, ikona("fala")),
        h("p", { klasa: "asystent-stan-tekst", id: "asystent-stan-tekst" }, "Gotowy"),
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-glos", id: "asystent-glos-okna", "data-asystent-glos": "", etykieta: "Rozmowa głosowa", "aria-keyshortcuts": "Control+Shift+Space", hidden: true, onclick: asystPrzelaczRozmoweGlosowa }, ikona("mikrofon")),
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", id: "asystent-wycisz-okna", "data-asystent-wycisz": "", etykieta: "Wycisz mikrofon", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", hidden: true, onclick: asystPrzelaczWyciszenie }, ikona("mikrofon-wyciszony")),
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", "data-asystent-stop": "", disabled: true, etykieta: "Zatrzymaj odpowiedź", onclick: asystZatrzymajRozmowe,
          opis: "Przerywa przetwarzanie pytania albo czytanie odpowiedzi; rozmowa głosowa trwa i mikrofon słucha dalej." }, ikona("stop"))),
      h("div", { klasa: "asystent-zacznij-glos", id: "asystent-zacznij-glos-wiersz", hidden: true },
        h("p", null, "Przeglądarka włącza mikrofon i dźwięk dopiero po kliknięciu."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", id: "asystent-zacznij-glos", onclick: asystZacznijPoGescie }, ikona("mikrofon"), "Zacznij rozmowę głosową")),
      h("div", { klasa: "asystent-glos-wybor", id: "asystent-glos-wybor-wiersz", hidden: true },
        h("label", { for: "asystent-glos-wybor" }, "Głos"),
        h("select", { id: "asystent-glos-wybor", etykieta: "Głos asystenta", opis: "Głos, którym asystent czyta odpowiedzi (Google Chirp 3 HD; wybór zapamiętuje ta przeglądarka).",
          onchange: (e) => asystZapamietajGlos(e.target.value) })),
      h("div", { klasa: "asystent-szczegoly", id: "asystent-szczegoly" },
        h("div", { klasa: "asystent-transkrypcja", id: "asystent-transkrypcja", rola: "region", etykieta: "Ostatnie pytanie i odpowiedź", tabindex: "0" }),
        h("details", { klasa: "asystent-kontekst", open: true },
          h("summary", null, "Kontekst"),
          h("dl", { id: "asystent-kontekst-lista" })))));
  asystPrzygotujPrzeciaganie(id("asystent-karta-naglowek"), { pomin: "button:not([data-asystent-przesun])" });
  // Wysokość okna zmienia się, gdy dochodzi lista głosów albo transkrypcja, więc położenie liczy się od nowa.
  new ResizeObserver(() => asystUmiescOkno()).observe(okno);
  asystRysujSzczegolyPaska();
  asystRysujTranskrypcje();
  okno.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !id("asystent-karta").hidden && !document.querySelector("dialog[open]")) { e.preventDefault(); asystZmienWidok("pasek", true); }
  });
  const plik = id("asystent-plik-wejscie");
  plik.setAttribute("accept", ASYST_ZALACZNIKI.obrazy.concat(ASYST_ZALACZNIKI.tekst).map((r) => "." + r).join(","));
  plik.addEventListener("change", () => { const pliki = Array.from(plik.files); plik.value = ""; asystDolaczPliki(pliki); });
  document.addEventListener("pointerdown", (e) => { if (ASYST.menuPole && !(e.target.closest && e.target.closest(".asystent-menu-opakowanie"))) asystZamknijMenu(); }, true);
}

/* Podgląd kontekstu odświeża się po zmianie widoku, zaznaczenia i otwartych okien; zaznaczenie jest zapamiętywane, bo wpisanie pytania kasuje je na stronie. */
export function asystSledzZmianyKontekstu() {
  document.addEventListener("selectionchange", () => {
    const wybor = window.getSelection();
    const tekst = String(wybor).trim();
    const wAsystencie = (el) => !!(el && el.closest && el.closest("#asystent-panel, #asystent-okno"));
    if (tekst) {
      const wezel = wybor.anchorNode;
      if (!wAsystencie(wezel && (wezel.nodeType === 1 ? wezel : wezel.parentElement))) ASYST.zaznaczenie = tekst;
    } else if (!wAsystencie(document.activeElement)) {
      ASYST.zaznaczenie = "";
    }
    asystPlanujKontekst();
  });
  window.addEventListener("hashchange", () => { ASYST.zaznaczenie = ""; asystPlanujKontekst(); });
  const obserwator = new MutationObserver(asystPlanujKontekst);
  obserwator.observe(id("widok"), { childList: true, subtree: true, characterData: true });
  obserwator.observe(document.body, { attributes: true, attributeFilter: ["open"], subtree: true });
}
