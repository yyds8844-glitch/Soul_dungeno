"""純程式像素矩陣精靈生成器、受擊閃白工具與快取管理器（零外部圖片依賴）。"""

from __future__ import annotations

from typing import Mapping, Sequence

import pygame

ColorRGB = tuple[int, int, int]
ColorRGBA = tuple[int, int, int, int]
Palette = Mapping[str, ColorRGB | ColorRGBA | None]

# ==============================================================================
# 調色盤定義（經典深灰藍地牢石磚 ＋ 高對比霓虹亮色）
# ==============================================================================
PALETTE_PLAYER: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框深墨
    "w": (232, 240, 255),  # 盔甲亮銀
    "s": (162, 178, 206),  # 盔甲中鋼
    "d": (96, 112, 142),   # 盔甲暗部
    "b": (72, 164, 242),   # 披風亮藍
    "c": (42, 108, 184),   # 披風暗藍
    "v": (84, 255, 226),   # 霓虹青目鏡
    "p": (255, 76, 108),   # 頭盔紅翎
}

PALETTE_WEAPON: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框
    "w": (238, 246, 255),  # 銀刃／金屬亮邊
    "s": (168, 182, 206),  # 槍管鋼灰
    "d": (84, 96, 120),    # 深槍鐵
    "g": (142, 92, 54),    # 木質握把／護木
    "y": (246, 204, 78),   # 金黃飾條
    "n": (92, 242, 255),   # 霓虹青準星
    "r": (178, 26, 56),    # 吸血鬼刀暗紅
    "b": (255, 68, 108),   # 吸血鬼刀血光
    "x": (110, 18, 38),    # 吸血鬼刀深血影
}

PALETTE_CHARGER: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框
    "o": (255, 118, 66),   # 衝鋒怪烈焰橘
    "l": (255, 178, 92),   # 亮橘高光
    "d": (184, 58, 36),    # 暗紅橘陰影
    "w": (246, 238, 224),  # 骨角／利齒白
    "e": (255, 246, 98),   # 霓虹黃眼
    "r": (255, 56, 72),    # 怒口紅核
}

PALETTE_SHOOTER: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框
    "p": (196, 102, 255),  # 霓虹紫兜帽
    "d": (116, 48, 174),   # 暗紫斗篷
    "g": (106, 212, 92),   # 哥布林綠膚
    "l": (164, 244, 132),  # 綠膚高光
    "e": (255, 68, 184),   # 霓虹洋紅眼
}

PALETTE_SPREADER: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框
    "m": (255, 78, 148),   # 霓虹粉法袍邊
    "r": (168, 34, 88),    # 深緋紅飾帶
    "v": (46, 30, 68),     # 暗影長袍
    "d": (22, 14, 38),     # 虛空兜帽內影
    "e": (255, 232, 84),   # 霓虹黃雙瞳
    "c": (116, 246, 255),  # 魔力浮球青光
}

PALETTE_BOSS: dict[str, ColorRGB] = {
    "k": (10, 12, 20),     # 深黑外框
    "a": (70, 52, 112),    # 領主紫黑鎧甲
    "l": (116, 92, 168),   # 鎧甲亮邊
    "d": (40, 28, 70),     # 鎧甲暗影
    "r": (255, 62, 98),    # 深淵紅核心
    "p": (255, 134, 168),  # 核心粉白亮光
    "y": (255, 236, 94),   # 烈焰黃眼／王冠寶石
    "g": (214, 168, 56),   # 皇冠暗金
    "s": (184, 198, 224),  # 鋼角銀灰
}

PALETTE_DUNGEON: dict[str, ColorRGB] = {
    "0": (18, 23, 36),     # 石縫深灰藍
    "1": (26, 33, 48),     # 地板暗磚
    "2": (33, 42, 60),     # 地板中磚
    "3": (42, 53, 74),     # 地板亮邊
    "4": (30, 38, 55),     # 地板微異紋
    "5": (52, 64, 88),     # 石牆正面
    "6": (39, 49, 69),     # 石牆陰影
    "7": (78, 96, 128),    # 牆緣／鐵條亮面
    "8": (95, 114, 148),   # 鐵門外框
    "r": (176, 62, 82),    # 鎖門紅封鎖條
    "e": (255, 88, 118),   # 鎖門霓虹紅鎖芯
    "o": (14, 19, 30),     # 開門通道暗影
}

PALETTE_CHEST: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框
    "w": (146, 86, 46),    # 木箱中色
    "l": (188, 120, 68),   # 木紋亮部
    "d": (92, 52, 28),     # 木箱暗影
    "g": (244, 202, 74),   # 黃金包邊
    "y": (255, 240, 150),  # 金鎖高光
    "o": (30, 20, 16),     # 箱內暗處
    "c": (86, 236, 255),   # 寶物微光
}

