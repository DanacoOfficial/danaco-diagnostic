import { CZAS, app } from "../../wspolne/stale.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { zadanieJson, cyklTeraz } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { powiadom, oglos } from "../powiadomienie/powiadomienie.js";
import { ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";
import { ukryjDymek } from "../dymek/dymek.js";

/* ---------- Zaznaczanie hurtowe: stan listy, pola wyboru, pasek akcji, okno potwierdzenia, postęp i podsumowanie ----------
   Stan zaznaczenia jest w module (klucz listy → zbiór identyfikatorów), więc przeżywa odświeżanie widoku co kilka sekund.
   Akcje działają tylko na pozycjach obecnych na liście po filtrach (pozycje, które zniknęły, wypadają z zaznaczenia). */

const ZH_LISTY = new Map();
const ZH_MAKS_W_OKNIE = 12;
const ZH_KODY_OSIAGNIETE = new Set(["proces-zakonczony"]);
const oknoZaznaczania = id("okno-zaznaczania");
const ZH_OKNO = { lista: null, akcja: null, etap: null, pozycje: [], pominiete: [], wyniki: [], przerwij: false, wykonano: 0 };

function zhStanListy(klucz) {
  let s = ZH_LISTY.get(klucz);
  if (!s) {
    s = { klucz, wybrane: new Set(), kotwica: null, elementy: [], akcje: [], etykietaListy: "pozycje" };
    ZH_LISTY.set(klucz, s);
  }
  return s;
}

function zhDostepne(s) {
  return s.elementy.filter((e) => e.dostepny !== false);
}

function zhZaznaczoneElementy(s) {
  return s.elementy.filter((e) => s.wybrane.has(e.id));
}

function zhUstawElementy(s, elementy) {
  s.elementy = elementy;
  const obecne = new Set(elementy.filter((e) => e.dostepny !== false).map((e) => e.id));
  for (const x of Array.from(s.wybrane)) if (!obecne.has(x)) s.wybrane.delete(x);
  if (s.kotwica !== null && !obecne.has(s.kotwica)) s.kotwica = null;
}

function zhPrzelacz(s, el, zakres) {
  const lista = s.elementy;
  const wl = !s.wybrane.has(el.id);
  if (zakres && s.kotwica !== null) {
    const a = lista.findIndex((e) => e.id === s.kotwica);
    const b = lista.findIndex((e) => e.id === el.id);
    if (a >= 0 && b >= 0) {
      const docelowy = s.wybrane.has(s.kotwica);
      for (let i = Math.min(a, b); i <= Math.max(a, b); i += 1) {
        const e = lista[i];
        if (e.dostepny === false) continue;
        if (docelowy) s.wybrane.add(e.id); else s.wybrane.delete(e.id);
      }
      s.kotwica = el.id;
      odswiezWidok();
      return;
    }
  }
  if (wl) s.wybrane.add(el.id); else s.wybrane.delete(el.id);
  s.kotwica = el.id;
  odswiezWidok();
}

function zhZaznaczWszystkie(s) { for (const e of zhDostepne(s)) s.wybrane.add(e.id); odswiezWidok(); oglos("Zaznaczono " + s.wybrane.size + " " + s.etykietaListy + "."); }

function zhOdwroc(s) {
  for (const e of zhDostepne(s)) { if (s.wybrane.has(e.id)) s.wybrane.delete(e.id); else s.wybrane.add(e.id); }
  odswiezWidok();
  oglos("Zaznaczono " + s.wybrane.size + " " + s.etykietaListy + ".");
}

function zhWyczysc(s) { s.wybrane.clear(); s.kotwica = null; odswiezWidok(); oglos("Zaznaczenie wyczyszczone."); }

/* Pole wyboru w nagłówku: zaznacza wszystkie dostępne albo czyści; stan „częściowo” widać po znaczku i w aria-checked. */
function zhPoleNaglowka(s) {
  const d = zhDostepne(s);
  const ile = d.filter((e) => s.wybrane.has(e.id)).length;
  const wszystkie = d.length > 0 && ile === d.length;
  const czesc = ile > 0 && !wszystkie;
  return h("span", { klasa: "zaznaczanie-hurtowe-naglowek", klucz: "zh-n|" + s.klucz },
    h("input", {
      type: "checkbox", klasa: ["zaznaczanie-hurtowe-pole", czesc && "zaznaczanie-hurtowe-pole-czesc"], klucz: "zh-pn|" + s.klucz,
      checked: wszystkie ? true : null, disabled: d.length ? null : true, "aria-checked": czesc ? "mixed" : (wszystkie ? "true" : "false"),
      "aria-label": wszystkie ? "Odznacz wszystkie (" + d.length + ")" : "Zaznacz wszystkie " + s.etykietaListy + " (" + d.length + ")",
      opis: "Zaznacza wszystkie pozycje listy po filtrach (także te niewidoczne na tej stronie listy) albo czyści zaznaczenie. Shift z kliknięciem przy wierszu zaznacza zakres.",
      onclick: (e) => { e.stopPropagation(); if (wszystkie || czesc) zhWyczysc(s); else zhZaznaczWszystkie(s); },
    }));
}

function zhPoleWiersza(s, el) {
  const zaznaczony = s.wybrane.has(el.id);
  if (el.dostepny === false) {
    return h("input", { type: "checkbox", klasa: "zaznaczanie-hurtowe-pole", klucz: "zh-p|" + s.klucz + "|" + el.id, disabled: true, "aria-label": "Nie można zaznaczyć: " + el.etykieta, opis: el.powod || "Tej pozycji nie można objąć działaniem hurtowym." });
  }
  return h("input", {
    type: "checkbox", klasa: "zaznaczanie-hurtowe-pole", klucz: "zh-p|" + s.klucz + "|" + el.id, checked: zaznaczony ? true : null,
    "aria-label": (zaznaczony ? "Odznacz " : "Zaznacz ") + el.etykieta,
    onclick: (e) => { e.stopPropagation(); zhPrzelacz(s, el, e.shiftKey); },
    onkeydown: (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); zhPrzelacz(s, el, e.shiftKey); } },
  });
}

