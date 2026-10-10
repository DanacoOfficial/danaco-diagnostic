// Sesje Claude w serwerze próbnym API: odczyty „sesje-claude”, „sesja-opis”, „sesja-przebieg” i akcje usunięcia oraz zakończenia sesji.
// Odpowiedzi pochodzą z pliku sesje-claude.json obok stanu, zapisanego przez test z prawdziwego kodu usługi (bez pliku moduł niczego nie obsługuje).
// Warianty: scenariusz.sesje_claude_blad = nazwa serwera, którego lista kończy się błędem; usunięta sesja znika z listy do następnego /_scenariusz.
const fs = require("fs");
const path = require("path");

const AKCJE = ["usun-sesje-claude", "zakoncz-sesje-claude"];
const ODCZYTY = ["sesje-claude", "sesja-opis", "sesja-przebieg"];
let dane = null;
let wczytano = false;
const tokeny = new Map();
let numer = 0;

function wczytaj(katalog) {
  if (!wczytano) {
    wczytano = true;
    const plik = path.join(katalog, "sesje-claude.json");
    dane = fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : null;
  }
  return dane;
}

function nowyLicznik() {
  return { odczyty: [], przygotowania: [], wykonania: [], usuniete: [] };
}

function odczyt(d, l, cialo, scenariusz) {
  const p = cialo.parametry || {};
  if (cialo.odczyt === "sesje-claude") {
    if (scenariusz.sesje_claude_blad === cialo.serwer) return [502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem " + cialo.serwer + "." }];
    const lista = d.listy[cialo.serwer];
    if (!lista) return [400, { ok: false, kod: "zle-zadanie", komunikat: "Nieznany odczyt." }];
    return [200, Object.assign({ ok: true }, lista, { sesje: lista.sesje.filter((s) => !l.usuniete.includes(s.klucz)) })];
  }
  if (l.usuniete.includes(p.sesja) || !(p.sesja in d.opisy)) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Tej sesji nie ma już na serwerze. Odśwież listę sesji." }];
  if (cialo.odczyt === "sesja-opis") return [200, Object.assign({ ok: true }, d.opisy[p.sesja])];
  const strony = d.przebiegi[p.sesja] || {};
  const strona = strony[(p.kierunek || "dalej") + "|" + (p.od === undefined || p.od === null ? "" : p.od)];
  if (!strona) return [409, { ok: false, kod: "nie-ma", komunikat: "Ta sesja nie ma zapisanego przebiegu rozmowy." }];
  return [200, Object.assign({ ok: true }, strona)];
}

function przygotowanie(d, cialo, scenariusz) {
  const token = "sesje-token-" + (++numer);
  if (cialo.akcja === "usun-sesje-claude") {
    const opis = d.przygotowania[cialo.cel && cialo.cel.sesja];
    if (!opis) return [409, { ok: false, kod: "cel-niedozwolony", komunikat: "Sesja działa (proces Claude PID 7100). Najpierw ją zakończ, a potem usuń." }];
    tokeny.set(token, { akcja: cialo.akcja, cel: cialo.cel, potwierdzenie: null });
    return [200, Object.assign({ ok: true, token, wygasa_s: scenariusz.wygasa_s }, opis)];
  }
  const proces = d.procesy[String(cialo.cel && cialo.cel.pid)];
  if (!proces) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Ten proces już nie istnieje albo jego numer dostał inny program. Odśwież stronę." }];
  const potwierdzenie = proces.w_uzyciu ? { wpisz: "zakończ", tekst: "Sesja jest w użyciu. Aby ją mimo to zakończyć, wpisz słowo: zakończ" } : null;
  tokeny.set(token, { akcja: cialo.akcja, cel: cialo.cel, potwierdzenie: potwierdzenie && potwierdzenie.wpisz });
  return [200, {
    ok: true, token, wygasa_s: scenariusz.wygasa_s,
    opis: "Zakończyć sesję Claude (PID " + cialo.cel.pid + ") na serwerze " + cialo.serwer + "?", skutek: proces.ostrzezenia.join(" "), ostrzezenia: proces.ostrzezenia,
    ryzyko: proces.w_uzyciu ? "wysokie" : "srednie", ryzyko_opis: proces.w_uzyciu ? "Wysokie ryzyko — przerywa pracę, która właśnie trwa w sesji." : "Średnie ryzyko — sesja czeka na użytkownika.",
    odwracalne: "czesciowo", cofniecie: "Proces się zakończy, ale rozmowa zostaje na dysku.", szczegoly: [{ etykieta: "Proces", wartosc: "ccd-cli (PID " + cialo.cel.pid + ")" }],
    potwierdzenie_dodatkowe: potwierdzenie,
  }];
}

function wykonanie(l, cialo) {
  const wpis = tokeny.get(cialo.token);
  tokeny.delete(cialo.token);
  if (wpis.potwierdzenie && cialo.potwierdzenie !== wpis.potwierdzenie) return [409, { ok: false, kod: "potwierdzenie-niezgodne", komunikat: "Wpisany tekst nie zgadza się z wymaganym — nic nie zostało zmienione." }];
  l.wykonania.push({ akcja: wpis.akcja, cel: wpis.cel, potwierdzenie: cialo.potwierdzenie || null });
  if (wpis.akcja === "usun-sesje-claude") {
    l.usuniete.push(wpis.cel.sesja);
    return [200, { ok: true, komunikat: "Sesja trafiła do kosza (12,0 KiB). Można ją przywrócić z kosza przed jego najbliższym czyszczeniem.", szczegoly: {} }];
  }
  return [200, { ok: true, komunikat: "Sesja ccd-cli (PID " + wpis.cel.pid + ") została zakończona. Rozmowa zostaje zapisana na dysku.", szczegoly: {} }];
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const d = wczytaj(pomocnicy.katalog);
  if (!d || !cialo) return false;
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.sesjeClaude = licznik.sesjeClaude || nowyLicznik();
  const l = licznik.sesjeClaude;
  let odp = null;
  if (adres === "/api/zarzadzanie/odczyt" && ODCZYTY.includes(cialo.odczyt)) {
    l.odczyty.push(cialo);
    odp = odczyt(d, l, cialo, scenariusz);
  } else if (adres === "/api/akcje/przygotuj" && AKCJE.includes(cialo.akcja)) {
    l.przygotowania.push(cialo);
    odp = przygotowanie(d, cialo, scenariusz);
  } else if (adres === "/api/akcje/wykonaj" && tokeny.has(cialo.token)) {
    odp = wykonanie(l, cialo);
  }
  if (!odp) return false;
  odpowiedz(zadanie, wynik, odp[0], odp[1]);
  return true;
}

module.exports = { obsluz };
