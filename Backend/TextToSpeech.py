import pygame
import random
import asyncio
import edge_tts
import os
import re
import threading
import queue
from dotenv import dotenv_values

env_vars       = dotenv_values(".env")
_default_voice = env_vars.get("AssistantVoice", "en-US-AriaNeural")

# Path where the Settings panel writes live voice changes
_VOICE_DATA_PATH = os.path.join(os.getcwd(), "Frontend", "Files", "Voice.data")


def _get_current_voice() -> str:
    """
    Returns the active voice name.
    Priority: Frontend/Files/Voice.data → .env AssistantVoice → hardcoded fallback
    """
    try:
        if os.path.exists(_VOICE_DATA_PATH):
            with open(_VOICE_DATA_PATH, "r", encoding="utf-8") as f:
                voice = f.read().strip()
            if voice:
                return voice
    except Exception as e:
        print(f"[TTS] Could not read Voice.data: {e}")
    return _default_voice


def _split_sentences(text: str) -> list:
    """
    Split text into speakable sentence chunks for the pipeline.
    Short fragments (< 25 chars) are merged into the next sentence so we
    don't fire dozens of tiny network requests.
    """
    # Split on sentence boundaries
    raw = re.split(r'(?<=[.!?])\s+', text.strip())
    sentences = []
    buffer = ""
    for part in raw:
        buffer = (buffer + " " + part).strip() if buffer else part
        if len(buffer) >= 25:
            sentences.append(buffer)
            buffer = ""
    if buffer:
        if sentences:
            sentences[-1] += " " + buffer  # merge short tail into last sentence
        else:
            sentences.append(buffer)
    return sentences if sentences else [text]


async def _generate_audio_async(text: str, filepath: str, voice: str) -> bool:
    """Generate a single audio chunk via edge-tts and save to filepath."""
    try:
        if os.path.exists(filepath):
            os.remove(filepath)
        # rate='+20%' gives a crisp, JARVIS-like pace; pitch='+5Hz' keeps it natural
        communicate = edge_tts.Communicate(text, voice, pitch='+5Hz', rate='+20%')
        await communicate.save(filepath)
        return True
    except Exception as e:
        print(f"[TTS] Generation error for chunk: {e}")
        return False


def TTS(Text: str, func=lambda r=None: True) -> bool:
    """
    Pipelined TTS engine.

    A background thread generates audio for sentence N+1 while the main
    thread plays sentence N, so the first word is heard almost immediately
    after the response text arrives — no waiting for the full file.

    func() is polled during playback; returning False stops playback (interrupt).
    """
    voice     = _get_current_voice()
    sentences = _split_sentences(str(Text))

    audio_q    = queue.Queue()   # filled by generator, drained by player
    stop_event = threading.Event()

    os.makedirs("Data", exist_ok=True)

    # ── Background generator thread ───────────────────────────────────────────
    def _generator():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            for i, sentence in enumerate(sentences):
                if stop_event.is_set():
                    break
                if not sentence.strip():
                    continue
                filepath = os.path.join("Data", f"_speech_chunk_{i}.mp3")
                ok = loop.run_until_complete(
                    _generate_audio_async(sentence, filepath, voice)
                )
                if ok:
                    audio_q.put(filepath)
        finally:
            audio_q.put(None)   # sentinel: generation complete
            loop.close()

    gen_thread = threading.Thread(target=_generator, daemon=True, name="TTS-Generator")
    gen_thread.start()

    # ── Main player loop ──────────────────────────────────────────────────────
    pygame.mixer.init()
    try:
        while True:
            try:
                filepath = audio_q.get(timeout=12)   # wait up to 12 s per sentence
            except queue.Empty:
                print("[TTS] Generator timed out — aborting playback.")
                break

            if filepath is None:            # sentinel: all sentences processed
                break

            if not func():                  # check for interrupt before playing
                stop_event.set()
                break

            try:
                pygame.mixer.music.load(filepath)
                pygame.mixer.music.play()
                clock = pygame.time.Clock()
                while pygame.mixer.music.get_busy():
                    if not func():          # mid-sentence interrupt
                        stop_event.set()
                        pygame.mixer.music.stop()
                        break
                    clock.tick(15)
            except Exception as e:
                print(f"[TTS] Playback error: {e}")

    finally:
        stop_event.set()
        try:
            func(False)                     # signal callers that TTS ended
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        except Exception:
            pass

    gen_thread.join(timeout=4)
    return True


def TextToSpeech(Text: str, func=lambda r=None: True):
    """
    Entry point called by Main.py.
    Long responses: speak only the first two sentences + a redirect message
    so the user isn't kept waiting while a paragraph plays.
    """
    Data = str(Text).split(".")

    responses = [
        "The rest of the result has been printed to the chat screen, kindly check it out sir.",
        "The rest of the text is now on the chat screen, sir, please check it.",
        "You can see the rest of the text on the chat screen, sir.",
        "The remaining part of the text is now on the chat screen, sir.",
        "Sir, you'll find more text on the chat screen for you to see.",
        "The rest of the answer is now on the chat screen, sir.",
        "Sir, please look at the chat screen, the rest of the answer is there.",
        "You'll find the complete answer on the chat screen, sir.",
        "The next part of the text is on the chat screen, sir.",
        "Sir, please check the chat screen for more information.",
        "There's more text on the chat screen for you, sir.",
        "Sir, take a look at the chat screen for additional text.",
        "You'll find more to read on the chat screen, sir.",
        "Sir, check the chat screen for the rest of the text.",
        "The chat screen has the rest of the text, sir.",
        "There's more to see on the chat screen, sir, please look.",
        "Sir, the chat screen holds the continuation of the text.",
        "You'll find the complete answer on the chat screen, kindly check it out sir.",
        "Please review the chat screen for the rest of the text, sir.",
        "Sir, look at the chat screen for the complete answer.",
    ]

    if len(Data) > 4 and len(Text) >= 250:
        TTS(" ".join(Text.split(".")[0:2]) + ". " + random.choice(responses), func)
    else:
        TTS(Text, func)


if __name__ == "__main__":
    while True:
        TextToSpeech(input("Enter the text: "))