PALETTE_PORTAL: dict[str, ColorRGB] = {
    "k": (18, 14, 34),     # 傳送門暗暈
    "d": (84, 52, 184),    # 深紫渦流
    "p": (144, 108, 255),  # 霓虹紫環
    "b": (86, 214, 255),   # 霓虹藍環
    "c": (168, 246, 255),  # 亮青內環
    "w": (244, 252, 255),  # 純白核心
}

PALETTE_PICKUP: dict[str, ColorRGB] = {
    "k": (14, 18, 28),     # 外框
    "r": (244, 62, 96),    # 血球紅
    "p": (255, 142, 168),  # 血球亮紅
    "x": (152, 26, 52),    # 血球暗影
    "b": (68, 186, 255),   # 護盾藍
    "c": (144, 238, 255),  # 護盾亮青
    "u": (34, 98, 166),    # 護盾暗藍
    "g": (244, 194, 58),   # 金幣金
    "y": (255, 238, 134),  # 金幣亮黃
    "m": (164, 114, 26),   # 金幣暗金
    "w": (255, 255, 255),  # 高光白
}

# ==============================================================================
# 像素字元矩陣（'.' 為完全透明）
# ==============================================================================
GRID_PLAYER_IDLE: tuple[str, ...] = (
    "......kkk.......",
    ".....kpppk......",
    "....kkwwwkk.....",
    "...kwwwwwwwk....",
    "...kwkkkkkwk....",
    "...kwkvvvkwk....",
    "...kswwwwssk....",
    "....kkssskk.....",
    "...kbbwwwbbk....",
    "..kbbkssskbbk...",
    "..kcbkssskcck...",
    "..kcckdddkcck...",
    "...kkdwwwdkk....",
    "....kdk.kdk.....",
    "....kdk.kdk.....",
    "....kkk.kkk.....",
)

GRID_PLAYER_WALK_0: tuple[str, ...] = (
    "................",
    "......kkk.......",
    ".....kpppk......",
    "....kkwwwkk.....",
    "...kwwwwwwwk....",
    "...kwkkkkkwk....",
    "...kwkvvvkwk....",
    "...kswwwwssk....",
    "....kkssskk.....",
    "..kbbbwwwbbk....",
    ".kbbbkssskbbk...",
    ".kccbkdddkcck...",
    "..kkkdwwwdkk....",
    "...kdk...kdk....",
    "..kdk.....kdk...",
    "..kkk.....kkk...",
)

GRID_PLAYER_WALK_1: tuple[str, ...] = (
    "......kkk.......",
    ".....kpppk......",
    "....kkwwwkk.....",
    "...kwwwwwwwk....",
    "...kwkkkkkwk....",
    "...kwkvvvkwk....",
    "...kswwwwssk....",
    "....kkssskk.....",
    "...kbbwwwbbk....",
    "..kbbkssskbbk...",
    "..kcbkssskcck...",
    "...kckdddkck....",
    "....kdwwwdk.....",
    "....kdk.kkk.....",
    "....kdk.........",
    "....kkk.........",
)

GRID_WEAPON_PISTOL: tuple[str, ...] = (
    "................",
    "................",
    "................",
    "................",
    "....kkkkkkkk....",
    "...kwwwwwwwnk...",
    "...ksssssssdk...",
    "...kddddddddk...",
    "...kddkkddkkk...",
    "...kggk.kk......",
    "..kggk..........",
    "..kggk..........",
    "..kkkk..........",
    "................",
    "................",
    "................",
)

GRID_WEAPON_RIFLE: tuple[str, ...] = (
    "................",
    "................",
    "................",
    "................",
    "......kkkk......",
    ".kkkkkkkkkkkkkk.",
    "kddwwwwwwysssssk",
    "kddssssssddddkkk",
    "kggdddddddsk....",
    ".kkddkdkddk.....",
    "..kggk.kddk.....",
    "..kkkk..kdk.....",
    "........kkk.....",
    "................",
    "................",
    "................",
)

GRID_WEAPON_SHOTGUN: tuple[str, ...] = (
    "................",
    "................",
    "................",
    "................",
    "....kkkkkkkkkkk.",
    ".kkkwwwwwwwwwwsk",
    "kgggssssssssssdk",
    "kggkddgggggddkkk",
    "kggkddkkkkk.....",
    "kggkk...........",
    ".kkk............",
    "................",
    "................",
    "................",
    "................",
    "................",
)

