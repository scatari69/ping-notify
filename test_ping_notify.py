import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import ping_notify


class TestPingNotify(unittest.TestCase):
    def test_load_config_valid_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.json"
            p.write_text(
                json.dumps(
                    {
                        "hosts": ["1.1.1.1", {"name": "свитч подвал", "host": "192.168.1.10"}],
                        "interval_seconds": 30,
                    }
                ),
                encoding="utf-8",
            )
            cfg = ping_notify.load_config(p)
            self.assertEqual(
                cfg["hosts"],
                [("1.1.1.1", "1.1.1.1"), ("192.168.1.10", "свитч подвал (192.168.1.10)")],
            )
            self.assertEqual(cfg["interval_seconds"], 30)
            self.assertEqual(cfg["fail_threshold"], 3)
            self.assertEqual(cfg["discord_webhook"], "")

            p.write_text(json.dumps({"hosts": []}))
            with self.assertRaises(ValueError):
                ping_notify.load_config(p)

            p.write_text(json.dumps({"hosts": [{"name": "no-ip"}]}))
            with self.assertRaises(ValueError):
                ping_notify.load_config(p)

            p.write_text(json.dumps({"hosts": ["1.1.1.1"], "fail_threshold": 0}))
            with self.assertRaises(ValueError):
                ping_notify.load_config(p)

    def test_check_once_alerts_after_threshold_and_on_recovery(self):
        cfg = {
            "hosts": [("192.168.1.10", "свитч подвал (192.168.1.10)"), ("b.test", "b.test")],
            "timeout_seconds": 1,
            "fail_threshold": 3,
            "discord_webhook": "",
            "telegram": {},
        }
        fail_counts: dict[str, int] = {}

        with mock.patch("ping_notify.notify") as m_notify:
            # 2 misses then recovery -> no down alert, no recovery alert
            with mock.patch("ping_notify.is_host_up", side_effect=lambda h, t: h == "b.test"):
                ping_notify.check_once(cfg, fail_counts)
                ping_notify.check_once(cfg, fail_counts)
            self.assertEqual(m_notify.call_count, 0)
            with mock.patch("ping_notify.is_host_up", return_value=True):
                ping_notify.check_once(cfg, fail_counts)
            self.assertEqual(m_notify.call_count, 0)
            self.assertEqual(fail_counts, {})

            # 3 misses -> 1 down alert; 4th miss -> no duplicate
            with mock.patch("ping_notify.is_host_up", side_effect=lambda h, t: h == "b.test"):
                for _ in range(4):
                    ping_notify.check_once(cfg, fail_counts)
            self.assertEqual(m_notify.call_count, 1)
            self.assertEqual(m_notify.call_args[0][1], "Host unreachable: свитч подвал (192.168.1.10)")

            # Recovers -> 1 recovery alert, subsequent up checks stay silent
            with mock.patch("ping_notify.is_host_up", return_value=True):
                ping_notify.check_once(cfg, fail_counts)
                ping_notify.check_once(cfg, fail_counts)
            self.assertEqual(fail_counts, {})
            self.assertEqual(m_notify.call_count, 2)
            self.assertEqual(m_notify.call_args[0][1], "Host back online: свитч подвал (192.168.1.10)")

            # Goes down for 3 checks again -> alerts again
            with mock.patch("ping_notify.is_host_up", side_effect=lambda h, t: h == "b.test"):
                for _ in range(3):
                    ping_notify.check_once(cfg, fail_counts)
            self.assertEqual(m_notify.call_count, 3)

    def test_notify_sends_discord_and_telegram_and_survives_errors(self):
        cfg = {
            "discord_webhook": "https://discord.example/hook",
            "telegram": {"bot_token": "tok123", "chat_id": "999"},
        }
        calls = []

        def fake_post(url, payload, timeout=10):
            calls.append((url, payload))
            if "discord" in url:
                raise urllib.error.URLError("down")

        with mock.patch("ping_notify.post_json", side_effect=fake_post):
            ping_notify.notify(cfg, "Host unreachable: 1.2.3.4")

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], ("https://discord.example/hook", {"content": "Host unreachable: 1.2.3.4"}))
        self.assertEqual(
            calls[1],
            ("https://api.telegram.org/bottok123/sendMessage", {"chat_id": "999", "text": "Host unreachable: 1.2.3.4"}),
        )

    def test_is_host_up_localhost(self):
        self.assertTrue(ping_notify.is_host_up("127.0.0.1", timeout=1))


if __name__ == "__main__":
    unittest.main()
