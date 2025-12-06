# pip install aiogram==3.6.0

import asyncio
import logging
from typing import Dict, List, Optional, Tuple

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ChatMemberUpdated,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

API_TOKEN = "8546725207:AAESwotNeKDXjcI0SpJT3pAh3WVTJwwSFn0"  # <-- ВСТАВЬ СВОЙ ТОКЕН

logging.basicConfig(level=logging.INFO)

bot = Bot(API_TOKEN)
dp = Dispatcher()

Coord = Tuple[int, int]
BOARD_SIZE = 8


# ---------------------- ВСПОМОГАТЕЛЬНОЕ ---------------------- #

def in_bounds(r: int, c: int) -> bool:
    return 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE


def is_white(piece: str) -> bool:
    return piece in ("w", "W")


def is_black(piece: str) -> bool:
    return piece in ("b", "B")


def is_enemy(piece: str, other: str) -> bool:
    if piece == "." or other == ".":
        return False
    return (is_white(piece) and is_black(other)) or (is_black(piece) and is_white(other))


# ---------------------- ДОСКА ---------------------- #

def initial_board() -> List[List[str]]:
    """
    '.' - пусто
    'w' - белая шашка
    'b' - чёрная шашка
    'W' - белая дамка
    'B' - чёрная дамка
    """
    board = [["." for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]

    # чёрные сверху
    for r in range(3):
        for c in range(BOARD_SIZE):
            if (r + c) % 2 == 1:
                board[r][c] = "b"

    # белые снизу
    for r in range(5, 8):
        for c in range(BOARD_SIZE):
            if (r + c) % 2 == 1:
                board[r][c] = "w"

    return board


def piece_emoji(piece: str) -> str:
    if piece == "w":
        return "⚪"
    if piece == "b":
        return "⚫"
    if piece == "W":
        return "👑"  # белая дамка
    if piece == "B":
        return "💀"  # чёрная дамка
    return " "  # пустая клетка на кнопке


def board_text(board: List[List[str]]) -> str:
    lines = []
    for r in range(BOARD_SIZE):
        row = ""
        for c in range(BOARD_SIZE):
            cell = board[r][c]
            row += piece_emoji(cell) if cell != "." else "·"
        lines.append(row)
    return "\n".join(lines)


def board_keyboard(board: List[List[str]], selected: Optional[Coord] = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in range(BOARD_SIZE):
        row_buttons: List[InlineKeyboardButton] = []
        for c in range(BOARD_SIZE):
            cell = board[r][c]
            if selected == (r, c) and cell != ".":
                text = "🔴"
            else:
                text = piece_emoji(cell)
            row_buttons.append(
                InlineKeyboardButton(
                    text=text,
                    callback_data=f"cell:{r}:{c}",
                )
            )
        kb.row(*row_buttons)
    return kb.as_markup()


# ---------------------- ЛОГИКА ХОДОВ / РУБОК ---------------------- #

def normal_piece_moves(board: List[List[str]], r: int, c: int, color: str):
    """
    Обычная шашка:
      - ходит на 1 вперёд по диагонали
      - рубит на 2 по любой диагонали
    """
    moves: List[Coord] = []
    captures: List[Tuple[int, int, int, int]] = []  # (r_to, c_to, r_kill, c_kill)

    enemy_color = "b" if color == "w" else "w"

    # сдвиги для обычных ходов
    if color == "w":
        move_dirs = [(-1, -1), (-1, 1)]
    else:
        move_dirs = [(1, -1), (1, 1)]

    # простые ходы
    for dr, dc in move_dirs:
        r_to = r + dr
        c_to = c + dc
        if in_bounds(r_to, c_to) and board[r_to][c_to] == ".":
            moves.append((r_to, c_to))

    # рубки (во все стороны)
    cap_dirs = [(-2, -2), (-2, 2), (2, -2), (2, 2)]
    for dr, dc in cap_dirs:
        r_to = r + dr
        c_to = c + dc
        r_mid = r + dr // 2
        c_mid = c + dc // 2
        if not (in_bounds(r_to, c_to) and in_bounds(r_mid, c_mid)):
            continue
        if board[r_to][c_to] == "." and board[r_mid][c_mid].lower() == enemy_color:
            captures.append((r_to, c_to, r_mid, c_mid))

    return moves, captures


def queen_moves(board: List[List[str]], r: int, c: int, color: str):
    """
    Дамка:
      - ходит по диагонали на ЛЮБОЕ расстояние
      - рубит по диагонали на ЛЮБОЕ расстояние
    """
    moves: List[Coord] = []
    captures: List[Tuple[int, int, int, int]] = []

    enemy_color = "b" if color == "w" else "w"
    directions = [(-1, -1), (-1, 1), (1, -1), (1, 1)]

    for dr, dc in directions:
        rr, cc = r, c
        met_enemy: Optional[Coord] = None

        while True:
            rr += dr
            cc += dc
            if not in_bounds(rr, cc):
                break

            cell = board[rr][cc]

            if cell == ".":
                if met_enemy is None:
                    moves.append((rr, cc))
                else:
                    captures.append((rr, cc, met_enemy[0], met_enemy[1]))
                continue

            # своя фигура
            if (color == "w" and is_white(cell)) or (color == "b" and is_black(cell)):
                break

            # вражеская
            if cell.lower() == enemy_color:
                if met_enemy is None:
                    met_enemy = (rr, cc)
                    continue
                else:
                    # второй враг на линии — нельзя
                    break

    return moves, captures


def get_piece_moves(board: List[List[str]], r: int, c: int, color: str):
    """
    Возвращает (moves, captures):
      moves: [(r_to, c_to)]
      captures: [(r_to, c_to, r_kill, c_kill)]
    """
    piece = board[r][c]
    if piece == "." or piece.lower() != color:
        return [], []

    if piece.isupper():
        return queen_moves(board, r, c, color)
    else:
        return normal_piece_moves(board, r, c, color)


def any_captures_available(board: List[List[str]], color: str) -> bool:
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            if board[r][c].lower() == color:
                _, caps = get_piece_moves(board, r, c, color)
                if caps:
                    return True
    return False


def apply_move(
    board: List[List[str]],
    r_from: int,
    c_from: int,
    r_to: int,
    c_to: int,
    kill: Optional[Coord],
    color: str,
):
    """
    Выполняет ход/рубку.
      kill = (r_kill, c_kill) или None
    Возвращает: (has_more_captures: bool, new_r, new_c)
    """
    piece = board[r_from][c_from]
    board[r_from][c_from] = "."

    if kill is not None:
        rk, ck = kill
        board[rk][ck] = "."

    board[r_to][c_to] = piece

    # превращение в дамку
    if color == "w" and r_to == 0 and piece == "w":
        board[r_to][c_to] = "W"
    if color == "b" and r_to == 7 and piece == "b":
        board[r_to][c_to] = "B"

    _, caps = get_piece_moves(board, r_to, c_to, color)
    return (len(caps) > 0), r_to, c_to


# ---------------------- СОСТОЯНИЕ ИГР ---------------------- #

class PvpGame:
    def __init__(self, white_id: int):
        self.board: List[List[str]] = initial_board()
        self.white_id: int = white_id
        self.black_id: Optional[int] = None
        self.turn: str = "w"  # 'w' или 'b'
        self.selected: Optional[Coord] = None
        self.chain_mode: bool = False
        self.chain_pos: Optional[Coord] = None

    def color_for_player(self, user_id: int) -> Optional[str]:
        if user_id == self.white_id:
            return "w"
        if user_id == self.black_id:
            return "b"
        return None


class PveGame:
    def __init__(self, user_id: int):
        self.board: List[List[str]] = initial_board()
        self.user_id: int = user_id
        self.turn: str = "w"  # ход человека
        self.selected: Optional[Coord] = None
        self.chain_mode: bool = False
        self.chain_pos: Optional[Coord] = None


pvp_games: Dict[int, PvpGame] = {}        # chat_id -> PvpGame
pve_games: Dict[int, PveGame] = {}        # user_id -> PveGame (только личка)
players_in_game: set[int] = set()        # кто участвует в любом PVP


def pvp_header(game: PvpGame) -> str:
    w = f"<a href=\"tg://user?id={game.white_id}\">Белые</a>"
    if game.black_id:
        b = f"<a href=\"tg://user?id={game.black_id}\">Чёрные</a>"
    else:
        b = "Чёрные: <i>ждём игрока (/join1v1)</i>"
    turn_str = "Ход белых ⚪" if game.turn == "w" else "Ход чёрных ⚫"
    return f"{w} vs {b}\n{turn_str}\n\n"


def pve_header(game: PveGame) -> str:
    turn_str = "Твой ход ⚪" if game.turn == "w" else "Ход бота ⚫"
    return f"{turn_str}\n\n"


# ---------------------- ЗАВЕРШЕНИЕ ИГР ---------------------- #

async def end_pvp_game(chat_id: int, reason: str) -> None:
    game = pvp_games.pop(chat_id, None)
    if not game:
        return
    for uid in (game.white_id, game.black_id):
        if uid is not None and uid in players_in_game:
            players_in_game.remove(uid)
    try:
        await bot.send_message(chat_id, f"🏁 {reason}", parse_mode="HTML")
    except Exception:
        pass


async def end_pve_game(user_id: int, reason: str) -> None:
    game = pve_games.pop(user_id, None)
    if not game:
        return
    try:
        await bot.send_message(user_id, f"🏁 {reason}", parse_mode="HTML")
    except Exception:
        pass


async def check_pvp_over(chat_id: int) -> bool:
    game = pvp_games.get(chat_id)
    if not game:
        return True
    board = game.board

    whites = sum(board[r][c].lower() == "w" for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))
    blacks = sum(board[r][c].lower() == "b" for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))

    if whites == 0 and blacks == 0:
        await end_pvp_game(chat_id, "Обе стороны без шашек. Ничья.")
        return True
    if whites == 0:
        await end_pvp_game(chat_id, "⚫ Чёрные победили! У белых не осталось шашек.")
        return True
    if blacks == 0:
        await end_pvp_game(chat_id, "⚪ Белые победили! У чёрных не осталось шашек.")
        return True

    color = game.turn
    has_moves = False
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            if board[r][c].lower() == color:
                moves, caps = get_piece_moves(board, r, c, color)
                if moves or caps:
                    has_moves = True
                    break
        if has_moves:
            break

    if not has_moves:
        await end_pvp_game(chat_id, "Нет доступных ходов. Ничья.")
        return True
    return False


