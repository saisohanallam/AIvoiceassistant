"""
Automation.py  –  fixed YouTube play + search, content writer, app open/close.
                  + WhatsApp message / voice call / video call support
                    with app-first routing and 'on web' / 'on app' modifiers.
"""

from AppOpener import close, open as appopen
from dotenv import dotenv_values
from rich import print
from groq import Groq
import webbrowser
import subprocess
import keyboard
import asyncio
import os
import io
import contextlib
import urllib.parse

# ── WhatsApp integration ──────────────────────────────────────────────────────
from Backend.WhatsApp import (
    SendWhatsAppMessage,
    WhatsAppCall,
    ComposeWhatsAppMessage,
    parse_message_cmd,
    parse_call_cmd,
)

env_vars   = dotenv_values(".env")
GroqAPIKey = env_vars.get("GroqAPIKey")
Username   = env_vars.get("Username", "User")

client = Groq(api_key=GroqAPIKey)

GROQ_MODEL = "llama-3.3-70b-versatile"

CONTENT_SYSTEM_PROMPT = (
    f"Hello, I am {Username}, a content writer. "
    "You have to write content like letters, codes, applications, essays, notes, songs, poems, etc."
)

messages = []


# ─────────────────────────────────────────────────────────────────────────────
# GOOGLE SEARCH
# ─────────────────────────────────────────────────────────────────────────────

def GoogleSearch(topic: str) -> bool:
    encoded = urllib.parse.quote_plus(topic)
    webbrowser.open(f"https://www.google.com/search?q={encoded}")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# YOUTUBE SEARCH
# ─────────────────────────────────────────────────────────────────────────────

def YouTubeSearch(topic: str) -> bool:
    encoded = urllib.parse.quote_plus(topic)
    webbrowser.open(f"https://www.youtube.com/results?search_query={encoded}")
    return True


# ─────────────────────────────────────────────────────────────────────────────
# YOUTUBE PLAY
# ─────────────────────────────────────────────────────────────────────────────

def PlayYoutube(query: str) -> bool:
    video_url = _get_first_yt_url(query)
    if video_url:
        print(f"[PlayYoutube] Opening: {video_url}")
        webbrowser.open(video_url)
        return True
    print(f"[PlayYoutube] yt-dlp lookup failed; opening search results for: {query}")
    return YouTubeSearch(query)


