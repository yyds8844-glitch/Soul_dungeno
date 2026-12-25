"""純程式像素矩陣精靈生成器、受擊閃白工具與快取管理器（零外部圖片依賴）。"""

from __future__ import annotations

from typing import Mapping, Sequence

import pygame

ColorRGB = tuple[int, int, int]
ColorRGBA = tuple[int, int, int, int]
Palette = Mapping[str, ColorRGB | ColorRGBA | None]

# ==============================================================================
# 調色盤定義（經典深灰藍地牢石磚 ＋ 高對比霓虹亮色 ＋ 冰霜／熔岩多生態）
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
    "p": (174, 88, 255),   # 虛空／靈魂紫光
    "c": (108, 246, 255),  # 靈魂青焰
    "f": (255, 108, 186),  # 法姆粉紅酒液
    "h": (255, 102, 46),   # 地獄烈焰酒
    "m": (222, 198, 128),  # 竹簡棕黃
    "t": (132, 102, 54),   # 竹簡深邊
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
    "e": (96, 224, 128),   # 彈藥箱霓虹綠
    "d": (46, 122, 68),    # 彈藥箱暗綠
}

# --- 2F 冰霜洞窟調色盤 ---
PALETTE_FROST_DUNGEON: dict[str, ColorRGB] = {
    "0": (14, 28, 50),     # 深冰裂縫
    "1": (20, 42, 70),     # 暗冰磚
    "2": (28, 58, 94),     # 中冰面
    "3": (44, 86, 128),    # 冰面反光
    "4": (118, 180, 218),  # 薄雪層
    "5": (182, 230, 252),  # 亮積雪／冰錐
    "6": (232, 250, 255),  # 雪頂高光
    "7": (34, 72, 114),    # 冰岩暗面
    "8": (62, 128, 186),   # 冰柱暗稜
    "9": (136, 216, 250),  # 冰柱亮稜
}

PALETTE_FROST_CHARGER: dict[str, ColorRGB] = {
    "k": (12, 22, 42),     # 深藍墨框
    "w": (228, 246, 255),  # 雪白毛皮
    "l": (166, 216, 246),  # 冰藍毛皮中色
    "d": (86, 138, 184),   # 冰影暗部
    "c": (108, 234, 255),  # 銳利冰角／冰爪
    "e": (255, 86, 152),   # 高對比赤紅眼
    "b": (42, 82, 128),    # 暗冰腹甲
}

PALETTE_FROST_SHOOTER: dict[str, ColorRGB] = {
    "k": (12, 22, 42),     # 外框
    "i": (146, 228, 255),  # 冰晶尖盔亮面
    "w": (232, 252, 255),  # 冰晶高光
    "b": (52, 118, 186),   # 寒冰斗篷亮藍
    "d": (28, 64, 118),    # 斗篷深藍
    "f": (184, 224, 244),  # 霜白面甲
    "e": (96, 255, 240),   # 霓虹冰青眼
}

PALETTE_FROST_SPREADER: dict[str, ColorRGB] = {
    "k": (12, 22, 42),     # 外框
    "w": (236, 252, 255),  # 冰冠高光
    "c": (108, 236, 255),  # 冰靈青光
    "b": (58, 146, 218),   # 冰袍中藍
    "d": (26, 62, 116),    # 寒霧深藍
    "v": (16, 30, 62),     # 兜帽內影
    "e": (255, 240, 120),  # 亮黃法瞳
    "p": (196, 134, 255),  # 冰晶浮球紫光
}

PALETTE_BOSS_FROST: dict[str, ColorRGB] = {
    "k": (10, 20, 40),     # 深藍墨框
    "w": (234, 252, 255),  # 冰晶極亮光
    "i": (152, 228, 255),  # 冰甲亮面
    "m": (82, 162, 222),   # 冰甲中藍
    "d": (38, 84, 140),    # 冰甲暗部
    "v": (20, 42, 76),     # 面甲內影
    "c": (64, 242, 255),   # 冰核青光
    "p": (224, 96, 255),   # 狂暴紫電光
    "e": (255, 246, 180),  # 眼芯高光
}

# --- 3F 熔岩遺跡調色盤 ---
PALETTE_MAGMA_DUNGEON: dict[str, ColorRGB] = {
    "0": (18, 10, 14),     # 焦黑石縫
    "1": (30, 18, 22),     # 暗玄武岩
    "2": (42, 25, 30),     # 中玄武岩
    "3": (62, 38, 42),     # 岩面高光
    "4": (92, 56, 56),     # 焦岩亮脊
    "5": (156, 38, 18),    # 深紅熔岩邊
    "6": (238, 86, 26),    # 炙熱岩漿橘
    "7": (255, 168, 46),   # 烈焰黃橘
    "8": (255, 236, 126),  # 白熱岩漿芯
}

PALETTE_MAGMA_CHARGER: dict[str, ColorRGB] = {
    "k": (20, 8, 12),      # 焦黑外框
    "o": (66, 38, 42),     # 黑曜石甲
    "d": (40, 22, 26),     # 暗岩影
    "h": (104, 62, 62),    # 岩脊亮邊
    "r": (236, 68, 24),    # 熔岩裂脈紅
    "f": (255, 152, 38),   # 烈焰橘
    "y": (255, 236, 112),  # 灼黃魔眼／角尖
}

PALETTE_MAGMA_SHOOTER: dict[str, ColorRGB] = {
    "k": (20, 8, 12),      # 外框
    "r": (204, 52, 36),    # 炎魔赤膚
    "l": (248, 108, 52),   # 赤膚亮面
    "d": (118, 26, 24),    # 赤膚暗部
    "o": (52, 28, 32),     # 焦黑護肩／魔角
    "f": (255, 148, 38),   # 胸口火核橘
    "y": (255, 232, 92),   # 烈焰黃眼
    "w": (255, 248, 198),  # 白熱眼芯
}