async def check_pve_over(user_id: int) -> bool:
    game = pve_games.get(user_id)
    if not game:
        return True
    board = game.board

    whites = sum(board[r][c].lower() == "w" for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))
    blacks = sum(board[r][c].lower() == "b" for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))

    if whites == 0 and blacks == 0:
        await end_pve_game(user_id, "Обе стороны без шашек. Ничья.")
        return True
    if whites == 0:
        await end_pve_game(user_id, "⚫ Бот победил! У тебя не осталось шашек.")
        return True
    if blacks == 0:
        await end_pve_game(user_id, "⚪ Ты победил! У бота не осталось шашек.")
        return True

    # ходы у текущего игрока
    color = game.turn
    has_moves = False
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            if board[r][c].lower() == color:
                moves, caps = get_piece_moves(board, r, c, color)
                if moves or caps:
                    has_moves = True
                    break
        if has_moves:
            break

    if not has_moves:
        await end_pve_game(user_id, "Нет доступных ходов. Ничья.")
        return True
    return False


# ---------------------- БОТ-ХОД (PVE) ---------------------- #

import random


def bot_move(board: List[List[str]]) -> None:
    """
    Чёрные (бот):
      - если есть рубка — рубит (с цепочкой)
      - иначе делает случайный ход
    """
    color = "b"

    # ищем все фигуры бота
    pieces: List[Tuple[int, int]] = [
        (r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)
        if board[r][c].lower() == color
    ]
    if not pieces:
        return

    # сначала ищем рубки
    capture_moves: List[Tuple[int, int, int, int, int, int]] = []  # r_from,c_from,r_to,c_to,rk,ck
    for r, c in pieces:
        _, caps = get_piece_moves(board, r, c, color)
        for (rt, ct, rk, ck) in caps:
            capture_moves.append((r, c, rt, ct, rk, ck))

    if capture_moves:
        r_from, c_from, r_to, c_to, rk, ck = random.choice(capture_moves)
        has_more, nr, nc = apply_move(board, r_from, c_from, r_to, c_to, (rk, ck), color)

        # цепная рубка
        while has_more:
            _, caps2 = get_piece_moves(board, nr, nc, color)
            if not caps2:
                break
            r_to2, c_to2, rk2, ck2 = random.choice(caps2)
            has_more, nr, nc = apply_move(board, nr, nc, r_to2, c_to2, (rk2, ck2), color)
        return

    # обычные ходы
    simple_moves: List[Tuple[int, int, int, int]] = []
    for r, c in pieces:
        moves, _ = get_piece_moves(board, r, c, color)
        for (rt, ct) in moves:
            simple_moves.append((r, c, rt, ct))

    if simple_moves:
        r_from, c_from, r_to, c_to = random.choice(simple_moves)
        apply_move(board, r_from, c_from, r_to, c_to, None, color)


