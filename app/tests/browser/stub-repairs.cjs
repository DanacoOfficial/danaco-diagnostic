// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock napraw etapu 2 dla stub-api.cjs: przygotowanie i wykonanie akcji `veeam-*`, `zombie-reap`, `io-throttle*`, `disk-cleanup-*`, `trash-empty`, `config-deploy-*`
// Mock nowych akcji napraw dla stub-api.cjs: przygotowanie i wykonanie akcji `veeam-*`, `zombie-reap`, `io-throttle*`, `disk-cleanup-*`, `trash-empty`, `config-deploy-*`
// oraz odczyty wyboru celu `io-throttle-select`, `memory-consumer-select`, `config-deploy-areas`. Odpowiedzi mają kształt odpowiedzi usługi (opis, ryzyko, cofnięcie,
// szczegóły, `skutek`, `przebieg` w szczegółach wyniku). Wariant `scenariusz.naprawy_skutek = "brak"` zwraca wynik bez skutku.
const AKCJE = {
  "veeam-job-start": { opis: "Uruchomić kopię zapasową zadania", ryzyko: "srednie", odwracalne: "nie" },
  "veeam-difference-storage-create": { opis: "Założyć katalog pamięci różnicowej kopii", ryzyko: "niskie", odwracalne: "tak" },
  "veeam-difference-storage-remove": { opis: "Usunąć pusty katalog pamięci różnicowej", ryzyko: "niskie", odwracalne: "tak" },
  "zombie-reap": { opis: "Poprosić program nadrzędny o odebranie zakończonego procesu", ryzyko: "niskie", odwracalne: "nie" },
  "io-throttle": { opis: "Ograniczyć zapis procesu", ryzyko: "niskie", odwracalne: "tak" },
  "io-throttle-restore": { opis: "Cofnąć ograniczenie zapisu", ryzyko: "niskie", odwracalne: "tak" },
  "disk-cleanup-run": { opis: "Uruchomić sprzątanie pamięci podręcznych", ryzyko: "srednie", odwracalne: "częściowo" },
  "disk-cleanup-restore": { opis: "Przywrócić z kosza pliki usunięte sprzątaniem", ryzyko: "niskie", odwracalne: "tak" },
  "trash-empty": { opis: "Opróżnić kosz", ryzyko: "wysokie", odwracalne: "nie" },
  "config-deploy-area": { opis: "Wdrożyć obszar konfiguracji", ryzyko: "wysokie", odwracalne: "tak", haslo: true },
  "config-deploy-restore": { opis: "Cofnąć wdrożenie obszaru konfiguracji", ryzyko: "wysokie", odwracalne: "tak", haslo: true },
};
const ETYKIETY_RYZYKA = { niskie: "Niskie ryzyko", srednie: "Średnie ryzyko", wysokie: "Wysokie ryzyko" };
const tokeny = {};
let numer = 0;

const ODCZYTY = {
  "io-throttle-select": () => ({
    psi_io_full10: 12.5, kandydaci: [],
    wybrany: { pid: 300, start: "300", nazwa: "rsync", uzytkownik: "backup", zapis_b_na_s: 100 << 20, jednostka: "danaco-sync.service", mechanizm: "cgroup", urzadzenie: "/dev/md5",
      propozycja: { akcja: "io-throttle", cel: { pid: 300, start: "300", limit_mib: 50, urzadzenie: "/dev/md5" } } },
    podsumowanie: "rsync (PID 300) zapisuje 100 MiB/s; mechanizm: cgroup.",
  }),
  "memory-consumer-select": () => ({
    zmierzono: "2026-10-21T18:00:00Z", kandydaci: [], pamiec: { razem_b: 16 << 30, dostepne_b: 1 << 30 },
    wybrany: { pid: 301, start: "301", nazwa: "analysis", pamiec_b: 3 << 30, rosnie: true, propozycja: { akcja: "restart-uslugi", cel: { jednostka: "danaco-analysis.service" }, opis: "Uruchom ponownie usługę danaco-analysis.service", ryzyko: "srednie" } },
    podsumowanie: "analysis (PID 301) rośnie: 3,0 GiB pamięci.",
  }),
  "config-deploy-areas": () => ({ kod: 1, obszary: [{ obszar: "services/code-cli", plikow: 1, przyklady: ["/danaco-server/danaco-services/code-cli/README.md"] }, { obszar: "layout/server", plikow: 2, przyklady: ["/etc/danaco/secrets/README.md"] }], poza_wykazem: 0 }),
};

function opis(cialo, token) {
  const a = AKCJE[cialo.akcja];
  const cel = cialo.cel || {};
  const polecenie = cialo.akcja === "veeam-job-start" ? `veeamconfig job start --name ${cel.zadanie}` : cialo.akcja === "config-deploy-area" ? `danaco-config-deploy --deploy --area ${cel.obszar}` : cialo.akcja;
  return {
    ok: true, token, opis: `${a.opis} na serwerze ${cialo.serwer}?`, skutek: "Skutek próbny nowych akcji napraw.",
    ostrzezenia: ["Naprawa wykona dokładnie polecenie z listy faktów i zapisze kopię potrzebną do cofnięcia.", "Skutek zostanie sprawdzony po wykonaniu."],
    ryzyko: a.ryzyko, ryzyko_opis: `${ETYKIETY_RYZYKA[a.ryzyko]} — ocena z serwera próbnego.`, odwracalne: a.odwracalne, cofniecie: "Opis cofnięcia z serwera próbnego.",
    szczegoly: [{ etykieta: "Polecenie", wartosc: polecenie }, { etykieta: "Serwer", wartosc: cialo.serwer }], wymaga_hasla: Boolean(a.haslo), wygasa_s: 120,
  };
}

function obsluz(zadanie, wynik, adres, cialo, tresc, { odpowiedz, scenariusz, licznik }) {
  if (adres === "/api/zarzadzanie/odczyt" && cialo && ODCZYTY[cialo.odczyt]) {
    licznik.naprawyOdczyty = (licznik.naprawyOdczyty || []).concat([`${cialo.odczyt}@${cialo.serwer}`]);
    odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, ODCZYTY[cialo.odczyt](cialo)));
    return true;
  }
  if (adres === "/api/akcje/przygotuj" && cialo && AKCJE[cialo.akcja]) {
    const token = "rep-" + (++numer);
    tokeny[token] = cialo;
    licznik.naprawyPrzygotowania = (licznik.naprawyPrzygotowania || []).concat([cialo]);
    licznik.przygotuj += 1;
    licznik.ostatniePrzygotowanie = cialo;
    odpowiedz(zadanie, wynik, 200, opis(cialo, token));
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && tokeny[cialo.token]) {
    const przygotowane = tokeny[cialo.token];
    licznik.naprawyWykonania = (licznik.naprawyWykonania || []).concat([{ akcja: przygotowane.akcja, haslo: Boolean(cialo.haslo) }]);
    licznik.wykonaj += 1;
    licznik.ostatnieWykonanie = { haslo: Boolean(cialo.haslo), autoryzacja: zadanie.headers.authorization || null };
    const brak = scenariusz.naprawy_skutek === "brak";
    odpowiedz(zadanie, wynik, 200, {
      ok: true, komunikat: brak ? "Naprawa wykonana, ale nie przyniosła skutku." : "Naprawa wykonana.", skutek: brak ? "brak" : "ok",
      szczegoly: { przebieg: "rar-20261021120000-abc123", serwer: przygotowane.serwer },
      wiersze: ["OK: kontrola próbna — oczekiwano „ok”, jest „ok”"],
    });
    return true;
  }
  return false;
}

module.exports = { obsluz, AKCJE };
