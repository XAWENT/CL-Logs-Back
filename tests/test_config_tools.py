import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ConfigToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp.name) / "server_config.env"
        self.generated_dir = ROOT / "deploy" / "generated"

    def tearDown(self):
        if self.generated_dir.exists():
            for path in self.generated_dir.iterdir():
                path.unlink()
            self.generated_dir.rmdir()
        self.temp.cleanup()

    def _env(self, valid=True):
        values = {
            "CL_LOGS_DOMAIN": "logs.cl-logs.example",
            "APP_SECRET": "test-secret-with-more-than-thirty-two-characters",
            "DATA_ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
            "SMTP_EMAIL": "sender@cl-logs.test",
            "SMTP_PASSWORD": "yandex-app-password-for-tests",
            "CL_LOGS_DATA_DIR": str(Path(self.temp.name) / "data"),
        }
        if not valid:
            values["APP_SECRET"] = "CHANGE_ME"
        self.config_path.write_text(
            "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["CL_LOGS_CONFIG_FILE"] = str(self.config_path)
        env["CL_LOGS_DB_PATH"] = ""
        return env

    def test_check_config_accepts_complete_config_without_printing_secrets(self):
        env = self._env()
        result = subprocess.run(
            [sys.executable, "scripts/check_config.py"], cwd=ROOT, env=env,
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Яндекс SMTP задан", result.stdout)
        self.assertIn("cl_logs.sqlite3", result.stdout)
        self.assertNotIn("yandex-app-password-for-tests", result.stdout)
        self.assertNotIn("test-secret-with-more-than-thirty-two-characters", result.stdout)

    def test_check_config_rejects_placeholder_secret(self):
        result = subprocess.run(
            [sys.executable, "scripts/check_config.py"], cwd=ROOT, env=self._env(valid=False),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("APP_SECRET", result.stdout)

    def test_blank_database_override_uses_data_directory_default(self):
        env = self._env()
        result = subprocess.run(
            [sys.executable, "-c", "from config import Config; print(Config.DB_PATH)"],
            cwd=ROOT, env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = Path(self.temp.name) / "data" / "cl_logs.sqlite3"
        self.assertEqual(Path(result.stdout.strip()), expected)

    def test_database_override_may_point_to_existing_data_directory(self):
        env = self._env()
        data_dir = Path(self.temp.name) / "data"
        data_dir.mkdir(parents=True)
        env["CL_LOGS_DB_PATH"] = str(data_dir)
        result = subprocess.run(
            [sys.executable, "-c", "from config import Config; print(Config.DB_PATH)"],
            cwd=ROOT, env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = data_dir / "cl_logs.sqlite3"
        self.assertEqual(Path(result.stdout.strip()), expected)

    def test_nginx_generator_uses_the_central_domain(self):
        result = subprocess.run(
            [sys.executable, "scripts/render_nginx.py"], cwd=ROOT, env=self._env(),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        https_config = (self.generated_dir / "nginx.conf").read_text(encoding="utf-8")
        bootstrap_config = (self.generated_dir / "nginx-http-bootstrap.conf").read_text(encoding="utf-8")
        self.assertIn("server_name logs.cl-logs.example;", https_config)
        self.assertIn("/etc/letsencrypt/live/logs.cl-logs.example/fullchain.pem", https_config)
        self.assertIn("server_name logs.cl-logs.example;", bootstrap_config)
        self.assertNotIn("{{DOMAIN}}", https_config)


if __name__ == "__main__":
    unittest.main()
