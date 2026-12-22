"""Desktop-only bootstrap; original game and firmware sources stay unchanged."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent


def configure_font(ui):
    if not any(Path(path).is_file() for path in ui.FONT_FILES):
        ui.FONT_FILES=(str(ROOT/'fonts/NotoSansCJKtc-Regular.otf'),*ui.FONT_FILES)
        ui.font.cache_clear()


def main():
    args=sys.argv[1:]
    wifi=bool(args and args[0]=='--wifi')
    if wifi:
        import taiko_game as game
        ui=game
        sys.argv=['taiko_game.py',*args[1:]]
    else:
        import ble_game as game
        ui=game.ui
        sys.argv=['ble_game.py','--dual',*args]
    configure_font(ui)
    game.main()


if __name__=='__main__': main()
