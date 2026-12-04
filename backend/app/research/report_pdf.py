"""Report PDF (decisions.md 2026-12-04): a report's Markdown drawn as a designed A4 document with reportlab.

Dark mode, full-bleed pages: a darker cover band with the title, status chips and key figures; a tinted page with a gradient strip
and a running header; a dark footer band with page numbers. The emergency notice is a red box above everything;
the status lines are one card; sections are numbered; each explanation is a card with its assessment as coloured
pills; the bibliography, research log and footnotes are in small type.

`parse` turns the Markdown into plain data (tested); `render` draws it. The text is the report's, unchanged.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from markdown_it import MarkdownIt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, ListFlowable, ListItem, NextPageTemplate,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

# ---------- parsing ----------

MD = MarkdownIt("commonmark", {"html": False})
FOOTNOTE_DEF = re.compile(r"^\[\^(\d+)\]:\s?(.*)$")
FOOTREF_RUN = re.compile(r"(?:\[\^\d+\])+")
READINESS = re.compile(r"^Readiness for ([\w ]+): ([\w ]+)\.$")
ASSESSMENT = re.compile(r"^(Fit to your case|What the literature says|Certainty of that evidence):\s*(.+?)\.?$")
SMALL_SECTIONS = ("Bibliography", "Research log", "Footnotes", "Queries", "Papers read", "Claims with quotes",
                  "Knowledge used")
PILL_LABELS = {"Fit to your case": "Fit to the case", "What the literature says": "Literature",
               "Certainty of that evidence": "Certainty"}
GOOD, MID = {"good", "supported", "high", "strong"}, {"partial", "mixed", "moderate"}
BAD_VALUES = {"contradicted", "against", "poor"}


@dataclass
class Callout:
    tone: str  # ok | warn | bad | "" | emergency
    text: str  # paragraph markup; an emergency's paragraphs are joined with <br/><br/>


@dataclass
class Parsed:
    kicker: str = "Research report"
    emergency: list[str] = field(default_factory=list)  # paragraphs (markup)
    callouts: list[Callout] = field(default_factory=list)
    disclaimer: str = ""
    blocks: list[tuple] = field(default_factory=list)  # (h2|h3|h4, markup) (p, markup) (ul|ol, [items], start) ...
    footnotes: list[tuple[str, str]] = field(default_factory=list)  # (number, markup)


def tone(line: str) -> str:
    if line.startswith("Outcome: findings"):
        return "ok"
    if re.match(r"Outcome: (stopped|incomplete|safety)", line) or re.match(r"Safety: .*emergency", line, re.I):
        return "bad"
    if re.match(r"(Outcome|Safety|Research cut|Compact report|Review incomplete|Unresolved|Experimental)", line):
        return "warn"
    return ""


def value_tone(value: str) -> str:
    v = value.strip().lower()
    return "ok" if v in GOOD else "warn" if v in MID else "bad" if v in BAD_VALUES else ""


def _sup(m: re.Match) -> str:
    nums = ",".join(re.findall(r"\d+", m.group(0)))
    return f'<super><font color="#e879f9" size="7.5">{nums}</font></super>'


def inline(text_or_token) -> str:
    """Inline Markdown → reportlab paragraph markup (escaped; footnote references as superscripts)."""
    tok = MD.parseInline(text_or_token)[0] if isinstance(text_or_token, str) else text_or_token
    out, links = [], []
    for c in tok.children or []:
        t = c.type
        if t == "text":
            out.append(escape(c.content))
        elif t == "softbreak":
            out.append(" ")
        elif t == "hardbreak":
            out.append("<br/>")
        elif t in ("strong_open", "strong_close", "em_open", "em_close"):
            out.append({"strong_open": "<b>", "strong_close": "</b>", "em_open": "<i>", "em_close": "</i>"}[t])
        elif t == "code_inline":
            out.append(f'<font face="Courier">{escape(c.content)}</font>')
        elif t == "link_open":
            href = str(c.attrGet("href") or "")
            ok = href.startswith(("http://", "https://"))
            links.append(ok)
            if ok:
                out.append(f'<link href="{escape(href, {chr(34): "&quot;"})}" color="#22d3ee">')
        elif t == "link_close":
            if links and links.pop():
                out.append("</link>")
        elif t in ("html_inline", "image"):
            out.append(escape(c.content))
    return FOOTREF_RUN.sub(_sup, "".join(out))


def _blocks(text: str) -> list[tuple]:
    tokens, blocks, i = MD.parse(text), [], 0
    while i < len(tokens):
        t = tokens[i]
        if t.type == "heading_open":
            blocks.append((t.tag, inline(tokens[i + 1])))
            i += 3
            continue
        if t.type == "paragraph_open" and t.level == 0:
            blocks.append(("p", inline(tokens[i + 1])))
            i += 3
            continue
        if t.type in ("bullet_list_open", "ordered_list_open") and t.level == 0:
            close, items, j = t.type.replace("_open", "_close"), [], i + 1
            while j < len(tokens) and not (tokens[j].type == close and tokens[j].level == 0):
                u = tokens[j]
                if u.type == "list_item_open" and u.level == 1:
                    items.append([])
                elif u.type == "inline" and items:
                    items[-1].append(inline(u))
                j += 1
            kind = "ol" if t.type.startswith("ordered") else "ul"
            blocks.append((kind, ["<br/>".join(x) for x in items], int(t.attrGet("start") or 1)))
            i = j + 1
            continue
        if t.type == "blockquote_open" and t.level == 0:
            parts, j = [], i + 1
            while j < len(tokens) and not (tokens[j].type == "blockquote_close" and tokens[j].level == 0):
                if tokens[j].type == "inline":
                    parts.append(inline(tokens[j]))
                j += 1
            blocks.append(("quote", parts))
            i = j + 1
            continue
        if t.type in ("fence", "code_block") and t.level == 0:
            blocks.append(("code", escape(t.content.rstrip())))
        elif t.type == "hr" and t.level == 0:
            blocks.append(("hr",))
        i += 1
    return blocks


def _preamble(lines: list[str], parsed: Parsed) -> None:
    status: list[str] = []
    k = 0
    while k < len(lines):
        line = lines[k].strip()
        if line.startswith("# "):
            parsed.kicker = line[2:].strip() or parsed.kicker
        elif line.startswith(">"):
            group = []
            while k < len(lines) and lines[k].strip().startswith(">"):
                group.append(re.sub(r"^\s*>\s?", "", lines[k]).rstrip())
                k += 1
            if group and group[0].startswith("**Emergency.**"):
                paras, cur = [], []
                for g in group + [""]:
                    if g.strip():
                        cur.append(g.strip())
                    elif cur:
                        paras.append(" ".join(cur))
                        cur = []
                paras[0] = paras[0].removeprefix("**Emergency.**").strip()
                parsed.emergency = [inline(p) for p in paras if p]
            else:
                status += [g.strip() for g in group if g.strip()]
            continue
        elif line:
            parsed.disclaimer = (parsed.disclaimer + " " + inline(line.replace("**", ""))).strip()
        k += 1
    # "Readiness for X: untested." lines merged by state, in their order.
    merged: list[str] = []
    ready: dict[str, list[str]] = {}
    for line in status:
        m = READINESS.match(line)
        if m:
            if m.group(2) not in ready:
                merged.append(f"\0{m.group(2)}")
            ready.setdefault(m.group(2), []).append(m.group(1).replace("_", " "))
        else:
            merged.append(line)
    for line in merged:
        if line.startswith("\0"):
            state = line[1:]
            line = f"Readiness for {', '.join(ready[state])}: {state}."
        parsed.callouts.append(Callout(tone(line), inline(line)))


def parse(markdown: str) -> Parsed:
    parsed = Parsed()
    lines, body = [], []
    for line in markdown.replace("\r\n", "\n").split("\n"):
        m = FOOTNOTE_DEF.match(line)
        if m:
            parsed.footnotes.append((m.group(1), inline(m.group(2))))
        elif line.strip() != "## Footnotes":
            lines.append(line)
    first = next((n for n, line in enumerate(lines) if line.startswith("## ")), len(lines))
    _preamble(lines[:first], parsed)
    body = lines[first:]
    parsed.blocks = _blocks("\n".join(body))
    return parsed


# ---------- drawing ----------

PW, PH = A4
M = 17 * mm
W = PW - 2 * M
FOOT_H = 11 * mm
TOP = 20 * mm
BOTTOM = FOOT_H + 9 * mm
BODY_H = PH - TOP - BOTTOM

# Dark mode, the app's palette (src/styles/app.css).
INK, INK2, INK3 = colors.HexColor("#ececf1"), colors.HexColor("#b4b4c0"), colors.HexColor("#7a7a88")
LINE, LINE2 = colors.HexColor("#2a2a34"), colors.HexColor("#1f1f27")
PAGE, CARD = colors.HexColor("#0e0e13"), colors.HexColor("#15151c")
DARK, DARK2, DARK_TEXT = colors.HexColor("#08080b"), colors.HexColor("#17171f"), colors.HexColor("#a1a1ad")
CYAN, MAGENTA = colors.HexColor("#22d3ee"), colors.HexColor("#e040fb")
CYAN_D, MAGENTA_D = colors.HexColor("#0891b2"), colors.HexColor("#c026d3")
RED = colors.HexColor("#dc2626")
TONES = {  # text, background, accent
    "ok": ("#34d399", "#0f241d", "#10b981"),
    "warn": ("#fbbf24", "#2a2110", "#f59e0b"),
    "bad": ("#fb7185", "#2c1218", "#f43f5e"),
    "": ("#c4c4cf", "#1d1d26", "#6b6b78"),
}
DARK_TONES = {"ok": ("#34d399", "#0f241d"), "warn": ("#fbbf24", "#2a2110"), "bad": ("#fb7185", "#2c1218"),
              "": ("#c4c4cf", "#1d1d26")}

FONT_SETS = [
    ("C:/Windows/Fonts", "segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    ("/usr/share/fonts/truetype/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf",
     "DejaVuSans-BoldOblique.ttf"),
    ("/System/Library/Fonts/Supplemental", "Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf"),
]
_FONTS: tuple[str, str] | None = None


def fonts() -> tuple[str, str]:
    """A Unicode TrueType family when the system has one (any language in the report), else Helvetica."""
    global _FONTS
    if _FONTS is None:
        _FONTS = ("Helvetica", "Helvetica-Bold")
        for folder, *files in FONT_SETS:
            paths = [Path(folder) / f for f in files]
            if all(p.exists() for p in paths):
                names = ["HelixSans", "HelixSans-Bold", "HelixSans-Italic", "HelixSans-BoldItalic"]
                for name, path in zip(names, paths):
                    pdfmetrics.registerFont(TTFont(name, str(path)))
                pdfmetrics.registerFontFamily("HelixSans", normal=names[0], bold=names[1], italic=names[2],
                                              boldItalic=names[3])
                _FONTS = ("HelixSans", "HelixSans-Bold")
                break
    return _FONTS


@dataclass
class Meta:
    title: str
    investigation_id: int
    version: int
    date: str = ""
    outcome: str | None = None
    level: str | None = None
    safety_level: str | None = None
    synthetic: bool = False
    profile: str | None = None
    papers_read: int | None = None
    tokens: int | None = None
    max_tokens: int | None = None
    rounds: int | None = None
    cost: float | None = None


def _human(s) -> str:
    return str(s or "").replace("_", " ")


def _tokens(n) -> str:
    if n is None:
        return "–"
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{round(n / 1000)}k"


def _gradient(c, path_fn, x0, y0, x1, y1, c1=CYAN, c2=MAGENTA):
    c.saveState()
    p = c.beginPath()
    path_fn(p)
    c.clipPath(p, stroke=0, fill=0)
    c.linearGradient(x0, y0, x1, y1, (c1, c2), extend=True)
    c.restoreState()


def _spaced(c, x, y, text, font, size, color, space=1.2):
    c.saveState()  # the character spacing is graphics state: keep it from leaking into later text
    t = c.beginText(x, y)
    t.setFont(font, size)
    t.setCharSpace(space)
    t.setFillColor(color)
    t.textOut(text)
    t.setCharSpace(0)
    c.drawText(t)
    c.restoreState()
    return pdfmetrics.stringWidth(text, font, size) + space * len(text)


class Hero:
    """The cover band of page 1, measured first so the first frame starts below it."""

    def __init__(self, meta: Meta, kicker: str):
        self.meta, self.kicker = meta, kicker
        f, fb = fonts()
        self.title = Paragraph(escape(meta.title), ParagraphStyle("hero", fontName=fb, fontSize=27, leading=32,
                                                                   textColor=colors.white))
        _, self.title_h = self.title.wrap(W - 62 * mm, 120 * mm)  # the helix has the top-right corner
        o = meta.outcome
        self.chips = [c for c in [
            o and (_human(o).capitalize(), "ok" if o == "findings" else "bad" if o == "safety_stop" else "warn"),
            meta.level and (f"{_human(meta.level).capitalize()} report", ""),
            meta.safety_level and meta.safety_level != "none" and (
                f"Safety: {_human(meta.safety_level)}",
                "bad" if meta.safety_level == "emergency" else "warn" if meta.safety_level == "urgent" else ""),
            meta.synthetic and ("Synthetic case", ""),
            meta.profile and (f"Profile: {meta.profile}", ""),
        ] if c]
        self.chip_rows: list[list[tuple[str, str, float]]] = [[]]
        used = 0.0
        for text, t in self.chips:
            w = pdfmetrics.stringWidth(text, fb, 8.8) + 18
            if self.chip_rows[-1] and used + w > W:
                self.chip_rows.append([])
                used = 0.0
            self.chip_rows[-1].append((text, t, w))
            used += w + 6
        rounds = meta.rounds or 1
        self.figures = [
            (str(meta.papers_read) if meta.papers_read is not None else "–", "Papers read"),
            (_tokens(meta.tokens), f"Tokens of {_tokens(meta.max_tokens)}" if meta.max_tokens else "Tokens"),
            (str(rounds), "Research round" if rounds == 1 else "Research rounds"),
            (f"${meta.cost:.2f}" if meta.cost is not None else "–", "Cost at list price"),
        ]
        # Layout, top down from the page top.
        self.y_brand = PH - 15 * mm
        self.y_title_top = PH - 23 * mm
        self.y_meta = self.y_title_top - self.title_h - 15
        self.y_chips_top = self.y_meta - 12
        chips_h = len(self.chip_rows) * 19 - 5 if self.chips else 0
        self.y_fig_top = self.y_chips_top - chips_h - (13 if self.chips else 0)
        self.fig_h = 50
        self.bottom = self.y_fig_top - self.fig_h - 9 * mm
        self.height = PH - self.bottom

    def draw(self, c) -> None:
        f, fb = fonts()
        c.setFillColor(DARK)
        c.rect(0, self.bottom, PW, self.height, stroke=0, fill=1)
        c.saveState()
        p = c.beginPath()
        p.rect(0, self.bottom, PW, self.height)
        c.clipPath(p, stroke=0, fill=0)
        # top-left → down into the right corner: the mirror of the last page's helix
        h = self.height  # the whole cover band: touching the top and the right edge of the page
        w = h * 769 / 698  # the image's own proportions, never stretched
        c.drawImage(str(HELIX_COVER), PW - w, self.bottom, w, h)  # runs off the top and out of the right edge
        draw_bases(c, PW - 118 * mm, self.y_fig_top + 3 * mm, PW - 4 * mm, PH - 7 * mm, 30,
                   self.meta.investigation_id)
        c.restoreState()
        _gradient(c, lambda p: p.rect(0, PH - 4, PW, 4), 0, 0, PW, 0)
        _gradient(c, lambda p: p.rect(0, self.bottom, PW, 0.8), 0, 0, PW, 0)
        # brand
        _gradient(c, lambda p: p.roundRect(M, self.y_brand - 2.5, 12, 12, 3), M, self.y_brand - 2.5, M + 12,
                  self.y_brand + 9.5)
        x = M + 18
        x += _spaced(c, x, self.y_brand, "HELIX", fb, 9.8, colors.white, 2.2)
        _spaced(c, x + 6, self.y_brand, f"·  {self.kicker.upper()}", f, 8.6, DARK_TEXT, 1.4)
        # title and meta
        self.title.drawOn(c, M, self.y_title_top - self.title_h)
        c.setFillColor(DARK_TEXT)
        c.setFont(f, 10)
        bits = [f"Investigation {self.meta.investigation_id}", f"Version {self.meta.version}", self.meta.date]
        c.drawString(M, self.y_meta, "   ·   ".join(b for b in bits if b))
        # chips
        y = self.y_chips_top
        for row in self.chip_rows:
            x = M
            for text, t, w in row:
                fg, bg = DARK_TONES[t]
                c.setFillColor(colors.HexColor(bg))
                c.setStrokeColor(colors.HexColor(fg))
                c.setLineWidth(0.5)
                c.roundRect(x, y - 14, w, 14, 7, stroke=1, fill=1)
                c.setFillColor(colors.HexColor(fg))
                c.setFont(fb, 8.8)
                c.drawString(x + 9, y - 10, text)
                x += w + 6
            y -= 19
        # figures
        gap = 7
        fw = (W - 3 * gap) / 4
        for k, (n, label) in enumerate(self.figures):
            x = M + k * (fw + gap)
            c.setFillColor(DARK2)
            c.roundRect(x, self.y_fig_top - self.fig_h, fw, self.fig_h, 6, stroke=0, fill=1)
            _gradient(c, lambda p, x=x: p.rect(x + 10, self.y_fig_top - 8, 16, 1.8), x + 10, 0, x + 26, 0)
            c.setFillColor(colors.white)
            c.setFont(fb, 19)
            c.drawString(x + 10, self.y_fig_top - 28, n)
            _spaced(c, x + 10, self.y_fig_top - 41, label.upper(), f, 7.2, DARK_TEXT, 0.7)



# ---------- the helix: the dashboard's DnaHelix, still, captured from pdf-art.html (assets/, docs/pdf-art.md) ----------

ASSETS = Path(__file__).parent / "assets"
HELIX_COVER, HELIX_END = ASSETS / "helix-cover.png", ASSETS / "helix-end.png"

HELIX_A, HELIX_B, HELIX_MUT = colors.HexColor("#22d3ee"), colors.HexColor("#e040fb"), colors.HexColor("#fde047")


def draw_bases(c, x0: float, y0: float, x1: float, y1: float, count: int, seed: int) -> None:
    """Loose A/T/C/G letters in a box, like the dashboard's flying bases."""
    import random

    rnd = random.Random(seed * 31 + 5)
    for _ in range(count):
        c.saveState()
        c.translate(rnd.uniform(x0, x1), rnd.uniform(y0, y1))
        c.rotate(rnd.uniform(-70, 70))
        c.setFillColor(rnd.choice((HELIX_A, HELIX_A, HELIX_B, HELIX_B, HELIX_MUT)))
        c.setFillAlpha(rnd.uniform(0.22, 0.62))
        c.setFont("Courier-Bold", rnd.uniform(6.5, 12))
        c.drawCentredString(0, 0, rnd.choice("ATCG"))
        c.restoreState()


