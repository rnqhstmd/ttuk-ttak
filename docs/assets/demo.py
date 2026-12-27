"""README 맨 위 도트 애니메이션(demo.gif)을 그린다.

    pip install pillow
    npm pack galmuri && tar xzf galmuri-*.tgz     # 도트 한글 폰트 (OFL-1.1)
    python docs/assets/demo.py package/dist

1막: 동료가 남긴 결정과 다른 요청이 오면 먼저 묻는다.
2막: 파란 도깨비불(뚝)이 만들고 빨간 도깨비불(딱)이 따진다.
"""
import math
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, SCALE, TICK = 320, 136, 5, 80  # 도트 크기, 확대 배율, 한 프레임(ms)

COLORS = {  # Sweetie 16
    "k": "1a1c2c", "u": "5d275d", "r": "b13e53", "o": "ef7d57", "y": "ffcd75", "l": "a7f070", "g": "38b764", "t": "257179",
    "n": "29366f", "b": "3b5dc9", "s": "41a6f6", "c": "73eff7", "w": "f4f4f4", "a": "94b0c2", "e": "566c86", "f": "333c57",
}
KEYS = "".join(COLORS)
CLEAR = 16
PALETTE = [int(COLORS[key][i:i + 2], 16) for key in KEYS for i in (0, 2, 4)] + [255, 0, 255]

SPRITES = {
    "flame": """
        ..........n...........
        .........nsn..........
        .........nssn.........
        ........nscsn...n.....
        ...n....nscsbn.nsn....
        ..nsn..nsccssbnnsn....
        ..nssn.nsccssbnsbn....
        ...nssnssccssbssbn....
        ...nsssscccsssssbn....
        ..nssscccccccssssbn...
        ..nssccccccccccssbn...
        .nssccwwwwwwwwccssbn..
        .nsccwwwwwwwwwwccsbn..
        nssccwwwwwwwwwwccssbn.
        nsccwwwwwwwwwwwwccsbn.
        nsccwwkkwwwwkkwwccsbn.
        nsccwwkkwwwwkkwwccsbn.
        nsccwwkkwwwwkkwwccsbn.
        nssccwwwwwwwwwwccssbn.
        .nsccwwwwkkwwwwccsbn..
        .nssccwwwwwwwwccssbn..
        ..nbssccccccccssbbn...
        ...nbbssssssssbbbn....
        .....nnnnnnnnnnn......
    """,
    "club": """
        ..uuuuuu..
        .uywyyyou.
        .uyyyyoou.
        uwyyyyyoou
        .uyyyyoou.
        .uywyyyou.
        .uyyyyoou.
        uwyyyyyoou
        .uyyyyoou.
        .uywyyyou.
        .uyyyyoou.
        ..uyyyou..
        ..uyyyou..
        ...uyou...
        ..uuuuuu..
        ...uoou...
        ...uoou...
        ...uoou...
        ..uuuuuu..
    """,
    "gavel": """
        uuuuuuuuuuuuu
        uoyuooooouoyu
        uooyoooooyoru
        uooroooooroou
        uooroooooroou
        uorruooourrou
        uuuuuuuuuuuuu
        .....uyu.....
        .....uou.....
        .....uou.....
        .....uou.....
        .....uou.....
        .....uou.....
        .....uou.....
        .....uuu.....
    """,
    "dev": """
        .......uuuuuuuuuu.......
        .....uuuuuuuuuuuuuu.....
        ....uuuuuuuuuuuuuuuu....
        ...uuuuuuuuuuuuuuuuuu...
        ...uuuuuyyuuuuuyyuuuu...
        ..uuuuyyyyyyuuyyyyyuuu..
        ..uuuyyyyyyyyyyyyyyuuu..
        ..uuuyyyyyyyyyyyyyyuuu..
        ..uuyyykkyyyyyykkyyyuu..
        ..uuyyykkyyyyyykkyyyuu..
        ..uuyyykkyyyyyykkyyyuu..
        ..uuyooyyyyyyyyyyooyuu..
        ..uuuyyyyyyuuyyyyyyuuu..
        ..uuuuyyyyyyyyyyyyuuuu..
        ...uuuuyyyyyyyyyyuuuu...
        ....uuu..oyyyyo..uuu....
        ......gggggyyggggg......
        ....gggggggggggggggg....
        ...gggggggwggwggggggg...
        ..ggggggggwggwgggggggg..
        ..gggtggggggggggggtggg..
        ..gggtggggggggggggtggg..
        ..gggtggggggggggggtggg..
        ..gggtggggggggggggtggg..
    """,
    "laptop": """
        .aaaaaaaaaaaaaaaaaaaaaaaa.
        aeeeeeeeeeeeeeeeeeeeeeeeea
        aeeeeeeeeeeeeeeeeeeeeeeeea
        aeeeeeeeeeeeeeeeeeeeeeeeea
        aeeeeeeeeweeeeeeeeeeeeeeea
        aeeeeeeeeeweeeeeeeeeeeeeea
        aeeeeeeeeweewwweeeeeeeeeea
        aeeeeeeeeeeeeeeeeeeeeeeeea
        aeeeeeeeeeeeeeeeeeeeeeeeea
        aaaaaaaaaaaaaaaaaaaaaaaaaa
    """,
    "check": """
        ......ww
        .....www
        w...www.
        ww.www..
        .wwww...
        ..ww....
    """,
    "cross": """
        ww..ww
        wwwwww
        .wwww.
        .wwww.
        wwwwww
        ww..ww
    """,
    "alert": """
        .uuuu.
        uyyyyu
        uyyyyu
        uyyyyu
        uyyyyu
        uyyyyu
        .uyyu.
        .uyyu.
        ..uu..
        .uyyu.
        .uyyu.
        ..uu..
    """,
}
TO_RED = str.maketrans("nbsc", "uroy")


