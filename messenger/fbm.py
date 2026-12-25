#!/usr/bin/env python3
"""Talk to Chief (James Dennis's Grok agent) over Facebook Messenger, through the automation
Chrome on Lasso's desktop: Google Chrome with its own profile (~/.config/chrome-claude), control port 127.0.0.1:9222.
Karthick's personal Chrome profile is never automated.

  fbm.py status            is Facebook still logged in?
  fbm.py read [N]          print the last N messages in the James Dennis chat (default 20)
  fbm.py send FILE         send the text in FILE to James Dennis (only after Karthick approves)
  fbm.py watch             timer job: restart the browser if it is closed, notify if Facebook logs out
"""
import json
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


def messages(pg, n):
    rows = pg.evaluate(
        "() => [...document.querySelectorAll('[role=\"main\"] [role=\"row\"]')]"
        ".map(r => (r.innerText || '').trim()).filter(t => t)"
    )
    return rows[-n:]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "watch":
        return watch()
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
                print("---\n" + m)
            pg.screenshot(path=str(SHOT))
        elif cmd == "send":
            text = Path(sys.argv[2]).read_text().strip()
            open_thread(pg)
            box = pg.locator('[role="main"] [contenteditable="true"][role="textbox"]').last
            box.click()
            for i, line in enumerate(text.split("\n")):
                if i:
                    pg.keyboard.press("Shift+Enter")
                if line:
                    pg.keyboard.insert_text(line)
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(3000)
            last = messages(pg, 3)
            pg.screenshot(path=str(SHOT))
            ok = any(text.split("\n")[0][:40] in m for m in last)
            print("SENT" if ok else "SEND NOT CONFIRMED, check the screenshot")


if __name__ == "__main__":
    main()