/* ---------- Akcje wspólne każdej listy: kopiowanie nazw i eksport CSV (bez skutków na serwerze, więc bez okna potwierdzenia) ---------- */
function zhKomorkaCsv(w) {
  let x = w === null || w === undefined ? "" : String(w);
  if (/^[=+\-@\t\r]/.test(x)) x = "'" + x;
  return /[";\r\n]/.test(x) ? '"' + x.replace(/"/g, '""') + '"' : x;
}

function zhPobierzCsv(s, wybrane) {
  const naglowek = s.kolumnyCsv && s.kolumnyCsv.length ? s.kolumnyCsv : ["Pozycja"];
  const wiersze = [naglowek].concat(wybrane.map((e) => (Array.isArray(e.wiersz) ? e.wiersz : [e.etykieta])));
  const tekst = "\ufeff" + wiersze.map((w) => w.map(zhKomorkaCsv).join(";")).join("\r\n") + "\r\n";
  const adres = URL.createObjectURL(new Blob([tekst], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = adres;
  a.download = (s.nazwaPliku || "zaznaczone") + "-" + new Date().toISOString().slice(0, 10) + ".csv";
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(adres), 10000);
  powiadom("Pobrano plik CSV: " + wybrane.length + " " + (wybrane.length === 1 ? "pozycja" : "pozycji") + ".", "ok");
}

async function zhKopiuj(wybrane) {
  const tekst = wybrane.map((e) => (Array.isArray(e.wiersz) ? e.wiersz.join("\t") : e.etykieta)).join("\n");
  try {
    await navigator.clipboard.writeText(tekst);
    powiadom("Skopiowano do schowka: " + wybrane.length + " " + (wybrane.length === 1 ? "pozycja" : "pozycji") + ".", "ok");
  } catch (e) {
    powiadom("Przeglądarka nie pozwoliła na zapis do schowka. Użyj „Pobierz CSV”.", "info");
  }
}

function zhAkcjeWspolne(s) {
  return [
    { id: "kopiuj", tekst: "Kopiuj", wspolna: true, opis: "Kopiuje zaznaczone pozycje do schowka (wiersz pod wierszem, kolumny oddzielone tabulatorem). Niczego nie zmienia na serwerze.", zbiorczo: (w) => zhKopiuj(w) },
    { id: "csv", tekst: "Pobierz CSV", wspolna: true, opis: "Zapisuje zaznaczone pozycje do pliku CSV (średniki, UTF-8) do otwarcia w arkuszu. Niczego nie zmienia na serwerze.", zbiorczo: (w) => zhPobierzCsv(s, w) },
  ];
}

/* ---------- Pasek akcji hurtowych ---------- */
function zhPowodNiedostepnosci(akcja, el) {
  if (typeof akcja.dostepnaDla !== "function") return null;
  const w = akcja.dostepnaDla(el);
  if (w === true || w === null || w === undefined) return null;
  return typeof w === "string" ? w : "Ta czynność nie dotyczy tej pozycji.";
}

function zhPasek(s) {
  const wybrane = zhZaznaczoneElementy(s);
  const d = zhDostepne(s);
  const ile = wybrane.length;
  const przyciski = ile
    ? s.akcje.map((a) => {
      const pasujace = wybrane.filter((el) => !zhPowodNiedostepnosci(a, el)).length;
      return h("button", {
        type: "button", klasa: ["przycisk", "przycisk-maly", a.niszczaca ? "przycisk-niebezpieczny" : (a.wspolna ? "przycisk-obrys" : null)], klucz: "zh-a|" + s.klucz + "|" + a.id,
        "aria-disabled": pasujace ? null : "true", opis: a.opis + (pasujace < ile ? " Dotyczy " + pasujace + " z " + ile + " zaznaczonych." : ""),
        onclick: () => { if (pasujace && typeof a.zbiorczo === "function") a.zbiorczo(wybrane.filter((el) => !zhPowodNiedostepnosci(a, el))); else if (pasujace) zhOtworzPotwierdzenie(s, a); else powiadom("Żadna z zaznaczonych pozycji nie pozwala na: " + a.tekst.toLowerCase() + ".", "info"); },
      }, a.ikona ? ikona(a.ikona) : null, a.tekst + (pasujace && pasujace < ile ? " (" + pasujace + ")" : ""));
    })
    : [];
  return h("div", { klasa: ["zaznaczanie-hurtowe-pasek", ile && "zaznaczanie-hurtowe-pasek-aktywny"], klucz: "zh-pasek|" + s.klucz, rola: "toolbar", "aria-label": "Działania na zaznaczonych: " + s.etykietaListy },
    h("span", { klasa: "zaznaczanie-hurtowe-licznik", "aria-live": "polite", klucz: "zh-l|" + s.klucz },
      ile ? "Zaznaczono " + ile + " z " + d.length : "Nic nie zaznaczono (" + d.length + " do wyboru)"),
    h("span", { klasa: "zaznaczanie-hurtowe-wybor", klucz: "zh-w|" + s.klucz },
      h("button", { type: "button", klasa: "zaznaczanie-hurtowe-link", klucz: "zh-wsz|" + s.klucz, opis: "Zaznacza wszystkie pozycje tej listy po filtrach, także schowane pod „Pokaż kolejne”. Niczego nie zmienia na serwerze.", disabled: d.length && ile < d.length ? null : true, onclick: () => zhZaznaczWszystkie(s) }, "Zaznacz wszystkie"),
      h("button", { type: "button", klasa: "zaznaczanie-hurtowe-link", klucz: "zh-odw|" + s.klucz, opis: "Odwraca zaznaczenie: zaznaczone pozycje odznacza, a pozostałe zaznacza. Niczego nie zmienia na serwerze.", disabled: d.length ? null : true, onclick: () => zhOdwroc(s) }, "Odwróć"),
      h("button", { type: "button", klasa: "zaznaczanie-hurtowe-link", klucz: "zh-wyc|" + s.klucz, opis: "Czyści zaznaczenie tej listy. Niczego nie zmienia na serwerze.", disabled: ile ? null : true, onclick: () => zhWyczysc(s) }, "Wyczyść")),
    ile ? h("span", { klasa: "zaznaczanie-hurtowe-akcje", klucz: "zh-ak|" + s.klucz }, przyciski) : null);
}

/* ---------- Okno: potwierdzenie → wykonywanie → podsumowanie ---------- */
function zhOtworzPotwierdzenie(s, akcja) {
  const wybrane = zhZaznaczoneElementy(s);
  ZH_OKNO.lista = s;
  ZH_OKNO.akcja = akcja;
  ZH_OKNO.pozycje = wybrane.filter((el) => !zhPowodNiedostepnosci(akcja, el));
  // Kolejność ma znaczenie np. przy regułach zapory (numery przesuwają się po usunięciu, więc idą od najwyższego).
  if (typeof akcja.kolejnosc === "function") ZH_OKNO.pozycje.sort(akcja.kolejnosc);
  ZH_OKNO.pominiete = wybrane.filter((el) => zhPowodNiedostepnosci(akcja, el)).map((el) => ({ el, powod: zhPowodNiedostepnosci(akcja, el) }));
  ZH_OKNO.wyniki = [];
  ZH_OKNO.przerwij = false;
  ZH_OKNO.wykonano = 0;
  ZH_OKNO.etap = akcja.bezPotwierdzenia ? "wykonywanie" : "potwierdzenie";
  ukryjDymek();
  zhRysujOkno();
  if (!oknoZaznaczania.open) oknoZaznaczania.showModal();
  if (akcja.bezPotwierdzenia) zhWykonaj(ZH_OKNO.pozycje);
  else { const p = id("zaznaczanie-hurtowe-potwierdz"); if (p) p.focus(); }
}

function zhListaNazw(elementy, klucz) {
  const widoczne = elementy.slice(0, ZH_MAKS_W_OKNIE);
  return h("ul", { klasa: "zaznaczanie-hurtowe-lista" },
    widoczne.map((x, i) => h("li", { klucz: klucz + "|" + i }, x)),
    elementy.length > ZH_MAKS_W_OKNIE ? h("li", { klasa: "zaznaczanie-hurtowe-wiecej" }, "… i " + (elementy.length - ZH_MAKS_W_OKNIE) + " kolejnych") : null);
}

function zhTekstyLub(w, el) { return typeof w === "function" ? w(el) : w; }

function zhRysujOkno() {
  const a = ZH_OKNO.akcja;
  const s = ZH_OKNO.lista;
  if (!a || !s) { oknoZaznaczania.replaceChildren(); return; }
  const n = ZH_OKNO.pozycje.length;
  const zamknij = h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", disabled: ZH_OKNO.etap === "wykonywanie" ? true : null, onclick: () => oknoZaznaczania.close() }, ikona("zamknij"));
  let tresc;
  let stopka;
  if (ZH_OKNO.etap === "potwierdzenie") {
    tresc = [
      h("p", { klasa: "okno-pytanie-w-tresci" }, (a.pytanie || a.tekst) + ": " + n + " " + (n === 1 ? "pozycja" : "pozycji") + "."),
      a.ryzyko ? h("p", null, ryzykoPlakietka(zhTekstyLub(a.ryzyko, ZH_OKNO.pozycje))) : null,
      a.coSieStanie ? h("ul", { klasa: "zaznaczanie-hurtowe-skutki" }, [].concat(zhTekstyLub(a.coSieStanie, ZH_OKNO.pozycje)).map((t, i) => h("li", { klucz: "sk|" + i }, t))) : null,
      a.cofniecie ? h("p", { klasa: "zaznaczanie-hurtowe-cofniecie" }, h("strong", null, "Cofnięcie: "), a.cofniecie) : null,
      typeof a.podglad === "function" ? h("div", { klasa: "zaznaczanie-hurtowe-podglad" }, a.podglad(ZH_OKNO.pozycje)) : null,
      h("h3", { klasa: "zaznaczanie-hurtowe-podtytul" }, "Obejmie"),
      zhListaNazw(ZH_OKNO.pozycje.map((e) => e.etykieta), "poz"),
      ZH_OKNO.pominiete.length ? h("h3", { klasa: "zaznaczanie-hurtowe-podtytul" }, "Pominie (" + ZH_OKNO.pominiete.length + ")") : null,
      ZH_OKNO.pominiete.length ? zhListaNazw(ZH_OKNO.pominiete.map((p) => p.el.etykieta + " — " + p.powod), "pom") : null,
    ];
    stopka = [
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => oknoZaznaczania.close() }, "Anuluj"),
      h("button", { type: "button", id: "zaznaczanie-hurtowe-potwierdz", klasa: ["przycisk", "okno-przycisk", a.niszczaca && "przycisk-niebezpieczny"], onclick: () => zhWykonaj(ZH_OKNO.pozycje) },
        (a.przycisk || a.tekst) + " (" + n + ")"),
    ];
  } else {
    const ok = ZH_OKNO.wyniki.filter((w) => w.ok).length;
    const bledy = ZH_OKNO.wyniki.filter((w) => !w.ok);
    const trwa = ZH_OKNO.etap === "wykonywanie";
    tresc = [
      h("progress", { klasa: "zaznaczanie-hurtowe-postep", max: String(Math.max(n, 1)), value: String(n ? ZH_OKNO.wykonano : 1), "aria-label": "Postęp: " + ZH_OKNO.wykonano + " z " + n }),
      h("p", { klasa: "zaznaczanie-hurtowe-stan", "aria-live": "polite" },
        trwa ? "Wykonuję " + Math.min(ZH_OKNO.wykonano + 1, n) + " z " + n + "…" + (ZH_OKNO.przerwij ? " Zatrzymam po bieżącej pozycji." : "")
          : "Gotowe: udane " + ok + ", nieudane " + bledy.length + (ZH_OKNO.pominiete.length ? ", pominięte " + ZH_OKNO.pominiete.length : "") + (ZH_OKNO.wykonano < n ? ", niewykonane (przerwano) " + (n - ZH_OKNO.wykonano) : "") + "."),
      bledy.length ? h("h3", { klasa: "zaznaczanie-hurtowe-podtytul" }, "Nieudane") : null,
      bledy.length ? zhListaNazw(bledy.map((w) => w.el.etykieta + " — " + (w.komunikat || "błąd")), "bl") : null,
      !trwa && ok ? h("details", { klasa: "zaznaczanie-hurtowe-szczegoly" }, h("summary", null, "Udane (" + ok + ")"),
        zhListaNazw(ZH_OKNO.wyniki.filter((w) => w.ok).map((w) => w.el.etykieta + (w.komunikat ? " — " + w.komunikat : "")), "ok")) : null,
    ];
    stopka = trwa
      ? [h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: ZH_OKNO.przerwij ? true : null, onclick: () => { ZH_OKNO.przerwij = true; zhRysujOkno(); } }, "Przerwij")]
      : [
        bledy.length ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => zhWykonaj(bledy.map((w) => w.el)) }, "Ponów nieudane (" + bledy.length + ")") : null,
        h("button", { type: "button", id: "zaznaczanie-hurtowe-zamknij", klasa: "przycisk okno-przycisk", onclick: () => oknoZaznaczania.close() }, "Zamknij"),
      ];
  }
  oknoZaznaczania.replaceChildren(h("div", { klasa: "okno-wnetrze" },
    h("div", { klasa: "okno-naglowek" },
      h("div", null, h("p", { klasa: "k-kicker" }, "Działanie hurtowe · " + s.etykietaListy), h("h2", { id: "okno-zaznaczania-tytul" }, a.tytul || a.tekst)), zamknij),
    h("div", { klasa: "okno-tresc" }, tresc),
    h("div", { klasa: "okno-stopka" }, stopka)));
}