def _get_first_yt_url(query: str) -> str | None:
    try:
        import yt_dlp

        ydl_opts = {
            "quiet":           True,
            "no_warnings":     True,
            "skip_download":   True,
            "extract_flat":    True,
            "default_search":  "ytsearch1",
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{query}", download=False)
            entries = info.get("entries", [])
            if entries:
                video_id = entries[0].get("id") or entries[0].get("url", "")
                if video_id and not video_id.startswith("http"):
                    return f"https://www.youtube.com/watch?v={video_id}"
                return video_id
    except ImportError:
        print("[PlayYoutube] yt-dlp not installed. Run: pip install yt-dlp")
    except Exception as e:
        print(f"[PlayYoutube] yt-dlp error: {e}")
    return None


# ─────────────────────────────────────────────────────────────────────────────
# CONTENT WRITER
# ─────────────────────────────────────────────────────────────────────────────

def Content(topic: str) -> bool:
    def _open_notepad(file_path: str):
        try:
            subprocess.Popen(['notepad.exe', file_path])
        except Exception as e:
            print(f"[Content] Error opening Notepad: {e}")

    def _write_with_ai(prompt: str) -> str:
        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": CONTENT_SYSTEM_PROMPT},
                    {"role": "user",   "content": prompt},
                ],
                temperature=0.7,
                max_tokens=2048,
            )
            return response.choices[0].message.content.replace("</s>", "")
        except Exception as e:
            return f"Error generating content: {e}"

    topic = topic.replace("content", "").strip()
    generated = _write_with_ai(topic)

    os.makedirs("Data", exist_ok=True)
    filepath = os.path.join("Data", f"{topic.lower().replace(' ', '_')}.txt")

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(generated)
        print(f"[Content] Written to: {filepath}")
        _open_notepad(filepath)
        return True
    except Exception as e:
        print(f"[Content] Error writing file: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# APP OPEN / CLOSE
# ─────────────────────────────────────────────────────────────────────────────

_WEBSITES = {
    "youtube":   "https://www.youtube.com",
    "google":    "https://www.google.com",
    "instagram": "https://www.instagram.com",
    "facebook":  "https://www.facebook.com",
    "whatsapp":  "https://web.whatsapp.com",
    "chatgpt":   "https://chatgpt.com",
    "github":    "https://github.com",
    "linkedin":  "https://www.linkedin.com",
    "twitter":   "https://x.com",
    "x":         "https://x.com",
    "reddit":    "https://www.reddit.com",
    "netflix":   "https://www.netflix.com",
    "amazon":    "https://www.amazon.com",
    "flipkart":  "https://www.flipkart.com",
    "gmail":     "https://mail.google.com",
    "maps":      "https://maps.google.com",
}

_WEB_TRIGGERS = ["on web", "in web", "on browser", "in browser", "website"]


def OpenApp(app: str) -> bool:
    app_clean  = app.lower().strip()
    force_web  = False

    for trigger in _WEB_TRIGGERS:
        if trigger in app_clean:
            force_web = True
            app_clean = app_clean.replace(trigger, "").strip()
            break

    def _open_in_browser():
        if app_clean in _WEBSITES:
            webbrowser.open(_WEBSITES[app_clean])
        elif any(app_clean.replace(" ", "").endswith(ext)
                 for ext in [".com", ".org", ".net", ".in", ".edu", ".gov"]):
            url = app_clean.replace(" ", "")
            webbrowser.open(url if url.startswith("http") else f"https://{url}")
        else:
            webbrowser.open(f"https://www.{app_clean.replace(' ', '')}.com")

    if force_web:
        _open_in_browser()
        return True

    buf = io.StringIO()
    success = True
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            appopen(app_clean, match_closest=False)
        except Exception:
            success = False

    output = buf.getvalue().lower()
    if not success or any(kw in output for kw in ["not found", "cannot find", "error"]):
        print(f"[OpenApp] Local app '{app_clean}' not found — falling back to browser.")
        _open_in_browser()

    return True


def CloseApp(app: str) -> bool:
    if "chrome" in app.lower():
        try:
            subprocess.run(["taskkill", "/f", "/im", "chrome.exe"], check=True)
            return True
        except Exception:
            pass
    try:
        close(app, match_closest=True, output=True, throw_error=True)
        return True
    except Exception as e:
        print(f"[CloseApp] Error closing {app}: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM COMMANDS
# ─────────────────────────────────────────────────────────────────────────────

def PasteToNotepad(content: str) -> bool:
    """
    Opens Notepad and pastes the given content into it automatically.
    Called when the user says 'paste on notepad', 'copy and paste', etc.
    The content is whatever the assistant last said / the last answer.
    """
    import tempfile

    if not content or not content.strip():
        print("[PasteToNotepad] No content to paste.")
        return False

    # Write content to a temp .txt file and open it in Notepad
    try:
        os.makedirs("Data", exist_ok=True)
        filepath = os.path.join("Data", "_clipboard_paste.txt")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        subprocess.Popen(["notepad.exe", filepath])
        print(f"[PasteToNotepad] Opened Notepad with content ({len(content)} chars).")
        return True
    except Exception as e:
        print(f"[PasteToNotepad] Error: {e}")
        return False


def System(command: str) -> bool:
    cmd = command.lower().strip()
    try:
        if cmd in ("mute", "unmute"):
            keyboard.press_and_release("volume mute")
        elif cmd == "volume up":
            keyboard.press_and_release("volume up")
        elif cmd == "volume down":
            keyboard.press_and_release("volume down")
        else:
            print(f"[System] Unknown command: {command}")
            return False
        return True
    except Exception as e:
        print(f"[System] Error: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# WHATSAPP MESSAGE COMPOSITION HELPER
# ─────────────────────────────────────────────────────────────────────────────

# Keywords that signal the user gave an instruction, not a literal message.
_COMPOSITION_TRIGGERS = [
    # topic/subject patterns
    "about ", "regarding ", "related to ", "on the topic",
    # action/intent patterns
    "that i ", "that i'm ", "that i am ", "saying that",
    "tell him ", "tell her ", "tell them ", "let him know",
    "let her know", "let them know", "inform him", "inform her",
    "asking ", "requesting ", "explaining ", "apologizing",
    "congratulating ", "wishing ", "inviting ",
    # tone/style patterns (always means compose)
    "in formal", "formally", "in informal", "informally",
    "in a professional", "professionally", "in a casual",
    "in a friendly", "in a polite",
    # shorthand intent
    "i cant ", "i can't ", "i won't ", "i will not",
    "i am not ", "i'm not ", "i won't be ", "i will be ",
]


def _compose_if_needed(contact: str, message: str) -> str:
    """
    Returns a composed message if the message text looks like a natural-language
    instruction, otherwise returns the message unchanged (literal send).

    Special case: if message contains [FORWARD]...[ANSWER]...[END] markers,
    the answer was already fetched by Main.py — compose using that answer.
    """
    # ── Handle pre-fetched answer injection ───────────────────────────────────
    if "[FORWARD]" in message and "[ANSWER]" in message and "[END]" in message:
        try:
            instruction = message.split("[FORWARD]")[1].split("[ANSWER]")[0].strip()
            answer      = message.split("[ANSWER]")[1].split("[END]")[0].strip()
            print(f"[Automation] Forwarding fetched answer to {contact}: {answer[:60]}...")
            return ComposeWhatsAppMessage(contact, instruction, injected_answer=answer)
        except Exception as e:
            print(f"[Automation] Forward parse error: {e}")
            # Fall through to normal composition

    msg_low = message.lower().strip()

    # Short greetings / direct texts → send literally
    if len(msg_low) <= 30 and not any(t in msg_low for t in _COMPOSITION_TRIGGERS):
        return message

    # Check for composition triggers
    if any(msg_low.startswith(t) or f" {t}" in msg_low for t in _COMPOSITION_TRIGGERS):
        print(f"[Automation] Composing AI message for: '{message}'")
        return ComposeWhatsAppMessage(contact, message)

    # Default: send as literal text
    return message


# ─────────────────────────────────────────────────────────────────────────────
# ASYNC DISPATCHER
# ─────────────────────────────────────────────────────────────────────────────

async def TranslateAndExecute(commands: list[str]):
    funcs = []

    for command in commands:
        cmd = command.strip()
        print(f"[Automation] Dispatching: {cmd}")

        if cmd.startswith("open "):
            funcs.append(asyncio.to_thread(OpenApp, cmd.removeprefix("open ").strip()))

        elif cmd.startswith("close "):
            funcs.append(asyncio.to_thread(CloseApp, cmd.removeprefix("close ").strip()))

        elif cmd.startswith("play "):
            funcs.append(asyncio.to_thread(PlayYoutube, cmd.removeprefix("play ").strip()))

        elif cmd.startswith("content "):
            funcs.append(asyncio.to_thread(Content, cmd.removeprefix("content ").strip()))

        elif cmd.startswith("google search "):
            funcs.append(asyncio.to_thread(GoogleSearch, cmd.removeprefix("google search ").strip()))

        elif cmd.startswith("youtube search "):
            funcs.append(asyncio.to_thread(YouTubeSearch, cmd.removeprefix("youtube search ").strip()))

        elif cmd.startswith("system "):
            funcs.append(asyncio.to_thread(System, cmd.removeprefix("system ").strip()))

        elif cmd.startswith("paste notepad "):
            content = cmd.removeprefix("paste notepad ").strip()
            funcs.append(asyncio.to_thread(PasteToNotepad, content))

        # ── WhatsApp: send message ────────────────────────────────────────────
        elif cmd.startswith("whatsapp message "):
            contact, message, via = parse_message_cmd(cmd)
            if contact and message:
                # Detect whether 'message' is a literal text to send,
                # or a natural-language instruction to compose from.
                # Heuristic: if it starts with a composition keyword or is
                # clearly a topic/instruction, we compose via AI first.
                composed = _compose_if_needed(contact, message)
                funcs.append(asyncio.to_thread(SendWhatsAppMessage, contact, composed, via))
            else:
                print(f"[Automation] Bad whatsapp message format: '{cmd}'")
                print("[Automation] Expected: 'whatsapp message <name>: <text/instruction>'")

        # ── WhatsApp: video call  (check BEFORE voice call — longer prefix) ──
        elif cmd.startswith("whatsapp video call "):
            contact, via = parse_call_cmd(cmd, video=True)
            if contact:
                funcs.append(asyncio.to_thread(WhatsAppCall, contact, True, via))
            else:
                print(f"[Automation] Could not parse contact from: '{cmd}'")

        # ── WhatsApp: voice call ──────────────────────────────────────────────
        elif cmd.startswith("whatsapp call "):
            contact, via = parse_call_cmd(cmd, video=False)
            if contact:
                funcs.append(asyncio.to_thread(WhatsAppCall, contact, False, via))
            else:
                print(f"[Automation] Could not parse contact from: '{cmd}'")

        else:
            print(f"[Automation] No handler for: {cmd}")

    if funcs:
        results = await asyncio.gather(*funcs, return_exceptions=True)
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                print(f"[Automation] Command {i+1} failed: {result}")
            else:
                print(f"[Automation] Command {i+1} OK: {result}")
            yield result
    else:
        print("[Automation] No valid commands.")


async def Automation(commands: list[str]) -> bool:
    results = []
    async for result in TranslateAndExecute(commands):
        results.append(result)
    return True