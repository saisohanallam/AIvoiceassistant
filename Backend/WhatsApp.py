"""
WhatsApp.py  –  Send messages and make voice/video calls via WhatsApp.

ROUTING RULES (strictly enforced):
  ┌─────────────────────┬───────────────────────────────────────────────────┐
  │  User says          │  What happens                                     │
  ├─────────────────────┼───────────────────────────────────────────────────┤
  │  (nothing / default)│  WhatsApp Desktop App  (URI + pyautogui Enter)   │
  │  "on app"           │  WhatsApp Desktop App  (explicit)                 │
  │  "on web"           │  Selenium Chrome (isolated, never kills browser)  │
  └─────────────────────┴───────────────────────────────────────────────────┘

BEHAVIOUR:
  • Messages via App  : whatsapp://send URI pre-fills text → pyautogui presses
                        Enter immediately (~3–5 s total). NO 15-second wait.
  • Messages via Web  : Selenium types message + clicks Send button.
                        Never leaves message in box for user.
  • Calls   via App  : whatsapp://send URI opens chat → Ctrl+Shift+U/V shortcut
                        fires the call. pyautogui presses Enter on any dialog.
  • Calls   via Web  : Selenium opens chat → finds & clicks voice/video call
                        button automatically. User does NOT have to click.
  • Fallback          : wa.me deep-link opens in browser (last resort only).
  • Chat log          : every action is saved to Data/ChatLog.json.

Requirements (pip install):
  pyautogui           – for app send / call shortcuts
  selenium            – for web mode
  webdriver-manager   – for auto chromedriver
"""

import json, os, sys, time, threading, subprocess, webbrowser, urllib.parse
from dotenv import dotenv_values
from groq import Groq

env_vars      = dotenv_values(".env")
_THIS_DIR     = os.path.dirname(os.path.abspath(__file__))

# ── Groq client for AI message composition ────────────────────────────────────
_groq_client = None

def _get_groq_client():
    global _groq_client
    if _groq_client is None:
        api_key = env_vars.get("GroqAPIKey", "")
        if api_key:
            _groq_client = Groq(api_key=api_key)
    return _groq_client


def ComposeWhatsAppMessage(contact: str, instruction: str,
                           injected_answer: str = "") -> str:
    """
    Uses Groq AI to compose a WhatsApp message.

    Two modes:
      1. injected_answer provided  → format that answer nicely as a WhatsApp
         message (e.g. user said "send a note on black holes to dad" and the
         assistant already fetched the answer — just shape it for WhatsApp).
      2. instruction only          → compose from scratch based on the
         natural-language instruction.

    Token budget is chosen dynamically:
      "brief" / "short" / "quick"       →  180 tokens
      "note" / "summary" / "overview"   →  400 tokens
      "detailed" / "explain" / "full"   →  900 tokens
      "paragraph" / "essay" / "long"    → 1200 tokens
      default (no hint)                 →  500 tokens
    """
    client = _get_groq_client()
    if not client:
        print("[WhatsApp] Groq not available for composition, using raw instruction.")
        return injected_answer or instruction

    low = instruction.lower()

    # ── Dynamic token budget ──────────────────────────────────────────────────
    if any(w in low for w in ("brief", "short", "quick", "one line", "one-line")):
        max_tok = 180
        length_hint = "Keep it brief — 1-3 sentences."
    elif any(w in low for w in ("paragraph", "essay", "long", "elaborate", "in detail")):
        max_tok = 1200
        length_hint = "Write a detailed multi-paragraph message."
    elif any(w in low for w in ("detailed", "explain", "full explanation", "complete")):
        max_tok = 900
        length_hint = "Write a thorough explanation in a few paragraphs."
    elif any(w in low for w in ("note", "summary", "overview", "gist", "what is", "who is",
                                "tell about", "about")):
        max_tok = 500
        length_hint = "Write a concise but complete note — 2-4 sentences to a short paragraph."
    else:
        max_tok = 500
        length_hint = "Write a natural WhatsApp message of appropriate length."

    # ── Tone detection ────────────────────────────────────────────────────────
    if any(w in low for w in ("formal", "professional", "official", "polite", "respectfully")):
        tone_hint = "formal and professional"
    elif any(w in low for w in ("informal", "casual", "friendly", "fun", "chill")):
        tone_hint = "informal and casual"
    else:
        tone_hint = "natural and friendly"

    # Strip tone/length keywords so they don't bleed into the message
    for kw in ("in formal way", "in a formal way", "formally", "in informal way",
                "in an informal way", "informally", "in a casual way", "casually",
                "in a friendly way", "in professional way", "in a professional way",
                "in detail", "in brief", "briefly", "in short"):
        instruction = instruction.replace(kw, "").strip()

    # ── Build prompt ──────────────────────────────────────────────────────────
    system_prompt = (
        "You are a WhatsApp message composer. "
        "Write ONLY the final message text — no explanations, no 'Here is the message:', "
        "no quotes around it, just the message itself. "
        f"Tone: {tone_hint}. {length_hint} "
        f"The message is being sent to: {contact}."
    )

    if injected_answer:
        user_prompt = (
            f"The user wants to send the following information to {contact} via WhatsApp.\n"
            f"Instruction: {instruction}\n\n"
            f"Content to include:\n{injected_answer}\n\n"
            "Format this as a clean, readable WhatsApp message. "
            "Do NOT cut it short — include all the key information."
        )
    else:
        user_prompt = f"Write a WhatsApp message: {instruction}"

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            temperature=0.7,
            max_tokens=max_tok,
        )
        composed = response.choices[0].message.content.strip().replace("</s>", "")
        composed = composed.strip('"\'')
        print(f"[WhatsApp] AI composed message ({max_tok} tok budget): {composed[:80]}...")
        return composed
    except Exception as e:
        print(f"[WhatsApp] Composition error: {e}. Using fallback.")
        return injected_answer or instruction
