"""Soul Dungeon 進入點。"""

from __future__ import annotations

import pygame
import asyncio
import sys

from src.game import Game


async def main() -> None:
    game = Game()
    await game.run()
    if sys.platform != "emscripten":
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