async function zhWykonaj(pozycje) {
  const a = ZH_OKNO.akcja;
  ZH_OKNO.pozycje = pozycje;
  ZH_OKNO.wyniki = [];
  ZH_OKNO.wykonano = 0;
  ZH_OKNO.przerwij = false;
  ZH_OKNO.etap = "wykonywanie";
  zhRysujOkno();
  // Kilka pozycji naraz (`rownolegle`, domyślnie 1): np. zakończenie procesu czeka do 10 s na prośbę o zamknięcie, więc procesy idą po cztery.
  const kolejka = pozycje.slice();
  const pracownik = async () => {
    while (kolejka.length && !ZH_OKNO.przerwij) {
      const el = kolejka.shift();
      let wynik;
      try { wynik = await a.wykonaj(el); } catch (e) { wynik = { ok: false, komunikat: String(e && e.message ? e.message : e) }; }
      ZH_OKNO.wyniki.push({ el, ok: !!(wynik && wynik.ok), komunikat: wynik && wynik.komunikat });
      ZH_OKNO.wykonano += 1;
      if (oknoZaznaczania.open) zhRysujOkno();
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(a.rownolegle || 1, 8)) }, pracownik));
  ZH_OKNO.etap = "podsumowanie";
  const ok = ZH_OKNO.wyniki.filter((w) => w.ok);
  for (const w of ok) ZH_OKNO.lista.wybrane.delete(w.el.id);
  if (typeof a.poZakonczeniu === "function") a.poZakonczeniu(ZH_OKNO.wyniki);
  const bledy = ZH_OKNO.wyniki.length - ok.length;
  powiadom((a.tekst + ": udane " + ok.length + (bledy ? ", nieudane " + bledy : "") + "."), bledy ? "info" : "ok");
  if (oknoZaznaczania.open) { zhRysujOkno(); const z = id("zaznaczanie-hurtowe-zamknij"); if (z) z.focus(); }
  cyklTeraz();
  setTimeout(() => cyklTeraz(), 2000);
  odswiezWidok();
}