GRID_WEAPON_VAMPIRE_BLADE: tuple[str, ...] = (
    "................",
    "................",
    "................",
    "................",
    "......kkkkkkkk..",
    "....kkwwwwwwwwk.",
    "...krkwwbbbbwwkk",
    "kxxkrkssrrrrwwsk",
    "krrkkkddxxxxssdk",
    "kxxkrkddddddddk.",
    "...krkkkkkkkkk..",
    "....kk..........",
    "................",
    "................",
    "................",
    "................",
)

GRID_ENEMY_CHARGER_0: tuple[str, ...] = (
    "................",
    "..kk........kk..",
    ".kwwk.kkkk.kwwk.",
    "..kwwkllllkwwk..",
    "...kllllllllk...",
    "..kllooooooolk..",
    "..klokkoookklk..",
    "..klokeoookelk..",
    ".klooooooooooolk",
    ".kooddrrrrddook.",
    ".koodkwwwwkddok.",
    "..kddddddddddk..",
    "...kddk..kddk...",
    "...kdk....kdk...",
    "...kkk....kkk...",
    "................",
)

GRID_ENEMY_CHARGER_1: tuple[str, ...] = (
    "................",
    "................",
    ".kk..........kk.",
    "kwwk..kkkk..kwwk",
    ".kwwkllllllkwwk.",
    "..kllooooooolk..",
    ".klokkooookkolk.",
    ".klokeooooekolk.",
    "kloooooooooooolk",
    "koodddrrrrdddook",
    "kooddkwwwwkddook",
    ".kddddddddddddk.",
    "..kddk....kddk..",
    ".kdk........kdk.",
    ".kkk........kkk.",
    "................",
)

GRID_ENEMY_SHOOTER_0: tuple[str, ...] = (
    "................",
    ".....kkkkkk.....",
    "....kppppppk....",
    "...kppddddppk...",
    ".kkkpggggggpkkk.",
    "kggkpglgglgpkggk",
    ".kkkpgeggegpkkk.",
    "....kpggggpk....",
    "....kkddddkk....",
    "...kppppppppk...",
    "..kppdppppdppk..",
    "..kdkddddddkdk..",
    "...kkddddddkk...",
    "....kgk..kgk....",
    "....kkk..kkk....",
    "................",
)

GRID_ENEMY_SHOOTER_1: tuple[str, ...] = (
    "................",
    "................",
    ".....kkkkkk.....",
    "....kppppppk....",
    "...kppddddppk...",
    ".kkkpggggggpkkk.",
    "kggkpglgglgpkggk",
    ".kkkpgeggegpkkk.",
    "....kpggggpk....",
    "...kppddddppk...",
    "..kppppppppppk..",
    "..kdkddddddkdk..",
    "...kkddddddkk...",
    "...kgk....kgk...",
    "...kkk....kkk...",
    "................",
)

GRID_ENEMY_SPREADER_0: tuple[str, ...] = (
    "......kkkk......",
    ".....kmmmmk.....",
    "....kmrrrrmk....",
    "...kmrvvvvrmk...",
    "..kmrvddddvrmk..",
    "..krvdeddedvrk..",
    "..krvvddddvvrk..",
    "...krvvvvvvrk...",
    "..kmmrvvvvrmmk..",
    ".kmvvrrmmrrvvmk.",
    ".kckvvvvvvvvkck.",
    "..kkvvvmmvvvkk..",
    "...kvvvmmvvvk...",
    "...kvkvvvvkvk...",
    "...kk.k..k.kk...",
    "................",
)

GRID_ENEMY_SPREADER_1: tuple[str, ...] = (
    ".....kkkkkk.....",
    "....kmrrrrmk....",
    "...kmrvvvvrmk...",
    "..kmrvddddvrmk..",
    "..krvdeddedvrk..",
    "..krvvddddvvrk..",
    "...krvvvvvvrk...",
    "..kmmrvvvvrmmk..",
    ".kckvrrmmrrvkck.",
    ".kccvvvvvvvvcck.",
    "..kkvvvmmvvvkk..",
    "...kvvvmmvvvk...",
    "..kvkvvvvvvkvk..",
    "..kk.kk..kk.kk..",
    "................",
    "................",
)

