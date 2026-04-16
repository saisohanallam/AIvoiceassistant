from Frontend.GUI import (
    GraphicalUserInterface,
    SetAsssistantStatus,
    ShowTextToScreen,
    TempDirectoryPath,
    AnswerModifier,
    QueryModifier,
    GetAssistantStatus,
)

from Backend.Model                import FirstLayerDMM
from Backend.RealtimeSearchEngine import RealtimeSearchEngine
from Backend.Automation           import Automation
from Backend.SpeechToText         import (
    SpeechRecognition,
    StartWakeWordListener,
    StopWakeWordListener,
    PauseWakeWordListener,
    ResumeWakeWordListener,
    GetWakeWordQuery,
)
from Backend.Chatbot      import ChatBot
from Backend.TextToSpeech import TextToSpeech
from Backend.Weather      import GetWeather
from Backend.NewsBriefing import GetNews
from dotenv import dotenv_values
from asyncio import run
from time   import sleep, time
from concurrent.futures import ThreadPoolExecutor
import subprocess
import threading
import json
import os
import random
import re as _re

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

env_vars      = dotenv_values(".env")
Username      = env_vars.get("Username",      "User")
Assistantname = env_vars.get("Assistantname", "Assistant")

DefaultMessage = (
    f"{Username}: Hello {Assistantname}, How are you?\n"
    f"{Assistantname}: Welcome {Username}. I am doing well. How may I help you?"
)

functions = [
    "open", "close", "play", "system", "content",
    "google search", "youtube search", "weather", "news",
    "whatsapp message", "whatsapp video call", "whatsapp call",
    "paste notepad",   # ← ADDED
]

subprocess_list = []

# Tracks the last full assistant answer so "paste on notepad" can use it
_last_assistant_answer: str = ""

# Generic ack — spoken ONLY when wake word is said alone with no query yet
_ACK_RESPONSES = [
    "Yes sir?",
    "Listening.",
    "Go ahead.",
    "Yes?",
    "Here.",
]

# Stop-word replies
_INTERRUPT_REPLIES = [
    "Sure, stopping.",
    "Okay, I'll stop.",
    "Alright.",
    "Got it.",
    "Understood.",
]

# Stub — mic button not used
def SetMicrophoneStatus(v: str): pass

_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="Assistant")