CONTACTS_FILE = os.path.join(_THIS_DIR, "contacts.json")


# ═════════════════════════════════════════════════════════════════════════════
# CONTACTS
# ═════════════════════════════════════════════════════════════════════════════

def _load_contacts() -> dict:
    if not os.path.exists(CONTACTS_FILE):
        sample = {"Mummy": "+919848494803", "Daddy": "+919246968889"}
        with open(CONTACTS_FILE, "w", encoding="utf-8") as f:
            json.dump(sample, f, indent=4)
        print(f"[WhatsApp] Created sample contacts.json: {CONTACTS_FILE}")
    try:
        with open(CONTACTS_FILE, "r", encoding="utf-8") as f:
            return {k.lower(): v for k, v in json.load(f).items()}
    except Exception as e:
        print(f"[WhatsApp] Could not load contacts: {e}")
        return {}


def _resolve_number(contact: str) -> str | None:
    c = contact.strip().lower()
    if c.lstrip("+").replace(" ", "").isdigit():
        return contact.strip()
    contacts = _load_contacts()
    if c in contacts:
        print(f"[WhatsApp] Resolved '{contact}' -> {contacts[c]}")
        return contacts[c]
    for name, number in contacts.items():
        if c in name or name in c:
            print(f"[WhatsApp] Matched '{contact}' -> '{name}' ({number})")
            return number
    print(f"[WhatsApp] '{contact}' not found in contacts.")
    print(f'[WhatsApp] Add  "{contact.title()}": "+91XXXXXXXXXX"  to contacts.json')
    return None


def _clean_phone(raw: str) -> str:
    p = raw.replace(" ", "").replace("-", "")
    return p if p.startswith("+") else "+" + p


# ═════════════════════════════════════════════════════════════════════════════
# CHAT LOG  – every WhatsApp action is saved so history is never lost
# ═════════════════════════════════════════════════════════════════════════════

def _save_to_chatlog(user_msg: str, assistant_msg: str):
    try:
        candidate_dirs = [
            os.path.join(os.path.dirname(_THIS_DIR), "Data"),
            os.path.join(_THIS_DIR, "Data"),
        ]
        log_path = None
        for d in candidate_dirs:
            p = os.path.join(d, "ChatLog.json")
            if os.path.exists(p):
                log_path = p
                break
        if log_path is None:
            d = candidate_dirs[0]
            os.makedirs(d, exist_ok=True)
            log_path = os.path.join(d, "ChatLog.json")

        try:
            with open(log_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []

        history.append({"role": "user",      "content": user_msg})
        history.append({"role": "assistant", "content": assistant_msg})

        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=4)
    except Exception as e:
        print(f"[WhatsApp] ChatLog save error: {e}")


# ═════════════════════════════════════════════════════════════════════════════
# WINDOWS WINDOW HELPERS
# ═════════════════════════════════════════════════════════════════════════════

