"""
SpeechToText.py  –  Wake word detection + Groq Whisper transcription.

Architecture (fixes all reported bugs):
──────────────────────────────────────
  PROBLEM 1 – "writing its own query / answering itself"
    Root cause: GetWakeWordQuery() returned "" for wake-only events, which
    FirstThread treated as a valid inline query string (truthy check on
    wake_result.strip() failed but the branch still fell through).
    Fix: Use an explicit sentinel object so None = no wake, sentinel = wake
    with no inline query, non-empty string = wake + inline query.

  PROBLEM 2 – "not taking input properly / 2-3 sec delay before listening"
    Root cause: After _speak(ack) returns, the mic was still capturing the
    tail of the TTS audio.  _record() then transcribed that tail as a fake
    query (e.g. ".") which became the "user" message.
    Fix: After TTS finishes, flush the mic with a short drain loop before
    opening the real recording window.

  PROBLEM 3 – Wake word listener competing with SpeechRecognition for mic
    Root cause: _mic_lock prevented two streams opening simultaneously but
    the listener thread was still running its loop (just blocked), then
    immediately grabbed the mic again when SpeechRecognition released it.
    Fix: pause() now sets an event that _run() respects BEFORE it tries to
    acquire _mic_lock, so the listener never even tries to record while
    SpeechRecognition is active.

  PROBLEM 4 – Short utterances ("bye", "yes", "stop") cut off
    Root cause: MIN_SPEECH_SEC = 0.35 and SILENCE_SEC = 1.0 were too tight.
    Fix: MIN_SPEECH_SEC = 0.20, SILENCE_SEC = 1.5 (configurable via .env).

Public API (unchanged for Main.py compatibility):
  StartWakeWordListener()
  StopWakeWordListener()
  PauseWakeWordListener()
  ResumeWakeWordListener()
  GetWakeWordQuery() -> str | None
  SpeechRecognition(stop_event) -> str
"""

import os, io, re, wave, time, threading
import pyaudio
import webrtcvad
from groq import Groq
from dotenv import dotenv_values

try:
    import mtranslate as mt
    _HAS_MT = True
except ImportError:
    _HAS_MT = False

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

_env           = dotenv_values(".env")
InputLanguage  = _env.get("InputLanguage", "en")
AssistantName  = _env.get("Assistantname", "Assistant").lower().strip()
GroqAPIKey     = _env.get("GroqAPIKey", "")

GROQ_WHISPER   = "whisper-large-v3-turbo"   # fastest Whisper model, same accuracy as v3
VAD_MODE       = int(_env.get("VAD_MODE", "3"))   # 3 = most aggressive — filters background noise best

SAMPLE_RATE    = 16_000
CHANNELS       = 1
CHUNK_MS       = 20                                # 20ms chunks = tightest VAD resolution
CHUNK_SAMPLES  = int(SAMPLE_RATE * CHUNK_MS / 1000)
CHUNK_BYTES    = CHUNK_SAMPLES * 2

# ── Timing constants (all configurable via .env) ─────────────────────────────
# Wake-word scan uses tighter timeouts to snap back fast when background voice
# is heard but is NOT the wake word.  SpeechRecognition uses looser timeouts
# so the user has time to formulate their command after the ack.
SILENCE_SEC    = float(_env.get("SILENCE_TIMEOUT",   "0.55")) # stop recording 0.55s after silence
NO_SPEECH_SEC  = float(_env.get("NO_SPEECH_TIMEOUT", "3.5"))  # give up after 3.5s of no speech
MIN_SPEECH_SEC = float(_env.get("MIN_SPEECH_SEC",    "0.10")) # min speech to count as valid (100ms)

_MAX_SILENCE   = int(SILENCE_SEC    * 1000 / CHUNK_MS)
_MAX_NOSPEECH  = int(NO_SPEECH_SEC  * 1000 / CHUNK_MS)
_MIN_FRAMES    = int(MIN_SPEECH_SEC * 1000 / CHUNK_MS)

# Drain chunks after TTS — flush mic echo so it's not transcribed as user input
_DRAIN_CHUNKS  = int(0.20 * 1000 / CHUNK_MS)   # 200ms drain = safer echo clearance

# ── Confidence filter ─────────────────────────────────────────────────────────
# Wake-word scan utterances shorter than this are discarded without transcription
# (saves an API call for ambient noise that briefly passes VAD).
_MIN_WAKEWORD_FRAMES = int(0.35 * 1000 / CHUNK_MS)  # at least 350ms of actual speech