def _smart_reply(decision: list, raw_query: str) -> str:
    """
    Build a natural, specific spoken confirmation based on what the
    assistant is about to do.  Called BEFORE executing the task so the
    user hears an instant acknowledgement.

    Examples:
      "open whatsapp"        → "Opening WhatsApp for you, sir."
      "play shape of you"    → "Playing Shape Of You for you, sir."
      "play song on youtube" → "Playing that on YouTube for you, sir."
      "close chrome"         → "Closing Chrome, sir."
      "google search tesla"  → "Searching Google for Tesla, sir."
      "weather in hyderabad" → "Checking the weather in Hyderabad, sir."
      "news today"           → "Fetching today's top headlines, sir."
      "generate image lion"  → "Generating that image for you, sir."
      "realtime ..."         → "Let me look that up for you, sir."
      "general ..."          → ""  (no ack — the answer IS the reply)
    """
    import re as _re

    def _title(s: str) -> str:
        """Title-case a string, stripping trailing punctuation."""
        return s.strip(" .,?!").title()

    for item in decision:
        item = item.strip()

        # ── open ──────────────────────────────────────────────────────────────
        if item.startswith("open "):
            app = _title(item[5:])
            return f"Opening {app} for you, sir."

        # ── close ─────────────────────────────────────────────────────────────
        if item.startswith("close "):
            app = _title(item[6:])
            return f"Closing {app}, sir."

        # ── play ──────────────────────────────────────────────────────────────
        if item.startswith("play "):
            song = _title(item[5:])
            if song:
                return f"Playing {song} for you, sir."
            return "Playing that for you, sir."

        # ── google search ─────────────────────────────────────────────────────
        if item.startswith("google search "):
            topic = _title(item[14:])
            return f"Searching Google for {topic}, sir."

        # ── youtube search ────────────────────────────────────────────────────
        if item.startswith("youtube search "):
            topic = _title(item[15:])
            return f"Searching YouTube for {topic}, sir."

        # ── content / write ───────────────────────────────────────────────────
        if item.startswith("content "):
            topic = _title(item[8:])
            return f"Writing {topic} for you, sir."

        # ── system ────────────────────────────────────────────────────────────
        if item.startswith("system "):
            cmd = item[7:].strip().lower()
            if "mute" in cmd:
                return "Muting, sir."
            if "unmute" in cmd:
                return "Unmuting, sir."
            if "volume up" in cmd:
                return "Turning the volume up, sir."
            if "volume down" in cmd:
                return "Turning the volume down, sir."
            return "Done, sir."

        # ── weather ───────────────────────────────────────────────────────────
        if item.startswith("weather"):
            loc = item.replace("weather", "").strip(" .,?!in").title()
            if loc:
                return f"Checking the weather in {loc} for you, sir."
            return "Checking the weather for you, sir."

        # ── news ──────────────────────────────────────────────────────────────
        if item.startswith("news"):
            topic = item.replace("news", "").strip(" .,?!about").title()
            if topic and topic.lower() not in ("today", "now", "latest", ""):
                return f"Fetching the latest news on {topic} for you, sir."
            return "Fetching today's top headlines for you, sir."

        # ── generate image ────────────────────────────────────────────────────
        if item.startswith("generate image"):
            subject = _title(item[14:])
            if subject:
                return f"Generating an image of {subject} for you, sir."
            return "Generating that image for you, sir."

        # ── whatsapp message ──────────────────────────────────────────────────
        if item.startswith("whatsapp message "):
            body    = item.removeprefix("whatsapp message").strip()
            contact = body.split(":")[0].strip().title() if ":" in body else body.title()
            return f"Sending your WhatsApp message to {contact}, sir."

        # ── whatsapp video call  (check BEFORE voice call) ────────────────────
        if item.startswith("whatsapp video call "):
            contact = _title(item.removeprefix("whatsapp video call").strip())
            return f"Starting a WhatsApp video call with {contact}, sir."

        # ── whatsapp voice call ───────────────────────────────────────────────
        if item.startswith("whatsapp call "):
            contact = _title(item.removeprefix("whatsapp call").strip())
            return f"Calling {contact} on WhatsApp, sir."

        # ── paste notepad ─────────────────────────────────────────────────────
        if item.startswith("paste notepad"):
            return "Pasting the content to Notepad for you, sir."

        # ── realtime ─────────────────────────────────────────────────────────
        if item.startswith("realtime"):
            return "Let me look that up for you, sir."

        # ── exit ──────────────────────────────────────────────────────────────
        if item.startswith("exit"):
            return "Goodbye, sir. Have a great day!"

    # general chat — no ack, the LLM answer itself is the reply
    return ""

# ─────────────────────────────────────────────────────────────────────────────
# CHAT LOG HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def ShowDefaultChatIfNoChats():
    try:
        with open(r'Data\ChatLog.json', "r", encoding='utf-8') as f:
            content = f.read()
        if len(content) < 5:
            with open(TempDirectoryPath('Database.data'), 'w', encoding='utf-8') as f:
                f.write("")
            with open(TempDirectoryPath('Responses.data'), 'w', encoding='utf-8') as f:
                f.write(DefaultMessage)
    except FileNotFoundError:
        os.makedirs("Data", exist_ok=True)
        with open(r'Data\ChatLog.json', "w", encoding='utf-8') as f:
            f.write("[]")
        with open(TempDirectoryPath('Responses.data'), 'w', encoding='utf-8') as f:
            f.write(DefaultMessage)


