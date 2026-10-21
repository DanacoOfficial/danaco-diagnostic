/* ---------- Model kolejki przygotowanych napraw (czyste funkcje, bez DOM i bez importów): spłaszczanie sekcji `repair_queue` serwerów, filtry, sortowanie,
   opisy poleceń, kontroli i cofnięcia. Widok (repair-queue.js) tylko je rysuje; testy modelu: testy/modele_js/repair-queue-model.test.mjs. ---------- */
export const STANY_KOLEJKI = ["ready", "approved", "running", "verified", "failed", "reverted", "withdrawn"];

export const ETYKIETY_STANOW_KOLEJKI = {
  ready: "Gotowa", approved: "Zatwierdzona", running: "W toku", verified: "Zweryfikowana", failed: "Nieudana", reverted: "Cofnięta", withdrawn: "Wycofana",
};

export const POZIOMY_STANOW_KOLEJKI = { ready: "info", approved: "uwaga", running: "uwaga", verified: "ok", failed: "krytyczne", reverted: "neutralna", withdrawn: "neutralna" };

export const OPISY_STANOW_KOLEJKI = {
  ready: "Naprawa jest przygotowana i czeka na Twoje zatwierdzenie. Nic nie zostało zmienione na serwerze.",
  approved: "Naprawa jest zatwierdzona; usługa ponownie sprawdza cel i ją wykonuje.",
  running: "Naprawa została wykonana; usługa sprawdza, czy przyniosła skutek.",
  verified: "Naprawa została wykonana i skutek potwierdziły wszystkie kontrole.",
  failed: "Naprawa nie przyniosła skutku albo się nie udała. Sprawdź powód w szczegółach.",
  reverted: "Naprawa została cofnięta.",
  withdrawn: "Naprawa została wycofana: problem zniknął, minął czas przygotowania, cel się zmienił albo ją odrzucono.",
};

export const ETYKIETY_RODZAJOW_KOLEJKI = {
  usluga: "Usługa", zadanie: "Zadanie", kontener: "Kontener", proces: "Procesy", aktualizacje: "Aktualizacje", serwer: "Serwer", maszyna: "Maszyna", siec: "Sieć",
};

export const KOLEJNOSC_RYZYKA = { niskie: 0, srednie: 1, wysokie: 2 };

export const SORTOWANIA_KOLEJKI = [["wszystkie", "Najnowsze"], ["ryzyko", "Ryzyko"], ["serwer", "Serwer"], ["nazwa", "Naprawa"]];

export const NAZWY_PRZYGOTOWAWCOW = {
  service_start: "Uruchomienie usługi, która padła", service_crashloop_stop: "Zatrzymanie usługi, która ciągle pada", task_retry: "Ponowne uruchomienie zadania z błędem",
  ekancelaria_component_restart: "Restart składnika e-Kancelarii", site_backend_restart: "Restart usługi strony", tunnel_restart: "Naprawa tunelu SSH",
  container_start: "Uruchomienie zatrzymanego kontenera", container_unhealthy_restart: "Restart kontenera o złym zdrowiu", container_loop_stop: "Zatrzymanie kontenera w pętli restartów",
  orphans_end: "Zakończenie pozostałości po sesjach", security_updates_install: "Poprawki bezpieczeństwa", reboot_after_update: "Restart serwera po aktualizacji",
  machine_stop: "Zatrzymanie zawieszonej maszyny", timer_enable: "Włączenie wyłączonego zadania", backup_job_start: "Uruchomienie spóźnionej kopii",
  veeam_agent_restart: "Restart agenta Veeam", disk_cleanup: "Sprzątanie pełnego dysku", cache_cleanup: "Zwolnienie pamięci podręcznej", zombie_reap: "Sprzątanie procesów zombie",
  io_throttle: "Ograniczenie obciążenia dysku", memory_consumer_action: "Obsługa procesu zjadającego pamięć", config_deploy: "Wdrożenie konfiguracji", config_render: "Złożenie konfiguracji",
  caddy_reload: "Przeładowanie Caddy", process_end: "Zakończenie zbędnego procesu", access_restore: "Przywrócenie dostępu",
};

export function sekcjaWlaczona(sekcja) {
  return !!sekcja && typeof sekcja === "object" && sekcja.enabled === true;
}

function listaLub(v) { return Array.isArray(v) ? v : []; }

/* Wszystkie pozycje sekcji z grupą (`ready`, `running`, `recent`); pozycja bez identyfikatora albo planu jest pomijana. */
export function pozycjeSekcji(sekcja) {
  if (!sekcjaWlaczona(sekcja)) return [];
  const wynik = [];
  for (const grupa of ["ready", "running", "recent"]) {
    for (const p of listaLub(sekcja[grupa])) if (p && typeof p === "object" && typeof p.id === "string" && p.id) wynik.push({ ...p, plan: p.plan && typeof p.plan === "object" ? p.plan : {}, grupa });
  }
  return wynik;
}

