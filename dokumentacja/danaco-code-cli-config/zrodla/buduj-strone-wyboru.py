# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona HTML do wyboru konfiguracji Code CLI przez właściciela: każda zmienna z opisem, wartością domyślną,
rekomendacją i miejscem na własny wybór (zgoda, domyślna, własna wartość, uwagi). Wybory zapisują się w przeglądarce
i pobiera się je jako plik JSON. Strona jest samodzielna (dane wbudowane, bez zasobów z sieci). Wynik HTML na stdout.

Użycie: python3 -I buduj-strone-wyboru.py <code-cli-config-index.json> > wybor-zmiennych-silnika-cli.html
"""
import html
import json
import sys
from pathlib import Path

RODZAJE = {
    "zmienna": "zmienna środowiskowa", "zmienna_ogolna": "zmienna ogólna", "ustawienie": "klucz ustawień", "flaga": "flaga wywołania",
    "zdarzenie_hooka": "zdarzenie hooka", "narzedzie": "narzędzie", "pole_profilu": "pole profilu", "pole_miejsca": "pole miejsca",
}
KOLEJNOSC_DECYZJI = {"do_decyzji": 0, "ustawic": 1, "zabronione": 2, "domyslna": 3, "ustawia_silnik": 4, "nie_dotyczy": 5}
KATEGORIE = json.loads(r'''{
 "uwierzytelnianie-i-dostawcy": "Logowanie i dostawca modelu", "model-effort-i-myslenie": "Model, wysiłek i myślenie",
 "podagenci-zespoly-i-zadania-w-tle": "Podagenci i zadania w tle", "telemetria-i-prywatnosc": "Telemetria i prywatność",
 "narzedzia-wbudowane": "Narzędzia wbudowane", "sesje-headless-i-osadzanie": "Sesje bez rozmowy i aplikacje",
 "interfejs-terminala-i-ide": "Interfejs terminala i IDE", "siec-proxy-i-niezawodnosc": "Sieć, proxy i ponawianie",
 "skille-wtyczki-i-polecenia": "Skille, pluginy i polecenia", "mcp": "Serwery MCP", "cache-promptu": "Pamięć podręczna promptu",
 "kontekst-kompakcja-i-wyjscie": "Kontekst, skracanie i wyjście", "uprawnienia-i-tryby": "Uprawnienia i tryby",
 "pamiec-i-claude-md": "Pamięć i pliki CLAUDE.md", "aktualizacje-i-instalacja": "Aktualizacje i instalacja",
 "bezpieczenstwo-i-izolacja": "Bezpieczeństwo i izolacja", "instrukcja-i-tozsamosc": "Instrukcja i tożsamość",
 "diagnostyka-i-logi": "Diagnostyka i dzienniki", "ustawienia-i-zarzadzanie": "Ustawienia i zarządzanie", "hooki": "Hooki",
 "oznaczenia": "Oznaczenia i atrybucja", "kontekst_modelu": "Treść kontekstu modelu", "pamiec": "Pamięć", "narzedzia": "Narzędzia",
 "tryby_silnika": "Tryby Code CLI", "parametry_api": "Parametry zapytań API", "modele": "Modele", "opisy_narzedzi": "Opisy narzędzi i agentów",
 "sesja": "Sesja", "dostawca": "Dostawca modelu", "operacyjne": "Operacyjne",
 "spoza-indeksu": "Zmienne nieudokumentowane", "ogolne-srodowisko": "Zmienne ogólne środowiska",
 "Interface and terminal": "Ustawienia: interfejs", "Sandbox settings": "Ustawienia: sandbox", "Model and responses": "Ustawienia: model",
 "Plugins and skills": "Ustawienia: pluginy i skille", "Permission settings": "Ustawienia: uprawnienia",
 "Remote, desktop, and notifications": "Ustawienia: zdalne i powiadomienia", "Memory and context": "Ustawienia: pamięć i kontekst",
 "Global config settings": "Ustawienia: globalne", "Agents, sessions, and worktrees": "Ustawienia: agenci i sesje",
 "MCP": "Ustawienia: serwery MCP", "Authentication and providers": "Ustawienia: logowanie", "Hooks and automation": "Ustawienia: hooki",
 "Enterprise and managed settings": "Ustawienia: zarządzane", "Git and attribution": "Ustawienia: git i atrybucja",
 "Privacy and telemetry": "Ustawienia: prywatność", "Updates and versioning": "Ustawienia: aktualizacje", "Tools": "Ustawienia: narzędzia",
 "flagi-cli": "Flagi wywołania", "narzedzia-wbudowane-lista": "Narzędzia (lista)", "profil-rodzaju": "Pola profilu rodzaju",
 "plik-miejsca": "Pola pliku miejsca"
}''')
BEZ_WARTOSCI = ("", "brak", "—", "-")


def skrot_obecnych(obecnie: dict) -> str:
    czesci = []
    for serwer, miejsca in obecnie.items():
        grupy: dict[str, list[str]] = {}
        for miejsce, wartosc in miejsca.items():
            tekst = wartosc if isinstance(wartosc, str) else json.dumps(wartosc, ensure_ascii=False)
            grupy.setdefault(tekst[:160] + ("…" if len(tekst) > 160 else ""), []).append(miejsce)
        for wartosc, lista in grupy.items():
            czesci.append(f"{serwer}: {wartosc} ({len(lista)} miejsc: {', '.join(lista[:4])}{'…' if len(lista) > 4 else ''})")
    return "\n".join(czesci)


def proste_opisy() -> dict:
    """Proste opisy dla właściciela: (paczka, nazwa) → lista {co_robi, polecam, dlaczego} w kolejności pliku."""
    import csv
    import importlib.util
    katalog = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("buduj_wykaz", katalog / "buduj-wykaz.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    opisy: dict = {}
    for plik in sorted((katalog / "proste-opisy").glob("*.tsv")):
        with plik.open(encoding="utf-8", newline="") as f:
            for w in csv.DictReader(f, delimiter="\t"):
                opisy.setdefault((plik.stem, w["nazwa"]), []).append(
                    {k: (w.get(k) or "").strip() for k in ("co_robi", "polecam", "dlaczego")})
    zalecenia, _ = modul.wczytaj_zalecenia()
    return {"opisy": opisy, "paczka_dla": modul.paczka_dla, "zalecenia": zalecenia}


def pozycje(wykaz: dict) -> list[dict]:
    """Pozycje strony; zalecenia czytane wprost z `zalecenia/*.tsv` (aktualniejsze niż kopia w wykazie JSON)."""
    proste = proste_opisy()
    wynik = []
    for p in wykaz["pozycje"]:
        klucz = (proste["paczka_dla"](p), p["nazwa"])
        kolejka_zalecen = proste["zalecenia"].get(klucz) or []
        z = kolejka_zalecen.pop(0) if kolejka_zalecen else (p.get("zalecenie") or {})
        kolejka = proste["opisy"].get(klucz) or []
        prosty = kolejka.pop(0) if kolejka else {}
        kategoria = "narzedzia-wbudowane-lista" if p["rodzaj"] == "narzedzie" else p["kategoria"]
        opis = p.get("opis_pl") or ""
        wynik.append({
            "id": f"{p['rodzaj']}:{p['nazwa']}",
            "nazwa": p["nazwa"], "rodzaj": RODZAJE[p["rodzaj"]], "kategoria": KATEGORIE.get(kategoria, kategoria),
            "opis": opis or z.get("uzasadnienie", ""), "opis_en": "" if opis else p.get("opis_en", ""),
            "pomiar": p.get("zastosowanie_pl", "") if p["rodzaj"] != "ustawienie" else "",
            "typ": p.get("typ") or "", "wartosci": z.get("zakres", ""), "domyslna": p.get("domyslna") or "",
            "istnieje": p.get("w_binarce"),
            "decyzja": z.get("decyzja", ""),
            "rek_wl": "" if z.get("wartosc") in BEZ_WARTOSCI else z.get("wartosc", ""),
            "rek_apl": z.get("wartosc_aplikacji", ""),
            "gdzie": z.get("warstwa", ""), "uzasadnienie": z.get("uzasadnienie", ""),
            "obecnie": skrot_obecnych(p.get("obecnie") or {}),
            "co_robi": prosty.get("co_robi", ""), "polecam": prosty.get("polecam", ""), "dlaczego": prosty.get("dlaczego", ""),
        })
    wynik.sort(key=lambda x: (x["kategoria"], KOLEJNOSC_DECYZJI.get(x["decyzja"], 9), x["nazwa"]))
    return wynik


STRONA = r"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wybór konfiguracji Code CLI</title>
<style>
:root {
  --wybor-tlo: #f4f5f7; --wybor-karta: #ffffff; --wybor-tekst: #1d2330; --wybor-tekst-slaby: #5b6475;
  --wybor-ramka: #d9dde5; --wybor-akcent: #1f5fbf; --wybor-akcent-tekst: #ffffff;
  --wybor-ustawic: #1d7a46; --wybor-domyslna: #5b6475; --wybor-zabronione: #b3261e; --wybor-do-decyzji: #a15c00;
  --wybor-silnik: #6b4fa0; --wybor-nie-dotyczy: #8a919e; --wybor-wybrane: #e8f1ff;
  --wybor-odstep: 12px; --wybor-promien: 8px; --wybor-pismo: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --wybor-pismo-stale: ui-monospace, "Cascadia Mono", Consolas, monospace;
}
.wybor-strona { margin: 0; background: var(--wybor-tlo); color: var(--wybor-tekst); font: 14px/1.45 var(--wybor-pismo); }
.wybor-naglowek { position: sticky; top: 0; z-index: 2; background: var(--wybor-karta); border-bottom: 1px solid var(--wybor-ramka);
  padding: var(--wybor-odstep) calc(var(--wybor-odstep) * 2); }
.wybor-tytul { margin: 0 0 6px; font-size: 18px; }
.wybor-pasek { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.wybor-pole-szukaj { flex: 1 1 220px; padding: 6px 10px; border: 1px solid var(--wybor-ramka); border-radius: var(--wybor-promien); font: inherit; }
.wybor-lista-rozwijana { padding: 6px; border: 1px solid var(--wybor-ramka); border-radius: var(--wybor-promien); font: inherit; max-width: 280px; }
.wybor-przycisk { padding: 6px 12px; border: 1px solid var(--wybor-akcent); border-radius: var(--wybor-promien); background: var(--wybor-karta);
  color: var(--wybor-akcent); font: inherit; cursor: pointer; }
.wybor-przycisk-glowny { background: var(--wybor-akcent); color: var(--wybor-akcent-tekst); }
.wybor-filtry { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; color: var(--wybor-tekst-slaby); }
.wybor-postep { color: var(--wybor-tekst-slaby); margin-left: auto; }
.wybor-tresc { padding: var(--wybor-odstep) calc(var(--wybor-odstep) * 2); max-width: 1200px; margin: 0 auto; }
.wybor-kategoria { margin: 24px 0 8px; font-size: 16px; border-bottom: 2px solid var(--wybor-ramka); padding-bottom: 4px; }
.wybor-karta { background: var(--wybor-karta); border: 1px solid var(--wybor-ramka); border-radius: var(--wybor-promien);
  padding: var(--wybor-odstep); margin-bottom: 10px; display: grid; grid-template-columns: minmax(0, 3fr) minmax(260px, 2fr); gap: 16px; }
.wybor-karta-wybrana { background: var(--wybor-wybrane); }
.wybor-nazwa { font-family: var(--wybor-pismo-stale); font-weight: 600; word-break: break-all; }
.wybor-rodzaj { color: var(--wybor-tekst-slaby); font-size: 12px; margin-left: 6px; }
.wybor-nazwa-mala { font-size: 12px; font-weight: 500; color: var(--wybor-tekst-slaby); margin-left: 8px; }
.wybor-proste { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 4px 12px; margin: 10px 0 6px; }
.wybor-proste-etykieta { color: var(--wybor-tekst-slaby); font-size: 13px; padding-top: 1px; }
.wybor-proste-tekst { margin: 0; font-size: 15px; }
.wybor-proste-polecam { font-weight: 600; }
.wybor-szczegoly { margin-top: 6px; font-size: 13px; }
.wybor-szczegoly-tytul { color: var(--wybor-akcent); cursor: pointer; }
.wybor-odznaka { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 12px; color: var(--wybor-akcent-tekst); margin-left: 6px; }
.wybor-odznaka-ustawic { background: var(--wybor-ustawic); }
.wybor-odznaka-domyslna { background: var(--wybor-domyslna); }
.wybor-odznaka-zabronione { background: var(--wybor-zabronione); }
.wybor-odznaka-do_decyzji { background: var(--wybor-do-decyzji); }
.wybor-odznaka-ustawia_silnik { background: var(--wybor-silnik); }
.wybor-odznaka-nie_dotyczy { background: var(--wybor-nie-dotyczy); }
.wybor-opis { margin: 6px 0; }
.wybor-opis-en { color: var(--wybor-tekst-slaby); font-size: 12px; margin: 4px 0; }
.wybor-fakty { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 6px; }
.wybor-fakty th { text-align: left; color: var(--wybor-tekst-slaby); font-weight: 500; padding: 2px 8px 2px 0; white-space: nowrap; vertical-align: top; width: 110px; }
.wybor-fakty td { padding: 2px 0; white-space: pre-wrap; word-break: break-word; }
.wybor-wartosc { font-family: var(--wybor-pismo-stale); }
.wybor-rekomendacja { border-left: 3px solid var(--wybor-akcent); padding-left: 10px; margin-top: 8px; font-size: 13px; }
.wybor-panel { display: flex; flex-direction: column; gap: 6px; }
.wybor-opcja { display: flex; gap: 6px; align-items: flex-start; cursor: pointer; }
.wybor-pole { width: 100%; box-sizing: border-box; padding: 5px 8px; border: 1px solid var(--wybor-ramka); border-radius: var(--wybor-promien);
  font: 13px var(--wybor-pismo-stale); }
.wybor-pole-uwagi { font-family: var(--wybor-pismo); min-height: 38px; resize: vertical; }
.wybor-etykieta { font-size: 12px; color: var(--wybor-tekst-slaby); }
.wybor-ukryte { display: none; }
.wybor-komunikat { position: fixed; bottom: 16px; right: 16px; background: var(--wybor-tekst); color: var(--wybor-karta); padding: 8px 14px;
  border-radius: var(--wybor-promien); opacity: 0; transition: opacity .3s; }
.wybor-komunikat-widoczny { opacity: 1; }
@media (max-width: 800px) { .wybor-karta { grid-template-columns: 1fr; } }
</style>
</head>
<body class="wybor-strona">
<header class="wybor-naglowek">
  <h1 class="wybor-tytul">Wybór konfiguracji Code CLI __WERSJA__</h1>
  <div class="wybor-pasek">
    <input class="wybor-pole-szukaj" id="wybor-szukaj" type="search" placeholder="Szukaj nazwy lub opisu">
    <select class="wybor-lista-rozwijana" id="wybor-kategoria"><option value="">Wszystkie kategorie</option></select>
    <select class="wybor-lista-rozwijana" id="wybor-stan">
      <option value="">Wszystkie</option><option value="bez">Bez wyboru</option><option value="z">Z wyborem</option>
    </select>
    <button class="wybor-przycisk" id="wybor-zgoda-widoczne" type="button">Tak dla widocznych</button>
    <button class="wybor-przycisk wybor-przycisk-glowny" id="wybor-pobierz" type="button">Pobierz wybory</button>
    <button class="wybor-przycisk" id="wybor-wczytaj" type="button">Wczytaj wybory</button>
    <input class="wybor-ukryte" id="wybor-plik" type="file" accept="application/json">
    <span class="wybor-postep" id="wybor-postep"></span>
  </div>
  <div class="wybor-filtry" id="wybor-filtry"></div>
</header>
<main class="wybor-tresc" id="wybor-tresc"></main>
<div class="wybor-komunikat" id="wybor-komunikat"></div>
<script type="application/json" id="wybor-dane">__DANE__</script>
<script>
(function () {
  "use strict";
  const KLUCZ = "wybor-zmiennych-silnika-cli-__WERSJA__";
  const DECYZJE = {
    do_decyzji: "Twoja decyzja", ustawic: "do zmiany", zabronione: "zakazane", domyslna: "zostaje jak jest",
    ustawia_silnik: "program ustawia sam", nie_dotyczy: "nie dotyczy nas"
  };
  const dane = JSON.parse(document.getElementById("wybor-dane").textContent);
  let wybory = {};
  try { wybory = JSON.parse(localStorage.getItem(KLUCZ) || "{}"); } catch (e) { wybory = {}; }

  const el = (znacznik, klasa, tekst) => {
    const w = document.createElement(znacznik);
    if (klasa) w.className = klasa;
    if (tekst !== undefined) w.textContent = tekst;
    return w;
  };
  const zapisz = () => { localStorage.setItem(KLUCZ, JSON.stringify(wybory)); odswiezPostep(); };
  const komunikat = (tekst) => {
    const k = document.getElementById("wybor-komunikat");
    k.textContent = tekst; k.classList.add("wybor-komunikat-widoczny");
    setTimeout(() => k.classList.remove("wybor-komunikat-widoczny"), 2500);
  };

  function wierszFaktu(tabela, etykieta, wartosc, stala) {
    if (!wartosc) return;
    const tr = el("tr"); tr.appendChild(el("th", "", etykieta));
    tr.appendChild(el("td", stala ? "wybor-wartosc" : "", wartosc)); tabela.appendChild(tr);
  }

  function karta(p) {
    const k = el("section", "wybor-karta"); k.dataset.id = p.id;
    const lewa = el("div");
    const tytul = el("div");
    tytul.appendChild(el("span", "wybor-odznaka wybor-odznaka-" + p.decyzja, DECYZJE[p.decyzja] || p.decyzja));
    tytul.appendChild(el("span", "wybor-nazwa wybor-nazwa-mala", p.nazwa));
    lewa.appendChild(tytul);
    const proste = el("dl", "wybor-proste");
    [["Co to robi", p.co_robi || p.opis], ["Co polecam", p.polecam || (DECYZJE[p.decyzja] || p.decyzja)], ["Dlaczego", p.dlaczego]]
      .forEach(([etykieta, tekst]) => {
        if (!tekst) return;
        proste.appendChild(el("dt", "wybor-proste-etykieta", etykieta));
        proste.appendChild(el("dd", etykieta === "Co polecam" ? "wybor-proste-tekst wybor-proste-polecam" : "wybor-proste-tekst", tekst));
      });
    lewa.appendChild(proste);
    const szczegoly = el("details", "wybor-szczegoly");
    szczegoly.appendChild(el("summary", "wybor-szczegoly-tytul", "Szczegóły"));
    szczegoly.appendChild(el("p", "wybor-opis", p.rodzaj + (p.opis && p.opis !== p.co_robi ? ": " + p.opis : "")));
    if (p.opis_en) szczegoly.appendChild(el("p", "wybor-opis-en", "Dokumentacja: " + p.opis_en));
    const t = el("table", "wybor-fakty");
    wierszFaktu(t, "Typ", p.typ);
    wierszFaktu(t, "Wartości", p.wartosci, true);
    wierszFaktu(t, "Domyślna", p.domyslna, true);
    wierszFaktu(t, "Teraz", p.obecnie || "nigdzie nieustawiona", true);
    if (p.istnieje === false) wierszFaktu(t, "Uwaga", "brak w wersji Code CLI __WERSJA__");
    wierszFaktu(t, "Z pomiarów", p.pomiar);
    szczegoly.appendChild(t);
    const r = el("div", "wybor-rekomendacja");
    if (p.rek_wl) r.appendChild(el("div", "wybor-wartosc", "Wartość dla Twoich sesji: " + p.rek_wl));
    if (p.rek_apl) r.appendChild(el("div", "wybor-wartosc", "Wartość dla aplikacji: " + p.rek_apl));
    if (p.gdzie && p.gdzie !== "—") r.appendChild(el("div", "", "Gdzie ustawić: " + p.gdzie));
    if (p.uzasadnienie && p.uzasadnienie !== p.opis) r.appendChild(el("div", "", "Uzasadnienie techniczne: " + p.uzasadnienie));
    szczegoly.appendChild(r);
    lewa.appendChild(szczegoly);
    k.appendChild(lewa);
    k.appendChild(panelWyboru(p, k));
    return k;
  }

  function panelWyboru(p, k) {
    const panel = el("div", "wybor-panel");
    panel.appendChild(el("div", "wybor-etykieta", "Twój wybór"));
    const w = wybory[p.id] || {};
    const nazwaGrupy = "wybor-" + p.id;
    const wlasne = el("div", "wybor-panel");
    const poleWl = el("input", "wybor-pole"); poleWl.placeholder = "Twoje sesje"; poleWl.value = w.wartosc_wlasciciela || "";
    const poleApl = el("input", "wybor-pole"); poleApl.placeholder = "Aplikacje (puste = jak sesje)"; poleApl.value = w.wartosc_aplikacji || "";
    wlasne.appendChild(el("span", "wybor-etykieta", "Twoje sesje")); wlasne.appendChild(poleWl);
    wlasne.appendChild(el("span", "wybor-etykieta", "Aplikacje")); wlasne.appendChild(poleApl);
    const opcje = [["zgoda", "Tak, jak polecasz"], ["domyslna", "Zostawić jak jest"], ["wlasna", "Inaczej (wpiszę)"]];
    const ustaw = (wybor) => {
      wybory[p.id] = Object.assign(wybory[p.id] || {}, { wybor: wybor });
      wlasne.classList.toggle("wybor-ukryte", wybor !== "wlasna");
      k.classList.add("wybor-karta-wybrana"); zapisz();
    };
    opcje.forEach(([wartosc, etykieta]) => {
      const l = el("label", "wybor-opcja");
      const r = el("input"); r.type = "radio"; r.name = nazwaGrupy; r.value = wartosc; r.checked = w.wybor === wartosc;
      r.addEventListener("change", () => ustaw(wartosc));
      l.appendChild(r); l.appendChild(el("span", "", etykieta)); panel.appendChild(l);
    });
    wlasne.classList.toggle("wybor-ukryte", w.wybor !== "wlasna");
    const zmienWlasna = () => {
      wybory[p.id] = Object.assign(wybory[p.id] || {}, { wartosc_wlasciciela: poleWl.value, wartosc_aplikacji: poleApl.value });
      zapisz();
    };
    poleWl.addEventListener("input", zmienWlasna); poleApl.addEventListener("input", zmienWlasna);
    panel.appendChild(wlasne);
    const uwagi = el("textarea", "wybor-pole wybor-pole-uwagi"); uwagi.placeholder = "Uwagi"; uwagi.value = w.uwagi || "";
    uwagi.addEventListener("input", () => { wybory[p.id] = Object.assign(wybory[p.id] || {}, { uwagi: uwagi.value }); zapisz(); });
    panel.appendChild(uwagi);
    if (w.wybor) k.classList.add("wybor-karta-wybrana");
    return panel;
  }

  const tresc = document.getElementById("wybor-tresc");
  const karty = [];
  const naglowki = {};
  dane.pozycje.forEach((p) => {
    if (!naglowki[p.kategoria]) {
      naglowki[p.kategoria] = el("h2", "wybor-kategoria", p.kategoria);
      tresc.appendChild(naglowki[p.kategoria]);
    }
    const k = karta(p); karty.push([p, k]); tresc.appendChild(k);
  });

  const wyborKategorii = document.getElementById("wybor-kategoria");
  Object.keys(naglowki).forEach((n) => { const o = el("option", "", n); o.value = n; wyborKategorii.appendChild(o); });
  const filtry = document.getElementById("wybor-filtry");
  const pokazDecyzje = {};
  Object.keys(DECYZJE).forEach((d) => {
    const ile = dane.pozycje.filter((p) => p.decyzja === d).length;
    const l = el("label", "wybor-opcja");
    const domyslnieWidoczne = d !== "nie_dotyczy" && d !== "ustawia_silnik";
    const c = el("input"); c.type = "checkbox"; c.checked = domyslnieWidoczne; pokazDecyzje[d] = domyslnieWidoczne;
    c.addEventListener("change", () => { pokazDecyzje[d] = c.checked; filtruj(); });
    l.appendChild(c); l.appendChild(el("span", "", DECYZJE[d] + " (" + ile + ")")); filtry.appendChild(l);
  });

  function filtruj() {
    const fraza = document.getElementById("wybor-szukaj").value.trim().toLowerCase();
    const kat = wyborKategorii.value;
    const stan = document.getElementById("wybor-stan").value;
    const widoczneKategorie = {};
    karty.forEach(([p, k]) => {
      const maWybor = !!(wybory[p.id] && wybory[p.id].wybor);
      const widac = pokazDecyzje[p.decyzja] !== false
        && (!kat || p.kategoria === kat)
        && (!stan || (stan === "z") === maWybor)
        && (!fraza || [p.nazwa, p.co_robi, p.polecam, p.dlaczego, p.opis, p.uzasadnienie].join(" ").toLowerCase().includes(fraza));
      k.classList.toggle("wybor-ukryte", !widac);
      if (widac) widoczneKategorie[p.kategoria] = true;
    });
    Object.entries(naglowki).forEach(([n, h]) => h.classList.toggle("wybor-ukryte", !widoczneKategorie[n]));
    odswiezPostep();
  }
  function odswiezPostep() {
    const z = dane.pozycje.filter((p) => wybory[p.id] && wybory[p.id].wybor).length;
    const widoczne = karty.filter(([, k]) => !k.classList.contains("wybor-ukryte")).length;
    document.getElementById("wybor-postep").textContent = "Wybrane: " + z + " z " + dane.pozycje.length + " · widoczne: " + widoczne;
  }
  ["wybor-szukaj", "wybor-kategoria", "wybor-stan"].forEach((id) => document.getElementById(id).addEventListener("input", filtruj));

  document.getElementById("wybor-zgoda-widoczne").addEventListener("click", () => {
    const widoczne = karty.filter(([p, k]) => !k.classList.contains("wybor-ukryte") && !(wybory[p.id] && wybory[p.id].wybor));
    if (!widoczne.length) { komunikat("Brak widocznych pozycji bez wyboru"); return; }
    if (!window.confirm("Zaznaczyć „Tak, jak polecasz” dla " + widoczne.length + " widocznych pozycji bez wyboru?")) return;
    widoczne.forEach(([p, k]) => {
      wybory[p.id] = Object.assign(wybory[p.id] || {}, { wybor: "zgoda" });
      const r = k.querySelector('input[type=radio][value="zgoda"]'); if (r) r.checked = true;
      k.classList.add("wybor-karta-wybrana");
    });
    zapisz(); komunikat("Zaznaczono: " + widoczne.length);
  });

  document.getElementById("wybor-pobierz").addEventListener("click", () => {
    const wynik = { wersja_silnika: "__WERSJA__", pobrano: new Date().toISOString(), wybory: {} };
    dane.pozycje.forEach((p) => {
      const w = wybory[p.id];
      if (!w || (!w.wybor && !w.uwagi)) return;
      wynik.wybory[p.id] = {
        nazwa: p.nazwa, rodzaj: p.rodzaj, wybor: w.wybor || "", wartosc_wlasciciela: w.wartosc_wlasciciela || "",
        wartosc_aplikacji: w.wartosc_aplikacji || "", uwagi: w.uwagi || "",
        rekomendacja: { decyzja: p.decyzja, sesje_wlasciciela: p.rek_wl, aplikacje: p.rek_apl, gdzie: p.gdzie }
      };
    });
    const blob = new Blob([JSON.stringify(wynik, null, 2)], { type: "application/json" });
    const a = el("a"); a.href = URL.createObjectURL(blob); a.download = "wybory-zmiennych-silnika-cli.json"; a.click();
    URL.revokeObjectURL(a.href);
    komunikat("Pobrano wybory: " + Object.keys(wynik.wybory).length);
  });

  const plik = document.getElementById("wybor-plik");
  document.getElementById("wybor-wczytaj").addEventListener("click", () => plik.click());
  plik.addEventListener("change", () => {
    const f = plik.files[0]; if (!f) return;
    f.text().then((t) => {
      const wczytane = JSON.parse(t).wybory || {};
      Object.entries(wczytane).forEach(([id, w]) => {
        wybory[id] = { wybor: w.wybor, wartosc_wlasciciela: w.wartosc_wlasciciela, wartosc_aplikacji: w.wartosc_aplikacji, uwagi: w.uwagi };
      });
      localStorage.setItem(KLUCZ, JSON.stringify(wybory)); location.reload();
    }).catch(() => komunikat("Nie udało się wczytać pliku"));
  });

  filtruj();
})();
</script>
</body>
</html>
"""


def main() -> None:
    wykaz = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    dane = json.dumps({"pozycje": pozycje(wykaz)}, ensure_ascii=False).replace("</", "<\\/")
    wersja = html.escape(wykaz["wersja_silnika"])
    sys.stdout.write(STRONA.replace("__DANE__", dane).replace("__WERSJA__", wersja))


if __name__ == "__main__":
    main()