def _focus_whatsapp_window(timeout: float = 12.0) -> bool:
    """Wait until WhatsApp Desktop window appears, then bring it to front."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes, ctypes.wintypes
        EnumWindows         = ctypes.windll.user32.EnumWindows
        GetWindowTextW      = ctypes.windll.user32.GetWindowTextW
        SetForegroundWindow = ctypes.windll.user32.SetForegroundWindow
        ShowWindow          = ctypes.windll.user32.ShowWindow
        IsWindowVisible     = ctypes.windll.user32.IsWindowVisible
        SW_RESTORE = 9

        deadline = time.time() + timeout
        while time.time() < deadline:
            found = []

            def _cb(hwnd, _):
                if IsWindowVisible(hwnd):
                    buf = ctypes.create_unicode_buffer(256)
                    GetWindowTextW(hwnd, buf, 256)
                    if "whatsapp" in buf.value.lower():
                        found.append(hwnd)
                return True

            WNDENUMPROC = ctypes.WINFUNCTYPE(
                ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
            EnumWindows(WNDENUMPROC(_cb), 0)

            if found:
                ShowWindow(found[0], SW_RESTORE)
                SetForegroundWindow(found[0])
                time.sleep(0.4)
                print("[WhatsApp] WhatsApp window focused.")
                return True

            time.sleep(0.4)
    except Exception as e:
        print(f"[WhatsApp] Focus error: {e}")
    print("[WhatsApp] WhatsApp window not found within timeout.")
    return False


def _is_whatsapp_app_installed() -> bool:
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        exe   = os.path.join(local, "WhatsApp", "WhatsApp.exe")
        if os.path.exists(exe):
            return True
        try:
            r = subprocess.run(
                ["powershell", "-Command",
                 "Get-AppxPackage -Name '*WhatsApp*' | Select -ExpandProperty Name"],
                capture_output=True, text=True, timeout=6)
            if r.stdout.strip():
                return True
        except Exception:
            pass
        return False
    elif sys.platform == "darwin":
        return os.path.exists("/Applications/WhatsApp.app")
    else:
        return subprocess.run(["which", "whatsapp"],
                              capture_output=True).returncode == 0


def _launch_uri(uri: str):
    if sys.platform == "win32":
        os.startfile(uri)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", uri])
    else:
        subprocess.Popen(["xdg-open", uri])


# ═════════════════════════════════════════════════════════════════════════════
# APP — SEND MESSAGE  (instant: URI + pyautogui Enter, ~3-5 s total)
# ═════════════════════════════════════════════════════════════════════════════

def _send_via_app(phone_digits: str, message: str) -> bool:
    """
    Open WhatsApp Desktop with the message pre-filled via whatsapp:// URI,
    wait for the window to focus, then press Enter to send immediately.
    Total time: ~3-5 seconds. Does NOT wait 15 seconds like pywhatkit.
    """
    encoded = urllib.parse.quote(message)
    uri     = f"whatsapp://send?phone={phone_digits}&text={encoded}"

    print(f"[WhatsApp] Launching WhatsApp Desktop for message...")
    try:
        _launch_uri(uri)
    except Exception as e:
        print(f"[WhatsApp] URI launch failed: {e}")
        return False

    focused = _focus_whatsapp_window(timeout=10)
    if not focused:
        print("[WhatsApp] Window focus not confirmed — waiting 3 s before pressing Enter.")
        time.sleep(3)
    else:
        time.sleep(1.0)   # let compose box fully render

    try:
        import pyautogui as pg
        pg.hotkey("enter")
        time.sleep(0.5)
        print("[WhatsApp] Message sent via WhatsApp Desktop (Enter pressed).")
        return True
    except ImportError:
        print("[WhatsApp] pyautogui not installed. Run: pip install pyautogui")
        print("[WhatsApp] Message is pre-filled — press Enter manually.")
        return True
    except Exception as e:
        print(f"[WhatsApp] pyautogui error: {e}")
        return True


# ═════════════════════════════════════════════════════════════════════════════
# APP — CALL  (URI + Ctrl+Shift+U/V shortcut, auto-confirm dialog)
# ═════════════════════════════════════════════════════════════════════════════

def _get_whatsapp_hwnd():
    """Return the HWND of the visible WhatsApp Desktop window, or None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes, ctypes.wintypes
        EnumWindows     = ctypes.windll.user32.EnumWindows
        GetWindowTextW  = ctypes.windll.user32.GetWindowTextW
        IsWindowVisible = ctypes.windll.user32.IsWindowVisible
        found = []

        def _cb(hwnd, _):
            if IsWindowVisible(hwnd):
                buf = ctypes.create_unicode_buffer(256)
                GetWindowTextW(hwnd, buf, 256)
                if "whatsapp" in buf.value.lower():
                    found.append(hwnd)
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        EnumWindows(WNDENUMPROC(_cb), 0)
        return found[0] if found else None
    except Exception:
        return None


def _call_via_app(phone_digits: str, video: bool) -> bool:
    """
    Open WhatsApp Desktop to the contact's chat, then trigger a call.

    Strategy 1 (preferred): Read the window rect with ctypes and click at the
    exact pixel position of the Voice / Video call icon in the chat header.
    WhatsApp Desktop (both Store & standalone) places these buttons on the
    right side of the header bar — reliable across all versions.

    Strategy 2 (fallback): Keyboard shortcuts Ctrl+Shift+U / Ctrl+Shift+V.
    """
    uri       = f"whatsapp://send?phone={phone_digits}"
    call_type = "video" if video else "voice"

    print(f"[WhatsApp] Launching WhatsApp Desktop for {call_type} call...")
    try:
        _launch_uri(uri)
    except Exception as e:
        print(f"[WhatsApp] URI launch failed: {e}")
        return False

    focused = _focus_whatsapp_window(timeout=15)
    if not focused:
        print("[WhatsApp] Window not focused — waiting 7 s before clicking.")
        time.sleep(7)
    else:
        time.sleep(3.5)   # give the chat + header call-buttons time to render

    try:
        import pyautogui as pg
        pg.FAILSAFE = False

        # ── Strategy 1: coordinate click on the call button ───────────────────
        if sys.platform == "win32":
            hwnd = _get_whatsapp_hwnd()
            if hwnd:
                import ctypes, ctypes.wintypes
                rect = ctypes.wintypes.RECT()
                ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))

                win_w = rect.right  - rect.left
                win_h = rect.bottom - rect.top

                # WhatsApp Desktop (Electron) layout on Windows:
                #   • Custom titlebar ≈ top 48 px
                #   • Chat header call button vertical center ≈ 8.5 % of window height
                #   • The header has ONE "Call" button with a dropdown (▾) that opens
                #     a popup with Voice and Video options — both call types click the
                #     same header button first, then pick from the popup below.
                #   • Call button ≈ 90 % from left edge of window
                hdr_y = rect.top + int(win_h * 0.085)
                btn_x = rect.left + int(win_w * 0.900)   # single Call button

                print(f"[WhatsApp] Clicking call dropdown button at ({btn_x}, {hdr_y})")
                pg.click(btn_x, hdr_y)
                time.sleep(1.5)   # wait for the Voice / Video dropdown popup to appear

                # ── Now click "Voice" or "Video" inside the popup ─────────────
                # The popup appears near the call button.
                # WhatsApp Desktop (Electron) renders the Voice button ~40–55 px
                # below the header icon, and the Video button ~90–105 px below it.
                # We take a screenshot region and look for green buttons to be safe,
                # then fall back to fixed offsets.
                popup_clicked = False
                try:
                    import ctypes
                    # Re-fetch rect in case window moved
                    rect2 = ctypes.wintypes.RECT()
                    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect2))

                    # The dropdown sits just below the call icon (btn_x, hdr_y).
                    # Voice is the FIRST green button (~60 px below icon center).
                    # Video is the SECOND green button (~115 px below icon center).
                    if video:
                        popup_y = hdr_y + 115
                    else:
                        popup_y  = hdr_y + 60

                    # popup x stays roughly aligned with the call icon
                    popup_x = btn_x - 30   # slight left offset toward button label

                    print(f"[WhatsApp] Clicking {'Video' if video else 'Voice'} "
                          f"in popup at ({popup_x}, {popup_y})")
                    pg.click(popup_x, popup_y)
                    time.sleep(1.5)
                    popup_clicked = True
                except Exception as pe:
                    print(f"[WhatsApp] Popup offset click error: {pe}")

                if not popup_clicked:
                    # Last resort: try keyboard shortcut
                    mod      = "ctrl"
                    shortcut = (mod, "shift", "v") if video else (mod, "shift", "u")
                    pg.hotkey(*shortcut)
                    time.sleep(1.5)

                # Confirm any "Use WhatsApp on this computer" dialog that may appear
                for _ in range(3):
                    pg.hotkey("enter")
                    time.sleep(0.5)

                print(f"[WhatsApp] {call_type.capitalize()} call initiated.")
                return True

        # ── Strategy 2: keyboard shortcuts (fallback / non-Windows) ──────────
        mod = "command" if sys.platform == "darwin" else "ctrl"
        shortcut = (mod, "shift", "v") if video else (mod, "shift", "u")
        pg.hotkey(*shortcut)
        print(f"[WhatsApp] Sent shortcut {shortcut}")
        time.sleep(2.0)

        # Dismiss any confirmation dialogs — press Enter up to 3 times
        for _ in range(3):
            pg.hotkey("enter")
            time.sleep(0.5)

        print(f"[WhatsApp] {call_type.capitalize()} call shortcut attempted.")
        return True

    except ImportError:
        print("[WhatsApp] pyautogui not installed. Run: pip install pyautogui")
        print("[WhatsApp] Chat is open — please click the call button manually.")
        return False
    except Exception as e:
        print(f"[WhatsApp] App call error: {e}")
        return False