class EndHelix(Flowable):
    """The closing helix: horizontal, edge to edge across the bottom of the last page, just above the footer."""

    def __init__(self, seed: int = 7):
        super().__init__()
        self.seed = seed

    def wrap(self, aw, ah):
        self.aw = aw
        self.h = ah if ah >= 60 * mm else 72 * mm  # the rest of the page; too little room: the next page
        return aw, self.h

    def draw(self):
        c = self.canv
        below = BOTTOM - FOOT_H - 1.4  # down to the footer band
        band_w = PW  # edge to edge: four loops, a strand crossing at each edge
        band_h = band_w * 205 / 1255  # the image's own proportions, never stretched
        base = -below + 8 * mm  # a gap above the footer
        c.saveState()
        p = c.beginPath()
        p.rect(-M, -below, self.aw + 2 * M, self.h + below)
        c.clipPath(p, stroke=0, fill=0)
        c.drawImage(str(HELIX_END), -M, base, band_w, band_h)
        draw_bases(c, -M + 4 * mm, base + band_h + 2 * mm, self.aw + M - 4 * mm, base + band_h + 26 * mm, 44,
                   self.seed)
        c.restoreState()


class _NumberedCanvas(rl_canvas.Canvas):
    """Draws "Page n of N" in the footer band once the page count is known."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved: list[dict] = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            f, fb = fonts()
            self.setFillColor(colors.white)
            self.setFont(fb, 8.6)
            self.drawRightString(PW - M, FOOT_H / 2 - 2.6, f"{self._pageNumber} / {total}")
            super().showPage()
        super().save()


def _page_base(c, meta: Meta) -> None:
    f, fb = fonts()
    c.setFillColor(PAGE)
    c.rect(0, 0, PW, PH, stroke=0, fill=1)
    c.setFillColor(DARK)
    c.rect(0, 0, PW, FOOT_H, stroke=0, fill=1)
    _gradient(c, lambda p: p.rect(0, FOOT_H, PW, 1.4), 0, 0, PW, 0)
    c.setFillColor(DARK_TEXT)
    c.setFont(f, 7.9)
    c.drawString(M, FOOT_H / 2 - 2.4, "Helix  ·  an automated research synthesis of published literature, "
                                      "not a medical diagnosis or medical advice")


def _body_page(meta: Meta):
    def draw(c, doc):
        f, fb = fonts()
        _page_base(c, meta)
        _gradient(c, lambda p: p.rect(0, PH - 3, PW, 3), 0, 0, PW, 0)
        y = PH - 12 * mm
        x = M + _spaced(c, M, y, "HELIX", fb, 8.2, CYAN, 1.6)
        title = meta.title if len(meta.title) <= 70 else meta.title[:68] + "…"
        c.setFillColor(INK3)
        c.setFont(f, 8.6)
        c.drawString(x + 8, y, title)
        c.drawRightString(PW - M, y, f"Investigation {meta.investigation_id}  ·  Version {meta.version}")
        c.setStrokeColor(LINE)
        c.setLineWidth(0.5)
        c.line(M, y - 5, PW - M, y - 5)
    return draw


class SectionHeading(Flowable):
    def __init__(self, number: int, markup: str, style: ParagraphStyle):
        super().__init__()
        self.number, self.p = number, Paragraph(markup, style)
        self.spaceBefore, self.spaceAfter, self.keepWithNext = 15, 8, True

    def wrap(self, aw, ah):
        self.aw = aw
        _, self.ph = self.p.wrap(aw - 38, ah)
        self.h = max(self.ph, 20) + 7
        return aw, self.h

    def draw(self):
        c, fb = self.canv, fonts()[1]
        top = self.h
        _gradient(c, lambda p: p.roundRect(0, top - 19, 28, 18, 4.5), 0, top - 19, 28, top - 1, CYAN_D, MAGENTA_D)
        c.setFillColor(colors.white)
        c.setFont(fb, 9.6)
        c.drawCentredString(14, top - 13.4, f"{self.number:02d}")
        self.p.drawOn(c, 38, top - self.ph)
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.line(0, 0.5, self.aw, 0.5)


class CardHeading(Flowable):
    def __init__(self, number: str | None, markup: str, style: ParagraphStyle):
        super().__init__()
        self.number, self.p = number, Paragraph(markup, style)
        self.spaceAfter, self.keepWithNext = 5, True

    def wrap(self, aw, ah):
        self.indent = 27 if self.number else 0
        _, self.ph = self.p.wrap(aw - self.indent, ah)
        self.h = max(self.ph, 19)
        return aw, self.h

    def draw(self):
        c, fb = self.canv, fonts()[1]
        if self.number:
            cy = self.h - 9.5
            _gradient(c, lambda p: p.circle(9.5, cy, 9.5), 0, cy - 9.5, 19, cy + 9.5, CYAN_D, MAGENTA_D)
            c.setFillColor(colors.white)
            c.setFont(fb, 9.4)
            c.drawCentredString(9.5, cy - 3.3, self.number)
        self.p.drawOn(c, self.indent, self.h - self.ph)


class Pills(Flowable):
    """An explanation's assessment (fit, literature, certainty) as coloured pills."""

    def __init__(self, items: list[tuple[str, str, str]]):
        super().__init__()
        self.items, self.spaceBefore, self.spaceAfter = items, 2, 7

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, 35

    def draw(self):
        c = self.canv
        f, fb = fonts()
        gap = 6
        w = (self.aw - gap * (len(self.items) - 1)) / len(self.items)
        for k, (label, value, t) in enumerate(self.items):
            fg, bg, acc = TONES[t]
            x = k * (w + gap)
            c.setFillColor(colors.HexColor(bg))
            c.roundRect(x, 0, w, 35, 5, stroke=0, fill=1)
            c.setFillColor(colors.HexColor(acc))
            c.roundRect(x, 0, 3, 35, 1.5, stroke=0, fill=1)
            _spaced(c, x + 11, 23, label.upper(), f, 7, INK3, 0.6)
            c.setFillColor(colors.HexColor(fg))
            c.setFont(fb, 11)
            text = value[:1].upper() + value[1:]
            while len(text) > 3 and pdfmetrics.stringWidth(text, fb, 11) > w - 18:
                text = text[:-2] + "…"
            c.drawString(x + 11, 8, text)