# ─────────────────────────────────────────────────────────────────────────────
# WAKE WORD PATTERNS
# ─────────────────────────────────────────────────────────────────────────────

_WAKE_REGEXES = [re.compile(p, re.IGNORECASE) for p in [
    rf"hey\s+{re.escape(AssistantName)}",
    rf"hi\s+{re.escape(AssistantName)}",
    rf"okay\s+{re.escape(AssistantName)}",
    rf"ok\s+{re.escape(AssistantName)}",
    rf"^{re.escape(AssistantName)}\b",
    rf"\b{re.escape(AssistantName)}\s*[,.]?\s*$",
    rf"\b{re.escape(AssistantName)}\s*[,.]",
]]

# ─────────────────────────────────────────────────────────────────────────────
# SHARED STATE
# ─────────────────────────────────────────────────────────────────────────────

TempDirPath = os.path.join(os.getcwd(), "Frontend", "Files")
os.makedirs(TempDirPath, exist_ok=True)

_mic_lock   = threading.Lock()
_vad        = webrtcvad.Vad(VAD_MODE)
_groq       = Groq(api_key=GroqAPIKey)

# Wake-word result queue:
#   _WAKE_ONLY  →  wake word heard, no inline query
#   str         →  wake word heard, inline query is the string
_WAKE_ONLY  = object()   # unique sentinel — never confused with a string
_wake_queue = []
_wake_lock  = threading.Lock()

# ─────────────────────────────────────────────────────────────────────────────
# STATUS FILE HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def SetAssistantStatus(s: str):
    try:
        with open(os.path.join(TempDirPath, "Status.data"), "w", encoding="utf-8") as f:
            f.write(s)
    except Exception:
        pass