PALETTE_MAGMA_SPREADER: dict[str, ColorRGB] = {
    "k": (20, 8, 12),      # 外框
    "o": (58, 32, 38),     # 焦黑祭司袍
    "d": (32, 16, 22),     # 袍影
    "r": (212, 48, 26),    # 緋紅飾帶
    "f": (255, 134, 34),   # 火焰冠／浮火球
    "y": (255, 236, 110),  # 烈焰雙眼／火芯
    "v": (20, 10, 16),     # 兜帽深影
}

PALETTE_BOSS_MAGMA: dict[str, ColorRGB] = {
    "k": (18, 7, 10),      # 焦黑外框
    "h": (114, 70, 68),    # 黑曜石亮稜
    "o": (72, 42, 46),     # 黑曜石中灰紅
    "d": (40, 22, 28),     # 黑曜石暗影
    "r": (224, 54, 20),    # 深紅熔岩
    "f": (255, 136, 34),   # 烈焰橘
    "y": (255, 226, 94),   # 熔爐金黃
    "w": (255, 250, 204),  # 白熱核心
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

GRID_PICKUP_AMMO: tuple[str, ...] = (
    "..kkkkkk..",
    ".keeeeeek.",
    "kewyyyywek",
    "kewyggydek",
    "kegggggdek",
    "keddddddek",
    "kegyyyydek",
    "keddddddek",
    ".kddddddk.",
    "..kkkkkk..",
)

GRID_CRATE: tuple[str, ...] = (
    "kkkkkkkkkkkkkkkk",
    "kllllllllllllllk",
    "klwwwwwwwwwwwwdk",
    "klwddwwwwwwddwdk",
    "klwwddwwwwddwwdk",
    "klwwwddwwddwwwdk",
    "klwwwwddddwwwwdk",
    "klwwwwwwwwwwwwdk",
    "klwwwwddddwwwwdk",
    "klwwwddwwddwwwdk",
    "klwwddwwwwddwwdk",
    "klwddwwwwwwddwdk",
    "klwwwwwwwwwwwwdk",
    "kddddddddddddddk",
    "kddddddddddddddk",
    "kkkkkkkkkkkkkkkk",
)

GRID_TILE_PILLAR: tuple[str, ...] = (
    "0077777777777700",
    "0777777777777770",
    "0755555555555570",
    "0755577557755560",
    "0755555555555560",
    "0755655555565560",
    "0755655555565560",
    "0755655555565560",
    "0755655555565560",
    "0755555555555560",
    "0755566666655560",
    "0666666666666660",
    "0666666666666660",
    "0066666666666600",
    "0000000000000000",
    "0000000000000000",
)

GRID_WEAPON_SOUL_REAPER: tuple[str, ...] = (
    "........kkkkkk..",
    "......kkcccccck.",
    ".....kcwwppppppk",
    "....kccwpppppppk",
    "....kcwppkkkpppk",
    ".....kkpk..kkpk.",
    "......kpk...kk..",
    ".....kppk.......",
    "....kddk........",
    "...kddk.........",
    "..kddk..........",
    ".kddk...........",
    "kggk............",
    "kggk............",
    "kkk.............",
    "................",
)

GRID_WEAPON_VOID_PULSE: tuple[str, ...] = (
    "................",
    "................",
    "................",
    "......kkkkkk....",
    ".kkkkkkkkkkkkkk.",
    "kppwwwwccccccppk",
    "kppddddppppppkkk",
    "kddppppddddsk...",
    ".kkddkdkddk.....",
    "..kppk.kddk.....",
    "..kkkk..kdk.....",
    "........kkk.....",
    "................",
    "................",
    "................",
    "................",
)

GRID_WEAPON_FAMS_WINE: tuple[str, ...] = (
    "................",
    ".........kkkkkk.",
    "........kyyyyyyk",
    ".......kywffffyk",
    ".......kywfhffyk",
    ".......kyffhhfyk",
    "........kyffyyk.",
    ".........kkyyk..",
    "..........kyk...",
    "..........kyk...",
    "......k...kyk...",
    ".....kyk..kyk...",
    "....kkkk.kyyyk..",
    "........kyyyyyk.",
    "........kkkkkkk.",
    "................",
)

GRID_WEAPON_ANALECTS_OF_CONFUCIUS: tuple[str, ...] = (
    "................",
    "................",
    "..kkkkkkkkkkkk..",
    ".kymtmmtmmtmmwk.",
    ".kymrmmtmmrmmwk.",
    ".kymtmmtmmtmmwk.",
    ".kymtmmrmmtmmwk.",
    ".kymtmmtmmtmmwk.",
    ".kymrrmtmmtmmwk.",
    ".kymtmmtmmrrmwk.",
    ".kymtmmtmmtmmwk.",
    ".kymrmmtmmtmmwk.",
    ".kymtmmtmmtmmwk.",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
)

# ==============================================================================
# 2F 冰霜洞窟：瓦片（16x16）、原創小怪（16x16 x 2 幀）、冰霜巨像（32x32 + 拳）
# ==============================================================================
GRID_FROST_FLOOR_0: tuple[str, ...] = (
    "0000000000000000",
    "0222222002222220",
    "0222232002223320",
    "0222332002233220",
    "0223322002332220",
    "0222221002222210",
    "0111111001111110",
    "0000000000000000",
    "2220022222200222",
    "2320022223200232",
    "3320022233200332",
    "2220022332200222",
    "2220023322200222",
    "2210022222100221",
    "1110011111100111",
    "0000000000000000",
)

GRID_FROST_FLOOR_1: tuple[str, ...] = (
    "0000000000000000",
    "0665542002222220",
    "0655442002223220",
    "0544222002203220",
    "0422222002220220",
    "0222221002222010",
    "0111111001111110",
    "0000000000000000",
    "2220022222200456",
    "2220022032200455",
    "2220022203200244",
    "2220022220200222",
    "2220022202200222",
    "2210022222100221",
    "1110011111100111",
    "0000000000000000",
)

GRID_FROST_WALL: tuple[str, ...] = (
    "0666666666666660",
    "6555555555555556",
    "5555565555655555",
    "4445554444554444",
    "0444440444440440",
    "7777777777777777",
    "7256577565775657",
    "7256527565275657",
    "7225227565225627",
    "7125217252122527",
    "7115117252111517",
    "7111117151111117",
    "7111117111111117",
    "1111111111111111",
    "0111111111111110",
    "0000000000000000",
)

GRID_FROST_PILLAR: tuple[str, ...] = (
    "0222222002222220",
    "2222220602222222",
    "2222209680222222",
    "2222099688022222",
    "2220969688802222",
    "2220999688802222",
    "2220999688802222",
    "2220969688802222",
    "2220999688802222",
    "2220999688802222",
    "2204999688840222",
    "2055499688455022",
    "2045549684554022",
    "2200444044400222",
    "2222000000022222",
    "0000000000000000",
)

GRID_FROST_CHARGER_0: tuple[str, ...] = (
    "................",
    "..k..........k..",
    ".kck..kkkk..kck.",
    ".kcckkwwwwkkcck.",
    "..kckwwwwwwkck..",
    "..kwwkwwwwkwwk..",
    ".kwwwkekkekwwwk.",
    ".kwwlwwwwwwlwwk.",
    "kwwllbbbbbbllwwk",
    "kclllkwwwwkllclk",
    "kckllddddddllkck",
    ".kkddllllllddkk.",
    "...kddk..kddk...",
    "...kck....kck...",
    "...kkk....kkk...",
    "................",
)

GRID_FROST_CHARGER_1: tuple[str, ...] = (
    "................",
    "................",
    ".k............k.",
    "kck...kkkk...kck",
    "kcckkkwwwwkkkcck",
    ".kckwwwwwwwwkck.",
    "kwwwkkekkekkwwwk",
    "kwwllwwwwwwllwwk",
    "kclllbbbbbblllck",
    "kckllkwwwwkllkck",
    ".kkddddddddddkk.",
    "..kddllllllddk..",
    "..kddk....kddk..",
    ".kck........kck.",
    ".kkk........kkk.",
    "................",
)

GRID_FROST_SHOOTER_0: tuple[str, ...] = (
    ".......kk.......",
    "......kwwk......",
    ".....kwiwik.....",
    "....kwiibiwk....",
    "...kwiikkkiiwk..",
    "...kifkeekfik...",
    "...kiffffffik...",
    "....kkbbbbkk....",
    "..kkbbbbbbbbkk..",
    ".kbbdbbbbbbdwbk.",
    ".kddkddddddkddk.",
    "..kkdbbbbbbdik..",
    "...kddddddddk...",
    "....kdk..kdk....",
    "....kkk..kkk....",
    "................",
)

GRID_FROST_SHOOTER_1: tuple[str, ...] = (
    "................",
    ".......kk.......",
    "......kwwk......",
    ".....kwiwik.....",
    "....kwiibiwk....",
    "...kwiikkkiiwk..",
    "...kifkeekfik...",
    "...kiffffffik...",
    "..kkbbbbbbbbkk..",
    ".kbbdbbbbbbdwbk.",
    ".kddkddddddkddk.",
    "..kkdbbbbbbdik..",
    "...kddddddddk...",
    "...kdk....kdk...",
    "...kkk....kkk...",
    "................",
)

GRID_FROST_SPREADER_0: tuple[str, ...] = (
    "....k..kk..k....",
    "...kwkkwwkkwk...",
    "...kccwwwwcck...",
    "..kccvvvvvvcck..",
    "..kcvvevvevvck..",
    "..kcvvvvvvvvck..",
    "...kccbbbbcck...",
    ".kk.kbbbbbbk.kk.",
    "kppkbbccccbbkppk",
    ".kk.kbbccbbk.kk.",
    "...kdbbbbbbdk...",
    "...kddbbbbddk...",
    "...kd.kddk.dk...",
    "......k..k......",
    "................",
    "................",
)

GRID_FROST_SPREADER_1: tuple[str, ...] = (
    "................",
    "....k..kk..k....",
    "...kwkkwwkkwk...",
    "...kccwwwwcck...",
    "..kccvvvvvvcck..",
    "..kcvvevvevvck..",
    "..kcvvvvvvvvck..",
    ".kk.kccbbcck.kk.",
    "kppkbbbbbbbbkppk",
    "kppkbbccccbbkppk",
    ".kk.kdbbbbdk.kk.",
    "...kddbbbbddk...",
    "..kdd.kddk.ddk..",
    "..kk...kk...kk..",
    "................",
    "................",
)

GRID_BOSS_FROST_0: tuple[str, ...] = (
    "..............kkkk..............",
    ".............kwwwwk.............",
    "......kk....kwiiiiwk....kk......",
    ".....kwwk...kwimmiwk...kwwk.....",
    "....kwiiwk.kwimmmmiwk.kwiiwk....",
    "....kwimwikkwimmmmiwkkwimwik....",
    "...kwimmmiwkiiiiiiiiwkimmmiwk...",
    "...kwimmmmiwkkkkkkkkwimmmmiwk...",
    "....kddmmmikvvvvvvvvkimmdddk....",
    "...kkiiimmmkvccccccvkmmmiiikk...",
    "..kwwiiimmmkvecvvcevkmmmiiiwwk..",
    ".kwiiiiimmmkvvvvvvvvkmmiiiiiwwk.",
    "kwiiimmmmmmmkkkkkkkkmmmmmmmiiiwk",
    "kwimmmmmmmmmddddddddmmmmmmmmmmik",
    "kimmddmmmmmmimmiimmimmmmmmddmmik",
    "kdddddmmmmikkkkkkkkkkimmmmdddddk",
    ".kddddmmmmikcccccccckimmmmddddk.",
    ".kddddmmmiikccwwwwcckiimmmddddk.",
    "..kdddmmmiikccwccwcckiimmmdddk..",
    "..kdddmmmiikccwwwwcckiimmmdddk..",
    "...kddmmmmikcccccccckimmmmddk...",
    "...kddmmmmikkkkkkkkkkimmmmddk...",
    "....kddmmmmmmmiiiimmmmmmmddk....",
    ".....kddmmmmmmddddmmmmmmddk.....",
    "......kddmmmmmddddmmmmmddk......",
    ".......kddmmmmddddmmmmddk.......",
    "........kddmmmddddmmmddk........",
    ".........kddmmddddmmddk.........",
    "..........kddmddddmddk..........",
    "...........kddddddddk...........",
    "............kddiiddk............",
    ".............kkkkkk.............",
)

GRID_BOSS_FROST_1: tuple[str, ...] = (
    ".............kkkkkk.............",
    "............kwwwwwwk............",
    ".....kk....kwiiiiiiwk....kk.....",
    "....kwwk...kwimmmmiwk...kwwk....",
    "...kwiiwk.kwimmmmmmiwk.kwiiwk...",
    "...kwimwikkwimmmmmmiwkkwimwik...",
    "..kwimmmiwkiiiiiiiiiiwkimmmiwk..",
    "...kwimmmmiwkkkkkkkkwimmmmiwk...",
    "....kddmmmikvvvvvvvvkimmdddk....",
    "...kkiiimmmkvppppppvkmmmiiikk...",
    "..kwwiiimmmkvepvvpevkmmmiiiwwk..",
    ".kwiiiiimmmkvvvvvvvvkmmiiiiiwwk.",
    "kwiiimmmmmmmkkkkkkkkmmmmmmmiiiwk",
    "kwimmmppmmmmddddddddmmmmppmmmmik",
    "kimmppmmmmmmimmiimmimmmmmmppmmik",
    "kdddddmmmmikkkkkkkkkkimmmmdddddk",
    ".kddddmmmmikppppppppkimmmmddddk.",
    ".kddddmmmiikppwwwwppkiimmmddddk.",
    "..kdddmmmiikppwppwppkiimmmdddk..",
    "..kdddmmmiikppwwwwppkiimmmdddk..",
    "...kddmmmmikppppppppkimmmmddk...",
    "...kddmmmmikkkkkkkkkkimmmmddk...",
    "....kddmmmmmmmpippmmmmmmmddk....",
    ".....kddmmmmmmppppmmmmmmddk.....",
    "......kddmmmmmddddmmmmmddk......",
    ".......kddmmmmddddmmmmddk.......",
    "........kddmmmddddmmmddk........",
    ".........kddmmddddmmddk.........",
    "..........kddmddddmddk..........",
    "...........kddddddddk...........",
    "............kddppddk............",
    ".............kkkkkk.............",
)

GRID_BOSS_FROST_FIST: tuple[str, ...] = (
    "..kkkkkk..",
    ".kwwiiiik.",
    "kwiiimmmik",
    "kwiimmmddk",
    "kwiimmmddk",
    "kwimmmdddk",
    ".kimmdddk.",
    "..kmmddk..",
    "...kddk...",
    "....kk....",
)

# ==============================================================================
# 3F 熔岩遺跡：瓦片（16x16）、原創小怪（16x16 x 2 幀）、熔岩領主（32x32 + 拳）
# ==============================================================================
GRID_MAGMA_FLOOR_0: tuple[str, ...] = (
    "0000000000000000",
    "0322222003222220",
    "0222221002222210",
    "0221221002221210",
    "0222221002222210",
    "0211111002111110",
    "0111111001111110",
    "0000000000000000",
    "3220032222200322",
    "2210022222100222",
    "2210022122100221",
    "2210022222100221",
    "2210022222100221",
    "1110011111100111",
    "1110011111100111",
    "0000000000000000",
)

GRID_MAGMA_FLOOR_1: tuple[str, ...] = (
    "0000000000000000",
    "0322222003222220",
    "0256521002222210",
    "0225675002221210",
    "0222568652222210",
    "0211156765111110",
    "0111115651111110",
    "0000000500000000",
    "3220032565200322",
    "2210022256750222",
    "2210022125685221",
    "2210022222565221",
    "2210022222151221",
    "1110011111100111",
    "1110011111100111",
    "0000000000000000",
)

GRID_MAGMA_WALL: tuple[str, ...] = (
    "0000000000000000",
    "0444444444444440",
    "0333333333333330",
    "0322222322222230",
    "5667766776677665",
    "0222225785222220",
    "0222225675222220",
    "0223225675223220",
    "0222225665222220",
    "0111115665111110",
    "0222225675222220",
    "0222225665222220",
    "0212225565222120",
    "0111110550111110",
    "0111110000111110",
    "0000000000000000",
)

GRID_MAGMA_PILLAR: tuple[str, ...] = (
    "0222206006022220",
    "2222067667602222",
    "2220678778760222",
    "2220678888760222",
    "2204444444444022",
    "2203333333333022",
    "2203222565222022",
    "2203225676522022",
    "2203225686522022",
    "2203225676522022",
    "2202222565221022",
    "2202222555221022",
    "2201111111111022",
    "2200111111110022",
    "2220000000000222",
    "0000000000000000",
)

GRID_MAGMA_CHARGER_0: tuple[str, ...] = (
    "................",
    ".ky..........yk.",
    ".kfk..kkkk..kfk.",
    "..krkkooookkrk..",
    "..krohhooohork..",
    ".kooorkkkrkoook.",
    ".koorkyookyrook.",
    "kooooorffroooook",
    "kdooorfyyfrooodk",
    "kddoorrrrrrooddk",
    ".kdddoooooodddk.",
    "..kdddk..kdddk..",
    "..kdrk....krdk..",
    "..kfk......kfk..",
    "..kkk......kkk..",
    "................",
)

GRID_MAGMA_CHARGER_1: tuple[str, ...] = (
    "................",
    "................",
    "ky............yk",
    "kfk...kkkk...kfk",
    ".krkkkoooookkrk.",
    ".krohhoooohhork.",
    "kooorkkrrkkoook.",
    "koorkyoooykroook",
    "kdooorfyyfrooodk",
    "kddoorrrrrrooddk",
    ".kddddooooooddk.",
    "..kddk....kddk..",
    ".kdrk......krdk.",
    ".kfk........kfk.",
    ".kkk........kkk.",
    "................",
)

GRID_MAGMA_SHOOTER_0: tuple[str, ...] = (
    "................",
    "..kk........kk..",
    ".kook.kkkk.kook.",
    "..kookllllkook..",
    "...kllrllrllk...",
    "..kllkkyykkllk..",
    "..krlkywwyklrk..",
    "...krrrrrrrrk...",
    "..koodrrrrdook..",
    ".koodrrffrrdook.",
    ".kddkrrffrrkddk.",
    "..kkddddddddkk..",
    "...kddk..kddk...",
    "...krk....krk...",
    "...kkk....kkk...",
    "................",
)

GRID_MAGMA_SHOOTER_1: tuple[str, ...] = (
    "................",
    "................",
    ".kk..........kk.",
    "kook..kkkk..kook",
    ".kookllllllkook.",
    "..kllkkyykkllk..",
    "..krlkywwyklrk..",
    "...krrrrrrrrk...",
    ".kooddrrrrddook.",
    ".koodrrffrrdook.",
    ".kddkrrffrrkddk.",
    "..kkddddddddkk..",
    "..kddk....kddk..",
    "..krk......krk..",
    "..kkk......kkk..",
    "................",
)

GRID_MAGMA_SPREADER_0: tuple[str, ...] = (
    ".....k.kk.k.....",
    "....kfkffkfk....",
    "....kffyyffk....",
    "...koorrrrook...",
    "..koovvvvvvook..",
    "..kovvyvvyvvok..",
    "..kovvvvvvvvok..",
    "...kooorroook...",
    ".kk.koooooook.kk",
    "kfykooorroookfyk",
    ".kk.kddrrddk.kk.",
    "...kddooooddk...",
    "...kddkddkddk...",
    "...kkk.kk.kkk...",
    "................",
    "................",
)

GRID_MAGMA_SPREADER_1: tuple[str, ...] = (
    "......k..k......",
    "....kfkffkfk....",
    "...kffyyyyffk...",
    "...koorrrrook...",
    "..koovvvvvvook..",
    "..kovvyvvyvvok..",
    "..kovvvvvvvvok..",
    ".kk.koorrook.kk.",
    "kfykoooooookfyk.",
    "kfykooorroookfyk",
    ".kk.kddrrddk.kk.",
    "...kddooooddk...",
    "..kdddkddkdddk..",
    "..kkkk.kk.kkkk..",
    "................",
    "................",
)

GRID_BOSS_MAGMA_0: tuple[str, ...] = (
    ".kk..........................kk.",
    "kffk........................kffk",
    "kofk........................kfok",
    ".kook......................kook.",
    "..kook.......kkkkkk.......kook..",
    "...koook...kkhhhhhhkk...koook...",
    "....koook.khoooooooohk.koook....",
    ".....koookkoooooooooookoook.....",
    "......kkkkoddddddddddokkkk......",
    ".....kooooodkkyddyykdoooook.....",
    "....koooooodkyyddyykdooooook....",
    "...khhhoooooddddddddoooohhhk....",
    "..khhoooorooddddddddoorooohhk...",
    ".khhooooorfoooooooooofroooohhk..",
    "khhooooooookkkkkkkkkkooooooohhk.",
    "koooooooddokrrrrrrrrkddoooooook.",
    "koodddddodokrrffffrrkododddddook",
    "koodddddodokrfyyyyfrkododddddook",
    ".kddddddodokrfywwyfrkododdddddk.",
    ".kddddddodokrfyyyyfrkododdddddk.",
    "..kdddddddokrrffffrrkodddddddk..",
    "..kdddoooookrrrrrrrrkooooodddk..",
    "...kddooooookkkkkkkkooooooddk...",
    "....kddooooooorrrroooooooddk....",
    ".....kddooooorffffroooooddk.....",
    "......kkkkkrrfyyyyfrrkkkkk......",
    ".......krrffyywwwwyyffrrk.......",
    "........krrffyrrrryffrrk........",
    ".........krffk.kk.kffrk.........",
    "..........krfk....kfrk..........",
    "...........kk......kk...........",
    "................................",
)

GRID_BOSS_MAGMA_1: tuple[str, ...] = (
    "kyyk........................kyyk",
    "kwwk........................kwwk",
    "kffk........................kffk",
    ".kofk......................kfok.",
    "..kook.......kkkkkk.......kook..",
    "...koook...kkhhhhhhkk...koook...",
    "....koook.khoooooooohk.koook....",
    ".....koookkoooooooooookoook.....",
    "......kkkkoddddddddddokkkk......",
    ".....kooooodkkwddwwkdoooook.....",
    "....koooooodkwwddwwkdooooook....",
    "...khhhoooooddddddddoooohhhk....",
    "..khhooooyfooddddddddoofyoohhk..",
    ".khhooooyffoooooooooooffyoohhk..",
    "khhooooooookkkkkkkkkkooooooohhk.",
    "koooooooddokffffffffkddoooooook.",
    "koodddddodokffyyyyffkododddddook",
    "koodddddodokfywwwwyfkododddddook",
    ".kddddddodokfywwwwyfkododdddddk.",
    ".kddddddodokffyyyyffkododdddddk.",
    "..kdddddddokrrffffrrkodddddddk..",
    "..kdddoooookrrrrrrrrkooooodddk..",
    "...kddooooookkkkkkkkooooooddk...",
    "....kddooooooorffrooooooooddk...",
    ".....kddooooorfyyfroooooddk.....",
    "......kkkkkrrfywwyfrrkkkkk......",
    ".......krrffyywwwwyyffrrk.......",
    ".......krrffyyrrrrffyyrrk.......",
    "........krffk..kk..kffrk........",
    ".........krfk......kfrk.........",
    "..........kk........kk..........",
    "................................",
)

GRID_BOSS_MAGMA_FIST: tuple[str, ...] = (
    "..kkkkkk..",
    ".khoooohk.",
    "kooorfrook",
    "koorfyfrok",
    "koorfyfrok",
    "koddrfrddk",
    ".kddddddk.",
    "..kddddk..",
    "...kkkk...",
    "..........",
)

# ==============================================================================
# M10：棍母（虛無青灰無臉虛線空心剪影 2 幀）與滾木投射物（24x12）
# ==============================================================================
PALETTE_GUNMU: Palette = {
    "o": (182, 198, 214),  # 虛無青灰虛線外框
    "d": (118, 134, 152),  # 暗青灰殘影像素
    "f": (62, 74, 88),     # 極淡空心內部微光
    "q": (224, 236, 248),  # 高亮冷白微芒
}

GRID_PLAYER_GUNMU_0: tuple[str, ...] = (
    "................",
    ".....o.o.o......",
    "....o.....o.....",
    "...d...q...d....",
    "....o.fff.o.....",
    ".....d...d......",
    "...o.o...o.o....",
    "..o..f...f..o...",
    "..d..f...f..d...",
    "..o..f...f..o...",
    "...o.d...d.o....",
    "....o.o.o.o.....",
    "....o.....o.....",
    "...d..o.o..d....",
    "...o..d.d..o....",
    "................",
)

GRID_PLAYER_GUNMU_1: tuple[str, ...] = (
    "................",
    "....o.o.o.o.....",
    "...d.......d....",
    "...o...q...o....",
    "....d.fff.d.....",
    ".....o...o......",
    "..o..d...d..o...",
    "..d..f...f..d...",
    "...o.f...f.o....",
    "..o..f...f..o...",
    "..d..o...o..d...",
    "....d.o.o.d.....",
    "...o.......o....",
    "....d.o.o.d.....",
    "....o.....o.....",
    "................",
)

PALETTE_VOID_LOG: Palette = {
    "k": (42, 28, 20),     # 深褐外框
    "b": (122, 82, 50),    # 樹皮中褐
    "l": (162, 114, 72),   # 亮面木紋
    "d": (86, 56, 34),     # 暗面樹皮
    "r": (204, 166, 120),  # 截面年輪亮色
    "g": (182, 198, 214),  # 虛無青灰邊緣靈光
}

GRID_PROJECTILE_VOID_LOG: tuple[str, ...] = (
    "...gggggggggggggggggg...",
    ".kkbbbbbbbbbbbbbbbbbbkk.",
    "krrblblblblblblblblblrrk",
    "krdbllllllllllllllllbdrk",
    "krrbdddbbbbbbbbdddbblrrk",
    "krdbbbbblllddllbbbbbbdrk",
    "krrbllddbbbbbbbddllblrrk",
    "krdbbbbbbbbbllbbbbbbbdrk",
    "krrbddbbbbbbbbbbddbbbrrk",
    "krdbddddddddddddddddbdrk",
    ".kkddddddddddddddddddkk.",
    "...gggggggggggggggggg...",
)

# ==============================================================================
# 統一精靈規格註冊表：(字元矩陣, 調色盤, 預期寬高)
# ==============================================================================
SPRITE_SPECS: dict[str, tuple[tuple[str, ...], Palette, tuple[int, int]]] = {
    # 玩家（騎士：待機 + 走路 2 幀）
    "player_idle": (GRID_PLAYER_IDLE, PALETTE_PLAYER, (16, 16)),
    "player_walk_0": (GRID_PLAYER_WALK_0, PALETTE_PLAYER, (16, 16)),
    "player_walk_1": (GRID_PLAYER_WALK_1, PALETTE_PLAYER, (16, 16)),
    # 玩家（M10 棍母：虛線空心剪影 2 幀）
    "player_gunmu_0": (GRID_PLAYER_GUNMU_0, PALETTE_GUNMU, (16, 16)),
    "player_gunmu_1": (GRID_PLAYER_GUNMU_1, PALETTE_GUNMU, (16, 16)),
    # 4 把手持武器 + 2 把 Boss 專屬武器
    "weapon_pistol": (GRID_WEAPON_PISTOL, PALETTE_WEAPON, (16, 16)),
    "weapon_rifle": (GRID_WEAPON_RIFLE, PALETTE_WEAPON, (16, 16)),
    "weapon_shotgun": (GRID_WEAPON_SHOTGUN, PALETTE_WEAPON, (16, 16)),
    "weapon_vampire_blade": (GRID_WEAPON_VAMPIRE_BLADE, PALETTE_WEAPON, (16, 16)),
    "weapon_soul_reaper": (GRID_WEAPON_SOUL_REAPER, PALETTE_WEAPON, (16, 16)),
    "weapon_void_pulse": (GRID_WEAPON_VOID_PULSE, PALETTE_WEAPON, (16, 16)),
    "weapon_fams_wine": (GRID_WEAPON_FAMS_WINE, PALETTE_WEAPON, (16, 16)),
    "weapon_analects_of_confucius": (GRID_WEAPON_ANALECTS_OF_CONFUCIUS, PALETTE_WEAPON, (16, 16)),
    # 1F 深暗地牢 3 種小怪（各 2 幀）
    "enemy_charger_0": (GRID_ENEMY_CHARGER_0, PALETTE_CHARGER, (16, 16)),
    "enemy_charger_1": (GRID_ENEMY_CHARGER_1, PALETTE_CHARGER, (16, 16)),
    "enemy_shooter_0": (GRID_ENEMY_SHOOTER_0, PALETTE_SHOOTER, (16, 16)),
    "enemy_shooter_1": (GRID_ENEMY_SHOOTER_1, PALETTE_SHOOTER, (16, 16)),
    "enemy_spreader_0": (GRID_ENEMY_SPREADER_0, PALETTE_SPREADER, (16, 16)),
    "enemy_spreader_1": (GRID_ENEMY_SPREADER_1, PALETTE_SPREADER, (16, 16)),
    # 2F 冰霜洞窟 3 種專屬小怪（各 2 幀）
    "frost_enemy_charger_0": (GRID_FROST_CHARGER_0, PALETTE_FROST_CHARGER, (16, 16)),
    "frost_enemy_charger_1": (GRID_FROST_CHARGER_1, PALETTE_FROST_CHARGER, (16, 16)),
    "frost_enemy_shooter_0": (GRID_FROST_SHOOTER_0, PALETTE_FROST_SHOOTER, (16, 16)),
    "frost_enemy_shooter_1": (GRID_FROST_SHOOTER_1, PALETTE_FROST_SHOOTER, (16, 16)),
    "frost_enemy_spreader_0": (GRID_FROST_SPREADER_0, PALETTE_FROST_SPREADER, (16, 16)),
    "frost_enemy_spreader_1": (GRID_FROST_SPREADER_1, PALETTE_FROST_SPREADER, (16, 16)),
    # 3F 熔岩遺跡 3 種專屬小怪（各 2 幀）
    "magma_enemy_charger_0": (GRID_MAGMA_CHARGER_0, PALETTE_MAGMA_CHARGER, (16, 16)),
    "magma_enemy_charger_1": (GRID_MAGMA_CHARGER_1, PALETTE_MAGMA_CHARGER, (16, 16)),
    "magma_enemy_shooter_0": (GRID_MAGMA_SHOOTER_0, PALETTE_MAGMA_SHOOTER, (16, 16)),
    "magma_enemy_shooter_1": (GRID_MAGMA_SHOOTER_1, PALETTE_MAGMA_SHOOTER, (16, 16)),
    "magma_enemy_spreader_0": (GRID_MAGMA_SPREADER_0, PALETTE_MAGMA_SPREADER, (16, 16)),
    "magma_enemy_spreader_1": (GRID_MAGMA_SPREADER_1, PALETTE_MAGMA_SPREADER, (16, 16)),
    # 三層 Boss（32x32 各 2 幀 ＋ 浮空巨拳 10x10）
    "boss_0": (GRID_BOSS_0, PALETTE_BOSS, (32, 32)),
    "boss_1": (GRID_BOSS_1, PALETTE_BOSS, (32, 32)),
    "boss_frost_0": (GRID_BOSS_FROST_0, PALETTE_BOSS_FROST, (32, 32)),
    "boss_frost_1": (GRID_BOSS_FROST_1, PALETTE_BOSS_FROST, (32, 32)),
    "boss_frost_fist": (GRID_BOSS_FROST_FIST, PALETTE_BOSS_FROST, (10, 10)),
    "boss_magma_0": (GRID_BOSS_MAGMA_0, PALETTE_BOSS_MAGMA, (32, 32)),
    "boss_magma_1": (GRID_BOSS_MAGMA_1, PALETTE_BOSS_MAGMA, (32, 32)),
    "boss_magma_fist": (GRID_BOSS_MAGMA_FIST, PALETTE_BOSS_MAGMA, (10, 10)),
    # 1F 場景磚塊與互動物件（16x16）
    "tile_floor_0": (GRID_TILE_FLOOR_0, PALETTE_DUNGEON, (16, 16)),
    "tile_floor_1": (GRID_TILE_FLOOR_1, PALETTE_DUNGEON, (16, 16)),
    "tile_wall": (GRID_TILE_WALL, PALETTE_DUNGEON, (16, 16)),
    "tile_door_locked": (GRID_TILE_DOOR_LOCKED, PALETTE_DUNGEON, (16, 16)),
    "tile_door_open": (GRID_TILE_DOOR_OPEN, PALETTE_DUNGEON, (16, 16)),
    "tile_pillar": (GRID_TILE_PILLAR, PALETTE_DUNGEON, (16, 16)),
    # 2F 冰霜洞窟場景磚塊（16x16）
    "frost_tile_floor_0": (GRID_FROST_FLOOR_0, PALETTE_FROST_DUNGEON, (16, 16)),
    "frost_tile_floor_1": (GRID_FROST_FLOOR_1, PALETTE_FROST_DUNGEON, (16, 16)),
    "frost_tile_wall": (GRID_FROST_WALL, PALETTE_FROST_DUNGEON, (16, 16)),
    "frost_tile_pillar": (GRID_FROST_PILLAR, PALETTE_FROST_DUNGEON, (16, 16)),
    # 3F 熔岩遺跡場景磚塊（16x16）
    "magma_tile_floor_0": (GRID_MAGMA_FLOOR_0, PALETTE_MAGMA_DUNGEON, (16, 16)),
    "magma_tile_floor_1": (GRID_MAGMA_FLOOR_1, PALETTE_MAGMA_DUNGEON, (16, 16)),
    "magma_tile_wall": (GRID_MAGMA_WALL, PALETTE_MAGMA_DUNGEON, (16, 16)),
    "magma_tile_pillar": (GRID_MAGMA_PILLAR, PALETTE_MAGMA_DUNGEON, (16, 16)),
    # 共用互動物件
    "crate": (GRID_CRATE, PALETTE_CHEST, (16, 16)),
    "chest_closed": (GRID_CHEST_CLOSED, PALETTE_CHEST, (16, 16)),
    "chest_open": (GRID_CHEST_OPEN, PALETTE_CHEST, (16, 16)),
    "portal_0": (GRID_PORTAL_0, PALETTE_PORTAL, (16, 16)),
    "portal_1": (GRID_PORTAL_1, PALETTE_PORTAL, (16, 16)),
    # 掉落物（10x10）
    "pickup_hp": (GRID_PICKUP_HP, PALETTE_PICKUP, (10, 10)),
    "pickup_shield": (GRID_PICKUP_SHIELD, PALETTE_PICKUP, (10, 10)),
    "pickup_coin": (GRID_PICKUP_COIN, PALETTE_PICKUP, (10, 10)),
    "pickup_ammo": (GRID_PICKUP_AMMO, PALETTE_PICKUP, (10, 10)),
    # M10：棍母滾木投射物（24x12）
    "projectile_void_log": (GRID_PROJECTILE_VOID_LOG, PALETTE_VOID_LOG, (24, 12)),
}

# 預渲染霓虹子彈規格：(形狀, 尺寸, 主霓虹色, 白芯色)
BULLET_SPECS: dict[str, tuple[str, int, ColorRGB, ColorRGB]] = {
    "bullet_player": ("orb", 10, (92, 242, 255), (255, 255, 255)),
    "bullet_pistol": ("orb", 10, (92, 242, 255), (255, 255, 255)),
    "bullet_rifle": ("diamond", 10, (255, 232, 78), (255, 255, 255)),
    "bullet_shotgun": ("orb", 10, (255, 148, 56), (255, 255, 255)),
    "bullet_void_pulse": ("diamond", 12, (174, 88, 255), (242, 255, 255)),
    "bullet_fams_wine": ("orb", 12, (255, 108, 186), (255, 232, 168)),
    "bullet_analects_of_confucius": ("diamond", 12, (255, 212, 94), (255, 250, 224)),
    "bullet_enemy_red": ("orb", 12, (255, 76, 86), (255, 244, 246)),
    "bullet_enemy_purple": ("diamond", 12, (226, 78, 255), (255, 246, 255)),
    "bullet_boss_ring": ("orb", 14, (192, 84, 255), (255, 248, 255)),
    "bullet_boss_fan": ("diamond", 14, (255, 60, 128), (255, 244, 248)),
    "bullet_boss_spiral": ("diamond", 14, (58, 255, 198), (246, 255, 252)),
    # 2F / 3F 生態 Boss 專屬霓虹彈幕
    "bullet_boss_frost_fan": ("diamond", 12, (104, 232, 255), (244, 255, 255)),
    "bullet_boss_frost_shard": ("diamond", 10, (164, 244, 255), (255, 255, 255)),
    "bullet_boss_magma_orb": ("orb", 12, (255, 118, 42), (255, 246, 170)),
    "bullet_boss_magma_fire": ("diamond", 12, (255, 72, 38), (255, 240, 150)),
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



# 《孔子的論語》五德「仁義禮智信」15x15 像素彈幕精靈（高對比深底＋五德外框）
CONFUCIUS_BULLET_SPECS: dict[str, tuple[list[str], dict[str, ColorRGBA]]] = {
    "bullet_confucius_ren": (
        [
            "..BBBBBBBBBBB..",
            ".BDDDDDDDDDDDB.",
            "BDDDWDDDDDDDDDB",
            "BDDDWDDDDDDDDDB",
            "BDDWDDDWWWWWDDB",
            "BDWWDDDDDDDDDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDWWWWWWWDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDDDDDDDDDB",
            ".BDDDDDDDDDDDB.",
            "..BBBBBBBBBBB..",
        ],
        {
            "B": (255, 212, 94, 255),
            "D": (22, 18, 30, 240),
            "W": (255, 248, 214, 255),
        },
    ),
    "bullet_confucius_yi": (
        [
            "..BBBBBBBBBBB..",
            ".BDDDDDDDDDDDB.",
            "BDDDWDDDDWDDDDB",
            "BDDWWWWWWWWWDDB",
            "BDDDDDDWDDDDDDB",
            "BDDDWWWWWWWDDDB",
            "BDDDDDDWDDDDDDB",
            "BDDWWWWWWWWWDDB",
            "BDDDWWWDWDWDDDB",
            "BDDDDWDDWDDWDDB",
            "BDWWWWWWDWWDDDB",
            "BDDDDWDDWDDWDDB",
            "BDDDWWDWDDWWWDB",
            ".BDDDDDDDDDDDB.",
            "..BBBBBBBBBBB..",
        ],
        {
            "B": (244, 78, 86, 255),
            "D": (22, 18, 30, 240),
            "W": (255, 224, 226, 255),
        },
    ),
    "bullet_confucius_li": (
        [
            "..BBBBBBBBBBB..",
            ".BDDDDDDDDDDDB.",
            "BDDWDDWWWWWWWDB",
            "BDDDDDWDWDWDWDB",
            "BDWWWDWWWWWWWDB",
            "BDDDWDWDWDWDWDB",
            "BDDWDDWWWWWWWDB",
            "BDWWWDDWWWWWDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDWWWWWWDDB",
            "BDDWDDDWDDWDDDB",
            "BDDWDDDWDDWDDDB",
            "BDDWDDWWWWWWWDB",
            ".BDDDDDDDDDDDB.",
            "..BBBBBBBBBBB..",
        ],
        {
            "B": (74, 232, 186, 255),
            "D": (22, 18, 30, 240),
            "W": (224, 255, 244, 255),
        },
    ),
    "bullet_confucius_zhi": (
        [
            "..BBBBBBBBBBB..",
            ".BDDDDDDDDDDDB.",
            "BDDWDDDDWWWWDDB",
            "BDWWWWWDWDDWDDB",
            "BDDDWDDDWDDWDDB",
            "BDWWWWWDWWWWDDB",
            "BDDWDWDDDDDDDDB",
            "BDDDWWWWWWWDDDB",
            "BDDDWDDDDDWDDDB",
            "BDDDWWWWWWWDDDB",
            "BDDDWDDDDDWDDDB",
            "BDDDWDDDDDWDDDB",
            "BDDDWWWWWWWDDDB",
            ".BDDDDDDDDDDDB.",
            "..BBBBBBBBBBB..",
        ],
        {
            "B": (92, 178, 255, 255),
            "D": (22, 18, 30, 240),
            "W": (226, 244, 255, 255),
        },
    ),
    "bullet_confucius_xin": (
        [
            "..BBBBBBBBBBB..",
            ".BDDDDDDDDDDDB.",
            "BDDDWDDDWDDDDDB",
            "BDDDWDWWWWWWWDB",
            "BDDWDDDDDDDDDDB",
            "BDWWDDDWWWWWDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDDWWWWWDDB",
            "BDDWDDDDDDDDDDB",
            "BDDWDDDWWWWWDDB",
            "BDDWDDDWDDDWDDB",
            "BDDWDDDWDDDWDDB",
            "BDDWDDDWWWWWDDB",
            ".BDDDDDDDDDDDB.",
            "..BBBBBBBBBBB..",
        ],
        {
            "B": (255, 166, 62, 255),
            "D": (22, 18, 30, 240),
            "W": (255, 240, 216, 255),
        },
    ),
}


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

        for name, (grid, palette) in CONFUCIUS_BULLET_SPECS.items():
            validate_grid(grid, palette, name=name, expected_size=(15, 15))
            self._base[name] = build_surface(grid, palette)

        # 預先快取翻轉與閃白版本，避免戰鬥中即時計算
        for name, surf in self._base.items():
            flipped = _maybe_convert_alpha(pygame.transform.flip(surf, True, False))
            self._flipped[name] = flipped

            if not name.startswith(("tile_", "bullet_")) and "_tile_" not in name:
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