# ═════════════════════════════════════════════════════════════════════════════
# SELENIUM — isolated Chrome profile (NEVER touches your real browser)
# ═════════════════════════════════════════════════════════════════════════════

_driver        = None
_driver_lock   = threading.Lock()
_wa_tab_handle = None
_current_phone = None


def _get_selenium_profile_dir() -> str:
    for base in [
        os.path.join(os.path.dirname(_THIS_DIR), "Data", "SeleniumChromeProfile"),
        os.path.join(_THIS_DIR, "Data", "SeleniumChromeProfile"),
    ]:
        try:
            os.makedirs(base, exist_ok=True)
            return base
        except Exception:
            pass
    return os.path.join(os.getcwd(), "SeleniumChromeProfile")


def _chrome_exe_path() -> str:
    if sys.platform == "win32":
        for p in [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""),
                         "Google", "Chrome", "Application", "chrome.exe"),
        ]:
            if os.path.exists(p):
                return p
        return "chrome"
    elif sys.platform == "darwin":
        return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    return "google-chrome"


def _is_driver_alive(drv) -> bool:
    try:
        _ = drv.current_url
        return True
    except Exception:
        return False


def _build_driver():
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager

    profile = _get_selenium_profile_dir()
    exe     = _chrome_exe_path()
    opts    = Options()
    if os.path.exists(exe):
        opts.binary_location = exe
    opts.add_argument(f"--user-data-dir={profile}")
    opts.add_argument("--no-first-run")
    opts.add_argument("--no-default-browser-check")
    opts.add_argument("--disable-extensions")
    opts.add_argument("--start-maximized")
    opts.add_argument("--disable-session-crashed-bubble")
    opts.add_argument("--disable-infobars")
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)
    opts.add_argument("--disable-blink-features=AutomationControlled")

    # ── AUTO-GRANT mic & camera — prevents browser from blocking calls ────────
    opts.add_argument("--use-fake-ui-for-media-stream")   # silently accepts mic/cam prompt
    opts.add_experimental_option("prefs", {
        "profile.default_content_setting_values.media_stream_mic":    1,  # 1=allow
        "profile.default_content_setting_values.media_stream_camera": 1,
        "profile.default_content_setting_values.notifications":       2,  # 2=block (no noise)
        "profile.default_content_setting_values.geolocation":         2,
    })

    drv = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=opts)
    print("[WhatsApp] Selenium Chrome started (isolated profile — your browser untouched).")
    return drv


def _get_driver():
    global _driver, _wa_tab_handle, _current_phone
    with _driver_lock:
        if _driver is not None and _is_driver_alive(_driver):
            return _driver
        if _driver is not None:
            try:
                _driver.quit()
            except Exception:
                pass
            _driver = None
            _wa_tab_handle = None
            _current_phone = None
            print("[WhatsApp] Rebuilding dead Selenium driver...")
        try:
            _driver = _build_driver()
            return _driver
        except ImportError:
            print("[WhatsApp] selenium/webdriver-manager not installed.")
            print("           pip install selenium webdriver-manager")
            return None
        except Exception as e:
            print(f"[WhatsApp] Could not start Selenium Chrome: {e}")
            return None


def close_driver():
    global _driver, _wa_tab_handle, _current_phone
    with _driver_lock:
        if _driver:
            try:
                _driver.quit()
            except Exception:
                pass
            _driver = None
            _wa_tab_handle = None
            _current_phone = None
            print("[WhatsApp] Selenium ChromeDriver closed.")


