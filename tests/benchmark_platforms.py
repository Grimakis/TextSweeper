"""Exercise unmodified tokenized TextSweeper on each supported system ROM and display."""
import csv
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor


def check(send, model, mode, choices, size):
    stride = 80 if size > 3 else 40
    w = 32 if size <= 3 else 64
    h = 8 * ((size - 1) % 3 + 1)
    cells = w * h
    center = (h // 2 - 1) * w + w // 2
    indices = set(range(cells))

    def nearby(i):
        y, x = divmod(i, w)
        return {r*w+c for r in range(max(y-1, 0), min(y+2, h))
                for c in range(max(x-1, 0), min(x+2, w))}

    def travel(a, b):
        dx, dy = b % w - a % w, b // w - a // w
        return ('d' if dx > 0 else 'a') * abs(dx) + ('s' if dy > 0 else 'w') * abs(dy)

    def display(screen, board, loss=False):
        for i, tile in enumerate(board):
            glyph = 239
            if loss and tile & 16:
                glyph = 42
            elif tile & 32:
                glyph = 255
            elif tile & 128:
                glyph = 48 + (tile & 15) if tile & 15 else 32
            actual = screen[(i // w)*stride + 8 + i % w]
            assert actual == glyph, (i, tile, actual, glyph)
        if not loss and b'WIN!' not in screen:
            assert screen[:8] == b'    TEXT'
            assert screen[stride:stride+8] == b' SWEEPER'
            remaining = sum(not (v & 144) for v in board)
            assert int(screen[5*stride:5*stride+8]) == remaining

    pick = str(size) if choices > 1 else ''
    setup, _, _, menu, _ = send('@ ')
    if mode:
        assert len(menu) == 40 * 25
    if pick:
        assert b'Select Minefield Size' in menu
        for n in range(1, 7):
            assert (f'{n}. '.encode() in menu) == (n <= choices)
        elapsed, _, _, menu, _ = send(pick)
        setup += elapsed
    if mode:
        assert len(menu) == 40 * 25
    count = 52 * (cells // 256)
    assert f'Hard   ({count})'.encode() in menu
    elapsed, _, _, initial, board = send('3')
    setup += elapsed
    if mode:
        assert len(initial) == stride * 25
    assert board == bytes(cells)
    assert int(initial[5*stride:5*stride+8]) == cells - count
    opening, resident, gap, screen, board = send(' ')
    mines = {i for i, v in enumerate(board) if v & 16}
    assert len(mines) == count and not nearby(center) & mines
    counts = [len(nearby(i) & mines) for i in range(cells)]

    def flood(pending, seen):
        while pending:
            i = pending.pop()
            if i not in seen and i not in mines:
                seen.add(i)
                if not counts[i]:
                    pending.update(nearby(i) - seen)
        return seen

    def verify(data, seen, flags):
        assert data == bytes(counts[i] + 16*(i in mines) + 32*(i in flags)
                             + 128*(i in seen) for i in range(cells))

    opened = flood({center}, set())
    verify(board, opened, set())
    display(screen, board)
    target = next(i for i in sorted(opened) if counts[i] and nearby(i)-opened-mines)
    flags = nearby(target) & mines
    pos = center
    for i in sorted(flags):
        _, _, _, flagged, data = send(travel(pos, i)+'f')
        pos = i
    verify(data, opened, flags)
    display(flagged, data)
    help_on, _, _, overlay, _ = send('h')
    assert b'Controls' in overlay and overlay[8*stride:] == flagged[8*stride:]
    help_off, _, _, restored, data = send('h')
    assert restored == flagged
    assert b'[R]esume' in send('!')[3]
    assert send('r')[3] == flagged
    verify(send('f')[4], opened, flags - {pos})
    assert send('f')[4] == data
    _, _, _, screen, board = send(travel(pos, target)+'|')
    chord = flood(nearby(target), opened.copy())
    assert chord > opened
    verify(board, chord, flags)
    display(screen, board)
    mine = min(mines-flags, key=lambda i: len(travel(target, i)))
    _, _, _, screen, board = send(travel(target, mine)+' ')
    assert b'LOSE!' in screen
    display(screen, board, True)
    title = send('y')[3]
    assert b'TEXT SWEEPER' in title
    prompt = send(' '+pick+'5')[3]
    if mode:
        assert len(title) == len(prompt) == 40 * 25
    _, _, _, screen, board = send('10| ')
    assert len(board) == cells and sum(bool(v & 16) for v in board) == 10
    pos = center
    while b'WIN!' not in screen:
        safe = {i for i, v in enumerate(board) if not v & 144}
        i = min(safe, key=lambda i: len(travel(pos, i)))
        _, _, _, screen, board = send(travel(pos, i)+' ')
        assert board[i] & 128, (pos, i, screen[:90])
        pos = i
    assert all(v & 144 for v in board)
    display(screen, board)
    if mode:
        assert len(send('>n')[3]) == 40 * 25
    # Clamp beyond the lower-right corner and open at maximum density.
    maximum = 217 * (cells // 256)
    send('@ '+pick+f'5{maximum}|'+travel(center, cells-1)+'ds')
    dense, _, _, screen, board = send(' ')
    mines = {i for i, v in enumerate(board) if v & 16}
    assert len(mines) == maximum and not nearby(cells-1) & mines
    counts = [len(nearby(i) & mines) for i in range(cells)]
    verify(board, flood({cells-1}, set()), set())
    display(screen, board)
    title = send('!T')[3]
    assert b'TEXT SWEEPER' in title
    if mode:
        assert len(title) == 40 * 25
    assert b'[M]enu' in send(' '+pick+'3!')[3]
    assert len(send('>m')[3]) == (1000 if mode else len(title))
    return model, mode or 'LCD', f'{w}x{h}', setup, opening, len(opened), help_on, help_off, resident, gap, dense


def check_title_resize(send):
    # Reuse one running BASIC session, including the loader and F8 trap.
    send('@')
    for size in (3, 6, 3, 6):
        width = 32 if size == 3 else 64
        stride = 40 if size == 3 else 80
        menu = send(' ' + str(size))[3]
        assert len(menu) == 40 * 25 and b'Select Difficulty' in menu
        _, _, _, screen, board = send('2')
        assert len(screen) == stride * 25 and board == bytes(width * 24)
        board = send(' ')[4]
        assert sum(bool(v & 16) for v in board) == 46 * (width * 24 // 256)
        title = send('!t')[3]
        assert len(title) == 40 * 25 and b'TEXT SWEEPER' in title


def run(pair):
    model, mode = pair
    choices = 6 if mode else (2 if model == 200 else 1)
    with subprocess.Popen([sys.argv[1], str(model), str(mode), *sys.argv[2:]],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as process:
        def send(keys):
            print(keys, file=process.stdin, flush=True)
            row = process.stdout.readline().split()
            if len(row) not in (4, 5):
                raise RuntimeError(f'Unexpected probe response after {keys!r}')
            board = bytes.fromhex(row[4]) if len(row) == 5 else b''
            return (*map(int, row[:3]), bytes.fromhex(row[3]), board)

        if mode:
            title = send('@')[3]
            assert len(title) == 40 * 25 and b'TEXT SWEEPER' in title
        results = []
        for size in range(1, choices+1):
            try:
                results.append(check(send, model, mode, choices, size))
            except Exception as exc:
                raise RuntimeError((model, mode, size)) from exc
        if mode:
            check_title_resize(send)
        return results


if __name__ == '__main__':
    if len(sys.argv) != 5 or not __debug__:
        sys.exit('Run without -O: benchmark_platforms.py PROBE ROM_DIR DVI_DIR TSWEEP.BA')
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow('model,start_display,size,setup,opening,opened,help_show,help_restore,resident,stack_gap,dense_corner'.split(','))
    with ThreadPoolExecutor(3) as pool:
        for rows in pool.map(run, [(m, d) for m in (100, 102, 200) for d in (0, 40, 80)]):
            writer.writerows(rows)
            sys.stdout.flush()
