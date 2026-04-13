import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.sync_google_cookies import build_remote_write_command, render_account_env


class RenderAccountEnvTests(unittest.TestCase):
    def test_preserves_api_key_and_updates_cookie_fields(self) -> None:
        existing = (
            "API_KEY=abc123\n"
            "ACCOUNT_INDEX=0\n"
            "SECURE_1PSID=old-psid\n"
            "SECURE_1PSIDTS=old-psidts\n"
        )

        updated = render_account_env(
            existing,
            psid="new-psid",
            psidts="new-psidts",
            account_index=2,
        )

        self.assertEqual(
            updated,
            (
                "API_KEY=abc123\n"
                "ACCOUNT_INDEX=2\n"
                "SECURE_1PSID=new-psid\n"
                "SECURE_1PSIDTS=new-psidts\n"
            ),
        )

    def test_creates_missing_fields_with_empty_api_key(self) -> None:
        updated = render_account_env(
            "",
            psid="fresh-psid",
            psidts="fresh-psidts",
            account_index=2,
        )

        self.assertEqual(
            updated,
            (
                "API_KEY=\n"
                "ACCOUNT_INDEX=2\n"
                "SECURE_1PSID=fresh-psid\n"
                "SECURE_1PSIDTS=fresh-psidts\n"
            ),
        )

    def test_remote_write_command_embeds_rendered_content(self) -> None:
        command = build_remote_write_command(
            "/tmp/account1.env",
            "API_KEY=\nACCOUNT_INDEX=2\nSECURE_1PSID=abc\nSECURE_1PSIDTS=def\n",
        )

        self.assertIn('Path("/tmp/account1.env")', command)
        self.assertIn("write_text(", command)
        self.assertIn("SECURE_1PSIDTS=def", command)
        self.assertNotIn("sys.stdin.read()", command)


if __name__ == "__main__":
    unittest.main()
