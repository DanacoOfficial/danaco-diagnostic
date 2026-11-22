// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { pobierz, tablica } from "../../common/formatting.js";
import { wylaczony } from "../../common/servers.js";
import { obszarZPakietuLubBrak } from "../alerts/area-load.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, zadanieUslugi } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";

/* ---------- Dostęp: konteksty okien napraw, odczyt „sprawdź dostęp” i ocena kafla (program główny); widok (klucze SSH, ustawienia SSH, tunel) jest w pakiecie „obszary” (`access-view.js`) ---------- */
const ODSWIEZANIE_DOSTEPU_MS = 60000;

const LIMIT_DOSTEPU_MS = 70000;

const KONTEKSTY_DOSTEPU = {
  "zapamietaj-wzorzec-dostepu": {
    tytul: "Zapamiętać obecny dostęp jako wzorzec?", przycisk: "Zapamiętaj wzorzec",
    ryzyko: { poziom: "srednie", powod: "Wzorzec decyduje o tym, co „Przywróć dostęp” uzna za poprawne; sam zapis niczego na serwerze nie zmienia." },
    cofniecie: "Poprzedni wzorzec zostaje zastąpiony; nowy można zapamiętać jeszcze raz z innego stanu.",
    coSieStanie: ["Zapisane zostaną klucze logowania, ustawienia SSH i lista połączeń tunelu widoczne teraz."],
  },
  "przywroc-dostep": {
    tytul: "Przywrócić dostęp?", przycisk: "Przywróć dostęp",
    ryzyko: { poziom: "srednie", powod: "Zmienia pliki kluczy i ustawień SSH, ale tylko do stanu zapamiętanego jako poprawny." },
    cofniecie: "Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie przywracania.",
    coSieStanie: ["Naprawione zostaną tylko różnice ze wzorcem. Obcych kluczy to nie usuwa."],
  },
  "przywroc-klucze-ssh": {
    tytul: "Przywrócić klucze logowania?", przycisk: "Przywróć klucze",
    ryzyko: { poziom: "srednie", powod: "Zmienia pliki authorized_keys, ale tylko do stanu zapamiętanego jako poprawny." },
    cofniecie: "Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie zapisu.",
    coSieStanie: ["Brakujące klucze zostaną dopisane, a opcje i prawa plików poprawione. Obcych kluczy to nie usuwa."],
  },
  "uruchom-ponownie-tunel": {
    tytul: "Uruchomić tunel ponownie?", przycisk: "Uruchom tunel ponownie",
    ryzyko: { poziom: "niskie", powod: "Przerywa połączenia przez tunel tylko na chwilę." },
    cofniecie: "Tunel odtwarza się z tych samych plików ustawień.",
    coSieStanie: ["Ustawienia sieci zostaną przeładowane, a gdy to nie wystarczy, interfejs tunelu powstanie od nowa."],
  },
  "usun-obcy-klucz": {
    tytul: "Usunąć obcy klucz?", przycisk: "Usuń klucz",
    ryzyko: { poziom: "wysokie", powod: "Odcina każdego, kto loguje się tym kluczem." },
    cofniecie: "Nie. Klucza nie da się odzyskać z tej strony.",
    coSieStanie: ["Klucz zniknie z pliku logowania konta."],
  },
};

KONTEKSTY_DOSTEPU["dodaj-klucz-ssh"] = {
  tytul: "Dodać klucz SSH?", przycisk: "Dodaj klucz",
  ryzyko: { poziom: "wysokie", powod: "Klucz daje pełny dostęp do konta tym, którzy mają jego część prywatną." },
  cofniecie: "Klucz można usunąć w obszarze Dostęp, o ile nie należy do wzorca.",
  coSieStanie: ["Klucz zostanie dopisany do pliku logowania wybranego konta."],
};

export function kontekstDostepu(akcja, serwer, cel, fakty) {
  return Object.assign({ serwer, akcja, cel: cel || {}, kicker: "Dostęp", tytulSukcesu: "Gotowe", tytulBledu: "Nie wykonano", fakty: fakty || [["Serwer", serwer]], ostrzezenia: [] }, KONTEKSTY_DOSTEPU[akcja]);
}

export function wpisDostepu(serwer) {
  if (!app.dostep[serwer]) app.dostep[serwer] = { dane: null, blad: null, trwa: false, pobrano: 0 };
  return app.dostep[serwer];
}

export function pobierzDostepGdyPotrzebny(t, wymus) {
  const potrzebny = t && (t.widok === "serwer" || (t.widok === "obszar" && t.obszar === "dostep"));
  if (!potrzebny || !serviceConnected()) return;
  if (wylaczony(pobierz(app.stan, "serwery", t.serwer))) return;
  const wpis = wpisDostepu(t.serwer);
  if (wpis.trwa || (!wymus && Date.now() - wpis.pobrano < ODSWIEZANIE_DOSTEPU_MS)) return;
  wpis.trwa = true;
  zadanieUslugi("/api/dostep/sprawdz", { serwer: t.serwer }, LIMIT_DOSTEPU_MS).then((r) => {
    wpis.trwa = false;
    wpis.pobrano = Date.now();
    if (r.siec && r.dane && r.dane.ok === true && r.dane.dostep && typeof r.dane.dostep === "object") {
      wpis.dane = r.dane.dostep;
      wpis.blad = null;
    } else {
      const b = bladZOdpowiedzi(r);
      if (b.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
      wpis.blad = b.komunikat || "Nie udało się sprawdzić dostępu.";
    }
    if (app.dostep[t.serwer] === wpis) odswiezWidok();
  });
}

export function ocenaObszaruDostep(ctx) {
  const w = app.dostep[ctx.nazwa];
  if (!w || !w.dane) return { poziom: "neutralna", fakt: w && w.blad ? "Nie udało się sprawdzić dostępu" : "Klucze, SSH i tunel" };
  const zle = tablica(w.dane.wiersze).filter((x) => x && (x.poziom === "krytyczne" || x.poziom === "uwaga"));
  if (!zle.length) return { poziom: "ok", fakt: "Klucze, SSH i tunel w porządku" };
  return { poziom: zle.some((x) => x.poziom === "krytyczne") ? "krytyczne" : "uwaga", fakt: zle.map((x) => x.nazwa + ": " + x.tekst).join("; ") };
}

export function trescDostep(ctx) { return obszarZPakietuLubBrak(ctx, "accessAreaContent", "Dostęp", "dostep", "Dostęp jest sprawdzany, gdy strona ma połączenie z usługą diagnostyki."); }
