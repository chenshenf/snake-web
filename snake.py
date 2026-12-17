#!/usr/bin/env python3
"""
Terminal Snake game using curses (no external deps).
- Controls: Arrow keys or WASD. 'p' to pause, 'q' to quit, 'r' to restart on game over.
- Number keys 1-5 switch difficulty (speed presets) any time.
- Play inside your terminal. Resize to at least ~40x20.
"""
import curses
import random
import time
from collections import deque

# Directions as (dy, dx)
DIRS = {
    'UP':    (-1, 0),
    'DOWN':  (1, 0),
    'LEFT':  (0, -1),
    'RIGHT': (0, 1),
}

KEY_TO_DIR = {
    curses.KEY_UP: 'UP',
    curses.KEY_DOWN: 'DOWN',
    curses.KEY_LEFT: 'LEFT',
    curses.KEY_RIGHT: 'RIGHT',
    ord('w'): 'UP', ord('W'): 'UP',
    ord('s'): 'DOWN', ord('S'): 'DOWN',
    ord('a'): 'LEFT', ord('A'): 'LEFT',
    ord('d'): 'RIGHT', ord('D'): 'RIGHT',
}

BORDER_CH = '#'
SNAKE_HEAD_CH = 'O'
SNAKE_BODY_CH = 'o'
FOOD_CH = '*'
OBSTACLE_CH = 'X'
EMPTY_CH = ' '

MIN_HEIGHT = 20
MIN_WIDTH = 40

# Five difficulty presets
DIFFICULTIES = [
    ("悠闲 Easy", 220),
    ("标准 Normal", 160),
    ("进阶 Fast", 120),
    ("疯狂 Hard", 90),
    ("地狱 Insane", 65),
]
FOOD_COUNT = 3  # number of food dots on board at once
OBSTACLE_COUNT = 10  # only active on difficulty 3+
BLINK_DURATION = 10.0  # seconds for "灵光穿越" (ignore obstacles)
DEVOUR_DURATION = 10.0  # seconds for "吞食天下" (eat 3x3, obstacles worth 3)


def clamp_speed(ms: int) -> int:
    return max(40, min(300, ms))


def place_food(free_cells):
    # Choose a random free cell for food; return None if no free cells
    if not free_cells:
        return None
    return random.choice(free_cells)


def draw_borders(stdscr, h, w):
    # Draw a simple border rectangle
    for x in range(w):
        stdscr.addch(0, x, BORDER_CH)
        stdscr.addch(h - 1, x, BORDER_CH)
    for y in range(h):
        stdscr.addch(y, 0, BORDER_CH)
        stdscr.addch(y, w - 1, BORDER_CH)


