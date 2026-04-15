from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QTextEdit, QStackedWidget, QWidget,
    QVBoxLayout, QHBoxLayout, QPushButton, QFrame, QLabel,
    QSizePolicy, QGraphicsDropShadowEffect, QComboBox, QLineEdit,
    QScrollArea
)
from PyQt5.QtGui import (
    QIcon, QPainter, QMovie, QColor, QTextCharFormat,
    QFont, QPixmap, QLinearGradient, QPainterPath,
    QRadialGradient, QPen, QBrush
)
from PyQt5.QtCore import Qt, QSize, QTimer, QRect, QPropertyAnimation, QEasingCurve, pyqtProperty
from dotenv import dotenv_values
import sys
import os
import math

# ============================================================================
# CONFIGURATION & ENVIRONMENT VARIABLES
# ============================================================================

env_vars = dotenv_values(".env")
Assistantname = env_vars.get("Assistantname", "Assistant")
old_chat_message = ""

current_dir = os.getcwd()
TempDirPath = rf"{current_dir}\Frontend\Files"
GraphicsDirPath = rf"{current_dir}\Frontend\Graphics"

# ============================================================================
# SHARED STYLE CONSTANTS
# ============================================================================

COMBO_STYLE = """
    QComboBox {
        background: rgba(10, 20, 40, 200);
        border: 1px solid rgba(0, 200, 255, 120);
        border-radius: 8px;
        color: #00d4ff;
        font-size: 13px;
        padding: 8px 14px;
        min-height: 32px;
    }
    QComboBox:hover {
        border: 1px solid rgba(0, 200, 255, 220);
        background: rgba(0, 200, 255, 20);
    }
    QComboBox::drop-down {
        border: none;
        width: 30px;
    }
    QComboBox QAbstractItemView {
        background: rgba(10, 20, 40, 245);
        border: 1px solid rgba(0, 200, 255, 150);
        color: #00d4ff;
        selection-background-color: rgba(0, 200, 255, 60);
        outline: none;
        padding: 4px;
    }
"""

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def AnswerModifier(Answer):
    lines = Answer.split('\n')
    non_empty_lines = [line.strip() for line in lines if line.strip()]
    return '\n'.join(non_empty_lines)

def QueryModifier(Query):
    new_query = Query.lower().strip()
    query_words = new_query.split()
    question_words = ['how', 'what', 'who', 'where', 'when', 'why', 'which', 'whom', 'can you', "what's", "where's", "how's"]

    if any(word + " " in new_query for word in question_words):
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "?"
        else:
            new_query += "?"
    else:
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + '.'
        else:
            new_query += '.'
    return new_query.capitalize()

def SetMicrophoneStatus(Command):
    with open(TempDirectoryPath('Mic.data'), 'w', encoding='utf-8') as file:
        file.write(Command)

def GetMicrophoneStatus():
    try:
        with open(TempDirectoryPath('Mic.data'), 'r', encoding='utf-8') as file:
            return file.read().strip()
    except:
        return "False"

def SetAsssistantStatus(Status):
    with open(rf'{TempDirPath}\Status.data', 'w', encoding='utf-8') as file:
        file.write(Status)

def GetAssistantStatus():
    try:
        with open(rf'{TempDirPath}\Status.data', 'r', encoding='utf-8') as file:
            return file.read()
    except:
        return "Available..."

def MicButtonInitiated():
    SetMicrophoneStatus("False")

def MicButtonClosed():
    SetMicrophoneStatus("True")

def GraphicsDirectoryPath(Filename):
    return rf'{GraphicsDirPath}\{Filename}'

def TempDirectoryPath(Filename):
    return rf'{TempDirPath}\{Filename}'

def ShowTextToScreen(Text):
    """Append a new line to the chat display file so history accumulates."""
    if not Text:
        return
    try:
        existing = ""
        path = rf'{TempDirPath}\Responses.data'
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as file:
                existing = file.read()
        separator = "\n" if existing and not existing.endswith("\n") else ""
        with open(path, 'w', encoding='utf-8') as file:
            file.write(existing + separator + Text)
    except Exception as e:
        print(f"ShowTextToScreen error: {e}")

# ============================================================================
# CUSTOM WIDGETS
# ============================================================================

# ============================================================================
# GLASS ICON BUTTON  –  ReactBits "Glass Icons" style
# Frosted glass pill with colored inner glow, shine highlight, and hover lift
# ============================================================================

