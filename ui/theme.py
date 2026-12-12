"""Shared dark desktop tokens and native ttk component styles."""
from tkinter import ttk, font

from PIL import Image, ImageDraw, ImageTk

FONT_FAMILY = "Microsoft YaHei UI"
FONT_SIZE = 10
FONT_SIZE_SMALL = 9
COLOR_BG = "#111722"
COLOR_CARD_BG = "#192332"
COLOR_BORDER = "#2b3a50"
COLOR_BUTTON = "#25344b"
COLOR_HOVER = "#344964"
COLOR_SELECTED = "#244568"
COLOR_PRIMARY = "#a8ceff"
COLOR_SUCCESS = "#95dfbd"
COLOR_DANGER = "#ffafb8"
COLOR_TEXT = "#edf4ff"
COLOR_TEXT_SECONDARY = "#a8b8cf"


def setup_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    base = (FONT_FAMILY, FONT_SIZE)
    small = (FONT_FAMILY, FONT_SIZE_SMALL)
    style.configure(".", font=base, background=COLOR_BG, foreground=COLOR_TEXT,
                    bordercolor=COLOR_BORDER, lightcolor=COLOR_BORDER,
                    darkcolor=COLOR_BORDER, troughcolor=COLOR_BG, focuscolor=COLOR_PRIMARY)
    style.configure("TNotebook", borderwidth=0, tabmargins=(0, 0, 0, 0),
                    bordercolor=COLOR_BG, lightcolor=COLOR_BG, darkcolor=COLOR_BG)
    # Omit clam's beveled tab element; keep native focus and label elements.
    style.layout("TNotebook.Tab", [("Notebook.padding", {"sticky": "nswe", "children": [
        ("Notebook.focus", {"sticky": "nswe", "children": [
            ("Notebook.label", {"sticky": "nswe"})]})]})])
    style.configure("TNotebook.Tab", padding=(11, 7), background=COLOR_BG,
                    foreground=COLOR_TEXT_SECONDARY, borderwidth=0,
                    lightcolor=COLOR_BG, darkcolor=COLOR_BG)
    style.map("TNotebook.Tab", background=[("selected", COLOR_CARD_BG), ("active", COLOR_BUTTON)],
              foreground=[("selected", COLOR_TEXT), ("active", COLOR_TEXT)],
              lightcolor=[("selected", COLOR_CARD_BG)], darkcolor=[("selected", COLOR_CARD_BG)],
              expand=[("selected", (0, 0, 0, 0)), ("!selected", (0, 0, 0, 0))], padding=[])
    style.configure("TLabel", padding=0)
    style.configure("Card.TFrame", background=COLOR_CARD_BG)
    style.configure("Card.TLabel", background=COLOR_CARD_BG)
    style.configure("Detail.Card.TLabel", font=small, foreground=COLOR_TEXT_SECONDARY)
    style.configure("Summary.Card.TLabel", foreground=COLOR_PRIMARY, font=base + ("bold",))
    style.configure("Hero.Card.TLabel", foreground=COLOR_TEXT, font=(FONT_FAMILY, 16, "bold"))
    style.configure("Hero.TLabel", foreground=COLOR_TEXT, font=(FONT_FAMILY, 16, "bold"))
    style.configure("Muted.TLabel", font=small, foreground=COLOR_TEXT_SECONDARY)
    style.configure("Summary.TLabel", font=base + ("bold",), foreground=COLOR_PRIMARY)
    style.configure("TButton", font=small, width=0, padding=(9, 4), borderwidth=1,
                    background=COLOR_BUTTON, relief="flat", lightcolor=COLOR_BUTTON,
                    darkcolor=COLOR_BUTTON, bordercolor=COLOR_BUTTON)
    style.map("TButton", background=[("disabled", COLOR_CARD_BG), ("pressed", COLOR_SELECTED),
                                     ("active", COLOR_HOVER)],
              bordercolor=[("focus", COLOR_PRIMARY), ("!focus", COLOR_BUTTON)],
              foreground=[("disabled", "#73839a")],
              lightcolor=[("focus", COLOR_PRIMARY), ("!focus", COLOR_BUTTON)],
              darkcolor=[("focus", COLOR_PRIMARY), ("!focus", COLOR_BUTTON)])
    style.configure("Primary.TButton", background=COLOR_SELECTED, foreground=COLOR_PRIMARY)
    style.configure("Danger.TButton", foreground=COLOR_DANGER)
    style.configure("Subtle.TButton", background=COLOR_BG, foreground=COLOR_TEXT_SECONDARY)
    row_height = font.Font(root=root, font=base).metrics("linespace") + 6
    style.configure("Treeview", font=base, rowheight=row_height, borderwidth=0,
                    background=COLOR_CARD_BG, fieldbackground=COLOR_CARD_BG)
    style.configure("Treeview.Heading", font=small + ("bold",), padding=(6, 6),
                    background=COLOR_BUTTON, relief="flat", borderwidth=0,
                    lightcolor=COLOR_BUTTON, darkcolor=COLOR_BUTTON)
    style.map("Treeview", background=[("selected", COLOR_SELECTED)],
              foreground=[("selected", COLOR_TEXT)], bordercolor=[("focus", COLOR_PRIMARY)])
    style.map("Treeview.Heading", background=[("active", COLOR_HOVER)])
    style.configure("TEntry", fieldbackground=COLOR_CARD_BG, padding=(6, 4),
                    insertcolor=COLOR_TEXT, selectbackground=COLOR_SELECTED,
                    selectforeground=COLOR_TEXT)
    style.map("TEntry", fieldbackground=[("readonly", COLOR_CARD_BG)],
              bordercolor=[("focus", COLOR_PRIMARY)], lightcolor=[("focus", COLOR_PRIMARY)],
              darkcolor=[("focus", COLOR_PRIMARY)])
    for direction in ("Vertical", "Horizontal"):
        style.configure(direction + ".TScrollbar", arrowsize=11, background=COLOR_BUTTON,
                        arrowcolor=COLOR_TEXT_SECONDARY, relief="flat", borderwidth=0)
        style.map(direction + ".TScrollbar", background=[("active", COLOR_HOVER)])
    # Keep the dark layout and use the alt theme's checkmark indicator.
    style.element_create("Checkmark.indicator", "from", "alt", "Checkbutton.indicator")
    checkbox_layout = style.layout("TCheckbutton")
    checkbox_parts = checkbox_layout[0][1]["children"]
    checkbox_parts[0] = ("Checkmark.indicator", checkbox_parts[0][1])
    style.layout("TCheckbutton", checkbox_layout)
    style.configure("TCheckbutton", indicatorcolor=COLOR_BUTTON, bordercolor=COLOR_TEXT_SECONDARY,
                    lightcolor=COLOR_TEXT_SECONDARY, shadecolor=COLOR_TEXT_SECONDARY)
    style.map("TCheckbutton", indicatorcolor=[("selected", COLOR_SELECTED)],
              background=[("active", COLOR_BUTTON)], foreground=[("disabled", "#73839a")])
    style.configure("Card.TCheckbutton", background=COLOR_CARD_BG)
    style.layout("Preset.TRadiobutton", [("Radiobutton.padding", {"sticky": "nswe", "children": [
        ("Radiobutton.focus", {"sticky": "nswe", "children": [
            ("Radiobutton.label", {"sticky": "nswe"})]})]})])
    style.configure("Preset.TRadiobutton", font=small, padding=(8, 4),
                    background=COLOR_BUTTON, foreground=COLOR_TEXT_SECONDARY,
                    focuscolor=COLOR_PRIMARY)
    style.map("Preset.TRadiobutton", background=[("selected", COLOR_SELECTED), ("active", COLOR_HOVER)],
              foreground=[("selected", COLOR_PRIMARY), ("active", COLOR_TEXT)])
    style.map("TEntry", bordercolor=[("invalid", COLOR_DANGER), ("focus", COLOR_PRIMARY)])
    style.configure("TSeparator", background=COLOR_BORDER)
    return style