def draw_status(stdscr, score, high, speed_ms, diff_label, charges, has_obs, attack_ready, blink_active, devour_active):
    obs_txt = "ON" if has_obs else "OFF"
    atk_txt = "READY" if attack_ready else "-"
    blink_txt = "ON" if blink_active else "OFF"
    devour_txt = "ON" if devour_active else "OFF"
    status = (
        f" Score:{score} High:{high} Speed:{speed_ms}ms Diff:{diff_label} "
        f"Charges:{charges} Attack:{atk_txt} Blink:{blink_txt} Devour:{devour_txt} Obst:{obs_txt} "
        f"(Arrows/WASD) 1-5:Diff j:Attack k:Blink l:Devour p:Pause q:Quit "
    )
    h, w = stdscr.getmaxyx()
    # Put status on the top border line centered-ish
    y = 0
    x = max(1, (w - len(status)) // 2)
    for i, ch in enumerate(status):
        if x + i < w - 1:
            stdscr.addch(y, x + i, ch)


def game_loop(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.keypad(True)
    curses.noecho()
    curses.cbreak()

    # Colors if available
    if curses.has_colors():
        curses.start_color()
        curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)  # snake
        curses.init_pair(2, curses.COLOR_RED, curses.COLOR_BLACK)    # food
        curses.init_pair(3, curses.COLOR_CYAN, curses.COLOR_BLACK)   # status
        curses.init_pair(4, curses.COLOR_YELLOW, curses.COLOR_BLACK) # head
    else:
        # Fallback to pair 0 (default)
        pass

    high_score = 0
    difficulty_idx = 1  # default to Normal
    break_charges = 0
    attack_ready = False
    blink_until = 0.0
    devour_until = 0.0

    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()
        if h < MIN_HEIGHT or w < MIN_WIDTH:
            msg = f"Resize terminal to at least {MIN_WIDTH}x{MIN_HEIGHT}. Current: {w}x{h}"
            stdscr.addstr(0, 0, msg[:max(0, w-1)])
            stdscr.refresh()
            # Block a little to avoid busy loop
            time.sleep(0.2)
            # Check if user wants to quit anyway
            ch = stdscr.getch()
            if ch in (ord('q'), ord('Q')):
                return
            continue

        # Play area is inside the border (1..h-2, 1..w-2)
        draw_borders(stdscr, h, w)

        # Init snake centered
        start_y, start_x = h // 2, w // 2
        snake = deque()
        snake.append((start_y, start_x))
        snake.append((start_y, start_x - 1))
        snake.append((start_y, start_x - 2))
        direction = 'RIGHT'
        next_dir = direction
        score = 0
        base_speed = DIFFICULTIES[difficulty_idx][1]
        speed_ms = base_speed
        last_tick = time.time()
        paused = False
        attack_ready = False
        blink_until = 0.0
        devour_until = 0.0
        obstacles = []

        # Precompute empty cells set for food placement
        def compute_free():
            free = []
            for y in range(1, h - 1):
                for x in range(1, w - 1):
                    if (y, x) not in snake and (y, x) not in obstacles:
                        free.append((y, x))
            return free

        foods = []

        def refill_obstacles():
            if difficulty_idx < 2:
                obstacles.clear()
                return
            free = set(compute_free())
            random_free = list(free)
            random.shuffle(random_free)
            while len(obstacles) < OBSTACLE_COUNT and random_free:
                cell = random_free.pop()
                obstacles.append(cell)

        def refill_foods():
            free = set(compute_free())
            for fy, fx in foods:
                free.discard((fy, fx))
            while len(foods) < FOOD_COUNT and free:
                cell = place_food(list(free))
                if cell is None:
                    break
                foods.append(cell)
                free.discard(cell)

        refill_obstacles()
        refill_foods()

        while True:
            # Input handling (non-blocking)
            ch = stdscr.getch()
            if ch != -1:
                if ch in (ord('q'), ord('Q')):
                    return  # quit whole game
                if ch in (ord('p'), ord('P')):
                    paused = not paused
                elif ch in (ord('1'), ord('2'), ord('3'), ord('4'), ord('5')):
                    difficulty_idx = int(chr(ch)) - 1
                    base_speed = DIFFICULTIES[difficulty_idx][1]
                    speed_ms = base_speed
                    refill_obstacles()
                elif ch in (ord('j'), ord('J')):
                    if break_charges > 0:
                        attack_ready = True
                elif ch in (ord('k'), ord('K')):
                    if break_charges >= 3:
                        break_charges -= 3
                        attack_ready = False
                        blink_until = time.time() + BLINK_DURATION
                elif ch in (ord('l'), ord('L')):
                    if break_charges >= 10:
                        break_charges -= 10
                        attack_ready = False
                        devour_until = time.time() + DEVOUR_DURATION
                elif ch in KEY_TO_DIR:
                    cand = KEY_TO_DIR[ch]
                    # Prevent reversing into itself
                    dy, dx = DIRS[cand]
                    cdy, cdx = DIRS[direction]
                    if (dy, dx) != (-cdy, -cdx):
                        next_dir = cand

            # Draw status
            if curses.has_colors():
                stdscr.attron(curses.color_pair(3))
            now_ts = time.time()
            blink_active = now_ts < blink_until
            devour_active = now_ts < devour_until
            draw_status(stdscr, score, high_score, speed_ms, DIFFICULTIES[difficulty_idx][0], break_charges, difficulty_idx >= 2, attack_ready, blink_active, devour_active)
            if curses.has_colors():
                stdscr.attroff(curses.color_pair(3))

            if paused:
                pause_msg = " PAUSED - press 'p' to resume "
                py = h // 2
                px = max(2, (w - len(pause_msg)) // 2)
                stdscr.addstr(py, px, pause_msg)
                stdscr.refresh()
                time.sleep(0.05)
                continue

            # Tick based on speed
            now = time.time()
            if (now - last_tick) * 1000.0 < speed_ms:
                # Limit CPU
                time.sleep(0.002)
                continue
            last_tick = now

            # Advance
            direction = next_dir
            dy, dx = DIRS[direction]
            head_y, head_x = snake[0]
            new_head = (head_y + dy, head_x + dx)
            now_ts = time.time()
            blink_active = now_ts < blink_until
            devour_active = now_ts < devour_until

            # Collisions with walls
            if new_head[0] == 0 or new_head[0] == h - 1 or new_head[1] == 0 or new_head[1] == w - 1:
                high_score = max(high_score, score)
                break
            # Collisions with obstacles
            if new_head in obstacles:
                if blink_active or devour_active:
                    pass  # ignore obstacles during blink
                elif attack_ready and break_charges > 0:
                    break_charges -= 1
                    attack_ready = False
                    obstacles.remove(new_head)
                else:
                    high_score = max(high_score, score)
                    break

            # Collisions with self
            # allow stepping onto tail only if we are not eating (tail will move)
            tail_will_move = True
            if blink_active or devour_active:
                for fy, fx in foods:
                    if abs(fy - new_head[0]) <= 1 and abs(fx - new_head[1]) <= 1:
                        tail_will_move = False
                        break
                if tail_will_move:
                    for oy, ox in obstacles:
                        if abs(oy - new_head[0]) <= 1 and abs(ox - new_head[1]) <= 1:
                            tail_will_move = False
                            break
            else:
                for fy, fx in foods:
                    if (fy, fx) == new_head:
                        tail_will_move = False
                        break
            check_len = len(snake) - (1 if tail_will_move else 0)
            if new_head in list(snake)[:check_len]:
                high_score = max(high_score, score)
                break

            # Move snake
            snake.appendleft(new_head)

            eaten_indices = []
            eaten_obstacles = []
            if devour_active:
                for idx, cell in enumerate(foods):
                    fy, fx = cell
                    if abs(fy - new_head[0]) <= 1 and abs(fx - new_head[1]) <= 1:
                        eaten_indices.append(idx)
                for idx, cell in enumerate(obstacles):
                    oy, ox = cell
                    if abs(oy - new_head[0]) <= 1 and abs(ox - new_head[1]) <= 1:
                        eaten_obstacles.append(idx)
            else:
                for idx, cell in enumerate(foods):
                    if new_head == cell:
                        eaten_indices.append(idx)
                        break

            if eaten_indices:
                eaten_indices.sort(reverse=True)
                for _ in eaten_indices:
                    score += 1
                    break_charges += 1
                    speed_ms = clamp_speed(int(speed_ms * 0.96))
                for i in eaten_indices:
                    foods.pop(i)
            if eaten_obstacles:
                eaten_obstacles.sort(reverse=True)
                for i in eaten_obstacles:
                    obstacles.pop(i)
                    for _ in range(3):  # each obstacle counts as 3 energy
                        score += 1
                        break_charges += 1
                        speed_ms = clamp_speed(int(speed_ms * 0.96))
            if eaten_indices or eaten_obstacles:
                refill_foods()
            else:
                # Normal movement, remove tail
                snake.pop()

            # Draw frame
            # Clear play area inside border
            for y in range(1, h - 1):
                stdscr.move(y, 1)
                stdscr.clrtoeol()

            # Draw foods
            for fy, fx in foods:
                if curses.has_colors():
                    stdscr.attron(curses.color_pair(2))
                stdscr.addch(fy, fx, FOOD_CH)
                if curses.has_colors():
                    stdscr.attroff(curses.color_pair(2))

            # Draw obstacles
            for oy, ox in obstacles:
                if curses.has_colors():
                    stdscr.attron(curses.color_pair(2))
                stdscr.addch(oy, ox, OBSTACLE_CH)
                if curses.has_colors():
                    stdscr.attroff(curses.color_pair(2))

            # Draw snake
            for idx, (y, x) in enumerate(snake):
                if idx == 0:
                    if curses.has_colors():
                        stdscr.attron(curses.color_pair(4))
                    stdscr.addch(y, x, SNAKE_HEAD_CH)
                    if curses.has_colors():
                        stdscr.attroff(curses.color_pair(4))
                else:
                    if curses.has_colors():
                        stdscr.attron(curses.color_pair(1))
                    stdscr.addch(y, x, SNAKE_BODY_CH)
                    if curses.has_colors():
                        stdscr.attroff(curses.color_pair(1))

            stdscr.refresh()

        # Game over screen
        over_msg = f" Game Over! Score: {score}  High: {high_score}  (r)estart  (q)uit "
        oy = h // 2
        ox = max(2, (w - len(over_msg)) // 2)
        stdscr.addstr(oy, ox, over_msg)
        stdscr.refresh()

        # Wait for r/q
        stdscr.nodelay(False)
        while True:
            ch = stdscr.getch()
            if ch in (ord('q'), ord('Q')):
                return
            if ch in (ord('r'), ord('R')):
                stdscr.nodelay(True)
                break


def main():
    curses.wrapper(game_loop)


if __name__ == '__main__':
    main()
