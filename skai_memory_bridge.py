"""Glue between an extension/app and SKAI_ Memory (library skai_memory). Stdlib only.

    result, model = around_turn("sk_office_writer", request, ask_turn)

Before the turn it looks in the shared memory for what other SKAI apps know about the user's
message and hands it to the model as one extra system message; after the turn it keeps a short
record of the exchange in this app's own sub-chat. Every failure here is swallowed: the memory
may be missing, locked or not writable for this user, and the app must work all the same.
A write that fails is logged once as a warning that says why and how to fix it (explain_write_error);
`skai-memory check` in a terminal tells the same for the whole setup."""

from __future__ import annotations

import getpass
import grp
import logging
import os
import time

log = logging.getLogger(__name__)
_warned = set()
last_write_error = ""  # why the last write failed, with the fix ("" after a write that worked)


def explain_write_error(exc) -> str:
    """Why SKAI_ Memory could not be written, and what to do, in one line."""
    msg = str(exc).strip()
    user = getpass.getuser()
    if isinstance(exc, FileNotFoundError) and "sudo" in msg:
        return "sudo is not installed. Fix: as root, apt install sudo"
    if "password is required" in msg or "a terminal is required" in msg or "not allowed" in msg:
        try:
            group = grp.getgrnam("skai")
        except KeyError:
            return "the group 'skai' does not exist. Fix: sudo sh /usr/lib/skai/skai-memory-setup"
        if group.gr_gid in os.getgroups():
            return ("the sudo rule for SKAI_ Memory is missing. "
                    "Fix: sudo sh /usr/lib/skai/skai-memory-setup")
        if user in group.gr_mem:
            return f"{user} joined the group 'skai' after logging in. Fix: log out and log back in"
        return (f"{user} is not in the group 'skai'. "
                f"Fix: sudo usermod -aG skai {user}, then log out and log back in")
    if "skai-memory-write" in msg and ("not found" in msg or "No such file" in msg):
        return "the write helper is missing. Fix: install the sk-notes package"
    if msg.startswith("refused"):
        return f"the write helper refused the note ({msg}): please report it as a bug of this app"
    return msg or exc.__class__.__name__


def _open(app):
    try:
        import skai_memory
        mem = skai_memory.Memory(app)
        return mem if mem.available() else None
    except Exception as exc:  # noqa: BLE001 - library missing, bad app name, ...
        if "open" not in _warned:
            _warned.add("open")
            log.info("SKAI_ Memory not used: %s", exc)
        return None


def recall_text(mem, query, k=3):
    """The memory block for the model ('' when nothing relevant)."""
    try:
        hits = mem.search(query, hops=1, limit=k)[:k]
    except Exception as exc:  # noqa: BLE001
        log.info("SKAI_ Memory search failed: %s", exc)
        return ""
    if not hits:
        return ""
    lines = []
    for h in hits:
        ext = f" Links: {', '.join(h['external'][:3])}" if h["external"] else ""
        lines.append(f"- [{h['title']}] ({h['path']}) {h['snippet']}{ext}")
    return "Shared SKAI memory (what other SKAI apps know; use it only when it helps):\n" + "\n".join(lines)


def remember_turn(mem, app, question, reply) -> bool:
    """Keep the exchange in this app's sub-chat of the day. True when it was written."""
    global last_write_error
    try:
        mem.remember("chat " + time.strftime("%Y-%m-%d"), f"**Q:** {question[:600]}\n\n**A:** {reply[:900]}")
    except Exception as exc:  # noqa: BLE001
        last_write_error = explain_write_error(exc)
        if last_write_error not in _warned:  # one line in the log per reason, not one per turn
            _warned.add(last_write_error)
            log.warning("SKAI_ Memory not written by %s: %s", app, last_write_error)
        return False
    last_write_error = ""
    return True


def around_turn(app, request, ask):
    """Run ask(request) with the memory block added to the user message, then record the exchange."""
    mem = _open(app)
    question = str(request.get("user_message", ""))
    req = request
    if mem and question:
        ctx = recall_text(mem, question)
        if ctx:
            # Appended to the user's message, not put in the history: the apps trim the history to the last
            # user turn, which would silently drop a system message placed there.
            req = dict(request, user_message=question + "\n\n[" + ctx + "]")
    result, model = ask(req)
    if mem and question and isinstance(result, dict) and result.get("message"):
        remember_turn(mem, app, question, str(result["message"]))
    return result, model


open_memory = _open  # public name for apps that call recall_text / remember_turn themselves