/* Pozycje wszystkich serwerów: `serwery` to lista `{ nazwa, sekcja }`; pole `server` pozycji bywa puste w starych danych, więc uzupełnia je nazwa serwera. */
export function pozycjeSerwerow(serwery) {
  const wynik = [];
  for (const s of serwery) for (const p of pozycjeSekcji(s.sekcja)) wynik.push({ ...p, server: typeof p.server === "string" && p.server ? p.server : s.nazwa });
  return wynik;
}

export function ryzykoPozycji(p) {
  const r = p && p.plan && p.plan.risk;
  return KOLEJNOSC_RYZYKA[r] === undefined ? "srednie" : r;
}

export function etykietaRodzaju(rodzaj) {
  if (ETYKIETY_RODZAJOW_KOLEJKI[rodzaj]) return ETYKIETY_RODZAJOW_KOLEJKI[rodzaj];
  return typeof rodzaj === "string" && rodzaj ? rodzaj.charAt(0).toUpperCase() + rodzaj.slice(1) : "Inne";
}

/* Opcje listy filtra z licznikami: `pobierz(p)` daje wartość pozycji, `etykieta(wartosc)` jej nazwę. */
export function opcjeFiltra(lista, pobierz, etykieta, kolejnosc) {
  const liczniki = new Map();
  for (const p of lista) { const w = pobierz(p); if (w) liczniki.set(w, (liczniki.get(w) || 0) + 1); }
  const wartosci = Array.from(liczniki.keys()).sort(kolejnosc || ((a, b) => String(etykieta(a)).localeCompare(String(etykieta(b)), "pl")));
  return [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: lista.length }, ...wartosci.map((w) => ({ wartosc: w, tekst: etykieta(w), liczba: liczniki.get(w) }))];
}

export function filtrujPozycje(lista, f) {
  const tekst = String(f.tekst || "").trim().toLowerCase();
  const pasuje = (pole, wartosc) => !f[pole] || f[pole] === "wszystkie" || f[pole] === wartosc;
  return lista.filter((p) => pasuje("stan", p.state) && pasuje("serwer", p.server) && pasuje("ryzyko", ryzykoPozycji(p)) && pasuje("rodzaj", p.kind)
    && (!tekst || [p.name, p.problem, p.server, p.plan.command].some((x) => typeof x === "string" && x.toLowerCase().includes(tekst))));
}

const czasPrzygotowania = (p) => String(p.prepared_at || "");

export function sortujPozycje(lista, klucz) {
  const kopia = lista.slice();
  const nowsze = (a, b) => czasPrzygotowania(b).localeCompare(czasPrzygotowania(a)) || String(a.id).localeCompare(String(b.id));
  if (klucz === "ryzyko") return kopia.sort((a, b) => KOLEJNOSC_RYZYKA[ryzykoPozycji(b)] - KOLEJNOSC_RYZYKA[ryzykoPozycji(a)] || nowsze(a, b));
  if (klucz === "serwer") return kopia.sort((a, b) => String(a.server).localeCompare(String(b.server), "pl") || nowsze(a, b));
  if (klucz === "nazwa") return kopia.sort((a, b) => String(a.name).localeCompare(String(b.name), "pl") || nowsze(a, b));
  return kopia.sort(nowsze);
}

/* Lustro `repair_queue.mozna_cofnac` po stronie strony: powód, dla którego „Cofnij” jest niedostępne, albo null. Ostateczną kontrolę robi usługa. */
export function powodBrakuCofniecia(p) {
  if (p.state !== "verified" && p.state !== "failed") return "Cofnąć można tylko naprawę zweryfikowaną albo nieudaną.";
  const u = p.plan && p.plan.undo;
  if (!u || typeof u !== "object" || typeof u.action !== "string") return (p.plan && p.plan.undo_reason) || "Ta naprawa nie ma cofnięcia.";
  if (p.undo_run && p.undo_run.ok !== false) return "Cofnięcie tej naprawy już wykonano albo trwa.";
  return null;
}

export function opisCofniecia(p) {
  const u = p.plan && p.plan.undo;
  return u && typeof u === "object" && u.description ? String(u.description) : ((p.plan && p.plan.undo_reason) || "Tej naprawy nie da się cofnąć.");
}