# ---------------------- КОМАНДЫ: PVE (личка) ---------------------- #

@dp.message(Command("start", "startgame"))
async def cmd_start_pve(message: Message):
    if message.chat.type != "private":
        await message.answer("В группе для игры 1v1 используй /start1v1 и /join1v1.")
        return

    user_id = message.from_user.id
    pve_games[user_id] = PveGame(user_id=user_id)
    game = pve_games[user_id]

    text = (
        "Игра с ботом начата.\n"
        "Ты играешь за белых (⚪), бот — за чёрных (⚫).\n\n"
    )
    text += pve_header(game)
    text += board_text(game.board)

    await message.answer(
        text,
        reply_markup=board_keyboard(game.board),
        parse_mode="HTML",
    )


# ---------------------- КОМАНДЫ: PVP (группа) ---------------------- #

@dp.message(Command("start1v1"))
async def cmd_start1v1(message: Message):
    if message.chat.type == "private":
        await message.answer("Эта команда для групп. В личке играй с ботом через /start.")
        return

    chat_id = message.chat.id
    user_id = message.from_user.id

    if user_id in players_in_game:
        await message.answer("❌ Ты уже участвуешь в другой игре.")
        return

    if chat_id in pvp_games:
        await message.answer("В этом чате уже есть активная игра. Заверши её командой /endgame.")
        return

    pvp_games[chat_id] = PvpGame(white_id=user_id)
    players_in_game.add(user_id)
    game = pvp_games[chat_id]

    text = (
        "Создана новая игра 1v1.\n"
        "Ты играешь за белых (⚪).\n"
        "Второй игрок должен написать /join1v1, чтобы играть за чёрных (⚫).\n\n"
    )
    text += pvp_header(game)
    text += board_text(game.board)

    await message.answer(text, parse_mode="HTML")


