#!/usr/bin/env python3
"""Generate ready-to-use Nginx configs using CL_LOGS_DOMAIN from server_config.env."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from config import Config  # noqa: E402
except RuntimeError as exc:
    print(f"ОШИБКА: {exc}")
    raise SystemExit(2)


def main() -> int:
    if Config.CONFIG_FILE is None:
        print("ОШИБКА: сначала создайте server_config.env из server_config.env.example")
        return 2
    try:
        Config.validate_domain()
    except RuntimeError as exc:
        print(f"ОШИБКА: {exc}")
        return 2

    replacements = {
        "{{DOMAIN}}": Config.PUBLIC_DOMAIN,
        "{{UPSTREAM_PORT}}": "8042",
        "{{MAX_BODY}}": f"{max(1, (Config.MAX_CONTENT_LENGTH + 1023) // 1024)}k",
    }
    output_dir = ROOT / "deploy" / "generated"
    output_dir.mkdir(parents=True, exist_ok=True)

    for source_name, target_name in (
        ("nginx.conf.template", "nginx.conf"),
        ("nginx-http-bootstrap.conf.template", "nginx-http-bootstrap.conf"),
    ):
        source = ROOT / "deploy" / "templates" / source_name
        content = source.read_text(encoding="utf-8")
        for token, value in replacements.items():
            content = content.replace(token, value)
        target = output_dir / target_name
        target.write_text(content, encoding="utf-8")
        target.chmod(0o640)
        print(f"Создано: {target.relative_to(ROOT)}")

    print(f"Домен: {Config.PUBLIC_DOMAIN}")
    print("Секреты в сгенерированные Nginx-файлы не копируются.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
