// Odczyty na żądanie dla serwera próbnego API: starsze sesje kopii, dziennik sesji kopii i historia instalacji apt.
// Odpowiedzi pochodzą z pliku kopie-aktualizacje.json obok stanu, zapisanego przez test z prawdziwego kodu usługi (bez pliku moduł niczego nie obsługuje).
// Warianty: scenariusz.kopie_odczyt i scenariusz.historia_apt = "blad" (błąd serwera) albo "pusta" (historia bez wpisów).
const fs = require("fs");
const path = require("path");

const ODCZYTY = ["kopie-sesje", "kopie-sesja-dziennik", "aktualizacje-historia"];
let dane = null;
let wczytano = false;

function wczytaj(katalog) {
  if (!wczytano) {
    wczytano = true;
    const plik = path.join(katalog, "kopie-aktualizacje.json");
    dane = fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : null;
  }
  return dane;
}

const blad = (cialo) => [502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem " + cialo.serwer + "." }];

function odczyt(d, cialo, scenariusz) {
  const p = cialo.parametry || {};
  if (cialo.odczyt === "kopie-sesje") {
    if (scenariusz.kopie_odczyt === "blad") return blad(cialo);
    const przesuniecie = p.przesuniecie || 0;
    const ilosc = p.ilosc || 25;
    return [200, { ok: true, sesje: d.sesje.slice(przesuniecie, przesuniecie + ilosc), razem: d.sesje.length, przesuniecie, ilosc, pobrano: new Date().toISOString() }];
  }
  if (cialo.odczyt === "kopie-sesja-dziennik") {
    if (scenariusz.kopie_odczyt === "blad") return blad(cialo);
    const id = String(p.id || "").replace(/[{}]/g, "").toLowerCase();
    const wpis = d.dzienniki[id];
    if (!wpis) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Tej sesji nie ma już na liście agenta kopii. Odśwież stronę." }];
    return [200, Object.assign({ ok: true }, wpis[p.tylko_problemy ? "problemy" : "wszystko"])];
  }
  if (scenariusz.historia_apt === "blad") return blad(cialo);
  const filtr = String(p.pakiet || "").toLowerCase();
  const wpisy = scenariusz.historia_apt === "pusta" ? [] : d.historia.filter((w) => !filtr || w.dzialania.some((x) => x.pakiety.some((k) => k.nazwa.toLowerCase().includes(filtr))));
  const przesuniecie = p.przesuniecie || 0;
  const ilosc = p.ilosc || 25;
  return [200, { ok: true, wpisy: wpisy.slice(przesuniecie, przesuniecie + ilosc), razem: wpisy.length, przesuniecie, ilosc, pobrano: new Date().toISOString() }];
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (adres !== "/api/zarzadzanie/odczyt" || !cialo || !ODCZYTY.includes(cialo.odczyt)) return false;
  const d = wczytaj(pomocnicy.katalog);
  if (!d) return false;
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.odczytyUtrzymania = licznik.odczytyUtrzymania || [];
  licznik.odczytyUtrzymania.push(cialo);
  const [status, odp] = odczyt(d, cialo, scenariusz);
  odpowiedz(zadanie, wynik, status, odp);
  return true;
}

module.exports = { obsluz };