@dp.message(Command("join1v1"))
async def cmd_join1v1(message: Message):
    if message.chat.type == "private":
        await message.answer("Эта команда только для групп. В личке играй с ботом через /start.")
        return

    chat_id = message.chat.id
    user_id = message.from_user.id

    if chat_id not in pvp_games:
        await message.answer("Нет активной игры. Сначала /start1v1.")
        return

    if user_id in players_in_game:
        await message.answer("❌ Ты уже участвуешь в другой игре.")
        return

    game = pvp_games[chat_id]

    if game.black_id is not None:
        await message.answer("Чёрные уже заняты.")
        return

    if user_id == game.white_id:
        await message.answer("Ты уже играешь за белых.")
        return

    game.black_id = user_id
    players_in_game.add(user_id)

    text = "Второй игрок присоединился!\n\n"
    text += pvp_header(game)
    text += board_text(game.board)

    await message.answer(
        text,
        reply_markup=board_keyboard(game.board),
        parse_mode="HTML",
    )


@dp.message(Command("endgame"))
async def cmd_endgame(message: Message):
    if message.chat.type == "private":
        await message.answer("В личке завершение игры происходит автоматически.")
        return

    chat_id = message.chat.id
    user_id = message.from_user.id

    if chat_id not in pvp_games:
        await message.answer("Нет активной игры.")
        return

    game = pvp_games[chat_id]
    if user_id not in (game.white_id, game.black_id):
        await message.answer("Только участник текущей игры может завершить её.")
        return

    await end_pvp_game(chat_id, "Игра досрочно завершена по команде /endgame.")