GRID_BOSS_0: tuple[str, ...] = (
    "..kk........................kk..",
    ".kssk........kk..kk........kssk.",
    ".ksssk....kkggyg.gyggkk....ksssk",
    "..ksssk..kggyyggggyyggk..ksssk..",
    "...kssskkggggggggggggggkksssk...",
    "....ksskaallllllllllllaakssk....",
    ".....kkaallaaaaaaaaaallaakk.....",
    ".....kaaaaddddddddddddaaaak.....",
    "....kaaaadkkyykddkyykkdaaaak....",
    "....kaaaadkyyykddkyyykdaaaak....",
    "....kaddddkkyykddkyykkddddak....",
    "....kaddddddddddddddddddddak....",
    "...kklaaadddrrddddrrdddaaaldk...",
    "..klllaaaaadrrddddrrdaaaaalllk..",
    ".kllaaaaaaaadddddddaaaaaaaallk..",
    "kllaaaddlaaaakkkkkkaaaalddaallk.",
    "kaaaadllaaaaakrrrrkaaaaalldaaaak",
    "kaaaadllaaaakrrpprrkaaaalldaaaak",
    "kaddddaaaaakrrpppprrkaaaaaddddak",
    "kaddddaaaaakrrpppprrkaaaaaddddak",
    ".kddddaaaaakrrrpprrrkaaaaaddddk.",
    ".kddkaaaaaadkrrrrrrkdaaaaaakddk.",
    "..kk.kaddddddkkkkkkddddddak.kk..",
    ".....kaddddggggggggggddddak.....",
    ".....kaaaaadggyggyggdaaaaak.....",
    ".....kadddddaaaaaaaadddddak.....",
    "....kadddaaaaddddddaaaadddak....",
    "....kadddaaaakddddkaaaadddak....",
    "....kadddddk.kdkkdk.kdddddak....",
    "....kaddddk...kkkk...kddddak....",
    "....kdddddk..........kdddddk....",
    "....kkkkkkk..........kkkkkkk....",
)

GRID_BOSS_1: tuple[str, ...] = (
    ".kk..........................kk.",
    "kssk.........kk..kk.........kssk",
    "ksssk.....kkggyg.gyggkk....ksssk",
    ".ksssk...kggyyggggyyggk...ksssk.",
    "..ksssk.kggggggggggggggk.ksssk..",
    "...kssskaallllllllllllaaksssk...",
    "....kkkaallaaaaaaaaaallaakkk....",
    ".....kaaaaddddddddddddaaaak.....",
    "....kaaaadkkyykddkyykkdaaaak....",
    "....kaaaadkyyykddkyyykdaaaak....",
    "....kaddddkkyykddkyykkddddak....",
    "....kaddddddddddddddddddddak....",
    "...kklaaadddppddddppdddaaalkk...",
    "..klllaaaaadppddddppdaaaaalllk..",
    ".kllaaaaaaaadddddddaaaaaaaallk..",
    "kllaaaddlaaaakkkkkkaaaalddaallk.",
    "kaaaadllaaaaakppppkaaaaalldaaaak",
    "kaaaadllaaaakppyypprkaaaalldaaak",
    "kaddddaaaaakppyyyyppkaaaaaddddak",
    "kaddddaaaaakppyyyyppkaaaaaddddak",
    ".kddddaaaaakrrpyyprrkaaaaaddddk.",
    ".kddkaaaaaadkrrrrrrkdaaaaaakddk.",
    "..kk.kaddddddkkkkkkddddddak.kk..",
    ".....kaddddggggggggggddddak.....",
    ".....kaaaaadggyyyyggdaaaaak.....",
    ".....kadddddaaaaaaaadddddak.....",
    "....kadddaaaaddddddaaaadddak....",
    "...kadddaaaaakddddkaaaaadddak...",
    "...kadddddk..kdkkdk..kdddddak...",
    "...kaddddk....kkkk....kddddak...",
    "...kdddddk............kdddddk...",
    "...kkkkkkk............kkkkkkk...",
)

GRID_TILE_FLOOR_0: tuple[str, ...] = (
    "0000000000000000",
    "0333333003333330",
    "0322222003222220",
    "0322222003224220",
    "0322422003222220",
    "0222221002222210",
    "0111111001111110",
    "0000000000000000",
    "3330033333300333",
    "2220032222200322",
    "2220032242200322",
    "2420032222200322",
    "2220032222200322",
    "2210022222100222",
    "1110011111100111",
    "0000000000000000",
)

GRID_TILE_FLOOR_1: tuple[str, ...] = (
    "0000000000000000",
    "0333333003333330",
    "0322422003222220",
    "0324122003222220",
    "0322222003242220",
    "0222221002224210",
    "0111111001111110",
    "0000000000000000",
    "3330033333300333",
    "2220032222200322",
    "2220032012200322",
    "2220032202200342",
    "2420032222200322",
    "2210022222100222",
    "1110011111100111",
    "0000000000000000",
)

GRID_TILE_WALL: tuple[str, ...] = (
    "0000000000000000",
    "0111111111111110",
    "0101111111101110",
    "0111111111111110",
    "7777777777777777",
    "5555555005555555",
    "5555555005555555",
    "5556555005555655",
    "6666666006666666",
    "0000000000000000",
    "5550055555500555",
    "5550055555500555",
    "5650055655500555",
    "6660066666600666",
    "1110011111100111",
    "0000000000000000",
)