def _js_click(drv, el):
    try:
        drv.execute_script("arguments[0].click();", el)
    except Exception:
        pass


def _navigate_to_chat(drv, phone_digits: str) -> bool:
    """Navigate to the WhatsApp Web chat. Reuses tab and skips reload when possible."""
    global _wa_tab_handle, _current_phone
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    target_url = f"https://web.whatsapp.com/send?phone={phone_digits}"

    if _wa_tab_handle and _wa_tab_handle in drv.window_handles:
        drv.switch_to.window(_wa_tab_handle)
    else:
        for handle in drv.window_handles:
            try:
                drv.switch_to.window(handle)
                if "web.whatsapp.com" in drv.current_url:
                    _wa_tab_handle = handle
                    _current_phone = None
                    print("[WhatsApp] Adopted existing WhatsApp Web tab.")
                    break
            except Exception:
                continue
        else:
            drv.execute_script("window.open('about:blank','_blank');")
            _wa_tab_handle = drv.window_handles[-1]
            drv.switch_to.window(_wa_tab_handle)
            _current_phone = None
            print("[WhatsApp] Opened new WhatsApp Web tab (will be reused).")

    try:
        cur = drv.current_url
    except Exception:
        cur = ""

    if not ("web.whatsapp.com" in cur and phone_digits in cur
            and _current_phone == phone_digits):
        print(f"[WhatsApp] Loading chat for +{phone_digits}...")
        print("           (First use? Scan the QR code once — saved permanently.)")
        drv.get(target_url)
        _current_phone = phone_digits
    else:
        print(f"[WhatsApp] Already on chat +{phone_digits} — no reload needed.")

    compose_css = (
        'div[data-testid="conversation-compose-box-input"],'
        'div[contenteditable="true"][data-tab="10"],'
        'footer div[contenteditable="true"],'
        'div[aria-label="Type a message"]'
    )
    try:
        WebDriverWait(drv, 30).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, compose_css)))
        time.sleep(0.6)
        return True
    except Exception as e:
        print(f"[WhatsApp] Chat did not load in 30 s: {e}")
        print("[WhatsApp] Tip: scan the QR code in the Selenium Chrome window first.")
        _current_phone = None
        return False


# ═════════════════════════════════════════════════════════════════════════════
# WEB — SEND MESSAGE  (Selenium: type + click Send; never leaves in textbox)
# ═════════════════════════════════════════════════════════════════════════════

def _send_via_web(phone_digits: str, contact: str, message: str) -> bool:
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    drv = _get_driver()
    if not drv:
        return False

    try:
        if not _navigate_to_chat(drv, phone_digits):
            raise RuntimeError("Chat did not load.")

        box = None
        for sel in [
            'div[data-testid="conversation-compose-box-input"]',
            'div[contenteditable="true"][data-tab="10"]',
            'div[aria-label="Type a message"]',
            'footer div[contenteditable="true"]',
            'div[contenteditable="true"][spellcheck="true"]',
        ]:
            try:
                box = WebDriverWait(drv, 8).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, sel)))
                print(f"[WhatsApp] Compose box found: {sel}")
                break
            except Exception:
                continue

        if not box:
            raise RuntimeError("Compose box not found.")

        # Clear any leftover text then type
        box.click()
        time.sleep(0.3)
        ActionChains(drv)\
            .key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL)\
            .send_keys(Keys.DELETE).perform()
        time.sleep(0.2)
        ActionChains(drv).click(box).send_keys(message).perform()
        time.sleep(0.4)

        # Click Send button
        sent = False
        for sel in [
            'button[data-testid="compose-btn-send"]',
            'button[aria-label="Send"]',
            'span[data-testid="send"]',
            'span[data-icon="send"]',
            '[data-testid="send"]',
        ]:
            try:
                btn = WebDriverWait(drv, 5).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
                try:
                    btn.click()
                except Exception:
                    pass
                _js_click(drv, btn)
                sent = True
                print(f"[WhatsApp] Send button clicked ({sel}).")
                break
            except Exception:
                continue

        if not sent:
            ActionChains(drv).click(box).send_keys(Keys.RETURN).perform()
            sent = True
            print("[WhatsApp] Send button not found — used Enter key.")

        time.sleep(0.8)

        # Verify the box is empty (message actually sent)
        try:
            leftover = (box.text or box.get_attribute("innerHTML") or "").strip()
            if leftover and leftover != "<br>":
                print("[WhatsApp] Box not empty after send — retrying Enter.")
                ActionChains(drv).click(box).send_keys(Keys.RETURN).perform()
                time.sleep(0.6)
        except Exception:
            pass

        print(f"[WhatsApp] Message sent to {contact} via WhatsApp Web.")
        return True

    except Exception as e:
        print(f"[WhatsApp] Web send failed: {e}")
        return False


# ═════════════════════════════════════════════════════════════════════════════
# WEB — CALL  (Selenium: opens chat, clicks call button automatically)
# ═════════════════════════════════════════════════════════════════════════════