# ---------------------- CHAT MEMBER UPDATE (PVP) ---------------------- #

@dp.chat_member()
async def on_chat_member(update: ChatMemberUpdated):
    chat_id = update.chat.id
    if chat_id not in pvp_games:
        return

    game = pvp_games[chat_id]
    user_id = update.old_chat_member.user.id
    new_status = update.new_chat_member.status

    if user_id not in (game.white_id, game.black_id):
        return

    if new_status in ("left", "kicked"):
        opponent_id = game.black_id if user_id == game.white_id else game.white_id
        if opponent_id:
            reason = (
                f"Игрок <a href=\"tg://user?id={user_id}\">вышел</a> из чата. "
                f"Побеждает <a href=\"tg://user?id={opponent_id}\">оппонент</a>."
            )
        else:
            reason = "Один из игроков вышел. Игра завершена."
        await end_pvp_game(chat_id, reason)


# ---------------------- CALLBACK: ОБРАБОТКА ХОДОВ ---------------------- #

@dp.callback_query(F.data.startswith("cell:"))
async def on_cell_click(callback: CallbackQuery):
    chat = callback.message.chat
    user_id = callback.from_user.id
    _, rs, cs = callback.data.split(":")
    r = int(rs)
    c = int(cs)

    # ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ДЛЯ ОБНОВЛЕНИЯ ТЕКСТА
    async def redraw_pvp(game: PvpGame, notice: Optional[str] = None, selected: Optional[Coord] = None):
        text = pvp_header(game) + board_text(game.board)
        await callback.message.edit_text(
            text,
            reply_markup=board_keyboard(game.board, selected),
            parse_mode="HTML",
        )
        await callback.answer(notice or "")

    async def redraw_pve(game: PveGame, notice: Optional[str] = None, selected: Optional[Coord] = None):
        text = pve_header(game) + board_text(game.board)
        await callback.message.edit_text(
            text,
            reply_markup=board_keyboard(game.board, selected),
            parse_mode="HTML",
        )
        await callback.answer(notice or "")

    # ---------- PVE (личка, игра с ботом) ----------
    if chat.type == "private":
        if user_id not in pve_games:
            await callback.answer("Напиши /start, чтобы начать игру с ботом.")
            return

        game = pve_games[user_id]
        board = game.board

        if game.turn != "w":
            await callback.answer("Сейчас ход бота.")
            return

        piece = board[r][c]

        # режим цепной рубки
        if game.chain_mode:
            cr, cc = game.chain_pos
            if (r, c) == (cr, cc):
                await redraw_pve(game, "Продолжай рубку этой шашкой.", selected=(cr, cc))
                return

            _, caps = get_piece_moves(board, cr, cc, "w")
            cap_dests = [(rt, ct) for (rt, ct, _, _) in caps]
            if (r, c) not in cap_dests:
                await callback.answer("Ты обязан продолжить рубку этой же шашкой.")
                return

            for (r_to, c_to, rk, ck) in caps:
                if (r_to, c_to) == (r, c):
                    has_more, nr, nc = apply_move(board, cr, cc, r_to, c_to, (rk, ck), "w")
                    if has_more:
                        game.chain_mode = True
                        game.chain_pos = (nr, nc)
                        game.selected = (nr, nc)
                        await redraw_pve(game, "Продолжай рубку!", selected=(nr, nc))
                        return
                    else:
                        game.chain_mode = False
                        game.chain_pos = None
                        game.selected = None
                        game.turn = "b"  # ход бота

                        if await check_pve_over(user_id):
                            await redraw_pve(game)
                            return

                        # ход бота
                        bot_move(board)
                        game.turn = "w"

                        if await check_pve_over(user_id):
                            await redraw_pve(game)
                            return

                        await redraw_pve(game, "Рубка завершена, теперь ход бота.")
                        return

        # обычный режим
        if game.selected is None:
            if piece == ".":
                await callback.answer("Выбери свою шашку.")
                return
            if not is_white(piece):
                await callback.answer("Это не твоя шашка.")
                return

            moves, caps = get_piece_moves(board, r, c, "w")
            if not moves and not caps:
                await callback.answer("Эта шашка не может ходить.")
                return

            game.selected = (r, c)
            await redraw_pve(game, "Шашка выбрана.", selected=(r, c))
            return

        sr, sc = game.selected
        if (r, c) == (sr, sc):
            game.selected = None
            await redraw_pve(game, "Выбор снят.")
            return

        moves, caps = get_piece_moves(board, sr, sc, "w")
        global_caps = any_captures_available(board, "w")
        cap_dests = [(rt, ct) for (rt, ct, _, _) in caps]

        if global_caps and (r, c) not in cap_dests:
            await callback.answer("Есть обязательная рубка. Нужно рубить.")
            return

        # рубка
        if (r, c) in cap_dests:
            for (r_to, c_to, rk, ck) in caps:
                if (r_to, c_to) == (r, c):
                    has_more, nr, nc = apply_move(board, sr, sc, r_to, c_to, (rk, ck), "w")
                    if has_more:
                        game.chain_mode = True
                        game.chain_pos = (nr, nc)
                        game.selected = (nr, nc)
                        await redraw_pve(game, "Есть продолжение рубки!", selected=(nr, nc))
                        return
                    else:
                        game.chain_mode = False
                        game.chain_pos = None
                        game.selected = None
                        game.turn = "b"

                        if await check_pve_over(user_id):
                            await redraw_pve(game)
                            return

                        bot_move(board)
                        game.turn = "w"

                        if await check_pve_over(user_id):
                            await redraw_pve(game)
                            return

                        await redraw_pve(game, "Рубка выполнена, ход бота.")
                        return

        # простой ход
        if (r, c) in moves and not global_caps:
            has_more, nr, nc = apply_move(board, sr, sc, r, c, None, "w")
            game.selected = None
            game.chain_mode = False
            game.chain_pos = None
            game.turn = "b"

            if await check_pve_over(user_id):
                await redraw_pve(game)
                return

            bot_move(board)
            game.turn = "w"

            if await check_pve_over(user_id):
                await redraw_pve(game)
                return

            await redraw_pve(game, "Ход выполнен, теперь ход бота.")
            return

        await callback.answer("Так ходить нельзя.")
        return

    # ---------- PVP (группа) ----------
    chat_id = chat.id
    if chat_id not in pvp_games:
        await callback.answer("Нет активной игры. /start1v1")
        return

    game = pvp_games[chat_id]
    board = game.board

    color = game.color_for_player(user_id)
    if color is None:
        await callback.answer("Ты не участник этой игры.")
        return

    if color != game.turn:
        await callback.answer("Сейчас не твой ход.")
        return

    if game.black_id is None:
        await callback.answer("Ждём второго игрока (/join1v1).")
        return

    piece = board[r][c]

    async def redraw_pvp_local(notice: Optional[str] = None, selected: Optional[Coord] = None):
        await redraw_pvp(game, notice, selected)

    # режим цепной рубки
    if game.chain_mode:
        cr, cc = game.chain_pos
        if (r, c) == (cr, cc):
            await redraw_pvp_local("Нужно продолжить рубку этой шашкой.", selected=(cr, cc))
            return

        _, caps = get_piece_moves(board, cr, cc, color)
        cap_dests = [(rt, ct) for (rt, ct, _, _) in caps]

        if (r, c) not in cap_dests:
            await callback.answer("Ты обязан продолжить рубку этой же шашкой.")
            return

        for (r_to, c_to, rk, ck) in caps:
            if (r_to, c_to) == (r, c):
                has_more, nr, nc = apply_move(board, cr, cc, r_to, c_to, (rk, ck), color)
                if has_more:
                    game.chain_mode = True
                    game.chain_pos = (nr, nc)
                    game.selected = (nr, nc)
                    await redraw_pvp_local("Продолжай рубку!", selected=(nr, nc))
                    return
                else:
                    game.chain_mode = False
                    game.chain_pos = None
                    game.selected = None
                    game.turn = "b" if game.turn == "w" else "w"

                    if await check_pvp_over(chat_id):
                        await redraw_pvp_local()
                        return
                    await redraw_pvp_local("Рубка завершена.")
                    return

    # обычный режим
    if game.selected is None:
        if piece == ".":
            await callback.answer("Выбери свою шашку.")
            return
        if color == "w" and not is_white(piece):
            await callback.answer("Это не твоя шашка.")
            return
        if color == "b" and not is_black(piece):
            await callback.answer("Это не твоя шашка.")
            return

        moves, caps = get_piece_moves(board, r, c, color)
        if not moves and not caps:
            await callback.answer("Эта шашка не может ходить.")
            return

        game.selected = (r, c)
        await redraw_pvp_local("Шашка выбрана.", selected=(r, c))
        return

    sr, sc = game.selected
    if (r, c) == (sr, sc):
        game.selected = None
        await redraw_pvp_local("Выбор снят.")
        return

    moves, caps = get_piece_moves(board, sr, sc, color)
    global_caps = any_captures_available(board, color)
    cap_dests = [(rt, ct) for (rt, ct, _, _) in caps]

    if global_caps and (r, c) not in cap_dests:
        await callback.answer("Есть обязательная рубка. Нужно рубить.")
        return

    # рубка
    if (r, c) in cap_dests:
        for (r_to, c_to, rk, ck) in caps:
            if (r_to, c_to) == (r, c):
                has_more, nr, nc = apply_move(board, sr, sc, r_to, c_to, (rk, ck), color)
                if has_more:
                    game.chain_mode = True
                    game.chain_pos = (nr, nc)
                    game.selected = (nr, nc)
                    await redraw_pvp_local("Есть продолжение рубки!", selected=(nr, nc))
                    return
                else:
                    game.chain_mode = False
                    game.chain_pos = None
                    game.selected = None
                    game.turn = "b" if game.turn == "w" else "w"

                    if await check_pvp_over(chat_id):
                        await redraw_pvp_local()
                        return
                    await redraw_pvp_local("Рубка выполнена.")
                    return

    # простой ход
    if (r, c) in moves and not global_caps:
        has_more, nr, nc = apply_move(board, sr, sc, r, c, None, color)
        game.selected = None
        game.chain_mode = False
        game.chain_pos = None
        game.turn = "b" if game.turn == "w" else "w"

        if await check_pvp_over(chat_id):
            await redraw_pvp_local()
            return
        await redraw_pvp_local("Ход выполнен.")
        return

    await callback.answer("Так ходить нельзя.")


# ---------------------- MAIN ---------------------- #

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