class Dot(Flowable):
    def __init__(self, color):
        super().__init__()
        self.color = colors.HexColor(color)

    def wrap(self, aw, ah):
        return 8, 13

    def draw(self):
        self.canv.setFillColor(self.color)
        self.canv.circle(3.5, 8.2, 3.3, stroke=0, fill=1)


def _styles(small: bool = False) -> dict[str, ParagraphStyle]:
    f, fb = fonts()
    size, lead, color = (9.6, 13.6, INK2) if small else (11.2, 16.4, INK)
    return {
        "body": ParagraphStyle("body", fontName=f, fontSize=size, leading=lead, textColor=color, spaceAfter=5),
        "item": ParagraphStyle("item", fontName=f, fontSize=size, leading=lead, textColor=color, spaceAfter=2.6),
        "h2": ParagraphStyle("h2", fontName=fb, fontSize=16.5, leading=20, textColor=INK),
        "h3": ParagraphStyle("h3", fontName=fb, fontSize=12.6, leading=16.4, textColor=INK, keepWithNext=1,
                             spaceBefore=4, spaceAfter=4),
        "h4": ParagraphStyle("h4", fontName=fb, fontSize=11.2, leading=15, textColor=INK2, keepWithNext=1,
                             spaceBefore=4, spaceAfter=2),
        "label": ParagraphStyle("label", fontName=fb, fontSize=8.8, leading=11.5, textColor=INK3, spaceBefore=3,
                                spaceAfter=2, keepWithNext=1),
        "note": ParagraphStyle("note", fontName=f, fontSize=9, leading=12.6, textColor=INK2, leftIndent=18,
                               firstLineIndent=-18, spaceAfter=3),
        "code": ParagraphStyle("code", fontName="Courier", fontSize=9.4, leading=12.4, textColor=INK2),
    }