def make_tab_icons(root):
    """Draw a small consistent outline set locally, with no font glyph dependency."""
    size = max(14, round(14 * float(root.tk.call("tk", "scaling")) / (96 / 72)))
    images = []
    for name in ("today", "history", "manage", "settings"):
        image = Image.new("RGBA", (56, 56))
        draw = ImageDraw.Draw(image)
        color = COLOR_TEXT_SECONDARY
        if name == "today":
            for x, y in ((9, 33), (23, 21), (37, 9)):
                draw.rounded_rectangle((x, y, x + 9, 47), radius=2, outline=color, width=4)
        elif name == "history":
            draw.rounded_rectangle((7, 12, 49, 48), radius=5, outline=color, width=4)
            draw.line((7, 24, 49, 24), fill=color, width=4)
            draw.line((18, 6, 18, 18), fill=color, width=4)
            draw.line((38, 6, 38, 18), fill=color, width=4)
            for x in (18, 28, 38):
                draw.line((x, 34, x, 39), fill=color, width=4)
        elif name == "manage":
            for x in (7, 32):
                for y in (7, 32):
                    draw.rounded_rectangle((x, y, x + 17, y + 17), radius=3,
                                           outline=color, width=4)
        else:
            for x, y in ((14, 19), (28, 36), (42, 23)):
                draw.line((x, 8, x, 48), fill=color, width=4)
                draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=COLOR_BG,
                             outline=color, width=4)
        images.append(ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS), master=root))
    return images
