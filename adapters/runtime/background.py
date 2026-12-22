"""Consumidor do indicador. Só considera objetivos com consentimento adicional vigente."""
from contextlib import closing
import fcntl
import os
import sqlite3
from threading import Event, Thread
from time import time

if __package__:
    from . import capabilities, chat, goals
else:
    import capabilities, chat, goals


def window_lock(directory):
    # Compartilhado também durante a passagem de uma janela para sua substituta.
    handle = (directory / "window.lock").open("a")
    fcntl.flock(handle, fcntl.LOCK_SH)
    return handle


def window_open(directory):
    with (directory / "window.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def pending(db, env):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='background_goals'").fetchone():
        return None
    return db.execute("""SELECT g.id,b.session FROM goals g JOIN background_goals b ON b.goal=g.id
        WHERE g.environment=? AND (g.state=? OR (g.state=? AND g.due<=?))
        ORDER BY g.updated,g.id LIMIT 1""", (env, goals.RUNNING, goals.READY, int(time()))).fetchone()


def once():
    directory = chat.DATA / "conversations"
    if not (directory / "history.sqlite").is_file() or window_open(directory):
        return
    env = capabilities.environment(chat.DATA)
    with closing(chat.inventory_db()) as db:
        row = pending(db, env)
        if not row:
            return
        gid, session = row
        if not goals.valid_session(session) or chat.request(session, "session").get("Mode") != "normal":
            return
        job = chat.Reply()
        stop = Event()

        def watch():
            try:
                with closing(chat.inventory_db()) as monitor:
                    while not stop.wait(0.5):
                        allowed = monitor.execute("""SELECT 1 FROM background_goals b JOIN goals g ON b.goal=g.id
                            WHERE g.id=? AND b.session=? AND g.state IN (?,?) AND g.environment=?""",
                            (gid, session, goals.RUNNING, goals.READY, env)).fetchone()
                        if not allowed or window_open(directory) or os.getppid() == 1:
                            job.cancel()
                            return
            except (OSError, sqlite3.Error):
                job.cancel()

        thread = Thread(target=watch, daemon=True)
        thread.start()
        try:
            if not window_open(directory):
                return chat.maintenance(session, job, private=False, background=gid)
        finally:
            stop.set()
            thread.join(timeout=1)


if __name__ == "__main__":
    try:
        once()
    except (OSError, sqlite3.Error, chat.ChatError, goals.Error):
        raise SystemExit(1)
