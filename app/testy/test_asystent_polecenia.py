"""Rozpoznawanie poleceń asystenta: odczyt czy zmiana, serwer docelowy i opisy kroków."""

import unittest

from danaco_diagnostic.asystent_polecenia import etykiety_kroku, opis_kroku, polecenie_zmienia, serwer_polecenia

SERWERY = ("danaco-nexus", "danaco-server")


class TestRozpoznaniaZmian(unittest.TestCase):
    def test_odczyty_stanu_nie_sa_zmianami(self) -> None:
        for polecenie in (
            "sudo journalctl -u danaco-diagnostic -n 50 --no-pager", "systemctl status caddy.service", "sudo systemctl list-units --failed", "df -h && free -m",
            "cat /etc/fstab | grep danaco-user", "journalctl -n 5 2>&1 | tail -3", "ps aux | grep -v grep | head", "docker ps -a", "docker logs --tail 50 kontener",
            "docker compose ps", "sed -n 1,5p /etc/hosts", "find /var/log -name '*.log' -mtime -1", "curl -s -o /dev/null -w '%{http_code}' https://x.pl",
            "ip -s link", "ss -tlnp", "git -C /x status", "caddy validate --config /etc/caddy/Caddyfile", "jq '.serwery' /run/x/stan.json", "cd /var/log && ls -la",
            "timeout 20 ssh -o BatchMode=yes danaco-server 'sudo journalctl -n 5 --no-pager | tail'", "echo gotowe > /dev/null", "uname -a; uptime",
        ):
            self.assertFalse(polecenie_zmienia(polecenie), polecenie)

    def test_zmiany_i_nieznane_polecenia_sa_zmianami(self) -> None:
        for polecenie in (
            "sudo systemctl restart caddy", "systemctl daemon-reload", "echo x > /etc/plik", "echo x >> plik", "cat a | tee /etc/b", "sed -i 's/a/b/' /etc/c", "rm -rf /tmp/x",
            "docker restart kontener", "docker compose up -d", "apt-get install foo", "find / -name x -delete", "curl -X POST https://x", "curl -o plik https://x",
            "ssh danaco-server 'sudo systemctl restart x'", "ssh -p 22 admin@danaco-server rm /x", "unknown-program --flaga", "ls; rm x", "caddy reload", "cp a b", "mv a b",
            "mount /dev/sdb1 /mnt", "sudo -u postgres psql -c 'drop table x'", "ufw allow 22", "iptables -A INPUT -j DROP", "'niedomknięty cudzysłów", "",
        ):
            self.assertTrue(polecenie_zmienia(polecenie), polecenie)

    def test_przekierowanie_stderr_i_dev_null_nie_jest_zapisem(self) -> None:
        self.assertFalse(polecenie_zmienia("ls /x 2>/dev/null"))
        self.assertFalse(polecenie_zmienia("ls /x 2>&1"))
        self.assertTrue(polecenie_zmienia("ls /x 2> blad.txt"))


class TestSerweraIOpisow(unittest.TestCase):
    def test_serwer_z_ssh(self) -> None:
        self.assertEqual(serwer_polecenia("ssh danaco-server hostname", SERWERY), "danaco-server")
        self.assertEqual(serwer_polecenia("timeout 20 ssh -o ConnectTimeout=5 -p 22 admin@danaco-server 'sudo df -h'", SERWERY), "danaco-server")
        self.assertEqual(serwer_polecenia("ssh -i klucz obcy.example.pl uptime", SERWERY), "obcy.example.pl")
        self.assertIsNone(serwer_polecenia("sudo journalctl -n 5", SERWERY))
        self.assertIsNone(serwer_polecenia("", SERWERY))

    def test_etykiety_krokow(self) -> None:
        self.assertEqual(etykiety_kroku("sudo journalctl -u x", SERWERY), ("Sprawdzam dzienniki", "Sprawdzam dzienniki"))
        self.assertEqual(etykiety_kroku("ssh danaco-server 'sudo journalctl -u x'", SERWERY), ("Sprawdzam dzienniki", "Sprawdzam dzienniki na serwerze danaco-server"))
        self.assertEqual(etykiety_kroku("sudo systemctl restart x", SERWERY)[0], "Uruchamiam ponownie usługę")
        self.assertEqual(etykiety_kroku("docker restart x", SERWERY)[0], "Uruchamiam ponownie kontener")
        self.assertEqual(etykiety_kroku("sed -i s/a/b/ /etc/x", SERWERY)[0], "Zmieniam konfigurację")
        self.assertEqual(etykiety_kroku("rm x", SERWERY)[0], "Wprowadzam zmianę w systemie")
        self.assertEqual(etykiety_kroku("df -h", SERWERY)[1], "Sprawdzam miejsce na dyskach")
        self.assertEqual(etykiety_kroku("nieznany-odczyt", SERWERY)[0], "Wprowadzam zmianę w systemie")

    def test_opisy_narzedzi(self) -> None:
        self.assertEqual(opis_kroku("Read", {"file_path": "/etc/fstab"}), ("Czytam plik", "Czytam pliki", "/etc/fstab"))
        self.assertEqual(opis_kroku("Edit", {"file_path": "/etc/x"})[:2], ("Zapisuję plik", "Zmieniam plik"))
        self.assertEqual(opis_kroku("Grep", {"pattern": "błąd"})[2], "błąd")
        self.assertEqual(opis_kroku("WebSearch", {"query": "caddy 502"})[:3], ("Szukam w internecie", "Szukam informacji w internecie", "caddy 502"))
        self.assertEqual(opis_kroku("Nieznane", None), ("Sprawdzam", "Sprawdzam", ""))
        self.assertEqual(opis_kroku("ToolSearch", {"query": "select:mcp__danaco-programy__opis"}), ("Ładuję narzędzia", "", ""))
        self.assertEqual(opis_kroku("mcp__danaco-programy__opis", {"nazwa": "ssh"}), ("Czytam opis programu", "Czytam opis programu", "ssh"))
        self.assertEqual(opis_kroku("mcp__danaco-programy__uruchom", {"polecenie": "ffmpeg9 -i a.mov"})[0], "Uruchamiam program Danaco")
        self.assertEqual(opis_kroku("mcp__danaco-programy__nowe", {})[0], "Korzystam z katalogu programów")
        self.assertEqual(opis_kroku("Bash", {"command": "uptime"}, SERWERY)[2], "uptime")


if __name__ == "__main__":
    unittest.main()