def _list(kind: str, items: list[str], start: int, st: dict) -> ListFlowable:
    f, fb = fonts()
    removed = "A statement was removed"
    paras = [ListItem(Paragraph(f'<font color="#7a7a88"><i>{i}</i></font>' if i.startswith(removed) else i,
                                st["item"]), **({"value": n} if kind == "ol" else {}))
             for n, i in enumerate(items, start)]
    if kind == "ol":
        return ListFlowable(paras, bulletType="1", start=start, bulletFontName=fb, bulletFontSize=9.2,
                            bulletColor=CYAN_D, leftIndent=18, bulletDedent=18, spaceAfter=4)
    return ListFlowable(paras, bulletType="bullet", start="•", bulletFontName=f, bulletFontSize=9.4,
                        bulletColor=CYAN_D, leftIndent=14, bulletDedent=14, spaceAfter=4)


def _box(content: list, style: list) -> Table:
    t = Table([[content]], colWidths=[W])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 11), ("RIGHTPADDING", (0, 0), (-1, -1), 11),
                           ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                           ("ROUNDEDCORNERS", [6, 6, 6, 6]), *style]))
    return t


def _flow(block: tuple, st: dict) -> list:
    kind = block[0]
    if kind == "p":
        if re.fullmatch(r"(For|Against):", block[1]):
            color = "#34d399" if block[1].startswith("For") else "#fb7185"
            return [Paragraph(f'<font color="{color}">{block[1][:-1].upper()}</font>', st["label"])]
        return [Paragraph(block[1], st["body"])]
    if kind in ("ul", "ol"):
        return [_list(kind, block[1], block[2], st)] if block[1] else []
    if kind == "h4":
        return [Paragraph(block[1], st["h4"])]
    if kind == "quote":
        inner = [Paragraph(p, st["body"]) for p in block[1]]
        return [_box(inner, [("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0f1f26")),
                             ("LINEBEFORE", (0, 0), (0, -1), 2.5, CYAN_D)]), Spacer(1, 6)]
    if kind == "code":
        return [Paragraph(block[1].replace("\n", "<br/>"), st["code"]), Spacer(1, 5)]
    if kind == "hr":
        return [Spacer(1, 8)]
    return []