/* Kontrole skutku zapisane w planie: „nazwa: oczekiwane (po X s, do Y s)”. */
export function opisKontroliPlanu(p) {
  return listaLub(p.plan && p.plan.verify).filter((k) => k && typeof k === "object").map((k) => String(k.name) + ": " + String(k.expected)
    + (Number(k.deadline_s) > 0 ? " (po " + Math.round(Number(k.settle_s) || 0) + " s, do " + Math.round(Number(k.deadline_s)) + " s)" : ""));
}

/* Wynik kontroli z ostatniego przebiegu: `{ nazwa, oczekiwane, zaobserwowane, ok }`. */
export function wynikiKontroli(p) {
  return listaLub(p.run && p.run.checks).filter((k) => k && typeof k === "object").map((k) => ({
    nazwa: String(k.nazwa || k.name || "kontrola"), oczekiwane: k.oczekiwane === undefined ? (k.expected === undefined ? "" : String(k.expected)) : String(k.oczekiwane),
    zaobserwowane: k.zaobserwowane === undefined ? (k.observed === undefined ? "" : String(k.observed)) : String(k.zaobserwowane), ok: k.ok === true,
  }));
}

/* Krótki opis weryfikacji do kolumny: wynik kontroli albo termin, albo „—” dla pozycji, której jeszcze nie wykonano. */
export function podsumowanieWeryfikacji(p) {
  const wyniki = wynikiKontroli(p);
  if (p.state === "running") return { tekst: "Trwa kontrola skutku", poziom: "uwaga", termin: p.run && p.run.verify_until ? p.run.verify_until : null };
  if (p.state === "verified") return { tekst: wyniki.length ? "Potwierdzona (" + wyniki.filter((k) => k.ok).length + " z " + wyniki.length + ")" : "Potwierdzona", poziom: "ok", termin: null };
  if (p.state === "failed") {
    const powod = p.run && (p.run.failure || p.run.message);
    return { tekst: powod ? String(powod) : "Bez potwierdzenia skutku", poziom: "krytyczne", termin: null };
  }
  if (p.state === "reverted") return { tekst: "Cofnięta", poziom: "neutralna", termin: null };
  return { tekst: null, poziom: "neutralna", termin: null };
}

export function wiekPozycjiS(p, terazMs) {
  const t = Date.parse(p.prepared_at || "");
  return Number.isFinite(t) ? Math.max(0, Math.round((terazMs - t) / 1000)) : null;
}

/* Pozycje kolejki dla zatwierdzenia zbiorczego: wysokie ryzyko zatwierdza się osobno, w oknie z pełnym opisem. */
export function powodBlokadyZatwierdzeniaZbiorczego(p) {
  if (p.state !== "ready") return "Naprawa ma już stan „" + (ETYKIETY_STANOW_KOLEJKI[p.state] || p.state) + "”.";
  if (ryzykoPozycji(p) === "wysokie") return "Wysokie ryzyko: zatwierdź osobno, w oknie z pełnym opisem.";
  return true;
}

export function najwyzszeRyzyko(pozycje) {
  return pozycje.reduce((r, p) => (KOLEJNOSC_RYZYKA[ryzykoPozycji(p)] > KOLEJNOSC_RYZYKA[r] ? ryzykoPozycji(p) : r), "niskie");
}

export const ETYKIETY_POWODOW_WYCOFANIA = {
  odrzucona: "Odrzucona", wygasla: "Minął czas", "problem-znikl": "Problem zniknął", "przygotowawca-wylaczony": "Przygotowywanie wyłączone",
  "cel-zmienil-sie": "Cel się zmienił", "cel-niedozwolony": "Nie wolno wykonać",
};

export function powodWycofania(p) {
  const kod = p.withdrawn_reason;
  return kod ? (ETYKIETY_POWODOW_WYCOFANIA[kod] || String(kod)) : null;
}

/* „Wymaga decyzji”: problemy, dla których nie ma bezpiecznej naprawy do zatwierdzenia (brak uprawnienia, brak procesu, który wolno zakończyć, odmowa przy zatwierdzaniu).
   Sekcja kolejki serwera niesie je w `decisions`; wiersz ma problem, powód (zawsze niepusty) i obszar, do którego prowadzi link („Centrum napraw”, gdy obszaru brak). */
export function decyzjeSekcji(sekcja) {
  if (!sekcjaWlaczona(sekcja)) return [];
  return listaLub(sekcja.decisions).filter((d) => d && typeof d === "object" && typeof d.reason === "string" && d.reason.trim()).map((d) => ({
    id: typeof d.id === "string" ? d.id : null,
    problem: typeof d.problem === "string" && d.problem ? d.problem : (typeof d.name === "string" && d.name ? d.name : "Problem bez opisu."),
    powod: d.reason, obszar: typeof d.area === "string" && d.area ? d.area : "centrum-napraw",
  }));
}
