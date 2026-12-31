"""도우미 창에 쓰는 색과 부품. 윈도우 설정 창처럼 흰 묶음 안에 이름과 값을 한 줄씩 놓는다.

크기는 모두 화면 배율을 곱한 픽셀이다 (px 함수). 둥근 모서리는 크게 그린 뒤 줄여서 매끈하게 만든다."""

import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk

PAPER, CARD, FIELD, HOVER = "#f3f3f3", "#ffffff", "#fbfbfb", "#f0f0f0"
LINE, EDGE = "#e3e3e3", "#d6d6d6"
INK, SOFT = "#1b1b1b", "#5f5f5f"
BLUE, BLUE_HOVER, RED = "#0067c0", "#1975c5", "#b3261e"
FAMILY = "Malgun Gothic"


def font(px, size, *style):
    return (FAMILY, -px(size), " ".join(style)) if style else (FAMILY, -px(size))


def round_box(w, h, r, fill, edge, under, dot=None):
    """둥근 네모 그림. dot=(가운데 x, 반지름, 색)을 주면 동그라미도 그린다."""
    k = 4
    img = Image.new("RGB", (w * k, h * k), under)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), r * k, fill=fill, outline=edge, width=k if edge else 0)
    if dot:
        x, dr, color = dot
        d.ellipse(((x - dr) * k, (h / 2 - dr) * k, (x + dr) * k, (h / 2 + dr) * k), fill=color)
    return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))


class Card(tk.Frame):
    """흰 바탕의 둥근 묶음."""

    def __init__(self, master, px):
        super().__init__(master, bg=PAPER)
        self.px, self.size = px, None
        self.back = tk.Label(self, bd=0, bg=PAPER)
        self.back.place(x=0, y=0)
        self.bind("<Configure>", self.draw)

    def draw(self, e):
        if self.size != (e.width, e.height):
            self.size = (e.width, e.height)
            self.img = round_box(e.width, e.height, self.px(6), CARD, LINE, PAPER)
            self.back.configure(image=self.img)

    def row(self, top=8, bottom=8):
        """이름은 왼쪽, 값은 오른쪽에 놓을 한 줄."""
        f = tk.Frame(self, bg=CARD)
        f.pack(fill="x", padx=self.px(16), pady=(self.px(top), self.px(bottom)))
        return f

    def rule(self):
        tk.Frame(self, bg=LINE, height=1).pack(fill="x", padx=1)


def text(master, px, words, size=13, color=INK, *style):
    return tk.Label(master, text=words, bg=master["bg"], fg=color, font=font(px, size, *style), bd=0, padx=0, pady=0)


class Press(tk.Canvas):
    """마우스로도, Tab과 스페이스·엔터로도 누를 수 있는 부품. 모양은 draw()에서 그린다."""

    def __init__(self, master, command, w, h):
        super().__init__(master, width=w, height=h, bg=master["bg"], bd=0, cursor="hand2", takefocus=1,
                         highlightthickness=1, highlightbackground=master["bg"], highlightcolor=INK)
        self.w, self.h, self.hover = w, h, False
        for ev in ("<Button-1>", "<space>", "<Return>"):
            self.bind(ev, lambda e: command())
        self.bind("<Enter>", lambda e: self.over(True))
        self.bind("<Leave>", lambda e: self.over(False))

    def over(self, yes):
        self.hover = yes
        self.draw()

    def box(self, *args, **kw):
        self.delete("all")
        self.img = round_box(self.w, self.h, *args, self["bg"], **kw)
        self.create_image(1, 1, image=self.img, anchor="nw")   # 1 = 초점 테두리 두께


class OnOff(Press):
    """윈도우 설정과 같은 모양의 스위치. 왼쪽 글자(label)에 꺼짐·켜짐도 써 준다."""

    def __init__(self, master, var, words, label, command, px):
        self.var, self.words, self.label, self.px = var, words, label, px
        super().__init__(master, lambda: (var.set(not var.get()), command()), px(40), px(20))
        trace = var.trace_add("write", lambda *_: self.draw())
        self.bind("<Destroy>", lambda e: var.trace_remove("write", trace))
        self.draw()

    def draw(self):
        on, r = bool(self.var.get()), self.h / 2
        if on:
            self.box(r, BLUE_HOVER if self.hover else BLUE, None, dot=(self.w - r, self.px(6), "#ffffff"))
        else:
            self.box(r, HOVER if self.hover else CARD, "#8a8a8a", dot=(r, self.px(6), SOFT))
        self.label.configure(text=self.words[on])


class Choice(Press):
    """지금 값과 아래 화살표가 있는 칸. 누르면 고를 수 있는 값이 나온다."""

    def __init__(self, master, value, options, choose, px):
        self.value, self.px = value, px
        f = font(px, 13)
        w = tkfont.Font(master, font=f).measure(value)
        super().__init__(master, self.open, w + px(40), px(28))
        self.menu = tk.Menu(self, tearoff=0, font=f)
        for name, v in options:
            self.menu.add_command(label=name, command=lambda v=v: self.after_idle(choose, v))
        self.draw()

    def draw(self):
        px, mid = self.px, self.h // 2 + 1
        self.box(px(4), HOVER if self.hover else FIELD, EDGE)
        self.create_text(px(10) + 1, mid, text=self.value, anchor="w", fill=INK, font=font(px, 13))
        x, d = self.w - px(15), px(3)
        self.create_line(x - d, mid - d // 2, x, mid + d - d // 2, x + d, mid - d // 2, fill=SOFT, width=max(1, px(1)))

    def open(self):
        self.menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())


class Slot(Press):
    """바꿔 들 번호 하나. 고르면 파랗게 찬다."""

    def __init__(self, master, digit, var, command, px):
        self.var, self.digit, self.px = var, digit, px
        super().__init__(master, lambda: (var.set(not var.get()), self.draw(), command()), px(28), px(28))
        self.draw()

    def draw(self):
        on = bool(self.var.get())
        if on:
            self.box(self.px(4), BLUE_HOVER if self.hover else BLUE, None)
        else:
            self.box(self.px(4), HOVER if self.hover else FIELD, EDGE)
        self.create_text(self.w // 2 + 1, self.h // 2 + 1, text=self.digit, fill="white" if on else SOFT,
                         font=font(self.px, 13, "bold") if on else font(self.px, 13))


class Link(Press):
    """바탕 없이 글자만 있는 단추."""

    def __init__(self, master, words, command, px):
        self.words, self.font = words, font(px, 12)
        f = tkfont.Font(master, font=self.font)
        super().__init__(master, command, f.measure(words) + px(4), f.metrics("linespace"))
        self.draw()

    def draw(self):
        self.delete("all")
        self.create_text(self.w // 2 + 1, self.h // 2 + 1, text=self.words, font=self.font,
                         fill=BLUE if self.hover else SOFT)