def _card(blocks: list[tuple], st: dict) -> list:
    """An h3 and what follows it, in a card; the assessment bullets become pills. Too tall for a card → flat."""
    head = blocks[0][1]
    m = re.match(r"^(\d+)\.\s+(.*)$", head)
    content: list = [CardHeading(m.group(1) if m else None, m.group(2) if m else head, st["h3"])]
    for b in blocks[1:]:
        if b[0] == "ul":
            pills = [(PILL_LABELS[x.group(1)], x.group(2), value_tone(x.group(2)))
                     for x in (ASSESSMENT.match(i) for i in b[1]) if x]
            rest = [i for i in b[1] if not ASSESSMENT.match(i)]
            if pills:
                content.append(Pills(pills))
            if rest:
                content.append(_list("ul", rest, 1, st))
            continue
        content += _flow(b, st)
    text = " ".join(str(b[1]) for b in blocks[:3] if len(b) > 1)
    red = re.search(r"red flag|rule out|emergency", text, re.I)
    card = _box(content, [("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#211217") if red else CARD),
                          ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#7f1d2d") if red else LINE)])
    if card.wrap(W, BODY_H)[1] > BODY_H * 0.85:
        return [Paragraph(head, st["h3"]), *[f for b in blocks[1:] for f in _flow(b, st)]]
    return [card, Spacer(1, 7)]


def _cover_flow(parsed: Parsed) -> list:
    f, fb = fonts()
    out: list = []
    if parsed.emergency:
        white = colors.white
        kick = ParagraphStyle("ek", fontName=fb, fontSize=14, leading=17.5, textColor=white, spaceAfter=3)
        main = ParagraphStyle("em", fontName=fb, fontSize=12, leading=16.6, textColor=white, spaceAfter=5)
        rest = ParagraphStyle("er", fontName=f, fontSize=10.2, leading=14.2, textColor=colors.HexColor("#ffe4e4"))
        paras = [Paragraph("EMERGENCY", kick), Paragraph(parsed.emergency[0], main),
                 *[Paragraph(p, rest) for p in parsed.emergency[1:]]]
        out += [_box(paras, [("BACKGROUND", (0, 0), (-1, -1), RED), ("TOPPADDING", (0, 0), (-1, -1), 11),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 11), ("LEFTPADDING", (0, 0), (-1, -1), 14)]),
                Spacer(1, 9)]
    if parsed.callouts:
        line = ParagraphStyle("cl", fontName=f, fontSize=10, leading=14, textColor=INK2)
        rows = [[Dot(TONES[c.tone][2]), Paragraph(c.text, line)] for c in parsed.callouts]
        t = Table(rows, colWidths=[20, W - 20])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), CARD), ("BOX", (0, 0), (-1, -1), 0.6, LINE),
            ("ROUNDEDCORNERS", [6, 6, 6, 6]), ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE2),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, -1), 10),
            ("LEFTPADDING", (1, 0), (1, -1), 0), ("RIGHTPADDING", (0, 0), (0, -1), 0),
            ("RIGHTPADDING", (1, 0), (1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 4.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.6)]))
        out += [Paragraph("BEFORE YOU READ", ParagraphStyle("k", fontName=fb, fontSize=8.2, leading=10.5,
                                                            textColor=INK3, spaceAfter=4)), t, Spacer(1, 7)]
    if parsed.disclaimer:
        out.append(Paragraph(f"<i>{parsed.disclaimer}</i>", ParagraphStyle("d", fontName=f, fontSize=9,
                                                                            leading=12.4, textColor=INK3)))
    return out


