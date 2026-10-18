"""Atrapa API serwera pocztowego Stalwart do testów: JMAP w pamięci (domeny, konta, foldery, wiadomości) bez prawdziwego serwera."""

import base64
import copy
import json
from typing import Any

STREFA_DNS = (
    'danaco-core.pl. IN MX 10 mail.danaco-group.pl.\n'
    'danaco-core.pl. IN TXT "v=spf1 mx -all"\n'
    '_dmarc.danaco-core.pl. IN TXT "v=DMARC1; p=reject; rua=mailto:postmaster@danaco-core.pl"\n'
    'v1-rsa-20260818._domainkey.danaco-core.pl. IN TXT (\n    "v=DKIM1; k=rsa; h=sha256; p=AAAA"\n    "BBBB"\n)\n'
    '_imaps._tcp.danaco-core.pl. IN SRV 0 1 993 mail.danaco-group.pl.\n'
    'mta-sts.danaco-core.pl. IN CNAME mail.danaco-group.pl.\n'
)


class AtrapaStalwart:
    HASLO = "haslo-administratora"

    def __init__(self) -> None:
        self.domeny: dict[str, dict[str, Any]] = {
            "b": {"name": "danaco-group.pl", "isEnabled": True, "description": None, "catchAllAddress": None, "createdAt": "2026-07-30T03:49:55Z", "dnsZoneFile": STREFA_DNS},
            "c": {"name": "danaco-core.pl", "isEnabled": True, "description": "Core", "catchAllAddress": None, "createdAt": "2026-08-18T16:31:30Z", "dnsZoneFile": STREFA_DNS},
            "e": {"name": "pusta.pl", "isEnabled": True, "description": None, "catchAllAddress": None, "createdAt": "2026-08-18T16:31:30Z", "dnsZoneFile": ""},
        }
        self.konta: dict[str, dict[str, Any]] = {
            "a": self._konto("admin", "b", roles="Admin", opis="System administrator"),
            "j": self._konto("support", "c", rozmiar=2_000_000),
            "k": self._konto("dariusz", "b", aliasy={"0": {"enabled": True, "name": "postmaster", "domainId": "c", "description": None}}),
        }
        self.foldery = {"j": [
            {"id": "i1", "name": "Inbox", "role": "inbox", "totalEmails": 2, "unreadEmails": 1, "parentId": None},
            {"id": "i2", "name": "Deleted Items", "role": "trash", "totalEmails": 0, "unreadEmails": 0, "parentId": None},
            {"id": "i3", "name": "Faktury", "role": None, "totalEmails": 1, "unreadEmails": 0, "parentId": "i1"},
        ]}
        self.wiadomosci = {"j": {
            "m1": {"id": "m1", "from": [{"name": "Jan", "email": "jan@example.pl"}], "to": [{"name": None, "email": "support@danaco-core.pl"}], "subject": "Zapytanie",
                   "receivedAt": "2026-10-07T10:00:00Z", "size": 1200, "keywords": {}, "hasAttachment": True, "mailboxIds": {"i1": True},
                   "htmlBody": [{"partId": "1", "type": "text/html"}], "textBody": [{"partId": "2", "type": "text/plain"}],
                   "attachments": [{"blobId": "blob1", "name": "oferta.pdf", "type": "application/pdf", "size": 8}],
                   "bodyValues": {"1": {"value": "<p>Treść <script>alert(1)</script></p>", "isTruncated": False}, "2": {"value": "Treść", "isTruncated": False}}},
            "m2": {"id": "m2", "from": [{"name": None, "email": "a@example.pl"}], "to": [], "subject": "Stare", "receivedAt": "2026-10-06T10:00:00Z", "size": 300,
                   "keywords": {"$seen": True}, "hasAttachment": False, "mailboxIds": {"i1": True}, "htmlBody": [], "textBody": [], "attachments": [], "bodyValues": {}},
        }}
        self.zalaczniki = {"blob1": b"%PDF-1.4"}
        self.polecenia: list[tuple[str, dict[str, Any]]] = []
        self.nastepny = 1
        self.niedostepny = False
        self.bez_rozmiaru = False

    @staticmethod
    def _konto(nazwa: str, domena: str, roles: str = "User", opis: str | None = None, rozmiar: int = 0, aliasy: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"name": nazwa, "domainId": domena, "description": opis, "roles": {"@type": roles}, "permissions": {"@type": "Inherit"}, "quotas": {},
                "aliases": aliasy or {}, "usedDiskQuota": rozmiar, "createdAt": "2026-08-18T16:17:22Z", "@type": "User",
                "credentials": {"0": {"@type": "Password", "secret": "stare-haslo-konta"}}}

    def _adres(self, id_konta: str) -> str:
        k = self.konta[id_konta]
        return f"{k['name']}@{self.domeny[k['domainId']]['name']}"

    def _widok(self, id_konta: str) -> dict[str, Any]:
        wynik = copy.deepcopy(self.konta[id_konta])
        wynik["credentials"] = {k: {**c, "secret": "****"} for k, c in wynik["credentials"].items()}
        return {**wynik, "id": id_konta, "emailAddress": self._adres(id_konta)}

    def transport(self, metoda: str, adres: str, naglowki: dict[str, str], tresc: bytes | None, czas_s: float) -> tuple[int, bytes]:
        if self.niedostepny:
            raise OSError("połączenie odrzucone")
        poswiadczenie = base64.b64decode(naglowki.get("Authorization", "Basic ").split(" ", 1)[1]).decode()
        if poswiadczenie != "admin:" + self.HASLO:
            return 401, b""
        if adres.endswith("/jmap/session"):
            return 200, json.dumps({"primaryAccounts": {"urn:stalwart:jmap": "b"}, "downloadUrl": "http://127.0.0.1:2580/jmap/download/{accountId}/{blobId}/{name}?accept={type}"}).encode()
        zadanie = json.loads(tresc or b"{}")
        return 200, json.dumps({"methodResponses": [self._wywolanie(n, a, i) for n, a, i in zadanie["methodCalls"]]}).encode()

    def otworz(self, zadanie: Any, timeout: float) -> Any:
        blob = zadanie.full_url.split("/download/")[1].split("/")[1]
        dane = self.zalaczniki[blob]
        # Stalwart podaje `Content-Length` załącznika; `bez_rozmiaru` udaje odpowiedź bez tego nagłówka (strumień o nieznanej długości).
        naglowki = {} if self.bez_rozmiaru else {"Content-Length": str(len(dane))}

        class Odpowiedz:
            headers = naglowki
            def __init__(self) -> None:
                self.pozostalo = dane
            def read(self, n: int) -> bytes:
                kawalek, self.pozostalo = self.pozostalo[:n], self.pozostalo[n:]
                return kawalek
            def close(self) -> None:
                return None

        return Odpowiedz()

    def _wywolanie(self, nazwa: str, a: dict[str, Any], numer: str) -> list[Any]:
        self.polecenia.append((nazwa, copy.deepcopy(a)))
        if nazwa in ("Mailbox/get", "Email/query", "Email/get") and a["accountId"] not in self.konta:
            return ["error", {"type": "accountNotFound", "description": "Account not found"}, numer]
        typ, _, metoda = nazwa.rpartition("/")
        try:
            if typ == "x:Domain":
                wynik = self._rejestr(self.domeny, metoda, a, lambda i: {**self.domeny[i], "id": i})
            elif typ == "x:Account":
                wynik = self._rejestr(self.konta, metoda, a, self._widok)
            elif nazwa == "Mailbox/get":
                wynik = {"list": copy.deepcopy(self.foldery.get(a["accountId"], []))}
            elif nazwa == "Email/query":
                wynik = self._zapytanie_wiadomosci(a)
            elif nazwa == "Email/get":
                wynik = self._pobierz_wiadomosci(a)
            else:
                return ["error", {"type": "unknownMethod", "description": nazwa}, numer]
        except KeyError:
            return ["error", {"type": "accountNotFound", "description": "Nie ma takiego konta"}, numer]
        return [nazwa, {"accountId": a["accountId"], **wynik}, numer]

    def _rejestr(self, magazyn: dict[str, dict[str, Any]], metoda: str, a: dict[str, Any], widok: Any) -> dict[str, Any]:
        if metoda == "query":
            return {"ids": list(magazyn)}
        if metoda == "get":
            ids = a.get("ids") or list(magazyn)
            lista = [widok(i) for i in ids if i in magazyn]
            if a.get("properties"):
                lista = [{k: v for k, v in o.items() if k in a["properties"] or k == "id"} for o in lista]
            return {"list": lista, "notFound": [i for i in ids if i not in magazyn]}
        wynik: dict[str, Any] = {}
        for klucz, obiekt in (a.get("create") or {}).items():
            if "name" not in obiekt:
                wynik.setdefault("notCreated", {})[klucz] = {"type": "invalidProperties", "description": "Property 'name' is required"}
                continue
            nowy_id = f"n{self.nastepny}"
            self.nastepny += 1
            magazyn[nowy_id] = {**{"aliases": {}, "quotas": {}, "permissions": {"@type": "Inherit"}, "usedDiskQuota": 0, "createdAt": "2026-10-08T00:00:00Z", "isEnabled": True, "dnsZoneFile": ""}, **copy.deepcopy(obiekt)}
            wynik.setdefault("created", {})[klucz] = {"id": nowy_id}
        for i, zmiany in (a.get("update") or {}).items():
            if i not in magazyn:
                wynik.setdefault("notUpdated", {})[i] = {"type": "notFound", "description": "Nie ma obiektu"}
                continue
            for pole, wartosc in zmiany.items():
                if pole.startswith("credentials/") and pole.endswith("/secret"):
                    magazyn[i]["credentials"][pole.split("/")[1]]["secret"] = wartosc
                else:
                    magazyn[i][pole] = copy.deepcopy(wartosc)
            wynik.setdefault("updated", {})[i] = None
        for i in a.get("destroy") or []:
            magazyn.pop(i, None)
            wynik.setdefault("destroyed", []).append(i)
        return wynik

    def _zapytanie_wiadomosci(self, a: dict[str, Any]) -> dict[str, Any]:
        wiadomosci = self.wiadomosci.get(a["accountId"], {})
        folder = a["filter"]["inMailbox"]
        tekst = a["filter"].get("text", "").lower()
        trafione = sorted((m for m in wiadomosci.values() if folder in m["mailboxIds"] and tekst in m["subject"].lower()), key=lambda m: m["receivedAt"], reverse=True)
        poz = a.get("position", 0)
        return {"ids": [m["id"] for m in trafione[poz:poz + a.get("limit", 50)]], "total": len(trafione), "position": poz}

    def _pobierz_wiadomosci(self, a: dict[str, Any]) -> dict[str, Any]:
        ids = a.get("ids") if "ids" in a else self.polecenia_ostatnie_ids()
        wiadomosci = self.wiadomosci.get(a["accountId"], {})
        return {"list": [copy.deepcopy(wiadomosci[i]) for i in ids if i in wiadomosci], "notFound": [i for i in ids if i not in wiadomosci]}

    def polecenia_ostatnie_ids(self) -> list[str]:
        zapytanie = next(a for n, a in reversed(self.polecenia) if n == "Email/query")
        return self._zapytanie_wiadomosci(zapytanie)["ids"]


MockStalwart = AtrapaStalwart  # alias do fali 3
