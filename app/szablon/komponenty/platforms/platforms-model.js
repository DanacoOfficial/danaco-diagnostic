import { routeAddress } from "../../wspolne/route-registry.js";

/* ---------- Platformy: model widoków (czysta logika bez DOM; testy w node) ----------
   Dane przychodzą z API `/api/platforms/*` (ocena stanu liczona w zapleczu); tutaj filtry, sortowanie, adresy i opisy składników. */
export const PLATFORM_STATES = {
  critical: { poziom: "krytyczne", tekst: "Nie działa", waga: 0, opis: "Co najmniej jeden składnik platformy nie działa albo wygasa jej certyfikat." },
  warning: { poziom: "uwaga", tekst: "Wymaga uwagi", waga: 1, opis: "Platforma działa, ale któryś składnik wymaga sprawdzenia." },
  unknown: { poziom: "neutralna", tekst: "Brak danych", waga: 2, opis: "Brakuje danych, żeby ocenić platformę: sprawdzenie nieaktualne albo serwer nie odpowiada." },
  ok: { poziom: "ok", tekst: "Działa", waga: 3, opis: "Wszystkie składniki platformy działają." },
};

export const COMPONENT_BADGE_LEVELS = {
  critical: "krytyczne", warning: "uwaga", unknown: "neutralna", ok: "ok", neutral: "neutralna",
};

export const RATING_COMPONENTS = [
  { id: "strony", etykieta: "Adresy", opis: "Czy strony i usługi platformy odpowiadają z zewnątrz (moduł Strony)." },
  { id: "certyfikaty", etykieta: "Certyfikaty", opis: "Ile dni zostało do wygaśnięcia certyfikatów TLS adresów platformy." },
  { id: "uslugi", etykieta: "Usługi", opis: "Usługi systemd platformy na obu serwerach." },
  { id: "kontenery", etykieta: "Kontenery", opis: "Kontenery Docker platformy." },
  { id: "bazy", etykieta: "Bazy danych", opis: "Stan usług i kontenerów baz danych platformy." },
  { id: "alarmy", etykieta: "Alarmy", opis: "Trwające alarmy dotyczące platformy." },
  { id: "serwery", etykieta: "Serwery", opis: "Czy serwery platformy odpowiadają." },
];

export const SORT_OPTIONS = [
  { id: "stan", etykieta: "Stan" }, { id: "nazwa", etykieta: "Nazwa" }, { id: "alarmy", etykieta: "Alarmy" }, { id: "certyfikat", etykieta: "Certyfikat" },
];

export const PLATFORM_TABS = [
  { id: "przeglad", etykieta: "Przegląd" }, { id: "dostepnosc", etykieta: "Dostępność" }, { id: "skladniki", etykieta: "Usługi i kontenery" },
  { id: "bazy", etykieta: "Bazy danych" }, { id: "wydania", etykieta: "Wydania" }, { id: "alarmy", etykieta: "Alarmy" },
];

export const SERVICE_KINDS = [
  { id: "mcp", etykieta: "MCP" }, { id: "api", etykieta: "API" }, { id: "mail", etykieta: "Poczta" }, { id: "worker", etykieta: "Worker" },
  { id: "app", etykieta: "Aplikacja" }, { id: "cloud", etykieta: "Chmura" }, { id: "tool", etykieta: "Narzędzie" },
];

export const DATABASE_KINDS = { postgresql: "PostgreSQL", redis: "Redis", valkey: "Valkey", qdrant: "Qdrant", minio: "MinIO", mariadb: "MariaDB", mysql: "MySQL", mongodb: "MongoDB", sqlite: "SQLite", d1: "Cloudflare D1", "mail-store": "Magazyn poczty", other: "Baza danych" };

const CODE_PATTERN = /^[a-z0-9-]{1,40}$/;

export function platformState(stan) {
  return PLATFORM_STATES[stan] || PLATFORM_STATES.unknown;
}

export function listAddress() { return routeAddress("platforms"); }

export function platformAddress(id, karta) {
  const adres = routeAddress("platform", { id });
  return karta && karta !== "przeglad" ? adres + "?karta=" + encodeURIComponent(karta) : adres;
}

export function companyServicesAddress() { return routeAddress("company-services"); }

/* Adresy powiązanych widoków platformy: Projekt (#/projekty/:id), Przeglądarka (#/przegladarka?projekt=) i Odwiedziny platformy; brak danych = brak odnośnika. */
export function platformLinks(platforma) {
  const projekt = platforma && typeof platforma.projekt === "string" && CODE_PATTERN.test(platforma.projekt.toLowerCase().replace(/\./g, "-")) ? platforma.projekt : null;
  const host = platforma && typeof platforma.odwiedziny_host === "string" && platforma.odwiedziny_host ? platforma.odwiedziny_host : null;
  return {
    project: projekt ? "#/projekty/" + encodeURIComponent(projekt) : null,
    browser: projekt ? "#/przegladarka?projekt=" + encodeURIComponent(projekt) : null,
    visits: host ? "#/odwiedziny?witryna=" + encodeURIComponent(host) : null,
  };
}

/* Filtry listy z parametrów adresu (`stan`, `serwer`, `sortuj`, `q`); wartości spoza listy wracają do domyślnych. */
export function platformFilter(parametry, serwery) {
  const p = parametry || {};
  const stan = p.stan === "wszystkie" || PLATFORM_STATES[p.stan] ? p.stan : "wszystkie";
  const serwer = (serwery || []).includes(p.serwer) ? p.serwer : "wszystkie";
  const sortuj = SORT_OPTIONS.some((s) => s.id === p.sortuj) ? p.sortuj : "stan";
  return { stan: stan || "wszystkie", serwer, sortuj, tekst: typeof p.q === "string" ? p.q.trim().slice(0, 100) : "" };
}