def _story(parsed: Parsed) -> list:
    story: list = [NextPageTemplate("body"), *_cover_flow(parsed)]
    blocks = parsed.blocks + ([("h2", "Footnotes")] if parsed.footnotes else [])
    section, small, k = 0, False, 0
    st = _styles()
    while k < len(blocks):
        b = blocks[k]
        if b[0] == "h2":
            section += 1
            small = b[1].startswith(SMALL_SECTIONS)
            st = _styles(small)
            story.append(SectionHeading(section, b[1], st["h2"]))
            if b[1] == "Footnotes":
                story += [Paragraph(f'<font color="#e879f9"><b>{n}</b></font>&nbsp;&nbsp;&nbsp;{t}', st["note"])
                          for n, t in parsed.footnotes]
            k += 1
            continue
        if b[0] == "h3":
            end = k + 1
            while end < len(blocks) and blocks[end][0] not in ("h2", "h3"):
                end += 1
            story += _card(blocks[k:end], st)
            k = end
            continue
        story += _flow(b, st)
        k += 1
    return story + [Spacer(1, 6 * mm), EndHelix()]


def render(markdown: str, meta: Meta) -> bytes:
    """The report's Markdown as a designed A4 PDF."""
    parsed = parse(markdown)
    hero = Hero(meta, parsed.kicker)
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=TOP, bottomMargin=BOTTOM,
                          title=f"{parsed.kicker}: {meta.title}", author="Helix",
                          subject="Automated research synthesis of published literature, not medical advice")
    first_top = hero.bottom - 8 * mm
    first = Frame(M, BOTTOM, W, first_top - BOTTOM, id="first", leftPadding=0, rightPadding=0, topPadding=0,
                  bottomPadding=0)
    body = Frame(M, BOTTOM, W, BODY_H, id="body", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

    def on_first(c, d):
        _page_base(c, meta)
        hero.draw(c)

    doc.addPageTemplates([PageTemplate("first", [first], onPage=on_first),
                          PageTemplate("body", [body], onPage=_body_page(meta))])
    doc.build(_story(parsed), canvasmaker=_NumberedCanvas)
    return buf.getvalue()


def nice_date(iso: str | None) -> str:
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%B %Y')}"