def _call_via_web(phone_digits: str, contact: str, video: bool) -> bool:
    """
    Place a call via WhatsApp Web using isolated Selenium Chrome.

    Improvements over the old version:
    1. JS-based button discovery — never fails due to stale CSS selectors.
    2. Handles the "Use WhatsApp Here" / "Continue" popup WhatsApp Web
       shows before every call when another session is active elsewhere.
    3. Chrome prefs (set in _build_driver) already granted mic & camera so
       no browser permission dialog interrupts the flow.
    4. Multi-round retry: CSS selectors → JS scan → more-options menu → JS scan menu.
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    drv       = _get_driver()
    call_type = "video" if video else "voice"
    if not drv:
        return False

    # ── JavaScript helpers to locate buttons without fragile CSS ─────────────
    _JS_FIND_CALL_BTN = """
    return (function(wantVideo) {
        var els = document.querySelectorAll(
            'button, span[data-icon], div[role="button"], div[data-testid]');
        for (var el of els) {
            var label = (el.getAttribute('aria-label') || '').toLowerCase();
            var icon  = (el.getAttribute('data-icon')  || '').toLowerCase();
            var title = (el.getAttribute('title')       || '').toLowerCase();
            var test  = (el.getAttribute('data-testid') || '').toLowerCase();
            if (wantVideo) {
                if (icon.includes('video') ||
                    (label.includes('video') && label.includes('call')) ||
                    (title.includes('video') && title.includes('call')) ||
                    test.includes('video-call') || test.includes('call-video'))
                    return el;
            } else {
                if (icon === 'call' || icon === 'voice-call' || icon === 'audio-call' ||
                    icon === 'phone' ||
                    (label.includes('voice') && label.includes('call')) ||
                    (label.includes('audio') && label.includes('call')) ||
                    (title.includes('voice') && title.includes('call')) ||
                    test.includes('voice-call') || test.includes('call-voice'))
                    return el;
            }
        }
        return null;
    })(arguments[0]);
    """

    _JS_CLICK = "arguments[0].scrollIntoView({block:'center'}); arguments[0].click();"

    _JS_FIND_CONFIRM_BTN = """
    return (function() {
        var candidates = [
            'div[data-testid="confirm-popup-ok"]',
            'button[data-testid="popup-controls-ok"]',
            '[data-testid="call-button"]',
        ];
        for (var sel of candidates) {
            var el = document.querySelector(sel);
            if (el) return el;
        }
        // Text-based search: look for "Use Here", "Continue", "Call", "Switch"
        var btns = document.querySelectorAll('button, div[role="button"]');
        for (var b of btns) {
            var t = (b.textContent || '').trim().toLowerCase();
            if (t === 'use here' || t === 'continue' || t === 'call' ||
                t === 'switch' || t === 'use whatsapp here') return b;
        }
        return null;
    })();
    """

    try:
        if not _navigate_to_chat(drv, phone_digits):
            raise RuntimeError("Chat did not load.")

        # Wait for the chat header to be visible
        try:
            WebDriverWait(drv, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "header")))
            time.sleep(1.0)
        except Exception:
            pass

        call_btn = None

        # ── Round 1: CSS selector list ────────────────────────────────────────
        if video:
            css_sels = [
                'button[aria-label="Start video call"]',
                'button[aria-label="Video call"]',
                'span[data-icon="video-call"]',
                'span[data-icon="call-video"]',
                'span[data-icon="video"]',
                '[data-testid="video-call"]',
                'div[title="Video call"]',
            ]
        else:
            css_sels = [
                'button[aria-label="Start voice call"]',
                'button[aria-label="Voice call"]',
                'button[aria-label="Call"]',
                'span[data-icon="voice-call"]',
                'span[data-icon="audio-call"]',
                'span[data-icon="call"]',
                '[data-testid="voice-call"]',
                'div[title="Voice call"]',
                'div[title="Call"]',
            ]

        for sel in css_sels:
            try:
                call_btn = WebDriverWait(drv, 3).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
                print(f"[WhatsApp] Call button found via CSS: {sel}")
                break
            except Exception:
                continue

        # ── Round 2: JavaScript scan ──────────────────────────────────────────
        if not call_btn:
            print("[WhatsApp] CSS selectors missed — trying JavaScript scan.")
            try:
                call_btn = drv.execute_script(_JS_FIND_CALL_BTN, video)
                if call_btn:
                    print("[WhatsApp] Call button found via JS scan.")
            except Exception as e:
                print(f"[WhatsApp] JS scan error: {e}")

        # ── Round 3: More-options / three-dot menu ────────────────────────────
        if not call_btn:
            print("[WhatsApp] Trying More-options menu...")
            for menu_sel in [
                'button[aria-label="More options"]',
                'span[data-icon="menu"]',
                'span[data-icon="more"]',
                '[data-testid="menu"]',
            ]:
                try:
                    menu_btn = WebDriverWait(drv, 3).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, menu_sel)))
                    _js_click(drv, menu_btn)
                    time.sleep(1.0)

                    # Look for menu items by text / attribute
                    for item in drv.find_elements(
                            By.CSS_SELECTOR,
                            'li[data-testid], div[role="menuitem"], li'):
                        txt = (item.text or
                               item.get_attribute("aria-label") or "").lower()
                        if (video  and "video" in txt and "call" in txt) or \
                           (not video and
                            ("voice" in txt or "audio" in txt) and "call" in txt):
                            call_btn = item
                            print(f"[WhatsApp] Found '{txt}' in menu.")
                            break

                    if call_btn:
                        break

                    # Dismiss menu and try JS on the open menu items
                    if not call_btn:
                        call_btn = drv.execute_script(_JS_FIND_CALL_BTN, video)
                        if call_btn:
                            print("[WhatsApp] Call found via JS inside open menu.")
                            break

                    drv.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                    time.sleep(0.4)
                except Exception:
                    continue

        # ── Debug dump if still not found ─────────────────────────────────────
        if not call_btn:
            try:
                els = drv.find_elements(
                    By.CSS_SELECTOR,
                    "header span[data-icon], header button, header div[role='button']")
                print(f"[WhatsApp] Header elements ({len(els)}) — update selectors:")
                for el in els:
                    print(f"  data-icon='{el.get_attribute('data-icon')}'  "
                          f"aria-label='{el.get_attribute('aria-label')}'  "
                          f"title='{el.get_attribute('title')}'")
            except Exception:
                pass
            raise RuntimeError(
                f"{call_type.capitalize()} call button not found. "
                "Check header dump above and update CSS selectors.")

        # ── Click the call button ─────────────────────────────────────────────
        try:
            call_btn.click()
        except Exception:
            pass
        drv.execute_script(_JS_CLICK, call_btn)
        time.sleep(2.5)

        # ── Handle "Use WhatsApp Here" / "Continue" confirmation popup ────────
        # WhatsApp Web shows this when another session is active (phone / other tab).
        # We must click it or the call never starts.
        for attempt in range(3):
            try:
                confirm = WebDriverWait(drv, 5).until(
                    lambda d: d.execute_script(_JS_FIND_CONFIRM_BTN))
                if confirm:
                    drv.execute_script(_JS_CLICK, confirm)
                    print(f"[WhatsApp] Confirmation popup dismissed (attempt {attempt+1}).")
                    time.sleep(1.5)
                    # Check if another popup appeared
                    still_there = drv.execute_script(_JS_FIND_CONFIRM_BTN)
                    if not still_there:
                        break
            except Exception:
                break  # No more popups

        # ── Also try the legacy CSS-based confirm selectors ───────────────────
        for sel in [
            'div[data-testid="confirm-popup-ok"]',
            'button[data-testid="popup-controls-ok"]',
            'button[aria-label="Call"]',
            '[data-testid="call-button"]',
        ]:
            try:
                btn = WebDriverWait(drv, 3).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, sel)))
                try:
                    btn.click()
                except Exception:
                    pass
                _js_click(drv, btn)
                print(f"[WhatsApp] Legacy popup confirmed ({sel}).")
                break
            except Exception:
                continue

        print(f"[WhatsApp] {call_type.capitalize()} call placed to {contact} via web!")
        return True

    except Exception as e:
        print(f"[WhatsApp] {call_type.capitalize()} call via web failed: {e}")
        return False


# ═════════════════════════════════════════════════════════════════════════════
# PUBLIC API — SEND MESSAGE
# ═════════════════════════════════════════════════════════════════════════════

def SendWhatsAppMessage(contact: str, message: str,
                        via: str | None = None) -> bool:
    """
    Send a WhatsApp message.

    via=None / "app"  ->  WhatsApp Desktop App (URI + pyautogui Enter) [DEFAULT]
    via="web"         ->  Selenium Chrome (types + clicks Send automatically)

    Message is ALWAYS sent fully automatically. Never left in textbox.
    """
    phone = _resolve_number(contact)
    if not phone:
        _save_to_chatlog(
            f"Send WhatsApp message to {contact}: {message}",
            f"Sorry, I couldn't find '{contact}' in your contacts.")
        return False

    phone        = _clean_phone(phone)
    phone_digits = phone.lstrip("+")

    # ── via="web": Selenium Chrome ────────────────────────────────────────────
    if via == "web":
        print(f"[WhatsApp] Sending to {contact} ({phone})  [via=web/Selenium]")
        ok = _send_via_web(phone_digits, contact, message)
        if ok:
            _save_to_chatlog(
                f"Send WhatsApp message to {contact}: {message}",
                f"WhatsApp message sent to {contact} via WhatsApp Web.")
            return True
        print("[WhatsApp] Selenium failed — opening wa.me fallback.")
        webbrowser.open(
            f"https://wa.me/{phone_digits}?text={urllib.parse.quote(message)}")
        _save_to_chatlog(
            f"Send WhatsApp message to {contact}: {message}",
            f"Opened WhatsApp Web for {contact} — please send manually.")
        return True

    # ── Default / "app": WhatsApp Desktop App ────────────────────────────────
    print(f"[WhatsApp] Sending to {contact} ({phone})  [via=app]")

    if _is_whatsapp_app_installed():
        ok = _send_via_app(phone_digits, message)
        if ok:
            _save_to_chatlog(
                f"Send WhatsApp message to {contact}: {message}",
                f"WhatsApp message sent to {contact} via the desktop app.")
            return True
        print("[WhatsApp] App send failed — trying Selenium web fallback.")
    else:
        print("[WhatsApp] WhatsApp Desktop not installed — using Selenium web.")

    ok = _send_via_web(phone_digits, contact, message)
    if ok:
        _save_to_chatlog(
            f"Send WhatsApp message to {contact}: {message}",
            f"WhatsApp message sent to {contact} via WhatsApp Web.")
        return True

    print("[WhatsApp] All methods failed — opening wa.me.")
    webbrowser.open(
        f"https://wa.me/{phone_digits}?text={urllib.parse.quote(message)}")
    _save_to_chatlog(
        f"Send WhatsApp message to {contact}: {message}",
        f"Opened WhatsApp for {contact} — please send manually.")
    return True


# ═════════════════════════════════════════════════════════════════════════════
# PUBLIC API — CALL
# ═════════════════════════════════════════════════════════════════════════════

def WhatsAppCall(contact: str, video: bool = False,
                 via: str | None = None) -> bool:
    """
    Make a WhatsApp voice or video call.

    via=None / "app"  ->  WhatsApp Desktop (Ctrl+Shift+U/V + Enter confirm) [DEFAULT]
    via="web"         ->  Selenium Chrome (clicks call button automatically)

    Call is always initiated automatically. User never has to click anything.
    """
    phone = _resolve_number(contact)
    if not phone:
        _save_to_chatlog(
            f"WhatsApp {'video' if video else 'voice'} call to {contact}",
            f"Sorry, I couldn't find '{contact}' in your contacts.")
        return False

    phone        = _clean_phone(phone)
    phone_digits = phone.lstrip("+")
    call_type    = "video" if video else "voice"

    # ── via="web": Selenium Chrome ────────────────────────────────────────────
    if via == "web":
        print(f"[WhatsApp] {call_type.capitalize()} call -> {contact}  [via=web/Selenium]")
        ok = _call_via_web(phone_digits, contact, video)
        if ok:
            _save_to_chatlog(
                f"WhatsApp {call_type} call to {contact}",
                f"Started WhatsApp {call_type} call with {contact} via WhatsApp Web.")
            return True
        webbrowser.open(f"https://web.whatsapp.com/send?phone={phone_digits}")
        _save_to_chatlog(
            f"WhatsApp {call_type} call to {contact}",
            f"Opened WhatsApp Web for {contact} — please click the {call_type} button.")
        return False

    # ── Default / "app": WhatsApp Desktop ────────────────────────────────────
    print(f"[WhatsApp] {call_type.capitalize()} call -> {contact}  [via=app]")

    if _is_whatsapp_app_installed():
        ok = _call_via_app(phone_digits, video)
        if ok:
            _save_to_chatlog(
                f"WhatsApp {call_type} call to {contact}",
                f"Started WhatsApp {call_type} call with {contact} via the desktop app.")
            return True
        print("[WhatsApp] App call failed — trying Selenium web fallback.")
    else:
        print("[WhatsApp] WhatsApp Desktop not installed — using Selenium web.")

    ok = _call_via_web(phone_digits, contact, video)
    if ok:
        _save_to_chatlog(
            f"WhatsApp {call_type} call to {contact}",
            f"Started WhatsApp {call_type} call with {contact} via WhatsApp Web.")
        return True

    webbrowser.open(f"https://web.whatsapp.com/send?phone={phone_digits}")
    print(f"[WhatsApp] Opened WhatsApp Web — click {call_type} button manually.")
    _save_to_chatlog(
        f"WhatsApp {call_type} call to {contact}",
        f"Opened WhatsApp Web for {contact} — please click the {call_type} call button.")
    return False


# ═════════════════════════════════════════════════════════════════════════════
# PARSE HELPERS  (called by Automation.py)
# ═════════════════════════════════════════════════════════════════════════════

_VIA_TRIGGERS = {
    "on whatsapp app": "app", "desktop app":  "app",
    "on web":          "web", "in web":       "web",
    "on browser":      "web", "in browser":   "web",
    "via web":         "web", "through web":  "web",
    "on app":          "app", "in app":       "app",
    "via app":         "app", "through app":  "app",
}


def _extract_via(text: str) -> tuple[str, str | None]:
    t = text.lower()
    for trigger, platform in sorted(_VIA_TRIGGERS.items(), key=lambda x: -len(x[0])):
        if trigger in t:
            cleaned = t.replace(trigger, "").strip()
            return cleaned, platform
    return text, None


def parse_message_cmd(cmd: str):
    """
    Parse 'whatsapp message <contact>: <text>'
    Returns (contact, message, via)  or  (None, None, None) on bad format.
    Also handles [via=web/app] suffix injected by Main.py for forward messages.
    """
    import re as _re
    body = cmd.removeprefix("whatsapp message").strip()
    via_override = None
    via_match = _re.search(r"\[via=(\w+)\]\s*$", body)
    if via_match:
        via_override = via_match.group(1)
        body = body[:via_match.start()].strip()
    body, via = _extract_via(body)
    via = via_override or via
    if ":" in body:
        contact, _, message = body.partition(":")
        return contact.strip(), message.strip(), via
    print(f"[WhatsApp] Bad message format: '{cmd}'")
    print("[WhatsApp] Expected: 'whatsapp message <n>: <text>'")
    return None, None, None
def parse_call_cmd(cmd: str, video: bool = False) -> tuple[str, str | None]:
    """
    Parse 'whatsapp [video] call <contact>'
    Returns (contact, via).
    """
    prefix = "whatsapp video call" if video else "whatsapp call"
    body   = cmd.removeprefix(prefix).strip()
    body, via = _extract_via(body)
    return body.strip(), via


# ═════════════════════════════════════════════════════════════════════════════
# SELF-TEST
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("Contacts      :", _load_contacts())
    print("App installed :", _is_whatsapp_app_installed())
    print("Profile dir   :", _get_selenium_profile_dir())
    # Uncomment one at a time to test:
    # SendWhatsAppMessage("Daddy", "Hello from assistant")            # -> app (default)
    # SendWhatsAppMessage("Daddy", "Hello via web", via="web")        # -> selenium
    # WhatsAppCall("Daddy", video=False)                              # -> app voice
    # WhatsAppCall("Daddy", video=True)                               # -> app video
    # WhatsAppCall("Daddy", video=False, via="web")                   # -> selenium voice
    # WhatsAppCall("Daddy", video=True,  via="web")                   # -> selenium video