GRID_TILE_DOOR_LOCKED: tuple[str, ...] = (
    "0888888888888880",
    "8777777777777778",
    "8708008008008078",
    "8707007007007078",
    "8707007007007078",
    "87070rrrrrr07078",
    "87070reerer07078",
    "87070reeeer07078",
    "87070reerer07078",
    "87070rrrrrr07078",
    "8707007007007078",
    "8707007007007078",
    "8707007007007078",
    "8708008008008078",
    "8777777777777778",
    "0888888888888880",
)

GRID_TILE_DOOR_OPEN: tuple[str, ...] = (
    "8770oooooooo0778",
    "8700o111111o0078",
    "870oo122221oo078",
    "870oo122221oo078",
    "870oo124221oo078",
    "870oo122221oo078",
    "870oo122421oo078",
    "870oo122221oo078",
    "870oo122221oo078",
    "870oo122221oo078",
    "870oo124221oo078",
    "870oo122221oo078",
    "870oo122221oo078",
    "870oo122221oo078",
    "8700o111111o0078",
    "8770oooooooo0778",
)

GRID_CHEST_CLOSED: tuple[str, ...] = (
    "................",
    "................",
    "..kkkkkkkkkkkk..",
    ".kggggggggggggk.",
    ".kgyllwwwwllygk.",
    ".kgllwwwwwwllgk.",
    ".kggwwwwwwwwggk.",
    ".kgggggyygggggk.",
    ".kddddgyygddddk.",
    ".kgwwdggggdwwgk.",
    ".kgwwddddddwwgk.",
    ".kgwwwwwwwwwwgk.",
    ".kgddddddddddgk.",
    ".kggggggggggggk.",
    "..kkkkkkkkkkkk..",
    "................",
)

GRID_CHEST_OPEN: tuple[str, ...] = (
    "..kkkkkkkkkkkk..",
    ".kggggggggggggk.",
    ".kgyllwwwwllygk.",
    ".kgddddddddddgk.",
    ".kkkkkkkkkkkkkk.",
    ".kgooccccccoogk.",
    ".kgoccyccyccogk.",
    ".kgggggyygggggk.",
    ".kddddgyygddddk.",
    ".kgwwdggggdwwgk.",
    ".kgwwddddddwwgk.",
    ".kgwwwwwwwwwwgk.",
    ".kgddddddddddgk.",
    ".kggggggggggggk.",
    "..kkkkkkkkkkkk..",
    "................",
)

GRID_PORTAL_0: tuple[str, ...] = (
    "....kkkkkkkk....",
    "..kkddddddddkk..",
    ".kddppppppppddk.",
    ".kdppbbbbbbppdk.",
    "kdpbbccccccbbpdk",
    "kdpbcwwwwwwcbpdk",
    "kdpbcwccccwcbpdk",
    "kdpbcwcwwcwcbpdk",
    "kdpbcwcwwcwcbpdk",
    "kdpbcwccccwcbpdk",
    "kdpbcwwwwwwcbpdk",
    "kdpbbccccccbbpdk",
    ".kdppbbbbbbppdk.",
    ".kddppppppppddk.",
    "..kkddddddddkk..",
    "....kkkkkkkk....",
)

GRID_PORTAL_1: tuple[str, ...] = (
    "....kkkkkkkk....",
    "..kkppppppppkk..",
    ".kppbbbbbbbbppk.",
    ".kpbpccccccpbpk.",
    "kpbcwwwwwwwwcbpk",
    "kpbcwccccccwcbpk",
    "kpbcwcwwwwcwcbpk",
    "kpbcwcwccwcwcbpk",
    "kpbcwcwccwcwcbpk",
    "kpbcwcwwwwcwcbpk",
    "kpbcwccccccwcbpk",
    "kpbcwwwwwwwwcbpk",
    ".kpbpccccccpbpk.",
    ".kppbbbbbbbbppk.",
    "..kkppppppppkk..",
    "....kkkkkkkk....",
)

GRID_PICKUP_HP: tuple[str, ...] = (
    "...kkkk...",
    ".kkrrrrkk.",
    ".krpwwrrk.",
    "krpwwrrrrk",
    "krprrrrrxk",
    "krrrrrrrxk",
    "krrrrrrxxk",
    ".krrrrxxk.",
    ".kkxxxxkk.",
    "...kkkk...",
)

GRID_PICKUP_SHIELD: tuple[str, ...] = (
    ".kkkkkkkk.",
    "kcccccccck",
    "kcwwbbbbck",
    "kcwbbbbbuk",
    "kcbbbbbbuk",
    "kbbbbbbbuk",
    ".kbbbbbuk.",
    "..kbbbuk..",
    "...kuuk...",
    "....kk....",
)

