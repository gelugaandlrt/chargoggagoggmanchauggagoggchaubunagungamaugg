import queue
import random
import threading
import time
import tkinter as tk

WORDS = [
    "consciousness", "extraordinary", "misunderstanding",
    "characteristically", "uncharacteristically", "incomprehensible",
    "electromagnetism", "photosynthesis", "cryptography",
    "neuroscience", "acknowledgement", "disproportionate",
    "institutionalization", "counterrevolutionary", "interdisciplinary",
    "phosphorescence", "counterintelligence", "overintellectualization",
    "psychopharmacological", "electroencephalogram", "magnetohydrodynamics",
    "pseudoscientifically", "misrepresentation", "internationalization",
    "institutionalized", "deindustrialization", "anthropomorphization",
    "antidisestablishmentarianism", "counterproductive", "misinterpretation",
    "interchangeability", "extraterritoriality", "prestidigitation",
    "sesquipedalian", "floccinaucinihilipilification",
    "pneumonoultramicroscopicsilicovolcanoconiosis",
    "supercalifragilisticexpialidocious", "honorificabilitudinitatibus",
    "incomprehensibility", "overcompartmentalization",
    "psychoneuroimmunology", "electrocardiographic", "disproportionately",
    "miscommunication", "biotechnological", "nanotechnology",
    "cryptographically", "car", "cat",
]

SHOW_TIME = 5.0        # секунд, сколько слово видно
CORRECT_PAUSE = 700    # мс паузы после правильного ответа
SKIP_PAUSE = 1800      # мс, сколько показываем слово после "Пропустить"

# Цвета (Catppuccin Mocha)
BG = "#1e1e2e"
FIELD = "#313244"
TEXT = "#cdd6f4"
MUTED = "#585b70"
GREEN = "#a6e3a1"
RED = "#f38ba8"
YELLOW = "#f9e2af"
BLUE = "#89b4fa"
PURPLE = "#cba6f7"
PEACH = "#fab387"


class Speaker:
    """Озвучка в одном фоновом потоке: движок создаётся и используется
    только в нём, поэтому нет конфликтов при быстрых нажатиях."""

    def __init__(self):
        self.q = queue.Queue()
        self.available = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 150)
            for voice in engine.getProperty("voices"):
                if "en" in str(voice.languages).lower() or "english" in voice.name.lower():
                    engine.setProperty("voice", voice.id)
                    break
        except Exception:
            self.available = False
            return

        while True:
            text = self.q.get()
            # если накопилось несколько запросов — берём самый свежий
            try:
                while True:
                    text = self.q.get_nowait()
            except queue.Empty:
                pass
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception:
                pass

    def say(self, text):
        if self.available:
            self.q.put(text)


