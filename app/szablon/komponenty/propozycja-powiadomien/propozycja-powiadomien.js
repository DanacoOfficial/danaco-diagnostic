import { app } from "../../wspolne/stale.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { id } from "../../wspolne/drzewo-dom.js";
import { powiadom } from "../powiadomienia/powiadomienia.js";
import { pobierzTelefon, powiadomieniaWPrzegladarce, uruchomionoJakoAplikacje, wlaczPowiadomienia } from "../telefon/telefon.js";

/* ---------- Propozycja powiadomień po instalacji aplikacji ---------- */
const KLUCZ_PROPOZYCJI = "danaco-diagnostic-propozycja-powiadomien";

const ODSTEP_PROPOZYCJI_MS = 60000;

export const PROPOZYCJA = { sprawdzona: false, proba: 0 };

function propozycjaOdrzucona() {
  try {
    return localStorage.getItem(KLUCZ_PROPOZYCJI) === "nie";
  } catch (_) {
    // Bez pamięci przeglądarki nie da się zapamiętać odmowy, więc lepiej nie proponować wcale niż przy każdym uruchomieniu.
    return true;
  }
}

export function ustawOdrzuceniePropozycji(odrzucona) {
  try {
    if (odrzucona) localStorage.setItem(KLUCZ_PROPOZYCJI, "nie"); else localStorage.removeItem(KLUCZ_PROPOZYCJI);
  } catch (_) {
    // Brak pamięci przeglądarki: propozycja i tak się nie pokaże (patrz propozycjaOdrzucona).
  }
}

/* Tylko w zainstalowanej aplikacji, raz na uruchomienie, gdy ten sprzęt nie ma jeszcze powiadomień i nie zablokowano ich w przeglądarce. */
export async function zaproponujPowiadomienia() {
  if (PROPOZYCJA.sprawdzona || !app.sesja || !app.adres || app.tryb !== "na-zywo" || Date.now() - PROPOZYCJA.proba < ODSTEP_PROPOZYCJI_MS) return;
  if (!uruchomionoJakoAplikacje() || !powiadomieniaWPrzegladarce() || Notification.permission === "denied" || propozycjaOdrzucona()) { PROPOZYCJA.sprawdzona = true; return; }
  PROPOZYCJA.proba = Date.now();
  await pobierzTelefon(true);
  const t = app.telefon;
  if (!t.dane) return;
  PROPOZYCJA.sprawdzona = true;
  const wTymUrzadzeniu = tablica(t.dane.urzadzenia).some((u) => u.id === t.biezacy);
  if (!t.dane.dostepne || !t.dane.klucz_publiczny || wTymUrzadzeniu || (app.trasa && app.trasa.widok === "profil")) return;
  id("propozycja-powiadomien").hidden = false;
}

async function przyjmijPropozycjePowiadomien() {
  id("propozycja-powiadomien").hidden = true;
  await wlaczPowiadomienia();
  const wynik = app.profil.komunikaty.powiadomienia;
  if (wynik) powiadom(wynik.tekst, wynik.ok ? "ok" : "blad");
}

function odrzucPropozycjePowiadomien() {
  id("propozycja-powiadomien").hidden = true;
  ustawOdrzuceniePropozycji(true);
}

export function przygotujPropozycjePowiadomien() {
  id("propozycja-powiadomien-wlacz").addEventListener("click", przyjmijPropozycjePowiadomien);
  id("propozycja-powiadomien-pomin").addEventListener("click", odrzucPropozycjePowiadomien);
}