def ReadChatLogJson():
    try:
        with open(r'Data\ChatLog.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def SaveToChatLog(user_msg: str, assistant_msg: str):
    """
    Append a user/assistant exchange to Data/ChatLog.json.
    Called for EVERY response (general, realtime, task, weather, news, WhatsApp, etc.)
    so that the chat history is always complete and up to date.
    """
    try:
        os.makedirs("Data", exist_ok=True)
        log_path = r'Data\ChatLog.json'
        try:
            with open(log_path, 'r', encoding='utf-8') as f:
                history = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            history = []
        history.append({"role": "user",      "content": user_msg})
        history.append({"role": "assistant", "content": assistant_msg})
        with open(log_path, 'w', encoding='utf-8') as f:
            json.dump(history, f, indent=4)
    except Exception as e:
        print(f"[ChatLog] Save error: {e}")


def ChatLogIntegration():
    json_data = ReadChatLogJson()
    formatted = ""
    for entry in json_data:
        if entry["role"] == "user":
            formatted += f"{Username}: {entry['content']}\n"
        elif entry["role"] == "assistant":
            formatted += f"{Assistantname}: {entry['content']}\n"
    temp_dir = TempDirectoryPath('')
    os.makedirs(temp_dir, exist_ok=True)
    with open(TempDirectoryPath('Database.data'), 'w', encoding='utf-8') as f:
        f.write(AnswerModifier(formatted))


def ShowChatOnGUI():
    try:
        with open(TempDirectoryPath('Database.data'), 'r', encoding='utf-8') as f:
            data = f.read()
        if data:
            with open(TempDirectoryPath('Responses.data'), 'w', encoding='utf-8') as f:
                f.write(data)
    except FileNotFoundError:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# INITIALIZATION
# ─────────────────────────────────────────────────────────────────────────────

def InitialExecution():
    print("Initializing …")
    SetMicrophoneStatus("False")
    ShowTextToScreen("")
    ShowDefaultChatIfNoChats()
    ChatLogIntegration()
    ShowChatOnGUI()
    for fname in ("TextQuery.data", "InterruptQuery.data"):
        try:
            p = TempDirectoryPath(fname)
            if os.path.exists(p):
                with open(p, 'w', encoding='utf-8') as f:
                    f.write('')
        except Exception:
            pass
    print("Initialization complete.")


# ─────────────────────────────────────────────────────────────────────────────
# INTERRUPT / PLAYBACK MONITOR
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# PLAYBACK MONITOR  (no mic button — only typed query can interrupt)
# ─────────────────────────────────────────────────────────────────────────────

def Audio_Playback_Modifier(r=None):
    """Called by TTS every frame.  Return False to stop playback."""
    try:
        tq_path = TempDirectoryPath('TextQuery.data')
        if os.path.exists(tq_path):
            with open(tq_path, 'r', encoding='utf-8') as f:
                if f.read().strip():
                    return False
    except Exception:
        pass
    return True


# ─────────────────────────────────────────────────────────────────────────────
# STOP WORDS
# ─────────────────────────────────────────────────────────────────────────────

_STOP_WORDS = {
    "stop", "cancel", "stop talking", "wait", "quiet",
    "shush", "shut up", "hold on", "pause",
}


# ─────────────────────────────────────────────────────────────────────────────
# SPEAK HELPER
# ─────────────────────────────────────────────────────────────────────────────

def _speak(text: str):
    """Speak text; returns when TTS finishes or typed query arrives."""
    try:
        TextToSpeech(text, func=Audio_Playback_Modifier)
    except Exception as e:
        print(f"[Speak] Error: {e}")
    finally:
        SetAsssistantStatus("Available...")


# ─────────────────────────────────────────────────────────────────────────────
# CORE QUERY PROCESSOR  –  now with parallel DMM + prefetch
# ─────────────────────────────────────────────────────────────────────────────

def _clarify_whatsapp_call_type(Decision: list, Query: str) -> list:
    """
    If the DMM returned 'whatsapp call <contact>' but the user's original
    query contained neither 'voice' nor 'video', ask them which type they want
    (voice / video) and update Decision accordingly before execution.

    Called BEFORE _smart_reply so the spoken confirmation reflects the
    correct call type.
    """
    query_lower = Query.lower()
    # User explicitly said 'voice' or 'video' → nothing to clarify
    if "voice" in query_lower or "video" in query_lower:
        return Decision

    for i, d in enumerate(Decision):
        # 'whatsapp call <contact>'  is the voice-call command; distinguish it
        # from 'whatsapp video call <contact>' which already carries the type.
        if d.startswith("whatsapp call ") and not d.startswith("whatsapp video call "):
            contact = d.removeprefix("whatsapp call").strip()
            question = f"Voice call or video call with {contact.title()}, sir?"
            ShowTextToScreen(f"{Assistantname}: {question}")
            SetAsssistantStatus("Listening...")
            _speak(question)
            _stt_stop_event.clear()
            answer = SpeechRecognition(stop_event=_stt_stop_event)
            print(f"[ProcessQuery] Call-type answer: '{answer}'")
            if answer and "video" in answer.lower():
                Decision[i] = f"whatsapp video call {contact}"
                print("[ProcessQuery] Updated to: whatsapp video call")
            else:
                print("[ProcessQuery] Keeping: whatsapp call (voice)")
            break   # handle only the first call command per query
    return Decision


def ProcessQuery(Query: str) -> bool:
    global _last_assistant_answer
    if not Query or not Query.strip():
        return False

    t0 = time()

    try:
        print(f"[ProcessQuery] {Query}")
        ShowTextToScreen(f"{Username}: {Query}")

        # ── Explicit stop command ─────────────────────────────────────────────
        if Query.lower().strip().rstrip(".!?") in _STOP_WORDS:
            reply = random.choice(_INTERRUPT_REPLIES)
            ShowTextToScreen(f"{Assistantname}: {reply}")
            SetAsssistantStatus("Answering...")
            _speak(reply)
            SetAsssistantStatus("Available...")
            return True

        # ── DMM classification — run directly with timeout guard ─────────────
        SetAsssistantStatus("Thinking...")
        try:
            # Run DMM directly in a thread with a 15s hard timeout.
            # FirstLayerDMM already handles its own exceptions internally and
            # always returns a list, so we only need one attempt.
            dmm_future = _executor.submit(FirstLayerDMM, Query)
            Decision = dmm_future.result(timeout=15)
            # Validate — must be a non-empty list of strings
            if not Decision or not isinstance(Decision, list):
                raise ValueError(f"Bad DMM result: {Decision}")
        except Exception as e:
            print(f"[ProcessQuery] DMM failed ({e}) — using general fallback.")
            Decision = [f"general {Query}"]

        print(f"[ProcessQuery] DMM {(time()-t0)*1000:.0f}ms → {Decision}")

        # ── Intercept "send this/that/chat/report to <contact>" misclassifications ──
        # DMM sometimes classifies "send the chat to daddy" as ["paste notepad"].
        # If the query looks like a forward-to-person intent AND we have a previous
        # answer to forward, reroute it to a WhatsApp message right here.
        _SEND_FWD_RE   = _re.compile(r'\b(?:send|forward|share)\b.{0,70}\bto\s+([a-z]+)', _re.I)
        _PROXY_REF_KWS = {
            'this', 'that', 'it', 'chat', 'conversation', 'report', 'result',
            'answer', 'above', 'previous', 'same', 'message', 'info',
            'information', 'the chat', 'the report', 'the result', 'the answer',
        }
        def _intercept_send_forward(dec, q, last_ans):
            """
            If the user said "send [this/that/chat/report] to <contact>" but
            DMM did NOT produce a whatsapp message command, rewrite Decision
            to send _last_assistant_answer via WhatsApp instead.
            """
            if any(d.startswith('whatsapp message') for d in dec):
                return dec                     # DMM already got it right
            q_l = q.lower()
            m   = _SEND_FWD_RE.search(q_l)
            if not m:
                return dec                     # not a send-to pattern
            if not any(kw in q_l for kw in _PROXY_REF_KWS):
                return dec                     # no reference keyword → not a forward
            if not last_ans or not last_ans.strip():
                return dec                     # nothing to forward
            contact = m.group(1).strip()
            # Remove 'paste notepad'; add whatsapp message with the last answer
            new_dec = [d for d in dec if not d.startswith('paste notepad')]
            new_dec.append(f'whatsapp message {contact}: {last_ans.strip()}')
            print(f"[ProcessQuery] Intercepted forward → whatsapp message {contact}")
            return new_dec

        Decision = _intercept_send_forward(Decision, Query, _last_assistant_answer)
        print(f"[ProcessQuery] Decision after intercept → {Decision}")

        # ── Parse decision flags ──────────────────────────────────────────────
        G = any("general"  in d for d in Decision)
        R = any("realtime" in d for d in Decision)
        E = any("exit"     in d for d in Decision)
        W = any(d.startswith("weather") for d in Decision)
        N = any(d.startswith("news")    for d in Decision)

        ImageExecution       = False
        TaskExecution        = False
        ImageGenerationQuery = ""
        Merged_query         = ""
        WeatherQuery         = ""
        NewsQuery            = ""

        # Prefixes that are handled DIRECTLY by ProcessQuery (not by Automation)
        # These must NOT be forwarded to Automation dispatcher
        _DIRECT_PREFIXES = ("weather", "news", "general", "realtime", "exit",
                            "generate image", "reminder", "calendar")

        # ── Detect "send answer to someone" pattern ───────────────────────────
        # Two sub-cases:
        #
        # CASE A — whatsapp body IS a knowledge query itself:
        #   e.g. "send a note on black holes to daddy"
        #   DMM → ["whatsapp message daddy: brief note on black holes"]
        #   Body contains knowledge keywords → fetch answer, inject it.
        #
        # CASE B — a fetch command (weather/news/general/realtime) exists
        #   ALONGSIDE a whatsapp message in the same Decision:
        #   e.g. "check weather in Hyderabad and send that to daddy"
        #   DMM → ["weather in Hyderabad", "whatsapp message daddy: the weather in Hyderabad"]
        #   We fetch the weather answer first, then inject it into the whatsapp cmd.
        #
        # In both cases we rewrite the whatsapp Decision entry with a
        # [FORWARD]...[ANSWER]...[END] marker so Automation formats it properly.

        _KNOWLEDGE_PREFIXES = (
            "who is", "what is", "what are", "explain", "tell me about",
            "tell about", "note on", "brief on", "about", "define",
            "summarize", "summary of", "information on", "info on",
            "description of", "describe",
        )

        def _is_knowledge_query(text: str) -> bool:
            t = text.lower().strip()
            return any(t.startswith(p) or f" {p} " in t for p in _KNOWLEDGE_PREFIXES)

        # Collect all whatsapp message commands with their index
        _wa_cmds = []
        for idx, d in enumerate(Decision):
            if d.startswith("whatsapp message "):
                from Backend.WhatsApp import parse_message_cmd as _pmsg
                c, m, v = _pmsg(d)
                if c and m:
                    _wa_cmds.append((idx, c, m, v))

        # CASE B: detect fetch commands paired with whatsapp in same Decision
        _has_weather_cmd = any(d.startswith("weather") for d in Decision)
        _has_news_cmd    = any(d.startswith("news")    for d in Decision)
        _has_general_cmd = any("general"  in d         for d in Decision)
        _has_realtime_cmd= any("realtime" in d         for d in Decision)
        _has_fetch_cmd   = _has_weather_cmd or _has_news_cmd or _has_general_cmd or _has_realtime_cmd

        # Build the final list of forward cmds to resolve
        # Each entry: (idx, contact, instruction, via, fetch_type)
        # fetch_type: "weather"|"news"|"general"|"realtime"|"knowledge"
        whatsapp_forward_cmds = []

        for idx, contact, message, via in _wa_cmds:
            msg_low = message.lower().strip()

            # CASE B — paired with a fetch command
            if _has_fetch_cmd and _wa_cmds:
                if _has_weather_cmd and any(w in msg_low for w in (
                        "weather", "temperature", "forecast", "rain", "humidity",
                        "wind", "climate", "degrees", "celsius", "hot", "cold")):
                    whatsapp_forward_cmds.append((idx, contact, message, via, "weather"))
                    continue
                if _has_news_cmd and any(w in msg_low for w in (
                        "news", "headline", "latest", "briefing", "update")):
                    whatsapp_forward_cmds.append((idx, contact, message, via, "news"))
                    continue
                if (_has_general_cmd or _has_realtime_cmd) and any(
                        w in msg_low for w in ("that", "it", "this", "the answer",
                                               "above", "same", "result")):
                    ft = "realtime" if _has_realtime_cmd else "general"
                    whatsapp_forward_cmds.append((idx, contact, message, via, ft))
                    continue

            # CASE A — body is a knowledge query
            if _is_knowledge_query(message):
                rt_kw = ("latest", "recent", "current", "today", "now",
                         "news", "update", "price", "stock", "live")
                ft = "realtime" if any(k in msg_low for k in rt_kw) else "knowledge"
                whatsapp_forward_cmds.append((idx, contact, message, via, ft))
                continue

            # CASE C — body is a proxy reference to the last assistant answer
            # e.g. "send this to daddy" / "send the report" / "forward that"
            _PROXY_MSG_REFS = (
                "this", "that", "it", "the result", "the answer", "the report",
                "the chat", "the weather", "the news", "the above", "above",
                "previous", "same", "the information", "the info",
            )
            if any(msg_low == r or msg_low.startswith(r + " ") or msg_low == r + "."
                   for r in _PROXY_MSG_REFS):
                if _last_assistant_answer and _last_assistant_answer.strip():
                    whatsapp_forward_cmds.append((idx, contact, message, via, "proxy"))
                    continue

        for query_item in Decision:
            if "generate image" in query_item:
                ImageGenerationQuery = query_item.replace("generate image", "").strip()
                ImageExecution = True
            if any(query_item.startswith(f) for f in functions):
                TaskExecution = True
            if G and "general" in query_item:
                Merged_query = query_item.replace("general", "").strip()
            if R and "realtime" in query_item:
                Merged_query = query_item.replace("realtime", "").strip()
            if W and query_item.startswith("weather"):
                WeatherQuery = query_item.replace("weather", "").strip(" .,in") or Query
            if N and query_item.startswith("news"):
                NewsQuery = query_item.replace("news", "").strip() or Query

        # ── Clarify WhatsApp call type ────────────────────────────────────────
        Decision = _clarify_whatsapp_call_type(Decision, Query)

        # ── Smart ack (instant spoken feedback before execution) ──────────────
        if not G:
            smart_ack = _smart_reply(Decision, Query)
            if smart_ack:
                ShowTextToScreen(f"{Assistantname}: {smart_ack}")
                SetAsssistantStatus("Answering...")
                _speak(smart_ack)
                if not (R or W or N or E):
                    SaveToChatLog(Query, smart_ack)

        # ── Resolve "send answer" WhatsApp forwards BEFORE building cmds ──────
        # For each whatsapp message that needs a fetched answer, get the answer
        # and rewrite the Decision entry with the real content.
        if whatsapp_forward_cmds:
            SetAsssistantStatus("Researching...")
            # Pre-fetch weather/news once so we don't call the API twice
            _cached_weather = None
            _cached_news    = None

            for idx, contact, instruction, via, fetch_type in whatsapp_forward_cmds:
                try:
                    if fetch_type == "weather":
                        if _cached_weather is None:
                            _cached_weather = GetWeather(WeatherQuery or instruction)
                        raw_answer = _cached_weather

                    elif fetch_type == "news":
                        if _cached_news is None:
                            _cached_news = GetNews(NewsQuery or instruction)
                        raw_answer = _cached_news

                    elif fetch_type == "realtime":
                        raw_answer = RealtimeSearchEngine(QueryModifier(
                            Merged_query or instruction))

                    elif fetch_type == "proxy":
                        # User said "send this/that/the report to X" — use last answer
                        raw_answer = _last_assistant_answer.strip()

                    else:  # "general" or "knowledge"
                        raw_answer = ChatBot(QueryModifier(
                            Merged_query or instruction))

                    if not raw_answer:
                        print(f"[ProcessQuery] Empty raw_answer for {fetch_type} forward — skipping.")
                        continue

                    _last_assistant_answer = raw_answer

                    # Only show/speak the fetched answer if it's NOT a proxy forward
                    # (proxy just re-uses what was already shown/spoken before)
                    if fetch_type != "proxy":
                        ShowTextToScreen(f"{Assistantname}: {raw_answer}")
                        _speak(raw_answer)

                    # ── Compose a clean, human-readable WhatsApp message ────────
                    # Use ComposeWhatsAppMessage so the text is nicely formatted.
                    # This replaces the old [FORWARD]...[ANSWER]...[END] marker
                    # which Automation.py could not parse and never actually sent.
                    from Backend.WhatsApp import ComposeWhatsAppMessage as _ComposeWA
                    composed_msg = _ComposeWA(contact, instruction, injected_answer=raw_answer)

                    via_suffix = f" [via={via}]" if via else ""
                    Decision[idx] = f"whatsapp message {contact}: {composed_msg}{via_suffix}"
                    print(f"[ProcessQuery] Composed + injected {fetch_type} answer for "
                          f"whatsapp forward → {contact}: {composed_msg[:60]}...")

                    # If this was a weather/news forward, suppress the standalone
                    # weather/news fetch below (answer already shown + spoken)
                    if fetch_type == "weather":
                        W = False
                    elif fetch_type == "news":
                        N = False

                except Exception as e:
                    print(f"[ProcessQuery] Forward answer fetch failed: {e}")

        # ── Build automation commands (EXCLUDE direct-handled prefixes) ───────
        # Separate paste-notepad from other automation so we can inject the
        # CURRENT answer into it after it's generated (not the stale last one).
        has_paste     = any(q.strip() == "paste notepad" for q in Decision)
        paste_with_answer = has_paste and (G or R or W or N)  # answer coming this query

        automation_cmds = []
        for q in Decision:
            q = q.strip()
            if any(q.startswith(p) for p in _DIRECT_PREFIXES):
                continue
            if any(q.startswith(f) for f in functions):
                if q == "paste notepad":
                    if paste_with_answer:
                        # Don't enqueue yet — will paste AFTER answer is ready
                        continue
                    else:
                        # Paste immediately using last stored answer
                        content = _last_assistant_answer.strip() or "No previous answer to paste."
                        automation_cmds.append(f"paste notepad {content}")
                else:
                    automation_cmds.append(q)

        # ── Fire ALL tasks in parallel ────────────────────────────────────────
        futures = []

        # Automation tasks (open, close, play, whatsapp, paste, system, content…)
        if automation_cmds:
            SetAsssistantStatus("Executing task...")
            print(f"[ProcessQuery] Automation cmds: {automation_cmds}")
            futures.append(_executor.submit(lambda cmds=automation_cmds: run(Automation(cmds))))

        # Image generation
        if ImageExecution:
            SetAsssistantStatus("Generating image...")
            img_data_path = TempDirectoryPath('ImageGeneration.data')
            with open(img_data_path, "w", encoding="utf-8") as f:
                f.write(f"{ImageGenerationQuery},True")
            try:
                p1 = subprocess.Popen(
                    ['python', r"Backend\ImageGeneration.py"],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    stdin=subprocess.PIPE, shell=False,
                )
                subprocess_list.append(p1)
            except Exception as e:
                print(f"[ProcessQuery] Image gen error: {e}")

        # Realtime search
        if R:
            SetAsssistantStatus("Searching...")
            qf = Merged_query or Query
            futures.append(_executor.submit(RealtimeSearchEngine, QueryModifier(qf)))

        # Weather
        if W:
            SetAsssistantStatus("Fetching weather...")
            futures.append(_executor.submit(GetWeather, WeatherQuery or Query))

        # News
        if N:
            SetAsssistantStatus("Fetching news...")
            futures.append(_executor.submit(GetNews, NewsQuery or Query))

        # General / chat
        if G:
            qf = Merged_query or Query
            futures.append(_executor.submit(ChatBot, QueryModifier(qf)))

        # ── Collect results: track answer-bearing futures by offset ──────────
        answer_futures = []
        answer_labels  = []
        offset = 1 if automation_cmds else 0

        if R:
            answer_futures.append(futures[offset]);    answer_labels.append("realtime"); offset += 1
        if W:
            answer_futures.append(futures[offset]);    answer_labels.append("weather");  offset += 1
        if N:
            answer_futures.append(futures[offset]);    answer_labels.append("news");     offset += 1
        if G:
            answer_futures.append(futures[offset]);    answer_labels.append("general");  offset += 1

        # ── Display + speak each answer ───────────────────────────────────────
        for fut, label in zip(answer_futures, answer_labels):
            try:
                Answer = fut.result(timeout=30)
                if not Answer:
                    continue
                print(f"[ProcessQuery] {label} done in {(time()-t0)*1000:.0f}ms")
                ShowTextToScreen(f"{Assistantname}: {Answer}")
                if label in ("weather", "news"):
                    SaveToChatLog(Query, Answer)
                SetAsssistantStatus("Answering...")
                _speak(Answer)
                _last_assistant_answer = Answer
                ChatLogIntegration()

                # ── Paste to Notepad AFTER answer is ready (same query) ───────
                if paste_with_answer:
                    from Backend.Automation import PasteToNotepad
                    _executor.submit(PasteToNotepad, Answer)
                    paste_with_answer = False   # only paste once (first answer)

            except Exception as e:
                print(f"[ProcessQuery] {label} future failed: {e}")
                if label in ("realtime", "general"):
                    fallback = ChatBot(QueryModifier(Query))
                    ShowTextToScreen(f"{Assistantname}: {fallback}")
                    _speak(fallback)
                    _last_assistant_answer = fallback
                    ChatLogIntegration()
                    if paste_with_answer:
                        from Backend.Automation import PasteToNotepad
                        _executor.submit(PasteToNotepad, fallback)
                        paste_with_answer = False

        # ── Exit ──────────────────────────────────────────────────────────────
        if E:
            Answer = ChatBot(QueryModifier("Okay, Bye!"))
            ShowTextToScreen(f"{Assistantname}: {Answer}")
            SetAsssistantStatus("Answering...")
            _speak(Answer)
            sleep(2)
            os._exit(0)

        # ── Task-only (no answer futures) ─────────────────────────────────────
        if not answer_futures and not E:
            SetAsssistantStatus("Available...")
            ChatLogIntegration()

        return True

    except Exception as e:
        print(f"[ProcessQuery] Unhandled error: {e}")
        import traceback
        traceback.print_exc()
        SetAsssistantStatus("Available...")
        # Try to recover with a simple chatbot response
        try:
            fallback = ChatBot(QueryModifier(Query))
            ShowTextToScreen(f"{Assistantname}: {fallback}")
            _speak(fallback)
        except Exception:
            pass
        return False


# ─────────────────────────────────────────────────────────────────────────────
# THREADS
# ─────────────────────────────────────────────────────────────────────────────

_stt_stop_event = threading.Event()


def FirstThread():
    """
    Main logic loop — optimised for minimum latency.
    Polls at 20ms instead of 60ms, handles typed queries and wake words.
    Wake word listener self-pauses on detection; we only need to resume it.
    """
    print("[FirstThread] Started.")
    text_query_path = TempDirectoryPath('TextQuery.data')

    StartWakeWordListener()
    SetAsssistantStatus(f"Say '{Assistantname}'...")

    while True:
        try:
            # ── 1. Typed text query from GUI (highest priority) ───────────────
            typed = ""
            if os.path.exists(text_query_path):
                try:
                    with open(text_query_path, 'r', encoding='utf-8') as f:
                        typed = f.read().strip()
                    if typed:
                        with open(text_query_path, 'w', encoding='utf-8') as f:
                            f.write('')
                except Exception as e:
                    print(f"[FirstThread] TextQuery read error: {e}")

            if typed:
                print(f"[FirstThread] Typed query: {typed}")
                PauseWakeWordListener()
                ProcessQuery(typed)
                ResumeWakeWordListener()
                continue

            # ── 2. Wake word detected ─────────────────────────────────────────
            wake_result = GetWakeWordQuery()

            if wake_result is not None:
                # Listener already self-paused — no need to call PauseWakeWordListener()
                if wake_result.strip():
                    # Wake word + inline query in one breath — process immediately
                    query = wake_result.strip()
                    print(f"[FirstThread] Inline wake query: {query}")
                else:
                    # Wake word only — speak ack then record follow-up
                    ack = random.choice(_ACK_RESPONSES)
                    SetAsssistantStatus("Listening...")
                    _speak(ack)
                    _stt_stop_event.clear()
                    query = SpeechRecognition(stop_event=_stt_stop_event)
                    print(f"[FirstThread] Follow-up query: {query}")

                query = (query or "").strip()
                if query and query.lower().rstrip(".!?") not in _STOP_WORDS:
                    ProcessQuery(query)
                else:
                    SetAsssistantStatus(f"Say '{Assistantname}'...")

                ResumeWakeWordListener()
                continue

            # ── 3. Idle — poll every 20ms (was 60ms) ─────────────────────────
            sleep(0.02)

        except Exception as e:
            print(f"[FirstThread] Error: {e}")
            import traceback
            traceback.print_exc()
            sleep(0.5)


def SecondThread():
    print("[SecondThread] Starting GUI…")
    try:
        GraphicalUserInterface()
    except Exception as e:
        print(f"[SecondThread] Error: {e}")
        import traceback
        traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print(f"  {Assistantname} AI Assistant  –  starting up")
    print("=" * 55)

    InitialExecution()

    t1 = threading.Thread(target=FirstThread, daemon=True, name="Logic")
    t1.start()

    SecondThread()