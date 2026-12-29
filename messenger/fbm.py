#!/usr/bin/env python3
"""Talk to Chief (James Dennis's Grok agent) over Facebook Messenger, through the automation
Chrome on Lasso's desktop: Google Chrome with its own profile (~/.config/chrome-claude), control port 127.0.0.1:9222.
Karthick's personal Chrome profile is never automated.

  fbm.py status            is Facebook still logged in?
  fbm.py read [N]          print the last N messages in the James Dennis chat (default 20)
  fbm.py send FILE         send the text in FILE to James Dennis (only after Karthick approves)
  fbm.py watch             timer job: restart the browser if it is closed, notify if Facebook logs out
  fbm.py poll              timer job: notify Karthick's phone about new messages from James/Chief, log them to the inbox
"""
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
CONTACT = "James Dennis"
STATE = Path.home() / ".local/share/doorway/messenger.json"
SHOT = Path.home() / ".local/share/doorway/messenger.png"
WATCH = Path.home() / ".local/share/doorway/messenger-watch.json"
PROFILE = Path.home() / ".config/chrome-claude"
POLL = Path.home() / ".local/share/doorway/messenger-poll.json"
INBOX = Path.home() / ".local/share/doorway/inbox.jsonl"
LABEL = re.compile(r"^Enter, Message sent (?P<time>.+?) by (?P<who>[^:]+): (?P<text>.*)$", re.S)
NTFY = "https://ntfy.sh/" + (Path.home() / ".config/ntfy/topic").read_text().strip()


def notify(title, msg):
    try:
        urllib.request.urlopen(urllib.request.Request(NTFY, data=msg.encode(), headers={"Title": title, "Tags": "speech_balloon"}), timeout=10)
    except Exception as e:
        print(f"ntfy failed: {e}")


def browser_up():
    try:
        urllib.request.urlopen(CDP + "/json/version", timeout=5)
        return True
    except Exception:
        return False


def start_browser():
    subprocess.Popen(["/usr/bin/google-chrome-stable", f"--user-data-dir={PROFILE}", "--remote-debugging-port=9222",
                      "--remote-debugging-address=127.0.0.1", "--restore-last-session", "--no-first-run",
                      "--no-default-browser-check"],
                     env={"DISPLAY": ":1", "HOME": str(Path.home()), "PATH": "/usr/bin:/bin"},
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(20):
        time.sleep(1)
        if browser_up():
            return True
    return False


def watch():
    last = json.loads(WATCH.read_text()) if WATCH.exists() else {}
    if not browser_up() and not start_browser():
        status = "browser_down"
    else:
        with sync_playwright() as p:
            status = "ok" if logged_in(page(p)) else "logged_out"
    if status != last.get("status"):
        if status == "logged_out":
            notify("Facebook signed out on Lasso", "Claude can't message Chief until you log in again in Claude's Chrome window on Lasso's desktop.")
        elif status == "browser_down":
            notify("Claude's browser won't start on Lasso", "Claude's Chrome window on display :1 could not be started. Facebook messaging is paused.")
        elif last.get("status") in ("logged_out", "browser_down"):
            notify("Facebook is back on Lasso", "Claude can message Chief again.")
    WATCH.write_text(json.dumps({"status": status, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}))
    print(status)


def page(p):
    b = p.chromium.connect_over_cdp(CDP)
    ctx = b.contexts[0]
    for pg in ctx.pages:
        if "facebook.com" in pg.url:
            return pg
    pg = ctx.new_page()
    pg.goto("https://www.facebook.com/messages/t/", wait_until="domcontentloaded")
    return pg


def logged_in(pg):
    cookies = {c["name"] for c in pg.context.cookies("https://www.facebook.com")}
    return "c_user" in cookies and "xs" in cookies


def thread_url(pg):
    saved = json.loads(STATE.read_text()) if STATE.exists() else {}
    if saved.get("thread"):
        return saved["thread"]
    if "/messages/" not in pg.url:
        pg.goto("https://www.facebook.com/messages/t/", wait_until="domcontentloaded")
    pg.wait_for_timeout(6000)
    links = pg.evaluate(
        "() => [...document.querySelectorAll('a[href*=\"/messages/\"]')]"
        ".map(a => [a.getAttribute('href'), (a.innerText || '').split(String.fromCharCode(10))[0].trim()])"
    )
    for href, name in links:
        if name == CONTACT:
            url = "https://www.facebook.com" + href if href.startswith("/") else href
            STATE.parent.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps({"thread": url}))
            return url
    raise SystemExit(f"could not find a chat named {CONTACT}")


