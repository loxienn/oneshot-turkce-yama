import os
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
STEAM_GAMES = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
STEAM_GAMES = STEAM_GAMES / "Steam" / "steamapps" / "common"

CLASSIC_GAME = Path(os.environ.get("ONESHOT_CLASSIC_GAME", STEAM_GAMES / "OneShot"))
WME_GAME = Path(os.environ.get("ONESHOT_WME_GAME", STEAM_GAMES / "OneShot World Machine Edition"))
CLASSIC_PATCH = WORKSPACE / "Turkce-Yama-Dosyalari" / "Normal-OneShot"
