"""Read the questions of a PDF form (US-25 for PDFs), for a Form Reviewer to check.

Government forms are usually published as PDFs, not web pages. Most are
fillable: the fields are built into the file with their type, choices, length
and "required" flag, so they are read directly instead of guessed by OCR.

Three sources, best first:

1. Fillable fields (AcroForm), the structure the PDF itself declares.
2. XFA, Adobe's XML form description that IRS and many agencies embed
   alongside the fields. It carries the printed captions, the real labels,
   where the fillable fields only have machine names such as f1_01[0].
3. The page layout, for PDFs that are not fillable: blanks drawn as
   underscores, small square boxes and "Label:" followed by a line.

A scanned PDF (only images, no text) cannot be read this way and is refused
with an explanation; the reviewer can add its questions by hand. Every result
is a draft: it goes to the review queue like an extension import.

Only the blank form is read. No learner data is involved, and the server
never fetches anything: the reviewer uploads the file.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field as dataclass_field
from io import BytesIO
import re
import xml.etree.ElementTree as ET

MAX_BYTES = 4 * 1024 * 1024  # Vercel functions accept request bodies up to 4.5 MB.
MAX_PAGES = 60
MAX_QUESTIONS = 300
MAX_LABEL = 300
LONG_LABEL = 150
MAX_XFA_BYTES = 8 * 1024 * 1024

# Field flags (PDF 32000-1, tables 221, 226, 228, 230).
READ_ONLY, REQUIRED = 1 << 0, 1 << 1
MULTILINE, PASSWORD, FILE_SELECT, COMB = 1 << 12, 1 << 13, 1 << 20, 1 << 24
RADIO, PUSHBUTTON = 1 << 15, 1 << 16
# Annotation flags: hidden or not shown.
HIDDEN, NO_VIEW = 1 << 1, 1 << 5

BOX_GLYPHS = "☐□❏❑▢◻⬜"
MACHINE_NAME = re.compile(r"^(?:[a-z]{1,3}\d+(?:[_.-]\d+)*|text\s*\d+|check\s*box\s*\d+|field\s*\d+|untitled.*|undefined.*)$", re.I)


class PdfImportError(Exception):
    def __init__(self, code, message, status=422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass
class Question:
    page: int
    top: float
    left: float
    label: str
    input_type: str = "text"
    required: bool = False
    validation: dict = dataclass_field(default_factory=dict)
    label_source: str = "name"
    origin: object = None  # the fillable field it came from, if any


# ---------------------------------------------------------------- text helpers

def _squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def clean_label(text):
    """A short, readable question label from a caption or tooltip."""
    text = _squash(text).replace("’", "'")
    # Screen-reader spellings: "T I N" -> "TIN", "L L C" -> "LLC".
    text = re.sub(r"\b[A-Z](?: [A-Z]\b)+", lambda m: m.group(0).replace(" ", ""), text)
    # "Section 1., Enter First Name (Given Name)." -> "First Name (Given Name)"
    while True:
        stripped = re.sub(r"^(?:section|part|step|page|supplement)\s+[\w.-]+[.,:;]*\s*,?\s*", "", text, flags=re.I)
        if stripped == text:
            break
        text = stripped
    text = re.sub(r"^(?:please\s+)?(?:enter|type|provide|write|fill in)\s+(?:the\s+|your\s+)?(?=\w)", "", text, flags=re.I)
    text = re.sub(r"^(\d+[a-z]?)\s+(?=[A-Za-z])", r"\1. ", text)  # "1 Name" -> "1. Name"
    # Trailing instructions are not the question: "Name. An entry is required. (Use your legal name.)"
    while True:
        trimmed = re.sub(r"(?<=[.?!)])\s+(?:\([^()]*\)|an entry is required|this (?:field|entry) is required|"
                         r"see (?:the )?instructions[^.]*|required)\.?$", "", text, flags=re.I)
        if trimmed == text:
            break
        text = trimmed
    if len(text) > LONG_LABEL:
        # Keep the first sentence; the rest is explanation, not the question.
        match = re.search(r"^(.{10,}?[.?!:])\s", text)
        text = match.group(1) if match and len(match.group(1)) <= MAX_LABEL else text[:LONG_LABEL].rsplit(" ", 1)[0] + "…"
    text = re.sub(r"(?:\s*\$)+$", "", text).rstrip(" .:;,")  # "... by $500. $" -> "... by $500"
    return text[:1].upper() + text[1:] if text else ""


def meaningful(label):
    """A label a learner can read: at least one real word, not just "$" or "(c)"."""
    return bool(label) and bool(re.search(r"[A-Za-z]{2}", label)) and not MACHINE_NAME.match(label)


ITEM_MARKER = re.compile(r"^\(?\d{1,2}[a-z]?\)?\.?$|^\([a-z]\)$", re.I)
DANGLING = re.compile(r"\s+(?:whose|of|for|the|and|or|to|if|on|in|a|an|by|with|that|which)$", re.I)


def trim_dangling(text):
    while True:
        trimmed = DANGLING.sub("", text)
        if trimmed == text:
            return text
        text = trimmed


def readable_name(name):
    """A label from a field name such as "applicant.firstName[0]", or "" for machine names."""
    last = re.sub(r"\[\d+\]", "", name.split(".")[-1])
    words = _squash(re.sub(r"([a-z])([A-Z])", r"\1 \2", re.sub(r"[_\-]+", " ", last)))
    if not words or MACHINE_NAME.match(words) or not re.search(r"[A-Za-z]{3}", words):
        return ""
    return clean_label(words)


def says_required(text):
    return bool(re.search(r"\b(?:entry is required|is required|\(required\)|required field)\b", text or "", re.I))


def type_from_label(label):
    words = label.lower()
    if re.search(r"\be-?mail\b", words):
        return "email"
    if re.search(r"\b(?:phone|telephone|mobile|cell)\b", words):
        return "tel"
    if re.search(r"\b(?:date|mm/dd/yyyy|dd/mm/yyyy|d\.o\.b\.?|dob)\b", words) and not re.search(r"\bupdate", words):
        return "date"
    if re.search(r"\b(?:web\s?site|url)\b", words):
        return "url"
    return "text"


# ---------------------------------------------------------------- page text (pdfminer)

@dataclass
class Line:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


def _page_layout(data, page_count):
    """Text lines, horizontal rules and small square boxes on each page."""
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams, LTCurve, LTTextLine

    lines, rules, boxes = defaultdict(list), defaultdict(list), defaultdict(list)

    def walk(page_index, item):
        if isinstance(item, LTTextLine):
            text = _squash(item.get_text())
            if text:
                lines[page_index].append(Line(text, *item.bbox))
            return
        if isinstance(item, LTCurve):  # lines and rectangles are curves too
            x0, y0, x1, y1 = item.bbox
            width, height = x1 - x0, y1 - y0
            if width >= 40 and height <= 2.5:
                rules[page_index].append(Line("", x0, y0, x1, y1))
            elif 5 <= width <= 16 and 5 <= height <= 16 and abs(width - height) <= 2.5:
                boxes[page_index].append(Line("", x0, y0, x1, y1))
        for child in getattr(item, "__iter__", lambda: iter(()))():
            walk(page_index, child)

    try:
        for page_index, page in enumerate(extract_pages(BytesIO(data), laparams=LAParams(), maxpages=page_count)):
            for item in page:
                walk(page_index, item)
    except Exception:  # pdfminer cannot read every PDF pypdf can; labels then come from elsewhere.
        pass
    return lines, rules, boxes


def _overlaps_vertically(line, rect, slack=3):
    middle = (line.y0 + line.y1) / 2
    return rect[1] - slack <= middle <= rect[3] + slack


def text_left_of(rect, lines, reach=250, words_only=True):
    candidates = [l for l in lines if _overlaps_vertically(l, rect) and l.x1 <= rect[0] + 4 and rect[0] - l.x1 <= reach
                  and (not words_only or re.search(r"[A-Za-z]{2}", l.text))]
    return max(candidates, key=lambda l: l.x1, default=None)


def text_right_of(rect, lines, reach=40):
    candidates = [l for l in lines if _overlaps_vertically(l, rect) and l.x0 >= rect[2] - 2 and l.x0 - rect[2] <= reach]
    return min(candidates, key=lambda l: l.x0, default=None)


def text_above(rect, lines, reach=28):
    candidates = [l for l in lines if l.y0 >= rect[3] - 2 and l.y0 - rect[3] <= reach and l.x0 < rect[2] and l.x1 > rect[0]]
    return min(candidates, key=lambda l: (l.y0 - rect[3], abs(l.x0 - rect[0])), default=None)


def _usable(line):
    if not line:
        return ""
    text = re.sub(r"_{2,}|\.{4,}", " ", line.text)
    return clean_label(text) if re.search(r"[A-Za-z]{2}", text) else ""


# ---------------------------------------------------------------- XFA

@dataclass
class XfaField:
    kind: str
    caption: str = ""
    spoken: str = ""
    items: list = dataclass_field(default_factory=list)
    required: bool = False
    max_chars: int | None = None


def _xfa_template(root_dict):
    acro = root_dict.get("/AcroForm")
    xfa = acro.get_object().get("/XFA") if acro else None
    if xfa is None:
        return None
    xfa = xfa.get_object()
    if isinstance(xfa, list):
        parts = dict(zip([str(name) for name in xfa[0::2]], [part.get_object() for part in xfa[1::2]]))
        stream = parts.get("template")
        data = stream.get_data() if stream is not None else b""
    else:
        data = xfa.get_data()
    if not data or len(data) > MAX_XFA_BYTES:
        return None
    match = re.search(rb"<template[\s>].*?</template>", data, re.S)
    try:
        return ET.fromstring(match.group(0) if match else data)
    except ET.ParseError:
        return None


def xfa_fields(root_dict):
    """XFA fields keyed by the name a fillable field gets for them, e.g. "form1[0].Page1[0].name[0]"."""
    template = _xfa_template(root_dict)
    if template is None:
        return {}
    ns = template.tag[: template.tag.index("}") + 1] if template.tag.startswith("{") else ""
    containers = {f"{ns}{tag}" for tag in ("subform", "subformSet", "area", "exclGroup")}
    kinds = {"textEdit": "text", "numericEdit": "number", "dateTimeEdit": "date", "checkButton": "check",
             "choiceList": "choice", "signature": "signature", "button": "button", "imageEdit": "image",
             "passwordEdit": "text", "barcode": "button"}

    def text_of(element):
        return _squash("".join(element.itertext())) if element is not None else ""

    def describe(element):
        ui = element.find(f"{ns}ui")
        kind = "text"
        for child in list(ui) if ui is not None else []:
            name = child.tag.replace(ns, "")
            if name in kinds:
                kind = kinds[name]
                if name == "textEdit" and child.get("multiLine") == "1":
                    kind = "multiline"
        caption = text_of(element.find(f"{ns}caption/{ns}value"))
        assist = element.find(f"{ns}assist")
        spoken = (text_of(assist.find(f"{ns}speak")) or text_of(assist.find(f"{ns}toolTip"))) if assist is not None else ""
        items = [text_of(item) for item in (element.find(f"{ns}items") or []) if text_of(item)]
        validate = element.find(f"{ns}validate")
        text_value = element.find(f"{ns}value/{ns}text")
        max_chars = text_value.get("maxChars") if text_value is not None else None
        return XfaField(kind, caption, spoken, items, required=validate is not None and validate.get("nullTest") == "error",
                        max_chars=int(max_chars) if max_chars and max_chars.isdigit() else None)

    found = {}

    def walk(element, prefix, counters):
        for child in element:
            if child.tag not in containers and child.tag != f"{ns}field":
                continue
            name = child.get("name")
            if not name:  # unnamed containers do not appear in field names
                walk(child, prefix, counters)
                continue
            index = counters[name]
            counters[name] += 1
            path = f"{prefix}.{name}[{index}]" if prefix else f"{name}[{index}]"
            if child.tag == f"{ns}field":
                found[path] = describe(child)
            else:
                walk(child, path, Counter())

    walk(template, "", Counter())
    return found


# ---------------------------------------------------------------- fillable fields

@dataclass
class Widget:
    page: int
    rect: tuple
    on_state: str | None


@dataclass
class PdfField:
    name: str
    kind: str  # /Tx, /Btn, /Ch, /Sig
    flags: int
    tooltip: str
    options: list
    max_length: int | None
    widgets: list = dataclass_field(default_factory=list)


def _inherited(obj, key):
    seen = 0
    while obj is not None and seen < 32:
        if key in obj:
            return obj[key]
        parent = obj.get("/Parent")
        obj = parent.get_object() if parent is not None else None
        seen += 1
    return None


def _full_name(obj):
    parts, seen = [], 0
    while obj is not None and seen < 32:
        if "/T" in obj:
            parts.append(str(obj["/T"]))
        parent = obj.get("/Parent")
        obj = parent.get_object() if parent is not None else None
        seen += 1
    return ".".join(reversed(parts))


def _options(raw):
    values = []
    for option in raw or []:
        option = option.get_object() if hasattr(option, "get_object") else option
        if isinstance(option, list) and len(option) == 2:
            option = option[1]  # [export value, display text]
        text = _squash(str(option))
        if text and text not in values:
            values.append(text)
    return values


def fillable_fields(reader):
    fields = {}
    for page_index, page in enumerate(reader.pages):
        for annotation in page.get("/Annots") or []:
            widget = annotation.get_object()
            if widget.get("/Subtype") != "/Widget":
                continue
            if int(widget.get("/F", 0)) & (HIDDEN | NO_VIEW):
                continue
            name = _full_name(widget)
            kind = _inherited(widget, "/FT")
            if not name or kind is None:
                continue
            states = [str(key)[1:] for key in (widget.get("/AP", {}).get("/N", {}) or {}).keys() if str(key) != "/Off"]
            rect = tuple(sorted(float(v) for v in widget["/Rect"][0::2])) if "/Rect" in widget else (0, 0)
            rect_y = tuple(sorted(float(v) for v in widget["/Rect"][1::2])) if "/Rect" in widget else (0, 0)
            box = (rect[0], rect_y[0], rect[1], rect_y[1])
            entry = fields.get(name)
            if entry is None:
                max_length = _inherited(widget, "/MaxLen")
                entry = fields[name] = PdfField(
                    name=name, kind=str(kind), flags=int(_inherited(widget, "/Ff") or 0),
                    tooltip=_squash(str(_inherited(widget, "/TU") or "")), options=_options(_inherited(widget, "/Opt")),
                    max_length=int(max_length) if max_length else None,
                )
            entry.widgets.append(Widget(page_index, box, states[0] if states else None))
    return list(fields.values())


def _base(name):
    return re.sub(r"\[\d+\]$", "", name)


def _xfa_for(name, xfa):
    return xfa.get(name)


def _nearby_label(field, lines, option=False):
    widget = field.widgets[0]
    page_lines = lines.get(widget.page, [])
    if field.kind == "/Btn":
        return _usable(text_right_of(widget.rect, page_lines)) or ("" if option else _usable(text_left_of(widget.rect, page_lines, reach=120)))
    left = text_left_of(widget.rect, page_lines, reach=450)
    return (_usable(left) if left and widget.rect[0] - left.x1 <= 120 else "") \
        or _usable(text_above(widget.rect, page_lines)) or _usable(left)


def _label_for(field, xfa_info, lines, option=False):
    """(label, source) for one fillable field; for an option of a group, printed text wins over spoken text."""
    sources = [(xfa_info.caption if xfa_info else "", "xfa")]
    if option:
        sources.append((_nearby_label(field, lines, option=True), "nearby"))
    sources += [(xfa_info.spoken if xfa_info else "", "xfa"), (field.tooltip, "tooltip")]
    for text, source in sources:
        label = clean_label(text) if source != "nearby" else text
        if meaningful(label):
            return label, source
    nearby = "" if option else _nearby_label(field, lines)
    if nearby:
        return nearby, "nearby"
    name = readable_name(field.name)
    return (name, "name") if name else ("", "none")


def _group_label(members, first, page_lines):
    """The question above a set of boxes ("3a Check the appropriate box..."), else its item marker."""
    span = (min(m.widgets[0].rect[0] for m in members), first.rect[1], max(m.widgets[0].rect[2] for m in members), first.rect[3])
    above = sorted((l for l in page_lines if span[3] - 2 <= l.y0 <= span[3] + 30 and l.x0 < span[2] and l.x1 > span[0] - 30),
                   key=lambda l: -l.y0)
    asking = [l for l in above if re.search(r"\b(?:check|select|choose|mark|tick)\b", l.text, re.I)]
    if asking:
        start = above.index(asking[0])
        text = " ".join(l.text for l in above[start:start + 2] if re.search(r"[A-Za-z]{3}", l.text))
        text = re.sub(r"^(.*?[.?!])\s+[^.?!]{1,40}$", r"\1", _squash(text))  # drop an unfinished last fragment
        return trim_dangling(clean_label(text))
    marker = text_left_of(first.rect, page_lines, reach=30, words_only=False)
    if marker and ITEM_MARKER.match(marker.text.strip()):
        return f"{marker.text.strip()} Choose one"
    return ""


def strip_shared_prefixes(questions):
    """Drop a section title that starts many labels ("Employee Information and Attestation. ...")."""
    prefixes = Counter(m.group(1) for q in questions if (m := re.match(r"^(.{8,80}?\.)\s+\S", q.label)))
    for question in questions:
        for prefix, count in prefixes.items():
            if count >= 3 and question.label.startswith(prefix) and len(question.label) > len(prefix) + 3:
                question.label = clean_label(question.label[len(prefix):])
                break


def questions_from_fields(fields, xfa, lines):
    questions, skipped = [], []
    groups = defaultdict(list)
    for field in fields:
        if field.kind == "/Btn" and not field.flags & (RADIO | PUSHBUTTON) and len(field.widgets) == 1:
            groups[_base(field.name)].append(field)
    # Same-named checkboxes with different "on" values act as one "choose one" question (IRS line 3a).
    grouped = {name: members for name, members in groups.items()
               if len(members) >= 2 and len({m.widgets[0].on_state for m in members}) == len(members)}
    in_group = {id(m) for members in grouped.values() for m in members}
    handled_groups = set()

    for field in fields:
        info = _xfa_for(field.name, xfa)
        widget = min(field.widgets, key=lambda w: (w.page, -w.rect[3], w.rect[0]))
        where = (widget.page, -widget.rect[3], widget.rect[0])
        if id(field) in in_group:
            base = _base(field.name)
            if base in handled_groups:
                continue
            handled_groups.add(base)
            members = grouped[base]
            options = []
            for member in members:
                option, _ = _label_for(member, _xfa_for(member.name, xfa), lines, option=True)
                option = re.sub(r"^\d{1,2}[a-z]?\.\s+", "", option)  # "3a. Other" -> "Other"
                options.append(option or member.widgets[0].on_state or f"Option {len(options) + 1}")
            first = min((m.widgets[0] for m in members), key=lambda w: (w.page, -w.rect[3], w.rect[0]))
            label = _group_label(members, first, lines.get(first.page, []))
            options = list(dict.fromkeys(options))
            if len(options) < 2:
                continue
            questions.append(Question(first.page, -first.rect[3], first.rect[0], label or "Choose one",
                                      "select", any(m.flags & REQUIRED for m in members),
                                      {"allowedValues": options}, "nearby" if label else "none"))
            continue

        kind = field.kind
        if field.flags & READ_ONLY:
            skipped.append({"name": field.name, "reason": "read-only (the form fills it in)"})
            continue
        if kind == "/Sig" or (info and info.kind == "signature"):
            skipped.append({"name": field.name, "reason": "signature"})
            continue
        if kind == "/Btn" and field.flags & PUSHBUTTON or (info and info.kind in ("button", "image")):
            continue  # Print, Clear and similar buttons are not questions
        if kind == "/Tx" and field.flags & FILE_SELECT:
            skipped.append({"name": field.name, "reason": "file upload"})
            continue

        label, source = _label_for(field, info, lines)
        required = bool(field.flags & REQUIRED) or bool(info and info.required) or says_required(info.caption if info else field.tooltip)
        validation = {}
        if kind == "/Btn" and field.flags & RADIO:
            states = list(dict.fromkeys(w.on_state for w in field.widgets if w.on_state))
            if info and len(info.items) == len(states):
                states = info.items
            elif states and all(re.fullmatch(r"\d+|[A-Z]?\d*", s) for s in states):
                # Numbered states: name each option by the text printed next to its button.
                named = [_usable(text_right_of(w.rect, lines.get(w.page, []))) for w in field.widgets if w.on_state]
                if all(named) and len(set(named)) == len(named):
                    states = named
            if len(states) < 2:
                input_type, validation = "checkbox", {}
            else:
                input_type, validation = "select", {"allowedValues": states}
        elif kind == "/Btn":
            input_type = "checkbox"
        elif kind == "/Ch":
            options = field.options or (info.items if info else [])
            input_type, validation = ("select", {"allowedValues": options}) if options else ("text", {})
        else:
            if field.flags & MULTILINE or (info and info.kind == "multiline"):
                input_type = "textarea"
            elif info and info.caption.strip() == "$":
                input_type = "number"  # an amount of money
            elif info and info.kind in ("number", "date"):
                input_type = info.kind
            else:
                input_type = type_from_label(label)
            length = field.max_length or (info.max_chars if info else None)
            if length and input_type in ("text", "textarea", "email", "tel", "url"):
                validation = {"maxLength": int(length)}
        if not label:
            label, source = "", "none"
        questions.append(Question(*where, label=label, input_type=input_type, required=required,
                                  validation=validation, label_source=source, origin=field))
    prefixes = Counter(m.group(1).rstrip(".") for q in questions if (m := re.match(r"^(.{8,80}?\.)\s+\S", q.label)))
    titles = {prefix for prefix, count in prefixes.items() if count >= 3}
    strip_shared_prefixes(questions)
    for question in questions:
        # Only the section title: the words printed beside the field say more.
        if question.label in titles and question.origin is not None:
            nearby = _nearby_label(question.origin, lines)
            if nearby and nearby not in titles:
                question.label, question.label_source = nearby, "nearby"
    return questions, skipped


# ---------------------------------------------------------------- page layout (not fillable)

def questions_from_layout(lines, rules, boxes):
    questions = []
    for page, page_lines in lines.items():
        used_rules = set()
        for line in page_lines:
            # "Name ________  Date ______": one question per blank.
            if re.search(r"_{4,}", line.text):
                parts = re.split(r"_{4,}", line.text)
                for index, before in enumerate(parts[:-1]):
                    label = clean_label(before)
                    if not label and index == 0:
                        label = _usable(text_above((line.x0, line.y0, line.x1, line.y1), page_lines, reach=20))
                    if label and re.search(r"[A-Za-z]{2}", label):
                        questions.append(Question(page, -line.y1, line.x0 + index, label, type_from_label(label),
                                                  says_required(before), {}, "layout"))
                continue
            # "☐ Yes ☐ No" written with box characters.
            if any(glyph in line.text for glyph in BOX_GLYPHS):
                head, *choices = re.split(f"[{BOX_GLYPHS}]", line.text)
                options = [clean_label(c) for c in choices if clean_label(c)]
                label = clean_label(head) or _usable(text_above((line.x0, line.y0, line.x1, line.y1), page_lines, reach=20))
                if len(options) >= 2:
                    questions.append(Question(page, -line.y1, line.x0, label or "Choose one", "select", False,
                                              {"allowedValues": list(dict.fromkeys(options))}, "layout"))
                elif options:
                    questions.append(Question(page, -line.y1, line.x0, options[0], "checkbox", False, {}, "layout"))
                continue
            # "Label:" with a drawn line beside or just under it.
            if line.text.endswith(":") and len(line.text) <= 80:
                for index, rule in enumerate(rules.get(page, [])):
                    beside = _overlaps_vertically(line, (rule.x0, rule.y0 - 4, rule.x1, rule.y1 + 10)) and 0 <= rule.x0 - line.x1 <= 30
                    under = 0 <= line.y0 - rule.y1 <= 20 and rule.x0 <= line.x0 + 10 and rule.x1 > line.x1
                    if index not in used_rules and (beside or under):
                        used_rules.add(index)
                        label = clean_label(line.text)
                        questions.append(Question(page, -line.y1, line.x0, label, type_from_label(label), False, {}, "layout"))
                        break
        # Drawn square boxes with their text beside them.
        for box in boxes.get(page, []):
            option = _usable(text_right_of((box.x0, box.y0, box.x1, box.y1), page_lines))
            if option:
                questions.append(Question(page, -box.y1, box.x0, option, "checkbox", False, {}, "layout"))
    return questions


# ---------------------------------------------------------------- entry point

def _title(reader, filename):
    try:
        title = _squash(str((reader.metadata or {}).get("/Title") or ""))
    except Exception:
        title = ""
    if not title or MACHINE_NAME.match(title) or title.lower().endswith((".pdf", ".doc", ".docx")):
        title = re.sub(r"[_-]+", " ", re.sub(r"\.pdf$", "", filename or "", flags=re.I)).strip()
    return (title or "Imported PDF form")[:200]


def read_pdf(data, filename=""):
    """{title, fields (in the extension import format), report} for a PDF form."""
    from pypdf import PdfReader

    if len(data) > MAX_BYTES:
        raise PdfImportError("PDF_TOO_LARGE", "The PDF is larger than 4 MB. Upload a smaller copy of the form.", 413)
    if b"%PDF-" not in data[:1024]:
        raise PdfImportError("NOT_A_PDF", "This file is not a PDF.", 400)
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise PdfImportError("ENCRYPTED_PDF", "This PDF is password-protected, so its questions cannot be read.")
        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            raise PdfImportError("TOO_MANY_PAGES", f"This PDF has {page_count} pages; forms of up to {MAX_PAGES} pages can be imported.")
        root = reader.trailer["/Root"].get_object()
        fields = fillable_fields(reader)
        xfa = xfa_fields(root)
        title = _title(reader, filename)
    except PdfImportError:
        raise
    except Exception:
        raise PdfImportError("UNREADABLE_PDF", "This PDF could not be read. It may be damaged; try downloading it again.") from None

    lines, rules, boxes = _page_layout(data, page_count)
    skipped = []
    if fields:
        method = "fillable"
        questions, skipped = questions_from_fields(fields, xfa, lines)
    else:
        method = "layout"
        questions = questions_from_layout(lines, rules, boxes)
    if not questions:
        if not any(lines.values()):
            raise PdfImportError(
                "SCANNED_PDF",
                "This PDF is a scanned image, so it has no fillable fields or text to read. "
                "Import a fillable version if the agency publishes one, or add the questions by hand.",
            )
        raise PdfImportError("NO_QUESTIONS_FOUND", "No form questions were found in this PDF. Add them by hand after importing another copy.")

    questions.sort(key=lambda q: (q.page, round(q.top / 4), q.left))
    unique, seen = [], set()
    for question in questions:
        key = (question.label.lower(), question.input_type, question.page, round(question.top))
        if question.label and key in seen:
            continue
        seen.add(key)
        unique.append(question)
    unique = unique[:MAX_QUESTIONS]
    for number, question in enumerate(unique, start=1):
        if not question.label:
            question.label = f"Question {number}"

    return {
        "title": title,
        "fields": [
            {"position": number, "label": q.label[:MAX_LABEL], "input_type": q.input_type,
             "required": q.required, "validation": q.validation}
            for number, q in enumerate(unique, start=1)
        ],
        "report": {
            "method": method,
            "pages": page_count,
            "questions": len(unique),
            "xfa": bool(xfa),
            "labelSources": dict(Counter(q.label_source for q in unique)),
            "unlabelled": sum(1 for q in unique if q.label_source == "none"),
            "skipped": skipped[:20],
            "skippedCount": len(skipped),
        },
    }
