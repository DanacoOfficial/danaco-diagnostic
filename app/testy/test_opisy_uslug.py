import unittest

from danaco_diagnostic import opisy_uslug, uslugi
from danaco_diagnostic.opisy_uslug import WAZNOSC_NARZEDZIE, WAZNOSC_PROJEKT, WAZNOSC_SYSTEM

# Jednostki z danaco-nexus (stan z 07.10.2026): każda ma dostać projekt albo być jawnie systemowa i dostać ważność.
JEDNOSTKI_NEXUSA = """
ModemManager chrony clamav-daemon clamav-freshclam clamav-milter containerd cron danaco-caddy danaco-diagnostic danaco-ekran
danaco-nexus-2-indeks-python danaco-nexus-2-languagetool danaco-nexus-2-postgres-ci danaco-nexus-2-postgres-staging danaco-nexus-2-qdrant-staging
danaco-nexus-2-runners-nft danaco-nexus-api danaco-nexus-chmura-przedsionek danaco-nexus-chmura danaco-nexus-home-przedsionek danaco-nexus-home
danaco-nexus-languagetool danaco-nexus-postgres danaco-nexus-przedsionek danaco-nexus-qdrant danaco-nexus-valkey danaco-nexus-worker-przedsionek
danaco-nexus-worker danaco-poczta danaco-srodowiska dbus docker epmd fwupd mdmonitor multipathd netavark-firewalld-reload polkit rsyslog smartmontools
ssh systemd-journald systemd-logind systemd-networkd systemd-resolved systemd-udevd udisks2 unattended-upgrades uuidd veeammaservice veeamservice
cloud-init-main danaco-claude-code-najnowsza danaco-claude-code-pilnuj danaco-haslo-wyslij danaco-kopia-zrzuty danaco-kosz-czysc danaco-kosze
danaco-nexus-2-postgres-ci-cleanup danaco-nexus-2-powiadom@danaco-nexus-2-languagetool.service danaco-nexus-2-releases-intake-cleanup
danaco-nexus-build-safeguard danaco-nexus-chmura-cron-przedsionek danaco-nexus-chmura-cron danaco-nexus-kontrola danaco-nexus-raport-marzy
danaco-nexus-seo-agregaty danaco-poczta-cert danaco-poczta-logi danaco-porzadek-kontrola danaco-powiadom@danaco-nexus-api.service danaco-programy-przebuduj
danaco-przeprowadzka-koniec danaco-sesje-czysc danaco-sieroty-ubij danaco-srodowiska-kontrola danaco-wtyczki-synchronizacja danaco-zasady danaco-zapis-kontrola
dmesg e2scrub_reap grub-initrd-fallback grub2-common iscsid netavark-dhcp-proxy nvmefc-boot-connections nvmf-autoconnect open-iscsi open-vm-tools
secureboot-db snapd.autoimport snapd.core-fixup snapd.recovery-chooser-trigger snapd snapd.system-shutdown sshd-keygen systemd-confext systemd-fsck-root
systemd-pstore systemd-sysext ua-reboot-cmds ubuntu-advantage vgauth zfs-import-cache apparmor apport blk-availability cloud-config cloud-final
cloud-init-local cloud-init-network console-setup finalrd keyboard-setup lvm2-monitor netplan-configure nexus-one@produkcja nexus-one@przedsionek setvtrgb
snapd.apparmor snapd.seeded sysstat systemd-networkd-wait-online systemd-remount-fs systemd-udev-load-credentials ubuntu-fan ufw zfs-import-scan
zfs-load-module zfs-mount zfs-share zfs-volume-wait getty@tty1 serial-getty@ttyS1 user@0 user@1001
""".split()


def nazwa(jednostka: str) -> str:
    return jednostka if jednostka.endswith(".service") else f"{jednostka}.service"