oknoZaznaczania.addEventListener("cancel", (e) => { if (ZH_OKNO.etap === "wykonywanie") e.preventDefault(); });
oknoZaznaczania.addEventListener("close", () => {
  if (ZH_OKNO.etap === "wykonywanie") return;
  ZH_OKNO.akcja = null;
  ZH_OKNO.lista = null;
  oknoZaznaczania.replaceChildren();
});

/* ---------- Wykonanie naprawy z zamkniętej listy (przygotuj → wykonaj): każda pozycja przechodzi tę samą drogę co pojedyncze okno, więc
   trafia do dziennika akcji z prawami sesji; hasło nie jest potrzebne, bo strona jest zalogowana. ---------- */
export async function wykonajNaprawe(serwer, akcja, cel, dodatki) {
  if (!app.adres) return { ok: false, komunikat: "Brak połączenia z usługą diagnostyki." };
  const p = await zadanieJson(app.adres, "/api/akcje/przygotuj", { metoda: "POST", cialo: { serwer, akcja, cel, ...(dodatki || {}) }, limit: CZAS.limitStan });
  if (!p.siec) return { ok: false, komunikat: "Usługa diagnostyki nie odpowiedziała." };
  // Obiekt, który zniknął sam (np. proces zakończony razem z rodzicem), jest celem osiągniętym, nie błędem.
  if (p.dane && ZH_KODY_OSIAGNIETE.has(p.dane.kod)) return { ok: true, komunikat: p.dane.komunikat || "Już nie istnieje." };
  if (!p.dane || p.dane.ok !== true || typeof p.dane.token !== "string") return { ok: false, komunikat: (p.dane && p.dane.komunikat) || "Odmowa przygotowania." };
  const w = await zadanieJson(app.adres, "/api/akcje/wykonaj", { metoda: "POST", cialo: { token: p.dane.token }, limit: CZAS.limitAkcja });
  if (!w.siec) return { ok: false, komunikat: "Utracono połączenie w trakcie — sprawdź stan pozycji." };
  if (w.dane && (w.dane.ok === true || ZH_KODY_OSIAGNIETE.has(w.dane.kod))) return { ok: true, komunikat: w.dane.komunikat || "" };
  return { ok: false, komunikat: (w.dane && w.dane.komunikat) || "Naprawa nie powiodła się." };
}