class Game:
    def __init__(self, root):
        self.root = root
        self.speaker = Speaker()

        self.score = 0
        self.best = 0
        self.mistakes = 0
        self.current_word = ""
        self.failed = False          # была ли ошибка на текущем слове
        self.state = "idle"          # idle / showing / typing / feedback
        self.bag = []
        self.last_word = None
        self.deadline = 0.0
        self.tick_id = None
        self.next_id = None

        self._build_ui()
        self.set_state("idle")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- UI ----------
    def _build_ui(self):
        r = self.root
        r.title("GOGOGO")
        r.geometry("900x560")
        r.minsize(700, 480)
        r.configure(bg=BG)

        self.stats_label = tk.Label(r, font=("Helvetica", 16), fg=GREEN, bg=BG)
        self.stats_label.pack(pady=(20, 0))
        self.update_stats()

        self.timer_label = tk.Label(r, text="", font=("Helvetica", 14), fg=YELLOW, bg=BG)
        self.timer_label.pack(pady=(4, 0))

        self.word_label = tk.Label(
            r, text="Нажми Start Game", font=("Helvetica", 36),
            fg=MUTED, bg=BG, wraplength=840, justify="center",
        )
        self.word_label.pack(fill="both", expand=True, padx=20)

        self.status_label = tk.Label(r, text="", font=("Helvetica", 16), fg=RED, bg=BG)
        self.status_label.pack(pady=(0, 10))

        self.entry = tk.Entry(
            r, font=("Helvetica", 24), justify="center",
            bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat",
            disabledbackground=FIELD, disabledforeground=MUTED,
        )
        self.entry.pack(fill="x", padx=50, pady=(0, 10), ipady=10)
        self.entry.bind("<Return>", self.check_answer)

        frame = tk.Frame(r, bg=BG)
        frame.pack(pady=(0, 20))

        def make_btn(text, color, cmd):
            return tk.Button(
                frame, text=text, command=cmd, font=("Helvetica", 14),
                bg=color, fg=BG, activebackground=color, relief="flat",
                padx=15, pady=6, disabledforeground="#7f849c",
            )

        self.repeat_btn = make_btn("🔊 Повторить озвучку", PURPLE, self.repeat_voice)
        self.retry_btn = make_btn("↻ Заново", PEACH, self.retry_word)
        self.skip_btn = make_btn("Пропустить", YELLOW, self.skip_word)
        self.start_btn = make_btn("Start Game", BLUE, self.start_game)

        for b in (self.repeat_btn, self.retry_btn, self.skip_btn, self.start_btn):
            b.pack(side="left", padx=5)

    def update_stats(self):
        self.stats_label.config(
            text=f"Score: {self.score}    Рекорд: {self.best}    Ошибок: {self.mistakes}"
        )

    def set_word_text(self, text, color):
        n = len(text)
        size = 36 if n <= 14 else 30 if n <= 22 else 24 if n <= 32 else 20
        self.word_label.config(text=text, fg=color, font=("Helvetica", size))

    def set_state(self, state):
        self.state = state
        on, off = "normal", "disabled"

        self.entry.configure(state=on if state == "typing" else off)
        self.repeat_btn.config(state=on if state in ("showing", "typing") else off)
        self.retry_btn.config(state=on if state == "typing" and self.failed else off)
        self.skip_btn.config(state=on if state == "typing" else off)

    # ---------- таймеры ----------
    def cancel_timers(self):
        if self.tick_id is not None:
            self.root.after_cancel(self.tick_id)
            self.tick_id = None
        if self.next_id is not None:
            self.root.after_cancel(self.next_id)
            self.next_id = None

    def tick(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.tick_id = None
            self.hide_word()
            return
        self.timer_label.config(text=f"Запоминай: {remaining:.1f} с")
        self.tick_id = self.root.after(100, self.tick)

    # ---------- логика игры ----------
    def draw_word(self):
        if not self.bag:
            self.bag = WORDS[:]
            random.shuffle(self.bag)
            # чтобы одно и то же слово не выпало два раза подряд на стыке кругов
            if self.bag[-1] == self.last_word and len(self.bag) > 1:
                self.bag[0], self.bag[-1] = self.bag[-1], self.bag[0]
        word = self.bag.pop()
        self.last_word = word
        return word

    def next_word(self):
        self.next_id = None
        self.current_word = self.draw_word()
        self.failed = False
        self.show_word()

    def show_word(self):
        """Показывает текущее слово на SHOW_TIME секунд и озвучивает его."""
        self.cancel_timers()
        self.status_label.config(text="")
        self.entry.configure(state="normal")
        self.entry.delete(0, tk.END)
        self.set_state("showing")
        self.set_word_text(self.current_word, TEXT)
        self.speaker.say(self.current_word)
        self.deadline = time.monotonic() + SHOW_TIME
        self.tick()

    def hide_word(self):
        self.timer_label.config(text="")
        self.set_word_text("● ● ●", MUTED)
        self.set_state("typing")
        self.entry.focus_set()

    def check_answer(self, event=None):
        if self.state != "typing":
            return
        typed = self.entry.get().strip()
        if not typed:
            return

        if typed.lower() == self.current_word.lower():
            self.score += 1
            self.best = max(self.best, self.score)
            self.update_stats()
            self.status_label.config(text="CORRECT!", fg=GREEN)
            self.set_word_text(self.current_word, GREEN)
            self.set_state("feedback")
            self.next_id = self.root.after(CORRECT_PAUSE, self.next_word)
        else:
            self.mistakes += 1
            self.failed = True
            self.update_stats()
            self.status_label.config(
                text="ERROR! Попробуй ещё или нажми «Заново»", fg=RED
            )
            self.entry.delete(0, tk.END)
            self.set_state("typing")   # включает кнопку «Заново»
            self.entry.focus_set()

    def retry_word(self):
        """Показать то же слово ещё раз (после ошибки)."""
        if self.state == "typing" and self.failed:
            self.show_word()

    def skip_word(self):
        if self.state != "typing":
            return
        self.cancel_timers()
        self.status_label.config(text="Было слово:", fg=YELLOW)
        self.set_word_text(self.current_word, YELLOW)
        self.set_state("feedback")
        self.next_id = self.root.after(SKIP_PAUSE, self.next_word)

    def repeat_voice(self):
        if self.current_word:
            self.speaker.say(self.current_word)

    def start_game(self):
        self.cancel_timers()
        self.score = 0
        self.mistakes = 0
        self.update_stats()
        self.start_btn.config(text="Новая игра")
        self.next_word()

    def on_close(self):
        self.cancel_timers()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Game(root)
    root.mainloop()