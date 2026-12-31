"""도우미 창에 쓰는 색과 부품. 문장 속 밑줄 친 낱말을 눌러 값을 바꾸는, 글자 위주의 창이다."""

import tkinter as tk

PAPER, LINE = "#f3f3f0", "#d9d9d4"
INK, SOFT = "#22231f", "#666761"
GREEN, RED = "#1d6b45", "#a63a2b"
FAMILY = "Malgun Gothic"


def font(size, *style):
    return (FAMILY, size, " ".join(style)) if style else (FAMILY, size)


class Press(tk.Label):
    """마우스로도, Tab과 스페이스·엔터로도 누를 수 있는 글자."""

    def __init__(self, master, command, **kw):
        kw = {"bg": PAPER, "fg": INK, "highlightthickness": 1, "highlightbackground": PAPER,
              "highlightcolor": INK, **kw}
        super().__init__(master, bd=0, cursor="hand2", takefocus=1, **kw)
        for ev in ("<Button-1>", "<space>", "<Return>"):
            self.bind(ev, lambda e: command())


class OnOff(Press):
    """꺼짐이면 테두리만, 켜짐이면 초록으로 채운 글자."""

    def __init__(self, master, var, words, command, px):
        self.var, self.words = var, words
        super().__init__(master, lambda: (var.set(not var.get()), command()), width=6, pady=px(4), font=font(10))
        trace = var.trace_add("write", lambda *_: self.draw())
        self.bind("<Destroy>", lambda e: var.trace_remove("write", trace))
        self.draw()

    def draw(self):
        on = bool(self.var.get())
        self.configure(text=self.words[on], bg=GREEN if on else PAPER, fg="white" if on else INK,
                       highlightbackground=GREEN if on else SOFT)


class Choice(Press):
    """밑줄 친 낱말. 누르면 고를 수 있는 값이 나온다."""

    def __init__(self, master, text, options, choose):
        super().__init__(master, self.open, text=text, font=font(10, "underline"))
        self.menu = tk.Menu(self, tearoff=0, font=font(10))
        for label, value in options:
            self.menu.add_command(label=label, command=lambda v=value: self.after_idle(choose, v))

    def open(self):
        self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())


class Slot(Press):
    """번호 하나. 게임에서 손에 든 칸처럼, 고르면 테두리가 생긴다."""

    def __init__(self, master, digit, var, command, px):
        self.var = var
        super().__init__(master, lambda: (var.set(not var.get()), self.draw(), command()),
                         text=digit, width=2, pady=px(4), highlightthickness=2, highlightcolor=GREEN)
        self.draw()

    def draw(self):
        on = bool(self.var.get())
        self.configure(fg=INK if on else SOFT, font=font(11, "bold") if on else font(11),
                       highlightbackground=INK if on else PAPER)


def sentence(master, text, parts):
    """"{v}마다 눌러요"처럼 쓴 문장을 놓는다. {이름} 자리에는 parts[이름](틀)이 만든 부품이 들어간다."""
    row = tk.Frame(master, bg=PAPER)
    while text:
        before, brace, rest = text.partition("{")
        if before:
            tk.Label(row, text=before, bg=PAPER, fg=SOFT, font=font(10), bd=0, padx=0).pack(side="left")
        if not brace:
            break
        name, _, text = rest.partition("}")
        parts[name](row).pack(side="left")
    return row