GRID_PICKUP_COIN: tuple[str, ...] = (
    "..kkkkkk..",
    ".kggggggk.",
    "kgwyyyyggk",
    "kgwyggyggk",
    "kggyggyggk",
    "kggyggygmk",
    "kggyyyygmk",
    "kggggggmmk",
    ".kmmmmmmk.",
    "..kkkkkk..",
)

# ==============================================================================
# 統一精靈規格註冊表：(字元矩陣, 調色盤, 預期寬高)
# ==============================================================================
SPRITE_SPECS: dict[str, tuple[tuple[str, ...], Palette, tuple[int, int]]] = {
    # 玩家（騎士：待機 + 走路 2 幀）
    "player_idle": (GRID_PLAYER_IDLE, PALETTE_PLAYER, (16, 16)),
    "player_walk_0": (GRID_PLAYER_WALK_0, PALETTE_PLAYER, (16, 16)),
    "player_walk_1": (GRID_PLAYER_WALK_1, PALETTE_PLAYER, (16, 16)),
    # 4 把手持武器
    "weapon_pistol": (GRID_WEAPON_PISTOL, PALETTE_WEAPON, (16, 16)),
    "weapon_rifle": (GRID_WEAPON_RIFLE, PALETTE_WEAPON, (16, 16)),
    "weapon_shotgun": (GRID_WEAPON_SHOTGUN, PALETTE_WEAPON, (16, 16)),
    "weapon_vampire_blade": (GRID_WEAPON_VAMPIRE_BLADE, PALETTE_WEAPON, (16, 16)),
    # 3 種小怪（各 2 幀）
    "enemy_charger_0": (GRID_ENEMY_CHARGER_0, PALETTE_CHARGER, (16, 16)),
    "enemy_charger_1": (GRID_ENEMY_CHARGER_1, PALETTE_CHARGER, (16, 16)),
    "enemy_shooter_0": (GRID_ENEMY_SHOOTER_0, PALETTE_SHOOTER, (16, 16)),
    "enemy_shooter_1": (GRID_ENEMY_SHOOTER_1, PALETTE_SHOOTER, (16, 16)),
    "enemy_spreader_0": (GRID_ENEMY_SPREADER_0, PALETTE_SPREADER, (16, 16)),
    "enemy_spreader_1": (GRID_ENEMY_SPREADER_1, PALETTE_SPREADER, (16, 16)),
    # Boss（32x32 地牢領主，2 幀）
    "boss_0": (GRID_BOSS_0, PALETTE_BOSS, (32, 32)),
    "boss_1": (GRID_BOSS_1, PALETTE_BOSS, (32, 32)),
    # 場景磚塊與互動物件（16x16）
    "tile_floor_0": (GRID_TILE_FLOOR_0, PALETTE_DUNGEON, (16, 16)),
    "tile_floor_1": (GRID_TILE_FLOOR_1, PALETTE_DUNGEON, (16, 16)),
    "tile_wall": (GRID_TILE_WALL, PALETTE_DUNGEON, (16, 16)),
    "tile_door_locked": (GRID_TILE_DOOR_LOCKED, PALETTE_DUNGEON, (16, 16)),
    "tile_door_open": (GRID_TILE_DOOR_OPEN, PALETTE_DUNGEON, (16, 16)),
    "chest_closed": (GRID_CHEST_CLOSED, PALETTE_CHEST, (16, 16)),
    "chest_open": (GRID_CHEST_OPEN, PALETTE_CHEST, (16, 16)),
    "portal_0": (GRID_PORTAL_0, PALETTE_PORTAL, (16, 16)),
    "portal_1": (GRID_PORTAL_1, PALETTE_PORTAL, (16, 16)),
    # 掉落物（10x10）
    "pickup_hp": (GRID_PICKUP_HP, PALETTE_PICKUP, (10, 10)),
    "pickup_shield": (GRID_PICKUP_SHIELD, PALETTE_PICKUP, (10, 10)),
    "pickup_coin": (GRID_PICKUP_COIN, PALETTE_PICKUP, (10, 10)),
}

# 預渲染霓虹子彈規格：(形狀, 尺寸, 主霓虹色, 白芯色)
BULLET_SPECS: dict[str, tuple[str, int, ColorRGB, ColorRGB]] = {
    "bullet_player": ("orb", 10, (92, 242, 255), (255, 255, 255)),
    "bullet_pistol": ("orb", 10, (92, 242, 255), (255, 255, 255)),
    "bullet_rifle": ("diamond", 10, (255, 232, 78), (255, 255, 255)),
    "bullet_shotgun": ("orb", 10, (255, 148, 56), (255, 255, 255)),
    "bullet_enemy_red": ("orb", 12, (255, 76, 86), (255, 244, 246)),
    "bullet_enemy_purple": ("diamond", 12, (226, 78, 255), (255, 246, 255)),
    "bullet_boss_ring": ("orb", 14, (192, 84, 255), (255, 248, 255)),
    "bullet_boss_fan": ("diamond", 14, (255, 60, 128), (255, 244, 248)),
    "bullet_boss_spiral": ("diamond", 14, (58, 255, 198), (246, 255, 252)),
}