class GlassIconButton(QPushButton):
    """
    A button styled after the ReactBits Glass Icons component:
      - Translucent frosted-glass background (backdrop blur simulated via layered gradients)
      - Colored tint matching the icon's accent color
      - Inner top-edge shine (white gradient highlight)
      - Soft outer glow on hover
      - Smooth scale-up / lift animation on hover via QPropertyAnimation
    """

    def __init__(self, emoji: str, label: str, color: tuple, parent=None):
        super().__init__(parent)
        self._emoji  = emoji
        self._label  = label
        self._color  = color          # (R, G, B)
        self._hovered = False

        r, g, b = color
        self.setFixedHeight(36)
        self.setMinimumWidth(100)
        self.setCursor(Qt.PointingHandCursor)
        self.setText(label)           # label only — no emoji
        self.setFont(QFont("Segoe UI", 10, QFont.Black))

        # Base stylesheet — rectangular glass with rounded corners
        self._style_normal = f"""
            QPushButton {{
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0   rgba({r},{g},{b}, 55),
                    stop:0.4 rgba({r},{g},{b}, 30),
                    stop:1   rgba({r},{g},{b}, 18)
                );
                border: 1px solid rgba({r},{g},{b}, 110);
                border-top: 1px solid rgba(255,255,255, 55);
                border-radius: 8px;
                color: rgba({max(r-40,0)},{max(g-40,0)},{max(b-40,0)}, 255);
                padding: 0px 16px;
                letter-spacing: 2px;
                font-weight: 900;
            }}
        """
        self._style_hover = f"""
            QPushButton {{
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0   rgba({r},{g},{b}, 95),
                    stop:0.4 rgba({r},{g},{b}, 60),
                    stop:1   rgba({r},{g},{b}, 35)
                );
                border: 1px solid rgba({r},{g},{b}, 200);
                border-top: 1px solid rgba(255,255,255, 90);
                border-radius: 8px;
                color: white;
                padding: 0px 16px;
                letter-spacing: 2px;
                font-weight: 900;
            }}
        """
        self.setStyleSheet(self._style_normal)

        # Outer glow effect — stronger on hover
        self._glow = QGraphicsDropShadowEffect()
        self._glow.setBlurRadius(18)
        self._glow.setColor(QColor(r, g, b, 80))
        self._glow.setOffset(0, 2)
        self.setGraphicsEffect(self._glow)

    def enterEvent(self, event):
        self._hovered = True
        self.setStyleSheet(self._style_hover)
        r, g, b = self._color
        self._glow.setBlurRadius(32)
        self._glow.setColor(QColor(r, g, b, 180))
        self._glow.setOffset(0, 4)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.setStyleSheet(self._style_normal)
        r, g, b = self._color
        self._glow.setBlurRadius(18)
        self._glow.setColor(QColor(r, g, b, 80))
        self._glow.setOffset(0, 2)
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        # Draw the inner top-edge shine highlight (white gradient strip)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        r_rect = self.rect().adjusted(1, 1, -1, -1)
        shine = QLinearGradient(0, 0, 0, r_rect.height() * 0.45)
        shine.setColorAt(0.0, QColor(255, 255, 255, 60))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        path = QPainterPath()
        path.addRoundedRect(r_rect.x(), r_rect.y(),
                            r_rect.width(), r_rect.height() * 0.45, 8, 8)
        painter.fillPath(path, QBrush(shine))
        painter.end()


# ============================================================================
# GLASS WINDOW CONTROL BUTTON  –  for ─  □  ✕
# ============================================================================

class GlassWinButton(QPushButton):
    def __init__(self, symbol: str, hover_color=(0, 200, 255), parent=None):
        super().__init__(symbol, parent)
        r, g, b = hover_color
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self._style_normal = f"""
            QPushButton {{
                background: rgba(255,255,255, 18);
                border: 1px solid rgba(255,255,255, 40);
                border-top: 1px solid rgba(255,255,255, 70);
                border-radius: 17px;
                color: rgba(255,255,255,180);
                font-size: 13px;
                font-weight: bold;
            }}
        """
        self._style_hover = f"""
            QPushButton {{
                background: rgba({r},{g},{b}, 90);
                border: 1px solid rgba({r},{g},{b}, 200);
                border-top: 1px solid rgba(255,255,255, 80);
                border-radius: 17px;
                color: white;
                font-size: 13px;
                font-weight: bold;
            }}
        """
        self.setStyleSheet(self._style_normal)
        glow = QGraphicsDropShadowEffect()
        glow.setBlurRadius(14)
        glow.setColor(QColor(r, g, b, 0))
        glow.setOffset(0, 0)
        self._glow = glow
        self.setGraphicsEffect(glow)

    def enterEvent(self, e):
        self.setStyleSheet(self._style_hover)
        self._glow.setColor(QColor(*self._get_color(), 160))
        self._glow.setBlurRadius(22)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.setStyleSheet(self._style_normal)
        self._glow.setColor(QColor(*self._get_color(), 0))
        super().leaveEvent(e)

    def _get_color(self):
        # extract from hover style
        return (0, 200, 255)





# ============================================================================
# REACTIVE GLOBE WIDGET
# ============================================================================