/* ---------- Publiczny interfejs ----------
   const z = zaznaczanie("procesy|danaco-server", { etykieta: "procesy", elementy: [{ id, etykieta, dostepny?, powod?, dane? }], akcje: [{
     id, tekst, opis, niszczaca?, tytul?, pytanie?, przycisk?, ryzyko? (poziom albo funkcja pozycji), coSieStanie?, cofniecie?, dostepnaDla?(el) → true | tekst powodu,
     wykonaj: async (el) → { ok, komunikat }, poZakonczeniu?(wyniki), bezPotwierdzenia?, rownolegle? (1–8), podglad?(pozycje) → węzeł w oknie }] });
   z.pasek() — pasek nad tabelą; z.kolumna — definicja kolumny dla komponentu tabela; z.komorka(el) — pole wiersza; z.wybrane() — zaznaczone pozycje. */
export function zaznaczanie(klucz, o) {
  const s = zhStanListy(klucz);
  s.akcje = (o.akcje || []).concat(zhAkcjeWspolne(s));
  s.etykietaListy = o.etykieta || "pozycje";
  s.kolumnyCsv = o.kolumnyCsv || null;
  s.nazwaPliku = o.nazwaPliku || String(klucz).replace(/[^A-Za-z0-9ąćęłńóśźżĄĆĘŁŃÓŚŹŻ_-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  zhUstawElementy(s, o.elementy || []);
  return {
    pasek: () => zhPasek(s),
    kolumna: { id: "wybor", naglowek: zhPoleNaglowka(s), etykieta: "Wybór", priorytet: 1, klasa: "zaznaczanie-hurtowe-kol", opisRef: "kolumny.wspolne.wybor" },
    komorka: (el) => zhPoleWiersza(s, el),
    pole: (el) => zhPoleWiersza(s, el),
    naglowek: () => zhPoleNaglowka(s),
    wybrane: () => zhZaznaczoneElementy(s),
    wyczysc: () => zhWyczysc(s),
    liczba: () => s.wybrane.size,
  };
}

/* Wspólne akcje hurtowe dla działań z zamkniętej listy napraw: jedna definicja na rodzaj, opis ryzyka z pierwszej pozycji. */
export function akcjaNaprawy(o) {
  return { ...o, wykonaj: (el) => wykonajNaprawe(el.dane && el.dane.serwer ? el.dane.serwer : o.serwer, o.akcja, typeof o.cel === "function" ? o.cel(el) : el.dane.cel) };
}
