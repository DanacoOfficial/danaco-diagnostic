# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rozpoznawanie poleceń asystenta: odczyt czy zmiana, serwer docelowy i opisy kroków."""

import unittest

from danaco_diagnostic.assistant_commands import etykiety_kroku, liczba_polecen, opis_kroku, polecenie_zmienia, serwer_polecenia

SERWERY = ("danaco-nexus", "danaco-server")


class TestRozpoznaniaZmian(unittest.TestCase):
    def test_odczyty_stanu_nie_sa_zmianami(self) -> None:
        for polecenie in (
            "sudo journalctl -u danaco-diagnostic -n 50 --no-pager", "systemctl status caddy.service", "sudo systemctl list-units --failed", "df -h && free -m",
            "cat /etc/fstab | grep danaco-users", "journalctl -n 5 2>&1 | tail -3", "ps aux | grep -v grep | head", "docker ps -a", "docker logs --tail 50 kontener",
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

    def test_polecenia_odczytu_z_opcjami_zmieniajacymi_sa_zmianami(self) -> None:
        zmiany = {
            "ip": ("ip link set wg0 down", "ip addr add 10.0.0.1/24 dev eth0", "ip route del default", "ip neigh flush all", "ip route replace default via 1.1.1.1",
                   "ip addr change 10.0.0.1/24 dev eth0", "ssh danaco-server \"ip link set wg0 down\"", "sudo ip -6 route add ::/0 dev eth0"),
            "hostname": ("hostname nowa-nazwa", "sudo hostname -F /etc/hostname"),
            "date": ("date -s '2026-01-01 12:00'", "date --set=12:00", "date 010112002026"),
            "journalctl": ("journalctl --vacuum-size=100M", "journalctl --vacuum-time=2d", "journalctl --rotate", "journalctl --flush"),
            "dmesg": ("dmesg -c", "dmesg -C", "dmesg -cT", "dmesg --clear", "dmesg --read-clear"),
            "ethtool": ("ethtool -s eth0 speed 100 duplex full", "ethtool -K eth0 tso off", "ethtool -G eth0 rx 512"),
            "smartctl": ("smartctl -t short /dev/sda", "smartctl -s off /dev/sda", "smartctl --test=long /dev/sda"),
            "git config": ("git config user.name Jan", "git config --global user.email a@b.pl", "git config --unset user.name"),
            "git branch": ("git branch -d stara", "git branch -D stara", "git branch nowa", "git branch -m a b"),
            "sort": ("sort -o wynik.txt dane.txt", "sort --output=wynik.txt dane.txt"),
            "awk": ("awk 'BEGIN{system(\"rm /x\")}'", "awk '{print > \"plik\"}' dane", "awk '{print | \"sh\"}' dane", "awk -f program.awk dane", "awk 'BEGIN{\"id\" | getline x}'"),
            "podstawienie": ("echo `id`", "echo $(rm /x)", "cat <(sudo reboot)"),
        }
        for rodzina, polecenia in zmiany.items():
            for polecenie in polecenia:
                self.assertTrue(polecenie_zmienia(polecenie), f"{rodzina}: {polecenie}")

    def test_te_same_polecenia_w_odczycie_nie_sa_zmianami(self) -> None:
        for polecenie in (
            "ip addr", "ip -s link", "ip route show", "hostname", "hostname -f", "date", "date +%s", "date -u", "date -d 'yesterday'", "journalctl -u x -n 5", "journalctl --since today",
            "dmesg", "dmesg -T", "ethtool eth0", "ethtool -S eth0", "smartctl -a /dev/sda", "smartctl -H /dev/sda", "git config user.name", "git config --get a.b", "git config --list",
            "git branch", "git branch -a", "git branch --show-current", "git branch --contains abc", "sort plik", "sort -u -k2 plik", "awk '{print $1}' plik", "awk -F: '{print $1,$3}' /etc/passwd",
        ):
            self.assertFalse(polecenie_zmienia(polecenie), polecenie)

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

    def test_liczba_polecen_w_lancuchu_takze_zdalnym(self) -> None:
        self.assertEqual([liczba_polecen(p) for p in ("rm x", "rm x; grep a b", "a && b || c", "cat a | grep b", "ssh danaco-server 'rm x'", "ssh danaco-server 'rm x; ls'", "sudo rm x")], [1, 2, 3, 2, 1, 2, 1])

    def test_etykiety_krokow(self) -> None:
        self.assertEqual(etykiety_kroku("sudo journalctl -u x", SERWERY), "Sprawdzam dzienniki")
        self.assertEqual(etykiety_kroku("ssh danaco-server 'sudo journalctl -u x'", SERWERY), "Sprawdzam dzienniki")
        self.assertEqual(etykiety_kroku("sudo systemctl restart x", SERWERY), "Uruchamiam ponownie usługę")
        self.assertEqual(etykiety_kroku("docker restart x", SERWERY), "Uruchamiam ponownie kontener")
        self.assertEqual(etykiety_kroku("sed -i s/a/b/ /etc/x", SERWERY), "Zmieniam konfigurację")
        self.assertEqual(etykiety_kroku("rm x", SERWERY), "Wprowadzam zmianę w systemie")
        self.assertEqual(etykiety_kroku("df -h", SERWERY), "Sprawdzam dyski")
        self.assertEqual(etykiety_kroku("nieznany-odczyt", SERWERY), "Wprowadzam zmianę w systemie")

    def test_opisy_narzedzi(self) -> None:
        self.assertEqual(opis_kroku("Read", {"file_path": "/etc/fstab"}), ("Czytam plik", "/etc/fstab"))
        self.assertEqual(opis_kroku("Edit", {"file_path": "/etc/x"})[0], "Zapisuję plik")
        self.assertEqual(opis_kroku("Grep", {"pattern": "błąd"})[1], "błąd")
        self.assertEqual(opis_kroku("WebSearch", {"query": "caddy 502"}), ("Szukam w internecie", "caddy 502"))
        self.assertEqual(opis_kroku("Nieznane", None), ("Sprawdzam", ""))
        self.assertEqual(opis_kroku("ToolSearch", {"query": "select:mcp__danaco-programy__opis"}), ("Ładuję narzędzia", ""))
        self.assertEqual(opis_kroku("mcp__danaco-programs__opis", {"nazwa": "ssh"}), ("Czytam opis programu", "ssh"))
        self.assertEqual(opis_kroku("mcp__danaco-programs__uruchom", {"polecenie": "ffmpeg9 -i a.mov"})[0], "Uruchamiam program Danaco")
        self.assertEqual(opis_kroku("mcp__danaco-programs__nowe", {})[0], "Korzystam z katalogu programów")
        # Dawna nazwa serwera MCP (przed zmianą 11.10.2026) nadal daje czytelne kroki w starych rozmowach.
        self.assertEqual(opis_kroku("mcp__danaco-programy__opis", {"nazwa": "ssh"}), ("Czytam opis programu", "ssh"))
        self.assertEqual(opis_kroku("Bash", {"command": "uptime"}, SERWERY)[1], "uptime")


if __name__ == "__main__":
    unittest.main()
