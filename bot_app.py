"""Compatibility launcher. The Telegram bot now lives in ../bot/bot.py."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "bot" / "bot.py"), run_name="__main__")