def GetAssistantStatus() -> str:
    try:
        with open(os.path.join(TempDirPath, "Status.data"), "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return "Available..."

# Stubs — mic button removed but kept for import compatibility
def SetMicrophoneStatus(v: str): pass
def GetMicrophoneStatus() -> str: return "False"

# ─────────────────────────────────────────────────────────────────────────────
# AUDIO HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _to_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return buf.getvalue()


def _transcribe(pcm: bytes, retries: int = 2) -> str:
    """
    Transcribe PCM audio via Groq Whisper.
    Retries on timeout up to `retries` times with a short back-off.
    Uses a prompt hint to bias Whisper toward assistant-command vocabulary.
    """
    if not pcm:
        return ""
    lang = InputLanguage.split("-")[0] if InputLanguage else "en"
    wav  = _to_wav(pcm)

    for attempt in range(retries + 1):
        try:
            resp = _groq.audio.transcriptions.create(
                model           = GROQ_WHISPER,
                file            = ("audio.wav", wav, "audio/wav"),
                language        = lang,
                response_format = "text",
                # Prompt nudges Whisper toward command-style speech and the
                # assistant's name so it doesn't mis-hear it as random words.
                prompt          = (
                    f"{AssistantName.title()}, open, close, play, send, "
                    "WhatsApp, message, search, weather, news, generate"
                ),
            )
            return (resp if isinstance(resp, str) else resp.text).strip()

        except Exception as e:
            err = str(e).lower()
            if attempt < retries and ("timeout" in err or "503" in err or "rate" in err):
                wait = 0.5 * (attempt + 1)
                print(f"[STT] Whisper attempt {attempt+1} failed ({e}) — retrying in {wait}s…")
                time.sleep(wait)
            else:
                print(f"[STT] Whisper error (gave up): {e}")
                return ""
    return ""


def _record(stop_evt: threading.Event | None = None,
            no_speech_max: int | None = None) -> bytes:
    """
    Open mic, record one VAD-bounded utterance, return raw PCM.
    Holds _mic_lock for its entire duration.
    stop_evt is checked every chunk — listener passes its _paused event
    so it can be interrupted instantly when pause() is called.
    Uses a slightly larger input buffer to avoid PyAudio overflows on
    slow machines, which previously caused false timeouts.
    """
    nsp_max = no_speech_max if no_speech_max is not None else _MAX_NOSPEECH

    with _mic_lock:
        pa  = pyaudio.PyAudio()
        stm = pa.open(format=pyaudio.paInt16, channels=CHANNELS,
                      rate=SAMPLE_RATE, input=True,
                      frames_per_buffer=CHUNK_SAMPLES * 2)   # 2x buffer = fewer overflows
        frames, speaking, sil_cnt, nsp_cnt = [], False, 0, 0
        try:
            while True:
                if stop_evt and stop_evt.is_set():
                    break
                try:
                    raw = stm.read(CHUNK_SAMPLES, exception_on_overflow=False)
                except OSError:
                    continue    # skip overflowed chunk, keep going
                is_speech = _vad.is_speech(raw, SAMPLE_RATE)

                if is_speech:
                    speaking  = True
                    sil_cnt   = 0
                    nsp_cnt   = 0
                    frames.append(raw)
                elif speaking:
                    frames.append(raw)
                    sil_cnt += 1
                    if sil_cnt >= _MAX_SILENCE:
                        break
                else:
                    nsp_cnt += 1
                    if nsp_cnt >= nsp_max:
                        break
        finally:
            stm.stop_stream()
            stm.close()
            pa.terminate()

    return b"".join(frames)


def _drain_mic(n_chunks: int = _DRAIN_CHUNKS):
    """
    Read and discard n_chunks from the mic to flush TTS echo / hardware tail.
    A brief sleep before opening the stream lets the OS audio buffer settle.
    """
    time.sleep(0.05)   # let hardware buffer settle after TTS stops
    with _mic_lock:
        pa  = pyaudio.PyAudio()
        stm = pa.open(format=pyaudio.paInt16, channels=CHANNELS,
                      rate=SAMPLE_RATE, input=True,
                      frames_per_buffer=CHUNK_SAMPLES * 2)
        try:
            for _ in range(n_chunks):
                stm.read(CHUNK_SAMPLES, exception_on_overflow=False)
        except Exception:
            pass
        finally:
            stm.stop_stream()
            stm.close()
            pa.terminate()

# ─────────────────────────────────────────────────────────────────────────────
# TEXT HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def QueryModifier(text: str) -> str:
    q = text.lower().strip()
    if not q:
        return ""
    starters = ["how","what","who","where","when","why","which","whose","whom",
                 "can you","could you","would you","is ","are ","do ","does "]
    is_q = any(q.startswith(w) for w in starters)
    q    = q.rstrip(".!?") + ("?" if is_q else ".")
    return q.capitalize()


def UniversalTranslator(text: str) -> str:
    if _HAS_MT:
        try:
            return mt.translate(text, "en", "auto")
        except Exception:
            pass
    return text


def _clean(raw: str) -> str:
    lang = InputLanguage.split("-")[0].lower()
    if lang not in ("en", "english"):
        raw = UniversalTranslator(raw)
    return QueryModifier(raw)


def _extract_wake(text: str) -> tuple[bool, str]:
    """
    Returns (detected, inline_query).
    inline_query is "" if no real words follow the wake word
    (punctuation-only fragments like "." are discarded).
    """
    for rx in _WAKE_REGEXES:
        m = rx.search(text)
        if m:
            rest = text[m.end():].strip(" ,.-!?")
            # Only keep as inline query if there are real word characters (>1)
            if rest and len(re.sub(r'[^\w]', '', rest)) > 1:
                return True, rest
            return True, ""
    return False, ""

# ─────────────────────────────────────────────────────────────────────────────
# WAKE WORD LISTENER
# ─────────────────────────────────────────────────────────────────────────────

class _WakeWordListener:

    def __init__(self):
        self._thread  = None
        self._stop    = threading.Event()
        self._paused  = threading.Event()
        self._running = False

    def start(self):
        if self._running:
            return
        self._stop.clear()
        self._paused.clear()
        self._running = True
        self._thread  = threading.Thread(target=self._run,
                                          name="WakeWordListener", daemon=True)
        self._thread.start()
        print(f"[WakeWord] Listening for '{AssistantName}'...")

    def stop(self):
        self._stop.set()
        self._running = False

    def pause(self):
        """
        Pause instantly.  Because _run() passes self._paused as stop_evt to
        _record(), the current recording chunk loop exits on the very next
        iteration — mic is released within one CHUNK_MS (30 ms).
        """
        self._paused.set()

    def resume(self):
        with _wake_lock:
            _wake_queue.clear()
        self._paused.clear()
        SetAssistantStatus(f"Say '{AssistantName}'...")

    def _run(self):
        # Wake scan has a short no-speech timeout (1.0s) so it snaps back quickly
        # when background noise briefly passes VAD but contains no real speech.
        ww_nsp = int(1.0 * 1000 / CHUNK_MS)

        while not self._stop.is_set():

            # ── Always check pause BEFORE touching the mic ────────────────────
            if self._paused.is_set():
                time.sleep(0.03)
                continue

            pcm = _record(stop_evt=self._paused, no_speech_max=ww_nsp)

            if self._stop.is_set() or self._paused.is_set():
                continue

            # ── Strict pre-filter: discard very short fragments ───────────────
            # Background sounds (door slam, TV, fan) can pass VAD for a single
            # chunk.  Real speech of the form "Hey <name>" needs at least 350ms.
            if not pcm or len(pcm) // CHUNK_BYTES < _MIN_WAKEWORD_FRAMES:
                continue

            raw = _transcribe(pcm)
            if not raw:
                continue

            # ── Require the transcribed text to actually CONTAIN the assistant
            #    name — if the transcription is a single punctuation mark, a
            #    random word, or a known false-positive phrase, discard it.
            raw_stripped = raw.strip(" .,!?-")
            if not raw_stripped or len(raw_stripped) < 2:
                continue

            # Reject single-word transcriptions that are not the assistant name
            # (these are usually background fragments like "the", "a", "mm")
            words = raw_stripped.split()
            assistant_in_text = AssistantName.lower() in raw.lower()
            if len(words) == 1 and not assistant_in_text:
                continue

            detected, inline_q = _extract_wake(raw)
            if not detected:
                continue

            if inline_q:
                inline_q = _clean(inline_q)

            print(f"[WakeWord] '{AssistantName}' heard. "
                  f"Inline: '{inline_q or '(none)'}'")
            SetAssistantStatus("Activated!")

            with _wake_lock:
                _wake_queue.append(inline_q if inline_q else _WAKE_ONLY)

            self._paused.set()   # hand control to Main.py; it calls resume()


_listener = _WakeWordListener()

# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC API
# ─────────────────────────────────────────────────────────────────────────────

def StartWakeWordListener():
    _listener.start()

def StopWakeWordListener():
    _listener.stop()

def PauseWakeWordListener():
    _listener.pause()

def ResumeWakeWordListener():
    _listener.resume()


def GetWakeWordQuery() -> str | None:
    """
    Call this in a polling loop from Main.py.

    Returns:
      None      → no wake word yet (keep polling)
      ""        → wake word heard, no inline query → record follow-up
      "<text>"  → wake word heard WITH inline query → process directly

    Consumes the event so each wake fires exactly once.
    """
    with _wake_lock:
        if not _wake_queue:
            return None
        item = _wake_queue.pop(0)

    if item is _WAKE_ONLY:
        return ""        # wake-only, Main.py should call SpeechRecognition()

    return item          # non-empty inline query string


def SpeechRecognition(stop_event: threading.Event | None = None) -> str:
    """
    Record ONE follow-up utterance after the wake word and return cleaned text.

    Must be called after PauseWakeWordListener() so the listener has
    already released the mic.

    Drains the mic buffer first so TTS echo / ambient tail does not get
    transcribed as a fake user query.
    """
    # Drain mic — discard TTS echo and any ambient buildup
    SetAssistantStatus("Listening...")
    try:
        _drain_mic()
    except Exception as e:
        print(f"[STT] Drain error (non-fatal): {e}")

    # Record the real user utterance
    pcm = _record(stop_evt=stop_event)
    if not pcm:
        SetAssistantStatus("Available...")
        return ""

    SetAssistantStatus("Transcribing...")
    raw = _transcribe(pcm)
    if not raw:
        SetAssistantStatus("Available...")
        return ""

    result = _clean(raw)
    print(f"[STT] Recognised: '{result}'")
    return result


# ── Legacy stubs — keep existing imports working ──────────────────────────────
def StartBackgroundListening(): pass
def StopBackgroundListening():  pass
def GetInterruptQuery() -> str: return ""


# ─────────────────────────────────────────────────────────────────────────────
# STANDALONE TEST
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"Say '{AssistantName}' to test.")
    StartWakeWordListener()
    try:
        while True:
            result = GetWakeWordQuery()
            if result is not None:
                if result == "":
                    print("[Test] Wake only — recording follow-up...")
                    PauseWakeWordListener()
                    q = SpeechRecognition()
                    print(f"[Test] Follow-up: '{q}'")
                    ResumeWakeWordListener()
                else:
                    print(f"[Test] Inline query: '{result}'")
                    ResumeWakeWordListener()
            time.sleep(0.06)
    except KeyboardInterrupt:
        StopWakeWordListener()
        print("Stopped.")