def open_thread(pg):
    url = thread_url(pg)
    if not pg.url.startswith(url):
        pg.goto(url, wait_until="domcontentloaded")
        pg.wait_for_timeout(7000)
    return url


def messages(pg, n=50):
    """Messages in the open thread, oldest first: [{"time", "who", "text"}]. Times are as Chrome shows them (UTC on Lasso)."""
    labels = pg.evaluate(
        "() => [...document.querySelectorAll('[role=\"main\"] [aria-label]')]"
        ".map(e => e.getAttribute('aria-label')).filter(l => l && l.startsWith('Enter, Message sent'))"
    )
    out = []
    for l in labels:
        m = LABEL.match(l.replace("\u202f", " "))
        if m:
            out.append({"time": m["time"], "who": m["who"].strip(), "text": m["text"].strip()})
    return out[-n:]


def shot(pg):
    try:
        pg.screenshot(path=str(SHOT), timeout=8000)
    except Exception:
        pass


def poll():
    with sync_playwright() as p:
        pg = page(p)
        if not logged_in(pg):
            print("logged out (fb-watch handles the alert)")
            return
        url = thread_url(pg)
        st = json.loads(POLL.read_text()) if POLL.exists() else {}
        stale = time.time() - st.get("loaded", 0) > 1800
        if not pg.url.startswith(url) or stale:
            pg.goto(url, wait_until="domcontentloaded")
            pg.wait_for_timeout(8000)
            st["loaded"] = time.time()
        if "Enter your PIN" in pg.inner_text("body"):
            if not st.get("pin_alerted"):
                notify("Messenger needs your PIN on Lasso", "Claude can't read Chief's messages until the PIN is entered in Claude's Chrome window.")
                st["pin_alerted"] = True
            POLL.write_text(json.dumps(st))
            print("pin needed")
            return
        st["pin_alerted"] = False
        msgs = messages(pg, 60)
        seen = set(st.get("seen", []))
        first_run = not seen
        new = []
        for m in msgs:
            key = hashlib.sha256(f"{m['who']}|{m['text']}".encode()).hexdigest()[:16]
            if key not in seen:
                seen.add(key)
                if not first_run and m["who"] != "You":
                    new.append(m)
        for m in new:
            with INBOX.open("a") as f:
                f.write(json.dumps({**m, "seen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
            body = m["text"] if len(m["text"]) <= 400 else m["text"][:400] + "..."
            notify(f"New message from {m['who']} (Chief)", body)
        st["seen"] = list(seen)[-500:]
        POLL.write_text(json.dumps(st))
        print(f"{len(msgs)} messages, {len(new)} new" + (" (first run, marked all as seen)" if first_run else ""))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "watch":
        return watch()
    if cmd == "poll":
        return poll()
    with sync_playwright() as p:
        pg = page(p)
        if not logged_in(pg):
            print("LOGGED OUT")
            sys.exit(2)
        if cmd == "status":
            print("logged in")
        elif cmd == "read":
            open_thread(pg)
            for m in messages(pg, int(sys.argv[2]) if len(sys.argv) > 2 else 20):
                print(f"--- {m['time']} {m['who']}:\n{m['text']}")
            shot(pg)
        elif cmd == "send":
            text = Path(sys.argv[2]).read_text().strip()
            url = open_thread(pg)
            # Close chat popups so the only message box is the James Dennis thread (Dec 27 misfire).
            pg.evaluate("() => document.querySelectorAll('[aria-label=\"Close chat\"]').forEach(b => b.click())")
            pg.wait_for_timeout(1000)
            main_el = pg.locator('[role="main"]')
            if not pg.url.startswith(url) or CONTACT not in main_el.inner_text()[:400]:
                print(f"ABORT: open conversation is not {CONTACT}")
                sys.exit(3)
            box = main_el.locator('[contenteditable="true"][role="textbox"]')
            if box.count() != 1:
                print(f"ABORT: expected one message box, found {box.count()}")
                sys.exit(3)
            box.click()
            for i, line in enumerate(text.split("\n")):
                if i:
                    pg.keyboard.press("Shift+Enter")
                if line:
                    pg.keyboard.insert_text(line)
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(3000)
            last = messages(pg, 3)
            shot(pg)
            pg.wait_for_timeout(4000)
            failed = "Couldn't send" in main_el.inner_text() or "Couldn\u2019t send" in main_el.inner_text()
            ok = not failed and any(m["who"] == "You" and text.split("\n")[0][:40] in m["text"] for m in last)
            print("SENT" if ok else ("FAILED: Messenger shows Couldn't send. Refresh and retry." if failed else "SEND NOT CONFIRMED, check the screenshot"))


if __name__ == "__main__":
    main()
