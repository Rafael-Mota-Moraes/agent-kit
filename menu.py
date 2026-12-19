"""Seleção de componentes no terminal, com alternativa para terminais simples."""

import os
import sys
import textwrap


def choose(items, selected):
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM", "dumb") != "dumb":
        try:
            import curses
        except ImportError:
            pass
        else:
            try:
                return curses.wrapper(checklist, items, set(selected))
            except curses.error:
                pass
    return numbered(items, set(selected))


def checklist(screen, items, selected):
    import curses

    try:
        curses.curs_set(0)
    except curses.error:
        pass
    curses.set_escdelay(100)
    accent = curses.A_BOLD
    if curses.has_colors():
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        accent |= curses.color_pair(1)

    index = 0
    while True:
        height, width = screen.getmaxyx()
        if height < 12 or width < 50:
            raise curses.error("Terminal pequeno")
        left = max(2, (width - 78) // 2)
        columns = width - 2 * left
        rows = min(height - 10, len(items))
        first = min(max(0, index - rows // 2), len(items) - rows)
        top = max(0, (height - rows - 10) // 2)

        def line(y, text, style=0):
            screen.addnstr(top + y, left, text, columns, style)

        screen.erase()
        line(0, "AGENT KIT    /    Instalação", accent)
        line(2, f"O que você quer instalar?    {len(selected)} de {len(items)}", curses.A_BOLD)
        for pos in range(first, first + rows):
            item = items[pos]
            label = f" [{'x' if item.key in selected else ' '}]  {item.label}"
            style = curses.A_REVERSE if pos == index else (accent if item.key in selected else 0)
            line(4 + pos - first, label.ljust(columns), style)
        current = items[index]
        for n, part in enumerate(textwrap.wrap(current.detail, columns)[:2]):
            line(rows + 5 + n, part, accent)
        line(rows + 8, "↑ ↓  navegar    Espaço  marcar    Enter  revisar")
        line(rows + 9, "A  todos/nenhum    Q ou Esc  cancelar")
        screen.refresh()
        key = screen.get_wch()
        if key == "\x1b":
            # Alguns terminais enviam a sequência normal mesmo no modo de aplicação.
            screen.timeout(60)
            try:
                if screen.get_wch() not in ("[", "O"):
                    return None
                key = {"A": curses.KEY_UP, "B": curses.KEY_DOWN}.get(screen.get_wch())
            except curses.error:
                return None
            finally:
                screen.timeout(-1)
        if key in ("q", "Q"):
            return None
        if key in ("\n", "\r", curses.KEY_ENTER):
            return selected
        if key in ("k", curses.KEY_UP):
            index = (index - 1) % len(items)
        elif key in ("j", curses.KEY_DOWN):
            index = (index + 1) % len(items)
        elif key == " ":
            selected ^= {current.key}
        elif key in ("a", "A"):
            selected = set() if len(selected) == len(items) else {i.key for i in items}


def numbered(items, selected):
    while True:
        print("\nAGENT KIT   /   O que você quer instalar?\n")
        for n, item in enumerate(items, 1):
            print(f" {n:2}  [{'x' if item.key in selected else ' '}] {item.label}")
            print(f"         {item.detail}")
        answer = input("\nNúmeros (ex. 1 3), A todos/nenhum, Enter revisar, Q sair > ").strip().lower()
        if answer == "q":
            return None
        if not answer:
            return selected
        if answer == "a":
            selected = set() if len(selected) == len(items) else {i.key for i in items}
            continue
        numbers = answer.replace(",", " ").split()
        if all(n.isdecimal() and 1 <= int(n) <= len(items) for n in numbers):
            selected ^= {items[int(n) - 1].key for n in numbers}
        else:
            print("Escolha os números da lista.")