# ==============================================================================
# 共用繪製與轉換輔助函式
# ==============================================================================
def _maybe_convert_alpha(surface: pygame.Surface) -> pygame.Surface:
    """若視窗已建立則呼叫 convert_alpha() 加速；無視窗測試環境直接回傳原物件。"""
    if pygame.display.get_surface() is not None:
        return surface.convert_alpha()
    return surface


def validate_grid(
    grid: Sequence[str],
    palette: Palette,
    name: str = "<grid>",
    expected_size: tuple[int, int] | None = None,
) -> tuple[int, int]:
    """驗證字元矩陣非空、每列等長且無未知色碼；合法時回傳 (width, height)。"""
    if not grid:
        raise ValueError(f"精靈 '{name}' 不可為空矩陣。")

    height = len(grid)
    width = len(grid[0])
    if width == 0:
        raise ValueError(f"精靈 '{name}' 第 0 列為空字串。")

    for row_idx, row in enumerate(grid):
        if len(row) != width:
            raise ValueError(
                f"精靈 '{name}' 第 {row_idx} 列長度不一致："
                f"預期 {width}，實際 {len(row)}。"
            )
        for col_idx, ch in enumerate(row):
            if ch == ".":
                continue
            if ch not in palette:
                raise ValueError(
                    f"精靈 '{name}' 於 ({col_idx}, {row_idx}) 出現未知色碼 '{ch}'。"
                )

    if expected_size is not None and (width, height) != expected_size:
        raise ValueError(
            f"精靈 '{name}' 尺寸不符：預期 {expected_size}，實際 {(width, height)}。"
        )
    return width, height


def build_surface(
    grid: Sequence[str],
    palette: Palette,
    scale: int = 1,
) -> pygame.Surface:
    """將字元矩陣與調色盤轉為帶透明通道的 pygame.Surface。"""
    width, height = validate_grid(grid, palette)
    surface = pygame.Surface((width, height), pygame.SRCALPHA)

    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            if ch == ".":
                continue
            color = palette[ch]
            if color is None:
                continue
            surface.set_at((x, y), color)

    if scale > 1:
        surface = pygame.transform.scale(surface, (width * scale, height * scale))
    return _maybe_convert_alpha(surface)


def make_flash_surface(
    surface: pygame.Surface,
    color: ColorRGB = (255, 255, 255),
) -> pygame.Surface:
    """將精靈所有非透明像素轉為純白（或指定色），保留原透明度供受擊閃白用。"""
    width, height = surface.get_size()
    flashed = pygame.Surface((width, height), pygame.SRCALPHA)
    r, g, b = color

    for y in range(height):
        for x in range(width):
            alpha = surface.get_at((x, y)).a
            if alpha > 0:
                flashed.set_at((x, y), (r, g, b, alpha))
    return _maybe_convert_alpha(flashed)


def make_bullet_surface(
    shape: str,
    size: int,
    glow_color: ColorRGB,
    core_color: ColorRGB = (255, 255, 255),
) -> pygame.Surface:
    """預渲染帶外暈與白芯的高對比霓虹圓點／菱形子彈 Surface。"""
    s = max(6, int(size))
    surf = pygame.Surface((s, s), pygame.SRCALPHA)
    cx = (s - 1) * 0.5
    cy = (s - 1) * 0.5
    max_r = s * 0.5
    gr, gg, gb = glow_color
    cr, cg, cb = core_color

    for y in range(s):
        for x in range(s):
            dx = abs(x - cx)
            dy = abs(y - cy)
            if shape == "diamond":
                dist = (dx + dy) / max_r
            else:
                dist = ((dx * dx + dy * dy) ** 0.5) / max_r

            if dist > 1.0:
                continue
            if dist <= 0.36:
                surf.set_at((x, y), (cr, cg, cb, 255))
            elif dist <= 0.68:
                surf.set_at((x, y), (gr, gg, gb, 255))
            else:
                fade = max(0.0, 1.0 - (dist - 0.68) / 0.32)
                alpha = int(45 + 150 * fade)
                surf.set_at((x, y), (gr, gg, gb, alpha))

    return _maybe_convert_alpha(surf)