class ReactiveGlobeWidget(QWidget):
    _CYAN      = (0,   200, 255)
    _CYAN_HOT  = (180, 255, 255)
    _TEAL_HOT  = (0,   255, 200)
    _IDLE_BASE = (10,  80,  160)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setMinimumSize(200, 150)

        self.state          = "idle"
        self._rot_y         = 0.0
        self._rot_x         = 0.38
        self._time          = 0.0

        self.pulse_direction = 1
        self.current_blur    = 10
        self.glow            = None
        self.scaled_size     = QSize(480, 270)

        N       = 700
        golden  = (1.0 + math.sqrt(5.0)) / 2.0
        self._pts = []
        for i in range(N):
            theta = math.acos(1.0 - 2.0 * (i + 0.5) / N)
            phi   = 2.0 * math.pi * i / golden
            self._pts.append((
                math.sin(theta) * math.cos(phi),
                math.sin(theta) * math.sin(phi),
                math.cos(theta),
                phi,
                theta
            ))

        self._has_audio   = False
        self._raw_audio   = None
        self._np          = None
        self._audio_stream = None
        self._setup_audio()

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(30)

        self.pulse_timer = QTimer(self)
        self.pulse_timer.timeout.connect(self.update_pulse)
        self.pulse_timer.start(30)

    def _setup_audio(self):
        try:
            import sounddevice as sd
            import numpy as np
            self._np = np
            self._raw_audio = np.zeros(1024, dtype=np.float32)

            def _cb(indata, frames, time_info, status):
                data = indata[:, 0] if indata.ndim > 1 else indata.flatten()
                self._raw_audio[:len(data)] = data

            self._audio_stream = sd.InputStream(
                channels=1, samplerate=44100,
                blocksize=1024, callback=_cb
            )
            self._audio_stream.start()
            self._has_audio = True
        except Exception as e:
            print(f"[Globe] sounddevice unavailable ({e}). Globe will use simulation.")
            self._has_audio = False

    def _rotate(self, ox, oy, oz, rx, ry):
        cy, sy = math.cos(ry), math.sin(ry)
        x1     = ox * cy + oz * sy
        z1     = -ox * sy + oz * cy
        cx2, sx = math.cos(rx), math.sin(rx)
        return x1, oy * cx2 - z1 * sx, oy * sx + z1 * cx2

    def _freq_at(self, phi):
        if self._has_audio and self.state == "listening" and self._raw_audio is not None:
            try:
                np = self._np
                win = self._raw_audio * np.hanning(len(self._raw_audio))
                fft = np.abs(np.fft.rfft(win))
                mx  = np.max(fft) + 1e-9
                fft = fft / mx
                idx = int((phi / (2 * math.pi)) * len(fft))
                return float(min(1.0, fft[min(idx, len(fft) - 1)] * 2.8))
            except Exception:
                pass

        t = self._time
        if self.state == "idle":
            return (math.sin(phi * 2 + t * 1.1) * 0.5 + 0.5) * 0.06
        elif self.state == "listening":
            w1   = math.sin(phi * 3  + t * 2.2) * 0.5 + 0.5
            w2   = math.sin(phi * 7  - t * 1.5) * 0.3 + 0.3
            bass = math.sin(t * 1.8) * 0.5 + 0.5
            return min(1.0, (w1 * 0.5 + w2 * 0.3) * bass * 0.9)
        else:
            w1   = math.sin(phi * 4 + t * 3.0) * 0.5 + 0.5
            bass = math.sin(t * 2.5) * 0.5 + 0.5
            return min(1.0, w1 * bass * 1.1)

    def _energy(self):
        if self._has_audio and self.state == "listening" and self._raw_audio is not None:
            try:
                rms = float(self._np.sqrt(self._np.mean(self._raw_audio ** 2)))
                return min(1.0, rms * 12.0)
            except Exception:
                pass
        t = self._time
        if self.state == "idle":
            return 0.03 + 0.04 * (math.sin(t * 1.2) * 0.5 + 0.5)
        elif self.state == "listening":
            return 0.28 + 0.36 * (math.sin(t * 1.7) * 0.5 + 0.5)
        else:
            return 0.42 + 0.34 * (math.sin(t * 2.5) * 0.5 + 0.5)

    def _dot_color(self, depth, freq):
        if self.state == "idle":
            r = int(10  + depth * 40)
            g = int(70  + depth * 150)
            b = int(160 + depth * 95)
        elif self.state == "listening":
            if freq > 0.42:
                t = (freq - 0.42) / 0.58
                r = int(0   + t * 180)
                g = int(200 + t * 55)
                b = 255
            else:
                r = int(10  + depth * 40 + freq * 50)
                g = int(130 + depth * 95 + freq * 40)
                b = 255
        else:
            if freq > 0.42:
                t = (freq - 0.42) / 0.58
                r = int(0   + depth * 80 + t * 80)
                g = 255
                b = int(min(255, 180 + depth * 75))
            else:
                r = int(0   + depth * 50 + freq * 40)
                g = int(190 + depth * 65 + freq * 40)
                b = int(170 + depth * 85)

        return min(r, 255), min(g, 255), min(b, 255)

    def _tick(self):
        self._time  += 0.030
        speeds = {"idle": 0.004, "listening": 0.008, "speaking": 0.011}
        self._rot_y += speeds.get(self.state, 0.004)
        self.update()

    def setScaledSize(self, size: QSize):
        self.scaled_size = size
        self.setFixedSize(size)

    def switch_movie(self, new_state: str):
        if self.state != new_state:
            self.state = new_state

    def update_state(self, mic_on: bool, status_text: str):
        s = status_text.lower()
        if "answering" in s or "speaking" in s:
            self.switch_movie("speaking")
        elif mic_on:
            self.switch_movie("listening")
        else:
            self.switch_movie("idle")

    def update_pulse(self):
        pass

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        W, H   = self.width(), self.height()
        MX, MY = W / 2.0, H / 2.0
        R      = min(W, H) * 0.40
        en     = self._energy()

        grad = QRadialGradient(MX, MY, R * 1.55)
        if self.state == "idle":
            gc = QColor(0, 100, 200, 18)
        elif self.state == "listening":
            gc = QColor(0, 200, 255, int(22 + en * 60))
        else:
            gc = QColor(0, 255, 190, int(22 + en * 75))
        grad.setColorAt(0.0, gc)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(0, 0, W, H, grad)

        core = QRadialGradient(MX, MY, R * 0.55)
        if self.state == "speaking":
            core.setColorAt(0.0, QColor(0, 255, 180, int(8 + en * 30)))
        else:
            core.setColorAt(0.0, QColor(0, 180, 255, int(8 + en * 28)))
        core.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(0, 0, W, H, core)

        projected = []
        for ox, oy, oz, phi, theta in self._pts:
            freq = self._freq_at(phi)
            idle_wave  = math.sin(self._time * 1.3 + theta * 3.5 + phi * 0.7) * 0.013
            audio_push = freq * 0.20 * (0.18 if self.state == "idle" else 1.0)
            sc         = 1.0 + idle_wave + audio_push
            rx3, ry3, rz3 = self._rotate(ox * sc, oy * sc, oz * sc, self._rot_x, self._rot_y)
            fov = 2.9
            zd  = rz3 + fov
            if zd <= 0.05:
                continue
            px    = MX + (rx3 * R * fov) / zd
            py    = MY + (ry3 * R * fov) / zd
            depth = (rz3 + 1.0) / 2.0
            sz    = max(0.4, 0.7 + depth * 2.2) * (1.0 + en * 0.38)
            projected.append((px, py, depth, sz, freq))

        projected.sort(key=lambda p: p[2])

        painter.setPen(Qt.NoPen)
        for px, py, depth, sz, freq in projected:
            al = int(14 + depth * 241)
            r, g, b = self._dot_color(depth, freq)
            painter.setBrush(QColor(r, g, b, al))
            d = sz * 2.0
            painter.drawEllipse(int(px - sz), int(py - sz), int(d), int(d))

        if en > 0.04:
            al_r = int(min(255, en * 210))
            if self.state == "speaking":
                rc = QColor(0, 255, 180, al_r)
            else:
                rc = QColor(0, 200, 255, al_r)

            painter.setBrush(Qt.NoBrush)

            pen1 = QPen(rc)
            pen1.setWidthF(1.5)
            painter.setPen(pen1)
            r1 = R * (1.02 + en * 0.14)
            painter.drawEllipse(int(MX - r1), int(MY - r1), int(r1 * 2), int(r1 * 2))

            rc2 = QColor(rc)
            rc2.setAlpha(max(0, al_r // 3))
            pen2 = QPen(rc2)
            pen2.setWidthF(0.8)
            painter.setPen(pen2)
            r2 = R * (1.17 + en * 0.20)
            painter.drawEllipse(int(MX - r2), int(MY - r2), int(r2 * 2), int(r2 * 2))

            if en > 0.30:
                rc3 = QColor(rc)
                rc3.setAlpha(max(0, al_r // 6))
                pen3 = QPen(rc3)
                pen3.setWidthF(0.5)
                painter.setPen(pen3)
                r3 = R * (1.35 + en * 0.28)
                painter.drawEllipse(int(MX - r3), int(MY - r3), int(r3 * 2), int(r3 * 2))


# ============================================================================
# GLOW BUTTON  –  Cyan neon glow style for primary actions
# ============================================================================

class GlowButton(QPushButton):
    """
    A full-width action button with a cyan neon glow effect,
    matching the dark glass aesthetic used throughout the UI.
    """

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(200)
        self.setFont(QFont("Segoe UI", 12, QFont.Bold))

        self._style_normal = """
            QPushButton {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(0, 200, 255, 60),
                    stop:1 rgba(0, 120, 200, 40)
                );
                border: 1px solid rgba(0, 200, 255, 180);
                border-top: 1px solid rgba(255, 255, 255, 60);
                border-radius: 10px;
                color: #00eeff;
                padding: 0px 28px;
                letter-spacing: 2px;
            }
        """
        self._style_hover = """
            QPushButton {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(0, 220, 255, 110),
                    stop:1 rgba(0, 150, 220, 80)
                );
                border: 1px solid rgba(0, 220, 255, 255);
                border-top: 1px solid rgba(255, 255, 255, 100);
                border-radius: 10px;
                color: white;
                padding: 0px 28px;
                letter-spacing: 2px;
            }
        """
        self.setStyleSheet(self._style_normal)

        self._glow = QGraphicsDropShadowEffect()
        self._glow.setBlurRadius(20)
        self._glow.setColor(QColor(0, 200, 255, 80))
        self._glow.setOffset(0, 0)
        self.setGraphicsEffect(self._glow)

    def enterEvent(self, event):
        self.setStyleSheet(self._style_hover)
        self._glow.setBlurRadius(36)
        self._glow.setColor(QColor(0, 220, 255, 200))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self._style_normal)
        self._glow.setBlurRadius(20)
        self._glow.setColor(QColor(0, 200, 255, 80))
        super().leaveEvent(event)


# ============================================================================
# SETTINGS SCREEN  ←  NEW
# ============================================================================

class SettingsScreen(QWidget):
    VOICES = [
        ("Aria — US Female (Default)", "en-US-AriaNeural"),
        ("Jenny — US Female",          "en-US-JennyNeural"),
        ("Michelle — US Female",       "en-US-MichelleNeural"),
        ("Ana — US Female",            "en-US-AnaNeural"),
        ("Guy — US Male",              "en-US-GuyNeural"),
        ("Eric — US Male",             "en-US-EricNeural"),
        ("Roger — US Male",            "en-US-RogerNeural"),
        ("Sonia — UK Female",          "en-GB-SoniaNeural"),
        ("Ryan — UK Male",             "en-GB-RyanNeural"),
        ("Neerja — India Female",      "en-IN-NeerjaNeural"),
        ("Prabhat — India Male",       "en-IN-PrabhatNeural"),
    ]

    LANGUAGES = [
        ("English — United States",        "en-US"),
        ("English — United Kingdom",       "en-GB"),
        ("English — India",                "en-IN"),
        ("Hindi — India",                  "hi-IN"),
        ("Spanish — Spain",                "es-ES"),
        ("French — France",                "fr-FR"),
        ("German — Germany",               "de-DE"),
        ("Japanese — Japan",               "ja-JP"),
        ("Chinese — China (Simplified)",   "zh-CN"),
        ("Arabic — Saudi Arabia",          "ar-SA"),
        ("Portuguese — Brazil",            "pt-BR"),
        ("Korean — Korea",                 "ko-KR"),
        ("Italian — Italy",                "it-IT"),
        ("Russian — Russia",               "ru-RU"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("SettingsScreen")
        self.setStyleSheet("#SettingsScreen { background: transparent; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(60, 30, 60, 30)
        outer.setSpacing(16)

        # ── Title ──────────────────────────────────────────────────────────
        title = QLabel("⚙   SETTINGS")
        title.setStyleSheet("""
            color: #00eeff;
            font-size: 24px;
            font-weight: 900;
            letter-spacing: 4px;
        """)
        title.setAlignment(Qt.AlignCenter)
        outer.addWidget(title)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: rgba(0,200,255,60);")
        outer.addWidget(sep)

        # ── Scroll area so it works on small screens ───────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                border: none; background: rgba(10,20,35,100);
                width: 8px; border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: rgba(0,200,255,150); border-radius: 4px; min-height: 20px;
            }
        """)

        inner_widget = QWidget()
        inner_widget.setStyleSheet("background: transparent;")
        inner_layout = QVBoxLayout(inner_widget)
        inner_layout.setSpacing(24)
        inner_layout.setContentsMargins(0, 0, 0, 0)

        # ── Voice Card ────────────────────────────────────────────────────
        voice_card = self._make_card()
        vc_layout = QVBoxLayout(voice_card)
        vc_layout.setSpacing(10)

        vc_title = QLabel("🔊   Assistant Voice")
        vc_title.setStyleSheet("color: #00ffff; font-size: 16px; font-weight: bold;")
        vc_layout.addWidget(vc_title)

        vc_desc = QLabel("Choose the voice used when the assistant speaks.")
        vc_desc.setStyleSheet("color: rgba(0,200,255,160); font-size: 12px;")
        vc_layout.addWidget(vc_desc)

        self.voice_combo = QComboBox()
        for label, _ in self.VOICES:
            self.voice_combo.addItem(label)
        current_voice = env_vars.get("AssistantVoice", "en-US-AriaNeural")
        for i, (_, val) in enumerate(self.VOICES):
            if val == current_voice:
                self.voice_combo.setCurrentIndex(i)
                break
        self.voice_combo.setStyleSheet(COMBO_STYLE)
        vc_layout.addWidget(self.voice_combo)

        inner_layout.addWidget(voice_card)

        # ── Language Card ─────────────────────────────────────────────────
        lang_card = self._make_card()
        lc_layout = QVBoxLayout(lang_card)
        lc_layout.setSpacing(10)

        lc_title = QLabel("🌐   Speech Recognition Language")
        lc_title.setStyleSheet("color: #00ffff; font-size: 16px; font-weight: bold;")
        lc_layout.addWidget(lc_title)

        lc_desc = QLabel(
            "Sets the language for microphone voice input.\n"
            "⚠  Restart the app for this change to take effect."
        )
        lc_desc.setStyleSheet("color: rgba(0,200,255,160); font-size: 12px;")
        lc_layout.addWidget(lc_desc)

        self.lang_combo = QComboBox()
        for label, _ in self.LANGUAGES:
            self.lang_combo.addItem(label)
        current_lang = env_vars.get("InputLanguage", "en-US")
        for i, (_, val) in enumerate(self.LANGUAGES):
            if val == current_lang:
                self.lang_combo.setCurrentIndex(i)
                break
        self.lang_combo.setStyleSheet(COMBO_STYLE)
        lc_layout.addWidget(self.lang_combo)

        inner_layout.addWidget(lang_card)

        # ── Assistant Name Card ───────────────────────────────────────────
        name_card = self._make_card()
        nc_layout = QVBoxLayout(name_card)
        nc_layout.setSpacing(10)

        nc_title = QLabel("🤖   Assistant Name")
        nc_title.setStyleSheet("color: #00ffff; font-size: 16px; font-weight: bold;")
        nc_layout.addWidget(nc_title)

        nc_desc = QLabel(
            "Change what your assistant is called.\n"
            "⚠  Restart the app for the name to update everywhere."
        )
        nc_desc.setStyleSheet("color: rgba(0,200,255,160); font-size: 12px;")
        nc_layout.addWidget(nc_desc)

        self.name_input = QLineEdit()
        self.name_input.setText(env_vars.get("Assistantname", "Assistant"))
        self.name_input.setPlaceholderText("Enter assistant name...")
        self.name_input.setStyleSheet("""
            QLineEdit {
                background: rgba(10, 20, 40, 200);
                border: 1px solid rgba(0, 200, 255, 120);
                border-radius: 8px;
                color: #00d4ff;
                font-size: 13px;
                font-weight: bold;
                padding: 8px 14px;
                min-height: 32px;
            }
            QLineEdit:focus {
                border: 1px solid rgba(0, 200, 255, 255);
                background: rgba(0, 200, 255, 15);
            }
        """)
        nc_layout.addWidget(self.name_input)

        inner_layout.addWidget(name_card)
        save_btn = GlowButton("💾   SAVE SETTINGS")
        save_btn.setFixedHeight(48)
        save_btn.clicked.connect(self.saveSettings)
        inner_layout.addWidget(save_btn, alignment=Qt.AlignCenter)

        # ── Status label ──────────────────────────────────────────────────
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "color: #00ff88; font-size: 13px; font-weight: bold; padding: 6px;"
        )
        inner_layout.addWidget(self.status_label)
        inner_layout.addStretch()

        scroll.setWidget(inner_widget)
        outer.addWidget(scroll)

    # ── Helper: styled card frame ─────────────────────────────────────────
    def _make_card(self):
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: rgba(10, 20, 35, 210);
                border: 1px solid rgba(0, 200, 255, 80);
                border-radius: 14px;
                padding: 6px;
            }
        """)
        return card

    # ── Save logic ────────────────────────────────────────────────────────
    def saveSettings(self):
        voice_val = self.VOICES[self.voice_combo.currentIndex()][1]
        lang_val  = self.LANGUAGES[self.lang_combo.currentIndex()][1]
        name_val  = self.name_input.text().strip() or "Assistant"

        errors = []

        # 1. Write voice to live settings file → TextToSpeech.py picks it up immediately
        try:
            os.makedirs(TempDirPath, exist_ok=True)
            with open(os.path.join(TempDirPath, "Voice.data"), "w", encoding="utf-8") as f:
                f.write(voice_val)
        except Exception as e:
            errors.append(f"Voice file: {e}")

        # 2. Persist all values to .env so they survive restarts
        try:
            self._update_env("AssistantVoice",  voice_val)
            self._update_env("InputLanguage",   lang_val)
            self._update_env("Assistantname",   name_val)
        except Exception as e:
            errors.append(f".env update: {e}")

        if errors:
            self.status_label.setStyleSheet(
                "color: #ffaa00; font-size: 13px; font-weight: bold; padding: 6px;"
            )
            self.status_label.setText("⚠  Partial save — " + " | ".join(errors))
        else:
            self.status_label.setStyleSheet(
                "color: #00ff88; font-size: 13px; font-weight: bold; padding: 6px;"
            )
            self.status_label.setText(
                f"✅  Settings saved!  Voice changed instantly.  "
                f"Assistant name set to '{name_val}'.  "
                f"Restart the app for name & language to take effect."
            )

    def _update_env(self, key, value):
        """Update a single key=value pair inside the .env file."""
        env_path = ".env"
        lines = []
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

        found = False
        new_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith(f"{key}=") or stripped.startswith(f"{key} ="):
                new_lines.append(f'{key}="{value}"\n')
                found = True
            else:
                new_lines.append(line)

        if not found:
            new_lines.append(f'{key}="{value}"\n')

        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)


# ============================================================================
# CHAT SECTION  (added text-input row at the bottom)
# ============================================================================

class ChatSection(QWidget):
    def __init__(self):
        super(ChatSection, self).__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        # ── Header row (title + clear button) ────────────────────────────
        header_layout = QHBoxLayout()

        chat_title = QLabel("💬  CHAT")
        chat_title.setStyleSheet(
            "color: #00eeff; font-size: 16px; font-weight: 900; letter-spacing: 3px;"
        )
        header_layout.addWidget(chat_title)
        header_layout.addStretch()

        self.clear_button = QPushButton("🗑️ CLEAR")
        self.clear_button.setFixedSize(80, 25)
        self.clear_button.setStyleSheet("""
            QPushButton {
                background: rgba(255, 50, 50, 50);
                border: 1px solid rgba(255, 50, 50, 150);
                border-radius: 5px;
                color: white;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(255, 50, 50, 100);
            }
        """)
        self.clear_button.clicked.connect(self.clearChat)
        header_layout.addWidget(self.clear_button)
        layout.addLayout(header_layout)

        # ── Chat text area ────────────────────────────────────────────────
        self.chat_text_edit = QTextEdit()
        self.chat_text_edit.setReadOnly(True)
        self.chat_text_edit.setTextInteractionFlags(Qt.NoTextInteraction)
        self.chat_text_edit.setFrameStyle(QFrame.NoFrame)
        self.chat_text_edit.setStyleSheet("""
            QTextEdit {
                background: rgba(5, 12, 25, 230);
                border: 1px solid rgba(0, 200, 255, 120);
                border-radius: 15px;
                color: #e0f8ff;
                padding: 15px;
            }
            QScrollBar:vertical {
                border: none;
                background: rgba(10, 20, 35, 100);
                width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: rgba(0, 200, 255, 150);
                border-radius: 4px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(0, 200, 255, 200);
            }
        """)
        font = QFont("Consolas", 13)
        font.setBold(True)
        self.chat_text_edit.setFont(font)
        layout.addWidget(self.chat_text_edit)

        # ── Globe + status ────────────────────────────────────────────────
        self.globe_widget = ReactiveGlobeWidget()
        self.globe_widget.setScaledSize(QSize(360, 200))
        globe_container = QWidget()
        globe_layout = QHBoxLayout(globe_container)
        globe_layout.addStretch()
        globe_layout.addWidget(self.globe_widget)
        globe_layout.addStretch()
        globe_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(globe_container)

        self.label = QLabel("")
        self.label.setStyleSheet("""
            QLabel {
                color: #00eeff;
                font-size: 17px;
                font-weight: 900;
                border: none;
                margin-top: -25px;
            }
        """)
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label)

        # ── Text input row  ←  NEW ────────────────────────────────────────
        input_frame = QFrame()
        input_frame.setStyleSheet("""
            QFrame {
                background: rgba(10, 20, 35, 180);
                border: 1px solid rgba(0, 200, 255, 80);
                border-radius: 12px;
            }
        """)
        input_row = QHBoxLayout(input_frame)
        input_row.setContentsMargins(10, 6, 10, 6)
        input_row.setSpacing(8)

        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Type a message and press Enter  (or click ➤)...")
        self.text_input.setStyleSheet("""
            QLineEdit {
                background: transparent;
                border: none;
                color: #00d4ff;
                font-size: 14px;
                padding: 6px 4px;
            }
            QLineEdit::placeholder {
                color: rgba(0, 200, 255, 80);
            }
        """)
        self.text_input.returnPressed.connect(self.sendTextMessage)
        input_row.addWidget(self.text_input)

        send_btn = QPushButton("➤  SEND")
        send_btn.setFixedSize(90, 36)
        send_btn.setStyleSheet("""
            QPushButton {
                background: rgba(0, 200, 255, 30);
                border: 1px solid rgba(0, 200, 255, 150);
                border-radius: 8px;
                color: #00d4ff;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(0, 200, 255, 70);
                border: 1px solid rgba(0, 200, 255, 255);
            }
            QPushButton:pressed {
                background: rgba(0, 150, 200, 100);
            }
        """)
        send_btn.clicked.connect(self.sendTextMessage)
        input_row.addWidget(send_btn)

        layout.addWidget(input_frame)

        # ── Polling timer ─────────────────────────────────────────────────
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.loadMessages)
        self.timer.timeout.connect(self.SpeechRecogText)
        self.timer.start(100)

    # ── Send typed message ────────────────────────────────────────────────
    def sendTextMessage(self):
        text = self.text_input.text().strip()
        if not text:
            return
        self.text_input.clear()
        try:
            os.makedirs(TempDirPath, exist_ok=True)
            with open(os.path.join(TempDirPath, "TextQuery.data"), "w", encoding="utf-8") as f:
                f.write(text)
        except Exception as e:
            print(f"Error writing text query: {e}")

    def clearChat(self):
        global old_chat_message
        self.chat_text_edit.clear()
        old_chat_message = ""
        try:
            with open(rf'{current_dir}\Data\ChatLog.json', 'w', encoding='utf-8') as f:
                f.write('[]')
            with open(TempDirectoryPath('Responses.data'), 'w', encoding='utf-8') as f:
                f.write('')
            with open(TempDirectoryPath('Database.data'), 'w', encoding='utf-8') as f:
                f.write('')
            self.addMessage("System: Chat history and AI memory cleared.", "#00ff88")
            # Reset so next response shows fresh
            old_chat_message = "System: Chat history and AI memory cleared."
        except Exception as e:
            print(f"Error clearing chat: {e}")

    def loadMessages(self):
        global old_chat_message
        try:
            with open(rf'{TempDirPath}\Responses.data', 'r', encoding='utf-8') as file:
                messages = file.read().strip()
            if messages and messages != old_chat_message:
                # Find only the new content to append (avoid re-printing old lines)
                if old_chat_message and messages.startswith(old_chat_message):
                    new_part = messages[len(old_chat_message):].strip()
                    if new_part:
                        self.addMessage(new_part, '#e0f8ff')
                else:
                    # Content was replaced entirely (e.g. after clear) — show it fresh
                    self.chat_text_edit.clear()
                    self.addMessage(messages, '#e0f8ff')
                old_chat_message = messages
        except FileNotFoundError:
            pass

    def SpeechRecogText(self):
        status_text = "Available..."
        mic_on = False
        try:
            status_text = GetAssistantStatus()
            self.label.setText(status_text)
            mic_status = GetMicrophoneStatus()
            mic_on = True if mic_status.lower() == "true" else False
            self.globe_widget.update_state(mic_on, status_text)
        except Exception:
            pass

    def addMessage(self, message, color):
        cursor = self.chat_text_edit.textCursor()
        cursor.movePosition(cursor.End)
        lines = message.strip().split("\n")
        for line in lines:
            if not line.strip():
                continue
            fmt = QTextCharFormat()
            # Color-code by speaker: user lines bright white, assistant lines cyan
            if line.startswith(f"{Assistantname}:") or ": " in line and not line.split(":")[0].strip() == "":
                speaker = line.split(":")[0].strip()
                # Assistant lines
                if speaker.lower() not in ["you", "user"] and speaker:
                    fmt.setForeground(QColor("#00eeff"))
                    fmt.setFontWeight(QFont.Bold)
                else:
                    fmt.setForeground(QColor("#ffffff"))
                    fmt.setFontWeight(QFont.Bold)
            else:
                fmt.setForeground(QColor(color))
                fmt.setFontWeight(QFont.Bold)
            cursor.setCharFormat(fmt)
            cursor.insertText(line + "\n")
        self.chat_text_edit.setTextCursor(cursor)
        self.chat_text_edit.ensureCursorVisible()


# ============================================================================
# MESSAGE SCREEN
# ============================================================================

class MessageScreen(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("MessageScreen")

        layout = QVBoxLayout()
        self.chat_section = ChatSection()
        layout.addWidget(self.chat_section)
        self.setLayout(layout)

        self.setStyleSheet("#MessageScreen { background: transparent; }")


# ============================================================================
# TOP BAR  (added ⚙ SETTINGS button)
# ============================================================================

class CustomTopBar(QWidget):
    def __init__(self, parent, stacked_widget):
        super().__init__(parent)
        self.stacked_widget = stacked_widget
        self.setObjectName("CustomTopBar")
        self.start_pos = None
        self.initUI()

    def initUI(self):
        self.setFixedHeight(60)
        self.setStyleSheet("""
            #CustomTopBar {
                background: rgba(10, 20, 35, 240);
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(10)

        title_label = QLabel(f"  {Assistantname.upper()}")
        title_label.setStyleSheet("""
            color: #00eeff;
            font-size: 20px;
            font-weight: 900;
            letter-spacing: 2px;
            text-shadow: 0 0 8px #00eeff;
        """)
        layout.addWidget(title_label)
        layout.addStretch()

        home_button     = GlassIconButton("🏠", "HOME",     (0,   200, 255))
        message_button  = GlassIconButton("💬", "CHAT",     (0,   230, 180))
        settings_button = GlassIconButton("⚙",  "SETTINGS", (160, 100, 255))

        home_button.clicked.connect(self.showInitialScreen)
        message_button.clicked.connect(self.showMessageScreen)
        settings_button.clicked.connect(self.showSettingsScreen)

        minimize_button      = GlassWinButton("─", hover_color=(0, 200, 255))
        self.maximize_button = GlassWinButton("□", hover_color=(0, 200, 255))
        close_button         = GlassWinButton("✕", hover_color=(255, 60, 60))

        minimize_button.clicked.connect(self.window().showMinimized)
        self.maximize_button.clicked.connect(self.maximizeWindow)
        close_button.clicked.connect(self.window().close)

        layout.addWidget(home_button)
        layout.addWidget(message_button)
        layout.addWidget(settings_button)
        layout.addWidget(minimize_button)
        layout.addWidget(self.maximize_button)
        layout.addWidget(close_button)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start_pos = event.globalPos()

    def mouseMoveEvent(self, event):
        if self.start_pos is not None:
            if not self.window().isMaximized():
                delta = event.globalPos() - self.start_pos
                self.window().move(self.window().pos() + delta)
                self.start_pos = event.globalPos()

    def mouseReleaseEvent(self, event):
        self.start_pos = None

    def maximizeWindow(self):
        if self.window().isMaximized():
            self.window().showNormal()
        else:
            self.window().showMaximized()

    def showMessageScreen(self):
        self.stacked_widget.setCurrentIndex(1)

    def showInitialScreen(self):
        self.stacked_widget.setCurrentIndex(0)

    def showSettingsScreen(self):
        self.stacked_widget.setCurrentIndex(2)


# ============================================================================
# INITIAL SCREEN  (unchanged)
# ============================================================================

class InitialScreen(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        desktop = QApplication.desktop()
        screen_width = desktop.screenGeometry().width()

        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("InitialScreen")

        content_layout = QVBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)

        self.globe_widget = ReactiveGlobeWidget()
        globe_w = int(screen_width * 0.42)
        globe_h = int(globe_w / 16 * 9)
        self.globe_widget.setScaledSize(QSize(globe_w, globe_h))

        # ── Status indicator (not clickable — wake word activated only) ───────
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(150, 150)
        self.icon_label.setAlignment(Qt.AlignCenter)
        self._set_idle_style()

        self._status_glow = QGraphicsDropShadowEffect()
        self._status_glow.setBlurRadius(30)
        self._status_glow.setColor(QColor(0, 200, 255, 120))
        self._status_glow.setOffset(0, 0)
        self.icon_label.setGraphicsEffect(self._status_glow)

        # Load default mic-on icon as the visual centrepiece
        self._load_icon(r'\Mic_on.png')

        # Status label
        self.label = QLabel(f"Say '{env_vars.get('Assistantname','Assistant')}'...")
        self.label.setStyleSheet("""
            color: #00eeff;
            font-size: 20px;
            font-weight: 900;
            margin-bottom: 0;
        """)

        content_layout.addStretch(1)
        content_layout.addWidget(self.globe_widget, alignment=Qt.AlignCenter)
        content_layout.addWidget(self.label,        alignment=Qt.AlignCenter)
        content_layout.addWidget(self.icon_label,   alignment=Qt.AlignCenter)
        content_layout.addStretch(1)
        content_layout.setContentsMargins(0, 0, 0, 0)

        self.setLayout(content_layout)
        self.setStyleSheet("#InitialScreen { background: transparent; }")

        # Poll assistant status every 100 ms and update visuals
        self._last_status = ""
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.SpeechRecogText)
        self.timer.start(100)

    # ── Style helpers ─────────────────────────────────────────────────────────

    def _set_idle_style(self):
        self.icon_label.setStyleSheet("""
            QLabel {
                background: rgba(0, 200, 255, 20);
                border: 3px solid rgba(0, 200, 255, 100);
                border-radius: 75px;
            }
        """)

    def _set_active_style(self):
        self.icon_label.setStyleSheet("""
            QLabel {
                background: rgba(0, 255, 180, 40);
                border: 3px solid rgba(0, 255, 180, 220);
                border-radius: 75px;
            }
        """)

    def _set_listening_style(self):
        self.icon_label.setStyleSheet("""
            QLabel {
                background: rgba(0, 200, 255, 50);
                border: 4px solid rgba(0, 200, 255, 255);
                border-radius: 75px;
            }
        """)

    def _set_thinking_style(self):
        self.icon_label.setStyleSheet("""
            QLabel {
                background: rgba(160, 80, 255, 40);
                border: 3px solid rgba(160, 80, 255, 200);
                border-radius: 75px;
            }
        """)

    def _load_icon(self, filename: str, w: int = 80, h: int = 80):
        try:
            px = QPixmap(GraphicsDirPath + filename)
            self.icon_label.setPixmap(
                px.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        except Exception:
            pass

    # ── Polling timer ─────────────────────────────────────────────────────────

    def SpeechRecogText(self):
        try:
            status = GetAssistantStatus()
            if status == self._last_status:
                return          # nothing changed — skip redraw
            self._last_status = status

            self.label.setText(status)
            s = status.lower()

            if any(k in s for k in ("activated", "listening")):
                self._set_listening_style()
                self._load_icon(r'\Mic_on.png')
                self._status_glow.setColor(QColor(0, 255, 180, 200))
                self._status_glow.setBlurRadius(50)
                self.globe_widget.update_state(True, status)

            elif any(k in s for k in ("thinking", "searching", "answering",
                                      "transcrib", "executing", "fetching",
                                      "checking", "generating")):
                self._set_thinking_style()
                self._load_icon(r'\Mic_on.png')
                self._status_glow.setColor(QColor(160, 80, 255, 180))
                self._status_glow.setBlurRadius(40)
                self.globe_widget.update_state(True, status)

            else:
                # Idle / available
                self._set_idle_style()
                self._load_icon(r'\Mic_on.png')
                self._status_glow.setColor(QColor(0, 200, 255, 100))
                self._status_glow.setBlurRadius(25)
                self.globe_widget.update_state(False, status)

        except Exception:
            pass


# ============================================================================
# MAIN WINDOW  (added SettingsScreen at index 2)
# ============================================================================

class MainWindow(QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowOpacity(0.9)
        self.initUI()

    def initUI(self):
        desktop       = QApplication.desktop()
        screen_width  = desktop.screenGeometry().width()
        screen_height = desktop.screenGeometry().height()

        main_frame = QFrame()
        main_frame.setObjectName("MainFrame")
        main_frame.setStyleSheet("""
            #MainFrame {
                border: 5px solid rgba(0, 200, 255, 200);
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(0, 8, 20, 220),
                    stop:1 rgba(0, 29, 61, 220)
                );
            }
        """)

        main_layout = QVBoxLayout(main_frame)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        stacked_widget  = QStackedWidget()
        initial_screen  = InitialScreen()
        message_screen  = MessageScreen()
        settings_screen = SettingsScreen()          # ← NEW (index 2)

        stacked_widget.addWidget(initial_screen)    # index 0
        stacked_widget.addWidget(message_screen)    # index 1
        stacked_widget.addWidget(settings_screen)   # index 2

        top_bar = CustomTopBar(self, stacked_widget)

        main_layout.addWidget(top_bar)
        main_layout.addWidget(stacked_widget)

        normal_width  = int(screen_width  * 0.8)
        normal_height = int(screen_height * 0.8)
        pos_x = (screen_width  - normal_width)  // 2
        pos_y = (screen_height - normal_height) // 2

        self.setGeometry(pos_x, pos_y, normal_width, normal_height)
        self.setCentralWidget(main_frame)


def GraphicalUserInterface():
    app    = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    GraphicalUserInterface()