class TestOpisowUslug(unittest.TestCase):
    def test_kazda_jednostka_nexusa_ma_ocene_waznosci_i_opis(self) -> None:
        for jednostka in JEDNOSTKI_NEXUSA:
            with self.subTest(jednostka=jednostka):
                opis = opisy_uslug.opisz_usluge(nazwa(jednostka), "Opis z jednostki")
                self.assertIn(opis.waznosc, opisy_uslug.WAZNOSCI)
                self.assertTrue(opis.tekst)
                self.assertIsNotNone(opis.projekt)

    def test_chrony_to_synchronizacja_czasu_a_nie_przegladarka(self) -> None:
        opis = opisy_uslug.opisz_usluge("chrony.service", "chrony, an NTP client/server")
        self.assertEqual((opis.projekt, opis.waznosc), ("system", WAZNOSC_SYSTEM))
        self.assertIn("nie jest przeglądarka Chrome", opis.tekst)

    def test_projekty_z_nazw_usług_danaco(self) -> None:
        przypadki = {
            "danaco-nexus-2-qdrant-staging.service": ("nexus-2.0", WAZNOSC_NARZEDZIE),
            "danaco-nexus-api.service": ("nexus-1.0", WAZNOSC_PROJEKT),
            "danaco-nexus-home-przedsionek.service": ("nexus-1.0", WAZNOSC_NARZEDZIE),
            "nexus-one@produkcja.service": ("nexus-1.0", WAZNOSC_PROJEKT),
            "danaco-poczta.service": ("poczta", WAZNOSC_PROJEKT),
            "danaco-diagnostic.service": ("diagnostyka", WAZNOSC_SYSTEM),
            "danaco-lex-api.service": ("danaco-lex", WAZNOSC_PROJEKT),
            "danaco-kancelaria-web.service": ("e-kancelaria", WAZNOSC_PROJEKT),
            "danaco-group-strona.service": ("danaco-group", WAZNOSC_PROJEKT),
            "danaco-sesje-czysc.service": ("claude", WAZNOSC_NARZEDZIE),
            # Nazwy jednostek po zmianie nazw (13.10.2026): ważność ma być taka sama jak dla dotychczasowych nazw.
            "danaco-nexus-cloud.service": ("nexus-1.0", WAZNOSC_PROJEKT),
            "danaco-nexus-cloud-cron.timer": ("nexus-1.0", WAZNOSC_NARZEDZIE),
            "danaco-nexus-cloud-staging.service": ("nexus-1.0", WAZNOSC_NARZEDZIE),
            "danaco-mail-server.service": ("poczta", WAZNOSC_PROJEKT),
            "danaco-mail-certs.timer": ("poczta", WAZNOSC_NARZEDZIE),
            "danaco-mail-cert.path": ("poczta", WAZNOSC_NARZEDZIE),
            "danaco-mail-monitor.service": ("poczta", WAZNOSC_NARZEDZIE),
            "danaco-mail-logs-cleanup.timer": ("poczta", WAZNOSC_NARZEDZIE),
            "danaco-vm-broker.service": ("infrastruktura", WAZNOSC_SYSTEM),
            "danaco-vm-check.timer": ("infrastruktura", WAZNOSC_NARZEDZIE),
            "danaco-trash-cleanup.timer": ("infrastruktura", WAZNOSC_NARZEDZIE),
            "danaco-sessions-cleanup.service": ("claude", WAZNOSC_NARZEDZIE),
            "danaco-orphans-kill.timer": ("claude", WAZNOSC_NARZEDZIE),
            "danaco-notify@danaco-nexus-api.service.service": ("infrastruktura", WAZNOSC_NARZEDZIE),
            "danaco-console.service": ("infrastruktura", WAZNOSC_PROJEKT),
            "danaco-console-preview.service": ("infrastruktura", WAZNOSC_NARZEDZIE),
            "danaco-instytucje-search.service": ("infrastruktura", WAZNOSC_PROJEKT),
            "danaco-lex-search-service.service": ("danaco-lex", WAZNOSC_PROJEKT),
            "danaco-postgresql-18.service": ("danaco-lex", WAZNOSC_SYSTEM),
            "danaco-aio.service": ("danaco-group", WAZNOSC_PROJEKT),
            "danaco-aio-backup.timer": ("danaco-group", WAZNOSC_NARZEDZIE),
            "danaco-mcp.service": ("danaco-lex", WAZNOSC_PROJEKT),
            "danaco-hub.service": ("infrastruktura", WAZNOSC_PROJEKT),
            "ekancelaria-silnik.service": ("e-kancelaria", WAZNOSC_PROJEKT),
            "ekancelaria-alarm.timer": ("e-kancelaria", WAZNOSC_NARZEDZIE),
        }
        for jednostka, oczekiwane in przypadki.items():
            with self.subTest(jednostka=jednostka):
                opis = opisy_uslug.opisz_usluge(jednostka, "Opis")
                self.assertEqual((opis.projekt, opis.waznosc), oczekiwane)

    def test_katalog_projektu_wskazuje_projekt_nieznanej_usługi(self) -> None:
        opis = opisy_uslug.opisz_usluge("obsluga-klienta.service", "Obsługa klienta", "/danaco-nexus/danaco-projects/danaco-nexus-2.0/kod")
        self.assertEqual((opis.projekt, opis.waznosc), ("nexus-2.0", WAZNOSC_PROJEKT))
        inny = opisy_uslug.opisz_usluge("cos.service", "Coś", "/danaco-nexus/danaco-projects/nowy-projekt/app")
        self.assertEqual(inny.projekt, "nowy-projekt")
        usluga = opisy_uslug.opisz_usluge("narzedzie.service", None, "/danaco-nexus/danaco-services/caddy")
        self.assertEqual(usluga.projekt, "infrastruktura")

    def test_katalog_glowny_dowolnego_serwera_danaco_wskazuje_projekt(self) -> None:
        # Serwer dodany ze strony ma katalog główny nazwany jak on sam (np. /danaco-data), a nie tylko /danaco-nexus i /danaco-server.
        self.assertEqual(opisy_uslug.projekt_z_katalogu("/danaco-data/danaco-projects/danaco-lex/app"), "danaco-lex")
        self.assertEqual(opisy_uslug.projekt_z_katalogu("/danaco-web/danaco-services/caddy"), "infrastruktura")
        self.assertIsNone(opisy_uslug.projekt_z_katalogu("/opt/danaco-projects/x"))

    def test_nieznana_usluga_bez_wskazowek_nie_ma_oceny(self) -> None:
        opis = opisy_uslug.opisz_usluge("zupelnie-obca.service", "Obca usługa")
        self.assertEqual((opis.projekt, opis.waznosc), (None, None))
        self.assertEqual(opis.tekst, "Obca usługa.")

    def test_usluga_przejsciowa_to_narzedzie(self) -> None:
        opis = opisy_uslug.opisz_usluge("run-p1-i2.service", "Test", None, przejsciowa=True)
        self.assertEqual(opis.waznosc, WAZNOSC_NARZEDZIE)
        self.assertIn("systemd-run", opis.tekst)

    def test_opis_z_systemd_traci_przedrostek_marki_i_jest_skrocony(self) -> None:
        opis = opisy_uslug.opisz_usluge("danaco-lex-cos.service", "Danaco — " + "bardzo długi opis " * 20)
        self.assertLessEqual(len(opis.tekst), opisy_uslug.MAKS_DLUGOSC_OPISU + 1)
        self.assertTrue(opis.tekst.startswith("Bardzo"))

    def test_kontener_dostaje_projekt_z_compose(self) -> None:
        opis = opisy_uslug.opisz_kontener("web-1", "nexus-one2-przedsionek", "node:24")
        self.assertEqual(opis.projekt, "nexus-1.0")
        self.assertEqual(opis.waznosc, WAZNOSC_NARZEDZIE)
        self.assertEqual(opisy_uslug.opisz_kontener("db", "sklep", None).projekt, "sklep")

    def test_kontener_testowy_jest_rozpoznawany_po_calych_slowach_nazwy(self) -> None:
        """Podciąg „test” (obraz `latest`, kontener `contest-api`) nie czyni kontenera środowiskiem testowym; całe słowa tak (A03-14)."""
        for nazwa, projekt_compose, oczekiwana in (
            ("api-1", "sklep-latest", WAZNOSC_PROJEKT), ("contest-api", "sklep", WAZNOSC_PROJEKT), ("attestation", None, WAZNOSC_PROJEKT),
            ("web-1", "sklep-test", WAZNOSC_NARZEDZIE), ("test_web", "sklep", WAZNOSC_NARZEDZIE), ("db-ci-1", "sklep", WAZNOSC_NARZEDZIE),
            ("web-1", "sklep.staging", WAZNOSC_NARZEDZIE), ("web-1", "sklep-przedsionek", WAZNOSC_NARZEDZIE),
        ):
            with self.subTest(nazwa=nazwa, projekt_compose=projekt_compose):
                self.assertEqual(opisy_uslug.opisz_kontener(nazwa, projekt_compose).waznosc, oczekiwana)

    def test_jednostki_staging_pod_dawna_i_nowa_nazwa_maja_ten_sam_opis(self) -> None:
        def opis(nazwa: str):
            return opisy_uslug.opisz_usluge(nazwa + ".service", "Techniczny opis angielski z jednostki")
        for dawna, nowa in (("danaco-nexus-przedsionek", "danaco-nexus-staging"), ("danaco-nexus-home-przedsionek", "danaco-nexus-home-staging"),
                            ("danaco-nexus-worker-przedsionek", "danaco-nexus-worker-staging")):
            self.assertEqual(opis(dawna), opis(nowa), nowa)
        self.assertIn("Wersja testowa (staging)", opis("danaco-nexus-worker-staging").tekst)
        self.assertEqual(opisy_uslug.opisz_usluge("nexus-one@staging.service").waznosc, opisy_uslug.opisz_usluge("nexus-one@przedsionek.service").waznosc)

    def test_katalog_uslugi_z_workingdirectory_i_execstart(self) -> None:
        self.assertEqual(uslugi.katalog_uslugi({"WorkingDirectory": "/danaco-nexus/danaco-projects/x/kod"}), "/danaco-nexus/danaco-projects/x/kod")
        self.assertEqual(uslugi.katalog_uslugi({"WorkingDirectory": "!/srv/app"}), "/srv/app")
        wiersz = "{ path=/usr/bin/node ; argv[]=/usr/bin/node /danaco-nexus/danaco-projects/danaco-nexus-1.0/environments/production/nexus/app/server.js ; ignore_errors=no }"
        self.assertEqual(uslugi.katalog_uslugi({"WorkingDirectory": "", "ExecStart": wiersz}), "/danaco-nexus/danaco-projects/danaco-nexus-1.0/environments/production/nexus/app/server.js")
        self.assertIsNone(uslugi.katalog_uslugi({"ExecStart": "{ path=/usr/bin/true ; argv[]=/usr/bin/true }"}))

    def test_poprawione_opisy_i_ważność(self) -> None:
        def opis(nazwa: str):
            return opisy_uslug.opisz_usluge(nazwa, "Techniczny opis angielski z jednostki")
        self.assertEqual(opis("danaco-nexus-build-safeguard.service").projekt, "nexus-2.0")
        self.assertIn("sieć będzie gotowa", opis("systemd-networkd-wait-online.service").tekst)
        self.assertIn("nieudany rozruch", opis("grub-initrd-fallback.service").tekst)
        self.assertIn("zegar", opis("sysstat.service").tekst)
        self.assertIn("zamykaniu", opis("unattended-upgrades.service").tekst)
        self.assertEqual(opis("danaco-kopia-zrzuty.service").waznosc, WAZNOSC_SYSTEM)
        for para in (("danaco-kosz-czysc", "danaco-kosze"), ("danaco-claude-code-najnowsza", "danaco-claude-code-pilnuj"), ("danaco-poczta-cert", "danaco-poczta-logi")):
            self.assertNotEqual(opis(para[0] + ".service").tekst, opis(para[1] + ".service").tekst)
        for nazwa in ("danaco-nexus-2-qdrant-staging", "danaco-nexus-2-postgres-ci", "danaco-nexus-przedsionek", "danaco-nexus-home-przedsionek", "danaco-nexus-2-runners-nft"):
            tekst = opis(nazwa + ".service").tekst
            self.assertNotIn("Techniczny", tekst, nazwa)
            self.assertEqual(tekst.count(". "), 0, nazwa)


if __name__ == "__main__":
    unittest.main()
