#!/usr/bin/env python3
"""
CodePaster - Copie automatique de codes un par un
Version Python (fiable même en arrière-plan)
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import sys
import platform

# --- Clipboard ---
try:
    import pyperclip
    HAS_PYPERCLIP = True
except ImportError:
    HAS_PYPERCLIP = False

def get_clipboard() -> str:
    """Récupère le contenu actuel du presse-papier."""
    if HAS_PYPERCLIP:
        try:
            return pyperclip.paste() or ""
        except Exception:
            pass

    if platform.system() == "Windows":
        try:
            import ctypes
            CF_UNICODETEXT = 13
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32

            user32.OpenClipboard(0)
            handle = user32.GetClipboardData(CF_UNICODETEXT)
            if handle:
                ptr = kernel32.GlobalLock(handle)
                text = ctypes.wstring_at(ptr)
                kernel32.GlobalUnlock(handle)
                user32.CloseClipboard()
                return text or ""
            user32.CloseClipboard()
        except Exception:
            pass
        return ""

    try:
        import subprocess
        if platform.system() == "Darwin":
            result = subprocess.run(["pbpaste"], capture_output=True, text=True)
            return result.stdout or ""
        else:
            result = subprocess.run(
                ["xclip", "-selection", "clipboard", "-o"],
                capture_output=True, text=True
            )
            return result.stdout or ""
    except Exception:
        return ""


def copy_to_clipboard(text: str) -> bool:
    if HAS_PYPERCLIP:
        try:
            pyperclip.copy(text)
            return True
        except Exception:
            pass

    # Fallback Windows
    if platform.system() == "Windows":
        try:
            import ctypes

            CF_UNICODETEXT = 13
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32

            user32.OpenClipboard(0)
            user32.EmptyClipboard()

            text_bytes = (text + "\0").encode("utf-16le")
            h_mem = kernel32.GlobalAlloc(0x0002, len(text_bytes))
            ptr = kernel32.GlobalLock(h_mem)
            ctypes.memmove(ptr, text_bytes, len(text_bytes))
            kernel32.GlobalUnlock(h_mem)

            user32.SetClipboardData(CF_UNICODETEXT, h_mem)
            user32.CloseClipboard()
            return True
        except Exception:
            return False

    # Fallback macOS / Linux
    try:
        import subprocess
        if platform.system() == "Darwin":
            process = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            process.communicate(text.encode("utf-8"))
            return process.returncode == 0
        else:
            process = subprocess.Popen(
                ["xclip", "-selection", "clipboard"],
                stdin=subprocess.PIPE,
            )
            process.communicate(text.encode("utf-8"))
            return process.returncode == 0
    except Exception:
        return False


# --- Sound ---
def play_beep():
    """Joue un son court pour indiquer qu'un code a été copié."""
    system = platform.system()

    if system == "Windows":
        try:
            import winsound
            winsound.Beep(1100, 180)  # fréquence, durée (ms)
            return
        except Exception:
            pass

    # Fallback : beep terminal
    try:
        print("\a", end="", flush=True)
    except Exception:
        pass

    # macOS
    if system == "Darwin":
        try:
            import subprocess
            subprocess.Popen(
                ["afplay", "/System/Library/Sounds/Tink.aiff"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except Exception:
            pass

    # Linux (si paplay/sox disponible)
    if system == "Linux":
        try:
            import subprocess
            subprocess.Popen(
                ["paplay", "/usr/share/sounds/freedesktop/stereo/message.oga"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass


class CodePasterApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CodePaster")
        self.root.geometry("560x620")
        self.root.minsize(480, 520)
        self.root.configure(bg="#0f1117")

        # État
        self.running = False
        self.thread = None
        self.codes: list[str] = []
        self.current_index = 0
        self.mode = tk.StringVar(value="interval")  # "interval" ou "progressive"

        self._build_ui()
        self._apply_style()

    def _apply_style(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TFrame", background="#0f1117")
        style.configure("Card.TFrame", background="#1a1d27")
        style.configure("TLabel", background="#0f1117", foreground="#e8eaed", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground="#5b8def")
        style.configure("Subtitle.TLabel", font=("Segoe UI", 10), foreground="#9aa0a6")
        style.configure("Muted.TLabel", foreground="#9aa0a6", font=("Segoe UI", 9))
        style.configure("Status.TLabel", font=("Segoe UI", 10, "bold"))

        style.configure(
            "Accent.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=10,
            background="#5b8def",
            foreground="white",
        )
        style.map("Accent.TButton", background=[("active", "#4a7de0"), ("disabled", "#3a3f4b")])

        style.configure(
            "Stop.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=10,
            background="#2a2e3b",
            foreground="#f07178",
        )
        style.map("Stop.TButton", background=[("active", "#3a3f4b"), ("disabled", "#1a1d27")])

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=20)
        main.pack(fill=tk.BOTH, expand=True)

        # Header
        ttk.Label(main, text="CodePaster", style="Title.TLabel").pack(anchor="center")
        ttk.Label(
            main,
            text="Copie automatique de codes (version fiable)",
            style="Subtitle.TLabel",
        ).pack(anchor="center", pady=(0, 18))

        # Zone codes
        ttk.Label(main, text="LISTE DE CODES (un par ligne)", style="Muted.TLabel").pack(anchor="w")
        self.codes_text = scrolledtext.ScrolledText(
            main,
            height=10,
            font=("Consolas", 11),
            bg="#1a1d27",
            fg="#e8eaed",
            insertbackground="#e8eaed",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground="#2a2e3b",
            highlightcolor="#5b8def",
        )
        self.codes_text.pack(fill=tk.BOTH, expand=True, pady=(6, 16))

        # Mode selection
        mode_frame = ttk.Frame(main)
        mode_frame.pack(fill=tk.X, pady=(0, 12))

        ttk.Label(mode_frame, text="MODE", style="Muted.TLabel").pack(anchor="w")

        modes_row = ttk.Frame(mode_frame)
        modes_row.pack(fill=tk.X, pady=(6, 0))

        self.radio_interval = ttk.Radiobutton(
            modes_row,
            text="Intervalle fixe (avec son)",
            variable=self.mode,
            value="interval",
            command=self._on_mode_change,
        )
        self.radio_interval.pack(side=tk.LEFT, padx=(0, 20))

        self.radio_progressive = ttk.Radiobutton(
            modes_row,
            text="Progressif (après collage)",
            variable=self.mode,
            value="progressive",
            command=self._on_mode_change,
        )
        self.radio_progressive.pack(side=tk.LEFT)

        # Settings
        settings = ttk.Frame(main)
        settings.pack(fill=tk.X, pady=(0, 12))

        # Intervalle
        left = ttk.Frame(settings)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        ttk.Label(left, text="INTERVALLE (secondes)", style="Muted.TLabel").pack(anchor="w")
        self.interval_var = tk.StringVar(value="3")
        self.interval_entry = ttk.Entry(left, textvariable=self.interval_var, font=("Segoe UI", 11), width=10)
        self.interval_entry.pack(fill=tk.X, pady=(4, 0))

        # Délai démarrage
        right = ttk.Frame(settings)
        right.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))
        ttk.Label(right, text="DÉLAI AVANT DÉMARRAGE (s)", style="Muted.TLabel").pack(anchor="w")
        self.delay_var = tk.StringVar(value="2")
        delay_entry = ttk.Entry(right, textvariable=self.delay_var, font=("Segoe UI", 11), width=10)
        delay_entry.pack(fill=tk.X, pady=(4, 0))

        # Info mode progressif
        self.progressive_hint = ttk.Label(
            main,
            text="Mode Progressif : le prochain code est mis dans le presse-papier\ndès que le code actuel n’y est plus (après que tu l’as collé).",
            style="Muted.TLabel",
            justify="left",
        )
        # Caché par défaut (pack_forget déjà le cas)

        # Boutons
        self.btn_frame = ttk.Frame(main)
        self.btn_frame.pack(fill=tk.X, pady=(8, 16))

        self.start_btn = ttk.Button(
            self.btn_frame, text="▶  Démarrer", style="Accent.TButton", command=self.start
        )
        self.start_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        self.stop_btn = ttk.Button(
            self.btn_frame, text="■  Arrêter", style="Stop.TButton", command=self.stop, state=tk.DISABLED
        )
        self.stop_btn.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Status
        status_frame = ttk.Frame(main, style="Card.TFrame", padding=14)
        status_frame.pack(fill=tk.X)

        row1 = ttk.Frame(status_frame)
        row1.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row1, text="État", style="Muted.TLabel").pack(side=tk.LEFT)
        self.status_label = ttk.Label(row1, text="En attente", style="Status.TLabel", foreground="#9aa0a6")
        self.status_label.pack(side=tk.RIGHT)

        row2 = ttk.Frame(status_frame)
        row2.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row2, text="Progression", style="Muted.TLabel").pack(side=tk.LEFT)
        self.progress_label = ttk.Label(row2, text="0 / 0", style="Status.TLabel")
        self.progress_label.pack(side=tk.RIGHT)

        ttk.Label(status_frame, text="Code actuel", style="Muted.TLabel").pack(anchor="w")
        self.current_code_label = tk.Label(
            status_frame,
            text="—",
            font=("Consolas", 11),
            bg="#0f1117",
            fg="#e8eaed",
            anchor="w",
            padx=10,
            pady=8,
            relief="flat",
        )
        self.current_code_label.pack(fill=tk.X, pady=(4, 0))

        # Progress bar
        self.progress_bar = ttk.Progressbar(status_frame, mode="determinate", maximum=100)
        self.progress_bar.pack(fill=tk.X, pady=(12, 0))

        # Info
        info = ttk.Label(
            main,
            text="Astuce : Laisse cette fenêtre ouverte. Même minimisée, elle continue de copier.",
            style="Muted.TLabel",
            justify="center",
        )
        info.pack(pady=(16, 0))

    def _on_mode_change(self):
        """Affiche/masque les options selon le mode choisi."""
        if self.mode.get() == "progressive":
            self.interval_entry.config(state=tk.DISABLED)
            # Affiche l'astuce juste avant les boutons
            self.progressive_hint.pack(fill=tk.X, pady=(0, 8), before=self.btn_frame)
        else:
            self.interval_entry.config(state=tk.NORMAL)
            self.progressive_hint.pack_forget()

    def _get_codes(self) -> list[str]:
        raw = self.codes_text.get("1.0", tk.END).strip()
        if not raw:
            return []
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def _set_status(self, text: str, color: str = "#9aa0a6"):
        self.status_label.config(text=text, foreground=color)

    def _update_progress(self):
        total = len(self.codes)
        self.progress_label.config(text=f"{self.current_index} / {total}")
        percent = 0 if total == 0 else (self.current_index / total) * 100
        self.progress_bar["value"] = percent

    def start(self):
        if self.running:
            return

        self.codes = self._get_codes()
        if not self.codes:
            messagebox.showwarning("Aucun code", "Ajoute au moins un code dans la liste.")
            return

        try:
            delay = float(self.delay_var.get().replace(",", "."))
            if delay < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Valeur invalide", "Le délai doit être un nombre ≥ 0")
            return

        is_progressive = self.mode.get() == "progressive"
        interval = 3.0

        if not is_progressive:
            try:
                interval = float(self.interval_var.get().replace(",", "."))
                if interval < 0.3:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Valeur invalide", "L'intervalle doit être un nombre ≥ 0.3")
                return

        self.current_index = 0
        self.running = True
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self._set_status("En cours...", "#3dd68c")
        self._update_progress()
        self.current_code_label.config(text=f"Démarrage dans {delay}s...")

        self.thread = threading.Thread(
            target=self._worker,
            args=(interval, delay, is_progressive),
            daemon=True,
        )
        self.thread.start()

    def stop(self):
        self.running = False
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self._set_status("Arrêté", "#e0af68")
        self.current_code_label.config(text="Arrêté par l'utilisateur")

    def _worker(self, interval: float, delay: float, progressive: bool):
        # Délai initial
        start_time = time.time()
        while self.running and (time.time() - start_time) < delay:
            remaining = delay - (time.time() - start_time)
            self.root.after(
                0,
                lambda r=remaining: self.current_code_label.config(
                    text=f"Démarrage dans {r:.1f}s..."
                ),
            )
            time.sleep(0.1)

        if not self.running:
            return

        while self.running and self.current_index < len(self.codes):
            code = self.codes[self.current_index]

            success = copy_to_clipboard(code)

            # Son uniquement en mode intervalle
            if not progressive:
                play_beep()

            self.root.after(0, lambda c=code, s=success: self._on_copied(c, s, progressive))

            if progressive:
                # Mode Progressif : attendre que le presse-papier change
                self.root.after(
                    0,
                    lambda: self._set_status("En attente du collage...", "#e0af68"),
                )

                # On attend que le contenu du presse-papier ne soit plus le code actuel
                while self.running:
                    time.sleep(0.25)  # polling toutes les 250 ms
                    current_clip = get_clipboard().strip()
                    if current_clip != code.strip():
                        break

                if not self.running:
                    break

                self.root.after(0, lambda: self._set_status("En cours...", "#3dd68c"))
            else:
                # Mode Intervalle : attendre le temps défini
                end_wait = time.time() + interval
                while self.running and time.time() < end_wait:
                    time.sleep(0.05)

            self.current_index += 1
            self.root.after(0, self._update_progress)

            if self.current_index >= len(self.codes):
                break

        if self.running:
            self.root.after(0, self._finish_success)
        else:
            self.root.after(0, lambda: self._set_status("Arrêté", "#e0af68"))

    def _on_copied(self, code: str, success: bool, progressive: bool = False):
        if success:
            self.current_code_label.config(text=code)
            if progressive:
                self._set_status("Code prêt – colle-le !", "#3dd68c")
        else:
            self.current_code_label.config(text="⚠ Erreur de copie presse-papiers")

    def _finish_success(self):
        self.running = False
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self._set_status("Terminé ✓", "#5b8def")
        self.current_code_label.config(text="Tous les codes ont été copiés !")
        self.progress_bar["value"] = 100


def main():
    # Vérification pyperclip
    if not HAS_PYPERCLIP and platform.system() != "Windows":
        print(
            "⚠️  Conseil : installe pyperclip pour une meilleure compatibilité :\n"
            "   pip install pyperclip\n"
        )

    root = tk.Tk()
    # Icône par défaut / taille
    try:
        root.iconbitmap(default="")
    except Exception:
        pass

    app = CodePasterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
