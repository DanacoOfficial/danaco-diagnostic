import { app } from "./stale.js";
import { zadanieJson } from "./komunikacja.js";
import { odswiezWidok } from "./rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../komponenty/okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../komponenty/logowanie/logowanie.js";
import { uniewaznijDaneConfig } from "./config-dane.js";

/* ---------- Repozytorium konfiguracji: odczyty i zmiany przez trasy /api/konfiguracja/* ---------- */
const LIMIT_ODCZYTU_REPOZYTORIUM_MS = 60000;

// Zapis z testami albo wdrożeniem trwa dłużej niż zwykła akcja: limit usługi to kilkadziesiąt minut.
const LIMIT_DLUGIEJ_OPERACJI_MS = 3300000;

const kesz = new Map();

export function polaczonyZRepozytorium() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function klucz(serwer, operacja, cialo) {
  return serwer + "|" + operacja + "|" + JSON.stringify(cialo || {});
}

function pustyWpisKonfiguracji() {
  return { dane: null, blad: null, kod: null, trwa: false, pobrano: 0 };
}

// Wdrożenie i testy zgłaszają niepowodzenie narzędzia polem `ok: false` razem z wyjściem, więc to nie jest błąd żądania i wynik trzeba pokazać.
function wynikNarzedzia(dane) {
  return !!dane && dane.ok === false && (typeof dane.wyjscie === "string" || Array.isArray(dane.uruchomienia));
}

async function zapytanie(serwer, operacja, cialo, limit) {
  const r = await zadanieJson(app.adres, "/api/konfiguracja/" + operacja, { metoda: "POST", cialo: Object.assign({ serwer }, cialo || {}), limit });
  if (r.siec && r.dane && (r.dane.ok === true || wynikNarzedzia(r.dane))) return { ok: true, dane: r.dane };
  // Odpowiedź Caddy (nie usługi): bez wpisu w konfiguracji Caddy przyjmuje ona żądania tylko do 64 KB, więc większy plik nie dociera do usługi.
  if (r.siec && r.status === 413) return { ok: false, kod: "za-duzy-dla-caddy", blad: "Serwer HTTPS (Caddy) odrzucił ten plik jako za duży: bez osobnego wpisu w konfiguracji Caddy przyjmuje żądania do 64 KB. Limit dla zapisu plików konfiguracji ustawia się w konfiguracji Caddy serwera." };
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { ok: false, blad: b.komunikat + (b.pomoc ? " " + b.pomoc : ""), kod: b.kod || null };
}

async function pobierzOdczyt(w, serwer, operacja, cialo) {
  w.trwa = true;
  const r = await zapytanie(serwer, operacja, cialo, LIMIT_ODCZYTU_REPOZYTORIUM_MS);
  w.trwa = false;
  w.pobrano = Date.now();
  w.dane = r.ok ? r.dane : null;
  w.blad = r.ok ? null : r.blad;
  w.kod = r.ok ? null : r.kod;
  odswiezWidok();
}

export function odczytKonfiguracji(serwer, operacja, cialo, opcje) {
  const k = klucz(serwer, operacja, cialo);
  if (!kesz.has(k)) kesz.set(k, pustyWpisKonfiguracji());
  const w = kesz.get(k);
  const maxWiek = opcje && opcje.maxWiekMs;
  const przestarzaly = maxWiek && w.pobrano && Date.now() - w.pobrano > maxWiek;
  if (!w.trwa && polaczonyZRepozytorium() && (!w.pobrano || przestarzaly)) pobierzOdczyt(w, serwer, operacja, cialo);
  return w;
}

export function ponowOdczyt(serwer, operacja, cialo) {
  const w = kesz.get(klucz(serwer, operacja, cialo));
  if (w && !w.trwa) pobierzOdczyt(w, serwer, operacja, cialo);
}

export function uniewaznijKonfiguracje(serwer) {
  for (const k of [...kesz.keys()]) if (k.startsWith(serwer + "|")) kesz.delete(k);
  // Katalog opcji Code CLI (zakładka Danaco Config) jest składany z plików `opcje/*.json` tego repozytorium, więc zmiana w repozytorium unieważnia też jego pamięć.
  uniewaznijDaneConfig();
  odswiezWidok();
}

export async function zmienKonfiguracje(serwer, operacja, cialo, dluga) {
  const r = await zapytanie(serwer, operacja, cialo, dluga ? LIMIT_DLUGIEJ_OPERACJI_MS : LIMIT_ODCZYTU_REPOZYTORIUM_MS);
  if (r.ok && (operacja === "zapisz" || operacja === "cofnij" || operacja === "usun") && ["zapisano", "cofnieto", "usunieto"].includes(r.dane.status)) uniewaznijKonfiguracje(serwer);
  return r;
}