# ==============================================================================
# SpriteManager：集中生成、翻轉快取與受擊閃白快取
# ==============================================================================
class SpriteManager:
    """於 pygame.init() 後呼叫 load() 一次建立並快取全遊戲精靈。"""

    def __init__(self) -> None:
        self._base: dict[str, pygame.Surface] = {}
        self._flipped: dict[str, pygame.Surface] = {}
        self._flashed: dict[str, pygame.Surface] = {}
        self._flipped_flashed: dict[str, pygame.Surface] = {}
        self.loaded: bool = False

    def load(self) -> None:
        """生成並快取所有像素矩陣精靈、霓虹子彈、水平翻轉與受擊閃白版本。"""
        self._base.clear()
        self._flipped.clear()
        self._flashed.clear()
        self._flipped_flashed.clear()

        for name, (grid, palette, expected_size) in SPRITE_SPECS.items():
            validate_grid(grid, palette, name=name, expected_size=expected_size)
            self._base[name] = build_surface(grid, palette)

        for name, (shape, size, glow_color, core_color) in BULLET_SPECS.items():
            self._base[name] = make_bullet_surface(
                shape=shape,
                size=size,
                glow_color=glow_color,
                core_color=core_color,
            )

        # 預先快取翻轉與閃白版本，避免戰鬥中即時計算
        for name, surf in self._base.items():
            flipped = _maybe_convert_alpha(pygame.transform.flip(surf, True, False))
            self._flipped[name] = flipped

            if not name.startswith(("tile_", "bullet_")):
                flashed = make_flash_surface(surf)
                self._flashed[name] = flashed
                self._flipped_flashed[name] = _maybe_convert_alpha(
                    pygame.transform.flip(flashed, True, False)
                )

        self.loaded = True

    def get(
        self,
        name: str,
        flip: bool = False,
        flash: bool = False,
    ) -> pygame.Surface:
        """取得已快取精靈；支援水平翻轉與受擊閃白。"""
        if not self.loaded:
            self.load()

        if name not in self._base:
            raise KeyError(f"找不到精靈名稱：'{name}'")

        if not flip and not flash:
            return self._base[name]

        if flip and not flash:
            cached = self._flipped.get(name)
            if cached is None:
                cached = _maybe_convert_alpha(
                    pygame.transform.flip(self._base[name], True, False)
                )
                self._flipped[name] = cached
            return cached

        if not flip and flash:
            cached = self._flashed.get(name)
            if cached is None:
                cached = make_flash_surface(self._base[name])
                self._flashed[name] = cached
            return cached

        cached = self._flipped_flashed.get(name)
        if cached is None:
            flashed = self.get(name, flip=False, flash=True)
            cached = _maybe_convert_alpha(pygame.transform.flip(flashed, True, False))
            self._flipped_flashed[name] = cached
        return cached

    def has(self, name: str) -> bool:
        """檢查精靈是否存在。"""
        if not self.loaded:
            self.load()
        return name in self._base

    def names(self) -> tuple[str, ...]:
        """回傳所有已註冊精靈名稱。"""
        if not self.loaded:
            self.load()
        return tuple(self._base.keys())


# 相容 ARCHITECTURE.md 中可能引用的別名
SpriteBank = SpriteManager


# ==============================================================================
# 簡易自我檢查（不開視窗即可驗證所有矩陣尺寸、色碼、翻轉與閃白快取）
# ==============================================================================
if __name__ == "__main__":
    for sprite_name, (grid_data, pal, exp_size) in SPRITE_SPECS.items():
        w, h = validate_grid(grid_data, pal, name=sprite_name, expected_size=exp_size)
        assert (w, h) == exp_size

    pygame.init()
    try:
        manager = SpriteManager()
        manager.load()

        total_expected = len(SPRITE_SPECS) + len(BULLET_SPECS)
        assert len(manager.names()) == total_expected

        for sprite_name, (_, _, exp_size) in SPRITE_SPECS.items():
            base_surf = manager.get(sprite_name)
            flip_surf = manager.get(sprite_name, flip=True)
            flash_surf = manager.get(sprite_name, flash=True)
            both_surf = manager.get(sprite_name, flip=True, flash=True)
            assert base_surf.get_size() == exp_size
            assert flip_surf.get_size() == exp_size
            assert flash_surf.get_size() == exp_size
            assert both_surf.get_size() == exp_size

        for bullet_name, (_, b_size, _, _) in BULLET_SPECS.items():
            b_surf = manager.get(bullet_name)
            assert b_surf.get_size() == (b_size, b_size)

        print(
            f"sprites.py self-check OK: "
            f"{len(SPRITE_SPECS)} grid sprites + {len(BULLET_SPECS)} neon bullets verified."
        )
    finally:
        pygame.quit()