function platformSearchText(p) {
  return [p.id, p.nazwa, p.opis, ...(p.serwery || []), ...(p.powody || []).map((r) => r.tekst), p.wersja ? p.wersja.wydanie : ""].join(" ").toLowerCase();
}

export function filterPlatforms(lista, filtr) {
  const f = filtr || {};
  const tekst = (f.tekst || "").trim().toLowerCase();
  return (lista || []).filter((p) => (!f.stan || f.stan === "wszystkie" || p.stan === f.stan)
    && (!f.serwer || f.serwer === "wszystkie" || (p.serwery || []).includes(f.serwer))
    && (!tekst || platformSearchText(p).includes(tekst)));
}

export function sortPlatforms(lista, sortuj) {
  const po = (a, b) => String(a.nazwa).localeCompare(String(b.nazwa), "pl");
  const alarmy = (p) => (p.alarmy ? p.alarmy.krytyczny * 1000 + p.alarmy.ostrzezenie : 0);
  const certyfikat = (p) => (p.certyfikat && Number.isFinite(p.certyfikat.min_dni) ? p.certyfikat.min_dni : Infinity);
  const porownaj = {
    nazwa: po,
    alarmy: (a, b) => alarmy(b) - alarmy(a) || po(a, b),
    certyfikat: (a, b) => (certyfikat(a) === certyfikat(b) ? po(a, b) : certyfikat(a) - certyfikat(b)),
  }[sortuj] || ((a, b) => platformState(a.stan).waga - platformState(b.stan).waga || po(a, b));
  return (lista || []).slice().sort(porownaj);
}

export function stateCounts(lista) {
  const wynik = { wszystkie: 0, critical: 0, warning: 0, unknown: 0, ok: 0 };
  for (const p of lista || []) {
    wynik.wszystkie += 1;
    if (wynik[p.stan] !== undefined) wynik[p.stan] += 1;
  }
  return wynik;
}

export function platformServers(lista) {
  return Array.from(new Set((lista || []).flatMap((p) => p.serwery || []))).sort();
}

const LEVEL_WEIGHTS = { critical: 3, warning: 2, unknown: 1, ok: 0 };

/* Ocena jednego składnika platformy z jej powodów (najgorszy poziom) i liczników; `neutral`, gdy platforma nie ma tego składnika. */
export function componentRating(platforma, skladnik) {
  const powody = (platforma.powody || []).filter((r) => r.skladnik === skladnik);
  const poziom = powody.reduce((naj, r) => (LEVEL_WEIGHTS[r.poziom] > LEVEL_WEIGHTS[naj] ? r.poziom : naj), "ok");
  const licznik = { strony: platforma.strony && platforma.strony.razem, uslugi: platforma.uslugi && platforma.uslugi.razem, kontenery: platforma.kontenery && platforma.kontenery.razem, bazy: platforma.bazy && platforma.bazy.razem };
  if (licznik[skladnik] === 0) return { poziom: "neutral", tekst: "Nie dotyczy tej platformy." };
  if (skladnik === "certyfikaty" && !platforma.certyfikat) return { poziom: "neutral", tekst: "Brak odczytanych certyfikatów." };
  if (skladnik === "serwery") {
    const brak = powody.length > 0;
    return { poziom: brak ? poziom : "ok", tekst: brak ? powody[0].tekst : "Wszystkie serwery platformy odpowiadają." };
  }
  return { poziom, tekst: powody.length ? powody.map((r) => r.tekst).join(" ") : null };
}

export function ratingComponents(platforma) {
  return RATING_COMPONENTS.map((s) => Object.assign({}, s, componentRating(platforma, s.id)));
}

export function countsSummary(p) {
  return {
    strony: p.strony.razem ? p.strony.ok + " z " + p.strony.razem : null,
    uslugi: p.uslugi.razem ? p.uslugi.dziala + " z " + p.uslugi.razem : null,
    kontenery: p.kontenery.razem ? p.kontenery.dziala + " z " + p.kontenery.razem : null,
    bazy: p.bazy.razem ? p.bazy.ok + " z " + p.bazy.razem : null,
  };
}

export function shortCommit(commit) {
  return typeof commit === "string" && commit ? commit.slice(0, 8) : null;
}

/* Filtry usług firmy: rodzaj, stan, tekst; sortowanie od najgorszego stanu. */
export function serviceFilter(parametry) {
  const p = parametry || {};
  return {
    rodzaj: SERVICE_KINDS.some((r) => r.id === p.rodzaj) ? p.rodzaj : "wszystkie",
    stan: PLATFORM_STATES[p.stan] ? p.stan : "wszystkie",
    tekst: typeof p.q === "string" ? p.q.trim().slice(0, 100) : "",
  };
}

export function filterServices(lista, filtr) {
  const tekst = (filtr.tekst || "").toLowerCase();
  const wynik = (lista || []).filter((u) => (filtr.rodzaj === "wszystkie" || u.rodzaj === filtr.rodzaj) && (filtr.stan === "wszystkie" || u.stan === filtr.stan)
    && (!tekst || [u.nazwa, u.adres, u.opis, u.platforma_nazwa, u.protokol].join(" ").toLowerCase().includes(tekst)));
  return wynik.sort((a, b) => platformState(a.stan).waga - platformState(b.stan).waga || String(a.nazwa).localeCompare(String(b.nazwa), "pl"));
}

/* Adres szczegółów elementu w widokach serwera (usługa, kontener, alarm) — z rejestru tras. */
export function serverItemAddress(serwer, obszar, id) {
  return routeAddress("area:" + obszar, { server: serwer }) + "/" + encodeURIComponent(String(id));
}