def index(key):
    return CLEAR if key == "." else KEYS.index(key)


@lru_cache(None)
def sprite(name, red=False):
    rows = [row.strip() for row in SPRITES[name].strip().splitlines()]
    if red:
        rows = [row.translate(TO_RED) for row in rows]
    image = Image.new("P", (len(rows[0]), len(rows)), CLEAR)
    image.putdata([index(key) for row in rows for key in row])
    return image


def paste(canvas, image, x, y):
    mask = image.point([0 if i == CLEAR else 255 for i in range(256)], "L").convert("1")
    canvas.paste(image, (round(x), round(y)), mask)


@lru_cache(None)
def turned(name, angle):
    """손잡이 끝을 축으로 돌린 그림과 축 위치. 8배로 키워 돌린 뒤 줄여 모서리가 덜 깨지게 한다."""
    image = sprite(name)
    reach = image.height + image.width
    big = Image.new("P", (reach * 16, reach * 16), CLEAR)
    big.paste(image.resize((image.width * 8, image.height * 8)), ((reach - image.width // 2) * 8, (reach - image.height + 1) * 8))
    return big.rotate(-angle, Image.NEAREST, fillcolor=CLEAR).resize((reach * 2, reach * 2), Image.NEAREST), reach


def flame(canvas, x, y, tick, red=False, blink=False):
    """(x, y)는 바닥 가운데. 위쪽 줄일수록 좌우로 크게 흔들린다."""
    image = sprite("flame", red)
    left, top = round(x) - 11, round(y) - image.height
    for row in range(image.height):
        sway = round(math.sin(tick * 0.9 + row * 0.55 + (2 if red else 0)) * max(0, 9 - row) / 4.5)
        paste(canvas, image.crop((0, row, image.width, row + 1)), left + sway, top + row)
    draw = ImageDraw.Draw(canvas)
    if red:  # 따지는 쪽은 눈썹이 있다
        draw.line((left + 5, top + 13, left + 8, top + 14), fill=index("u"))
        draw.line((left + 12, top + 14, left + 15, top + 13), fill=index("u"))
    if blink:
        for eye in (6, 12):
            draw.rectangle((left + eye, top + 15, left + eye + 1, top + 16), fill=index("w"))


def tool(canvas, red, x, y, angle, face):
    image, pivot = turned("gavel" if red else "club", angle)
    if face < 0:
        image = image.transpose(Image.FLIP_LEFT_RIGHT)
        x += 1
    paste(canvas, image, x - pivot, y - pivot)
    x, y = round(x), round(y)
    ImageDraw.Draw(canvas).rectangle((x - 1, y - 2, x + 1, y), fill=index("w"), outline=index("u" if red else "n"))


FONTS = {"body": ("Galmuri11", 12), "bold": ("Galmuri11-Bold", 12), "small": ("Galmuri9", 10), "tiny": ("Galmuri7", 8)}


@lru_cache(None)
def words(text, style, key, zoom=1, edge=None):
    name, size = FONTS[style]
    face = ImageFont.truetype(str(Path(sys.argv[1]) / f"{name}.ttf"), size)
    image = Image.new("P", (face.getbbox(text)[2] + 2, size + 3), CLEAR)
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"
    if edge:
        for dx in range(3):
            for dy in range(3):
                draw.text((dx, dy), text, font=face, fill=index(edge))
    draw.text((1, 1), text, font=face, fill=index(key))
    return image.resize((image.width * zoom, image.height * zoom), Image.NEAREST)


def box(canvas, x, y, width, height, fill, edge):
    """모서리 한 점을 깎은 상자."""
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((x + 1, y, x + width - 2, y + height - 1), fill=index(edge))
    draw.rectangle((x, y + 1, x + width - 1, y + height - 2), fill=index(edge))
    draw.rectangle((x + 1, y + 1, x + width - 2, y + height - 2), fill=index(fill))


def bubble(canvas, x, y, text, tail, shown=None):
    box(canvas, x, y, words(text, "body", "k").width + 11, 22, "w", "k")
    draw = ImageDraw.Draw(canvas)
    for i in range(5):
        draw.line((tail + i // 2, y + 20 + i, tail + 6 - i, y + 20 + i), fill=index("w"))
    paste(canvas, words(text[:shown], "body", "k"), x + 6, y + 4)


def card(canvas, x, y, who, what, fresh=False):
    width = words(what, "bold", "k").width + 15
    box(canvas, x + 2, y + 2, width, 36, "k", "k")
    box(canvas, x, y, width, 36, "w", "e")
    ImageDraw.Draw(canvas).rectangle((x + 1, y + 1, x + 4, y + 34), fill=index("g" if fresh else "y"))
    paste(canvas, words(who, "small", "e"), x + 9, y + 4)
    paste(canvas, words(what, "bold", "k"), x + 9, y + 17)


BOOKS = {  # 색과 두께. Y는 뽑아 볼 기록.
    "context": "s4 b4 g5 a4 r5 t4 y5 b5 s4 o4 e5 g4 b5 a4",
    ".dev": "r5 a4 e5 s4 t5 Y6 g4 a4 b5 t4 r5 s4 e4",
}


def shelf(canvas, x, floor, pulled):
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((x, floor - 57, x + 73, floor - 1), fill=index("u"))
    for row, (name, books) in enumerate(BOOKS.items()):
        base = floor - 38 + row * 27
        draw.rectangle((x + 3, base - 16, x + 70, base), fill=index("k"))
        at = x + 4
        for n, book in enumerate(books.split()):
            key, wide, tall = book[0], int(book[1]), 11 + (n * 7 + row) % 5
            if key != "Y" or not pulled:
                draw.rectangle((at, base - tall, at + wide - 1, base), fill=index(key.lower()))
                draw.line((at, base - tall + 2, at + wide - 1, base - tall + 2), fill=index("k" if n % 3 else key.lower()))
            at += wide + (1 if n in (4, 9) else 0)
        draw.rectangle((x + 3, base + 1, x + 70, base + 9), fill=index("o"))
        draw.line((x + 3, base + 9, x + 70, base + 9), fill=index("r"))
        label = words(name, "tiny", "k")
        paste(canvas, label, x + 37 - label.width // 2, base - 1)


BLOCKS = (("계획", "b"), ("테스트", "g"), ("구현", "g"), ("리뷰", "o"), ("검증", "g"), ("커밋", "y"))
STEP, FIRST, TOP = 52, 5, 92  # 블록 간격, 첫 블록의 왼쪽, 블록 윗면
OFF, HALF, ON, FAIL = range(4)


def block(canvas, i, cam, state, press):
    name, key = BLOCKS[i]
    x, y = W + FIRST + i * STEP - cam, TOP + press
    fill = {OFF: "f", HALF: "n", ON: key, FAIL: "r"}[state]
    box(canvas, x, y, STEP - 2, 34, fill, "e" if state == OFF else "w")
    shine = {"f": "e", "n": "b", "b": "s", "g": "l", "r": "o", "o": "y", "y": "w"}[fill]
    ImageDraw.Draw(canvas).line((x + 2, y + 2, x + STEP - 5, y + 2), fill=index(shine))
    ink = "a" if state == OFF else "k" if fill in "gyo" else "w"
    label = words(name, "body", ink)
    icon = {ON: "check", FAIL: "cross"}.get(state)
    left = x + (STEP - 1 - label.width - (8 if icon else 0)) // 2
    paste(canvas, label, left, y + 11)
    if icon:
        mark = sprite(icon).point([index(ink) if v == index("w") else v for v in range(256)])
        paste(canvas, mark, left + label.width - 1, y + 15)


def sparks(canvas, x, y, age, many):
    draw = ImageDraw.Draw(canvas)
    for n in range(many if age < 4 else 0):
        turn = math.pi * (n + 0.5) / many
        near, far = 5 + age * 5, 9 + age * 6
        draw.line((x + math.cos(turn) * near, y - math.sin(turn) * near * 0.8,
                   x + math.cos(turn) * far, y - math.sin(turn) * far * 0.8), fill=index("yow"[n % 3]))


def ease(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


ASK, CHECK, ANSWER = "환불 14일로 늘려줘", "7일로 정했었는데, 바꿀까요?", "응, 14일로 바꾸고 커밋해줘"
FETCH, FOUND, QUESTION, REPLY, SCROLL, ARRIVE = 9, 18, 30, 60, 82, 96  # 1막의 시점
HITS = (  # 시점, 누가, 몇 번째 블록, 맞은 뒤 상태, 소리
    (111, "blue", 0, HALF, "뚝!"), (117, "red", 0, ON, "딱!"), (125, "blue", 1, FAIL, "뚝!"), (133, "blue", 2, ON, "뚝!"),
    (141, "red", 3, ON, "딱!"), (149, "blue", 4, ON, "뚝!"), (158, "blue", 5, HALF, ""), (158, "red", 5, ON, "뚝딱!"),
)
DONE, END = 166, 192
REST = 28  # 연장을 메고 있을 때의 각도


def spot(who, i):
    """i번째 블록을 치려고 내려서는 자리. 첫 블록과 마지막 블록은 둘이 마주 보고 친다."""
    middle = W + FIRST + i * STEP + STEP // 2 - 1
    apart = 19 if i in (0, 5) else 15
    return middle + apart if who == "red" and i in (0, 5) else middle - apart


def pose(who, tick):
    """(x, 뛴 높이, 연장 각도, 보는 쪽)"""
    first = spot(who, 0)
    if tick < SCROLL:
        there, back = ease((tick - FETCH) / 8), ease((tick - QUESTION + 5) / 6)
        if who == "red":
            return 190 + 16 * back, 0, REST, 1
        return 158 + 62 * there - 46 * back, abs(math.sin(there * math.pi * 2)) * 8 + math.sin(back * math.pi) * 6, REST, 1
    if tick < ARRIVE:
        step, start = ease((tick - SCROLL) / (ARRIVE - SCROLL)), 174 if who == "blue" else 206
        return start + (first - start) * step, abs(math.sin(step * math.pi * 3)) * 11, REST, 1
    x, face = first, -1 if who == "red" else 1
    for at, by, i, _, _ in HITS:
        if by != who:
            continue
        goal, turn = spot(who, i), -1 if who == "red" and i in (0, 5) else 1
        if tick < at - 5:
            break
        if tick < at:
            step = (tick - at + 5) / 5
            jump = math.sin(min(1, step * 1.05) * math.pi) * (18 + abs(goal - x) * 0.12)
            return x + (goal - x) * ease(step), jump, REST - 70 * ease(step * 1.6), turn
        if tick <= at + 2:
            return goal, 0, (125, 120, 84)[tick - at], turn
        x, face = goal, turn
    return x, abs(math.sin((tick - DONE) * 0.6)) * 6 if tick > DONE else 0, REST, face


def frame(tick):
    canvas = Image.new("P", (W, H), index("k"))
    canvas.putpalette(PALETTE)
    draw = ImageDraw.Draw(canvas)
    cam = round(W * ease((tick - SCROLL) / (ARRIVE - SCROLL)))
    shake = int(any(at == tick for at, *_ in HITS))
    for n in range(24):  # 별
        x, y = (n * 137 + 23) % (W * 2) - cam // 2, (n * 53 + 11) % 46
        draw.point((x, y), fill=index("w" if (tick // 6 + n) % 9 == 0 else "e" if n % 3 == 0 else "a"))
    floor = 108
    draw.rectangle((0, floor + shake, W, H), fill=index("f"))
    draw.line((0, floor + shake, W, floor + shake), fill=index("e"))

    if cam < W:
        typing = REPLY <= tick < REPLY + 16 and tick // 2 % 2
        paste(canvas, sprite("dev"), 30 - cam, 61 + typing)
        draw.rectangle((8 - cam, 94, 76 - cam, 97), fill=index("o"))
        draw.line((8 - cam, 98, 76 - cam, 98), fill=index("r"))
        for leg in (12, 70):
            draw.rectangle((leg - cam, 99, leg + 2 - cam, 111), fill=index("r"))
        paste(canvas, sprite("laptop"), 29 - cam, 84)
        shelf(canvas, 240 - cam, 112, pulled=tick >= FOUND)
    if cam > 0:
        state, press = [OFF] * 6, [0] * 6
        for at, _, i, after, _ in HITS:
            if tick >= at:
                state[i] = max(after, state[i]) if after != FAIL else FAIL
                press[i] = max(press[i], {0: 3, 1: 1}.get(tick - at, 0))
                if i == 2:  # 구현하면 실패하던 테스트가 통과한다
                    state[1] = ON
        for i in range(6):
            block(canvas, i, cam, state[i], press[i] + shake)
        for at, _, i, _, sound in HITS:
            if sound and at <= tick:
                sparks(canvas, FIRST + i * STEP + STEP // 2 - 1, TOP - 2, tick - at, 13 if sound == "뚝딱!" else 8)

    ground = 112 if cam < W // 2 else TOP
    for who in ("red", "blue"):
        x, up, angle, face = pose(who, tick)
        x -= cam
        if cam == 0:
            half = 9 - round(up / 5)
            draw.ellipse((x - half, ground, x + half, ground + 3), fill=index("k"))
        y = ground + (shake if not up else 0) - up
        flame(canvas, x, y, tick, who == "red", tick % 41 in ((0, 1) if who == "red" else (20, 21)))
        tool(canvas, who == "red", x + 11 * face, y - 6, angle, face)

    if tick < QUESTION - 2:
        bubble(canvas, 8, 32, ASK, 38)
    if FOUND <= tick < REPLY - 2:
        card(canvas, 207, 14 + (22, 5, 0)[min(2, tick - FOUND)], "민수 · 3월 12일", "환불은 7일까지")
    if FOUND + 1 <= tick < FOUND + 9:
        for who in ("blue", "red"):
            paste(canvas, sprite("alert"), pose(who, tick)[0] - 3, 72 - (tick % 4 < 2))
    if QUESTION <= tick < REPLY - 2:
        bubble(canvas, 62, 56, CHECK, 168)
    if REPLY <= tick < SCROLL - 1:
        bubble(canvas, 8, 32, ANSWER, 38, shown=tick - REPLY + 1)
    if ARRIVE + 1 <= tick < HITS[0][0] - 4:
        paste(canvas, words("만들고", "body", "c", 1, "k"), 7, 50)
        paste(canvas, words("따진다", "body", "o", 1, "k"), 47, 50)
    for at, who, i, _, sound in HITS:
        age = tick - at
        if sound and 0 <= age < 6:
            x = FIRST + i * STEP + STEP // 2 - 1
            shout = words(sound, "bold", "c" if who == "blue" else "y", 2, "n" if who == "blue" else "u")
            paste(canvas, shout, max(3, min(W - shout.width - 3, x - shout.width // 2)), 32 - (0, 3, 5, 6, 6, 6)[age])
    if tick >= DONE:
        slide = ease((tick - DONE) / 5)
        card(canvas, 92, round(-42 + 52 * slide), "지은 · 오늘", "환불은 14일까지", fresh=True)
        if slide == 1:
            note = words("다음 사람이 보게 .dev에 남김", "small", "a")
            paste(canvas, note, 144 - note.width // 2, 54)
    return canvas


def main():
    frames, durations = [], []
    for tick in range(END):
        image = frame(tick)
        if frames and image.tobytes() == frames[-1].tobytes():
            durations[-1] += TICK
        else:
            frames.append(image)
            durations.append(TICK)
    big = [image.resize((W * SCALE, H * SCALE), Image.NEAREST) for image in frames]
    out = Path(__file__).with_name("demo.gif")
    big[0].save(out, save_all=True, append_images=big[1:], duration=durations, loop=0, optimize=True, disposal=1)
    print(f"{out.name}: {len(big)}프레임, {sum(durations) / 1000:.1f}초, {out.stat().st_size / 1024:.0f}KB")


if __name__ == "__main__":
    main()
