// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Woluminy kontenerów i wyniki maszyn wirtualnych w serwerze próbnym API: odczyt „kontenery-montowania” (montowania wyliczone z kontenerów
// stanu) oraz pobranie wyników maszyny (POST /api/maszyny/wyniki wydaje jednorazowy token, GET /api/maszyny/wyniki/plik?t=… oddaje archiwum).
// Warianty: scenariusz.maszyny_wyniki = "blad" (odmowa brokera), "wolne" (odpowiedź po 700 ms); scenariusz.montowania = "blad" (odczyt kończy się błędem).
const ARCHIWUM = Buffer.concat([Buffer.from([0x1f, 0x8b, 0x08, 0x00, 0, 0, 0, 0, 0x00, 0x03]), Buffer.from("wyniki próbne")]);
const tokeny = new Map();
let numer = 0;

function montowania(kontener) {
  const nazwa = kontener.nazwa;
  if (nazwa === "nexus-migracja-1") return [];
  if (nazwa === "nexus-worker-1") return [{ rodzaj: "pamiec", nazwa: null, zrodlo: null, cel: "/tmp", zapis: true, plik: false }];
  const lista = [{ rodzaj: "wolumin", nazwa: nazwa.replace(/-\d+$/, "") + "-dane", zrodlo: "/var/lib/docker/volumes/" + nazwa.replace(/-\d+$/, "") + "-dane/_data", cel: "/data", zapis: true, plik: false }];
  if (nazwa === "nexus-api-1") lista.push({ rodzaj: "katalog", nazwa: null, zrodlo: "/srv/dane/api/ustawienia.conf", cel: "/etc/api/ustawienia.conf", zapis: false, plik: true });
  if (nazwa === "nexus-minio-1") {
    lista.push({ rodzaj: "katalog", nazwa: null, zrodlo: "/srv/dane/minio", cel: "/export", zapis: false, plik: false });
    lista.push({ rodzaj: "wolumin", nazwa: "a".repeat(64), zrodlo: "/var/lib/docker/volumes/" + "a".repeat(64) + "/_data", cel: "/cache", zapis: true, plik: false });
  }
  return lista;
}

function odczytMontowan(stan, serwer, scenariusz) {
  if (scenariusz.montowania === "blad") return [502, { ok: false, kod: "blad-wykonania", komunikat: "Docker nie odpowiada albo brak dostępu do jego gniazda." }];
  const lista = ((((stan.serwery || {})[serwer] || {}).kontenery || {}).lista || []).map((c) => ({ nazwa: c.nazwa, montowania: montowania(c) }));
  return [200, { ok: true, kontenery: lista, pobrano: new Date().toISOString().replace(/\.\d+Z$/, "Z") }];
}

function przygotujWyniki(l, cialo, scenariusz) {
  l.wyniki.push(cialo);
  if (scenariusz.maszyny_wyniki === "blad") {
    return [409, { ok: false, kod: "blad-wykonania", komunikat: "nie znaleziono żadnej ze wskazanych ścieżek w /home/danaco/praca" }];
  }
  const token = "wyniki-token-" + (++numer);
  tokeny.set(token, cialo);
  return [200, {
    ok: true, token, nazwa: cialo.strefa + "-gniazdo-" + cialo.gniazdo + "-wyniki.tar.gz", rozmiar: ARCHIWUM.length, wazny_s: 120,
    plikow: 3, bajtow: 1500, pominiete: [],
  }];
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  licznik.maszyny = licznik.maszyny || { wyniki: [], pobrane: [] };
  const l = licznik.maszyny;
  if (adres === "/api/maszyny/wyniki/plik" && zadanie.method === "GET") {
    const token = new URLSearchParams(zadanie.url.split("?")[1] || "").get("t");
    if (!tokeny.has(token)) return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "token-niewazny", komunikat: "Link do pobrania wygasł. Pobierz wyniki jeszcze raz." }) || true;
    const zadanieWyniku = tokeny.get(token);
    tokeny.delete(token);
    l.pobrane.push(zadanieWyniku);
    wynik.writeHead(200, {
      "Content-Type": "application/gzip", "Content-Length": ARCHIWUM.length, "Content-Disposition": "attachment; filename=\"" + zadanieWyniku.strefa + "-gniazdo-" + zadanieWyniku.gniazdo + "-wyniki.tar.gz\"",
      "Access-Control-Allow-Origin": zadanie.headers.origin || "*",
    });
    wynik.end(ARCHIWUM);
    return true;
  }
  if (!cialo) return false;
  let odp = null;
  if (adres === "/api/zarzadzanie/odczyt" && cialo.odczyt === "kontenery-montowania") {
    l.odczytyMontowan = (l.odczytyMontowan || 0) + 1;
    odp = odczytMontowan(pomocnicy.stan(), cialo.serwer, scenariusz);
  } else if (adres === "/api/maszyny/wyniki") {
    odp = przygotujWyniki(l, cialo, scenariusz);
    if (scenariusz.maszyny_wyniki === "wolne") {
      setTimeout(() => odpowiedz(zadanie, wynik, odp[0], odp[1]), 700);
      return true;
    }
  }
  if (!odp) return false;
  odpowiedz(zadanie, wynik, odp[0], odp[1]);
  return true;
}

module.exports = { obsluz };
