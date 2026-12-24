"""Soul Dungeon 進入點。"""

from __future__ import annotations

import sys

from src.game import Game


def main() -> None:
    game = Game()
    game.run()
    sys.exit(0)


if __name__ == "__main__":
    main()
