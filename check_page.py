"""Structural and consistency checks for the privacy policy page."""
import re
import sys
from html.parser import HTMLParser
from html import unescape

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
EMAIL = "alexfromakb@gmail.com"


class Checker(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
        self.ids = []
        self.hrefs = []
        self.text = {}
        self.cur = None
        self.h2 = {}
        self.blocks = {}
        self.counts = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a":
            self.hrefs.append(a.get("href", ""))
        if tag == "article":
            self.cur = a.get("id")
            self.text[self.cur] = []
            self.h2[self.cur] = []
            self.counts[self.cur] = {"p": 0, "li": 0, "tr": 0, "h3": 0}
        if tag == "section" and self.cur:
            self.blocks[a.get("id")] = {"p": 0, "li": 0, "tr": 0, "h3": 0, "h2": ""}
            self.cur_section = a.get("id")
        if self.cur and tag in self.counts[self.cur]:
            self.counts[self.cur][tag] += 1
            if tag != "h3" and hasattr(self, "cur_section"):
                self.blocks[self.cur_section][tag] += 1
        if tag not in VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack:
            self.errors.append(f"line {self.getpos()[0]}: closing </{tag}> with empty stack")
            return
        top, line = self.stack[-1]
        if top == tag:
            self.stack.pop()
        else:
            self.errors.append(f"line {self.getpos()[0]}: </{tag}> but open is <{top}> from line {line}")
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == tag:
                    del self.stack[i:]
                    break

    def handle_data(self, data):
        if self.cur is None or self.cur == "head":
            return
        t = data.strip()
        if not t:
            return
        self.text[self.cur].append(t)
        if re.match(r"^\d+\.\s", t):
            self.h2[self.cur].append(t)
        sec = getattr(self, "cur_section", None)
        if sec and sec in self.blocks and re.match(r"^\d+\.\s", t) and not self.blocks[sec]["h2"]:
            self.blocks[sec]["h2"] = t


def main(path):
    src = open(path, encoding="utf-8").read()
    c = Checker()
    c.feed(src)
    c.close()
    ok = True

    def report(name, passed, detail=""):
        nonlocal ok
        ok = ok and passed
        print(f"[{'OK' if passed else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))

    report("tags balanced", not c.errors and not c.stack, "; ".join(c.errors[:6]) or f"unclosed: {c.stack[:4]}")
    report("no template placeholders left", "{{" not in src and "}}" not in src)

    ru = [i for i in c.ids if i.startswith("ru-")]
    en = [i for i in c.ids if i.startswith("en-")]
    report("section ids match between languages", sorted(x[3:] for x in ru) == sorted(x[3:] for x in en) and len(ru) == 11, f"{len(ru)} ru / {len(en)} en")
    report("ids unique", len(c.ids) == len(set(c.ids)))

    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", src)
    report("only the intended email is present", bool(emails) and set(emails) == {EMAIL}, f"{len(emails)} occurrences, unique: {sorted(set(emails))}")
    report("email spelled right in mailto links", src.count("mailto:") == 5 and src.count(f"mailto:{EMAIL}") == 5, f"{src.count('mailto:')} mailto links")

    report("developer name present", src.count("Aleksandr Pokhilko") == 4, f"{src.count('Aleksandr Pokhilko')} occurrences")
    report("package id complete", src.count("ru.alexpokhilko.wheremypass") == 2)
    report("source link correct", "Djangist/WhereMyPass" in src and "WriteMyPass" not in src)

    for lang in ("ru", "en"):
        report(f"{lang}: counts", True, ", ".join(f"{k}={v}" for k, v in c.counts[lang].items()))
    for k in ("p", "li", "tr", "h3"):
        report(f"structure parity '{k}'", c.counts["ru"][k] == c.counts["en"][k], f"ru={c.counts['ru'][k]} en={c.counts['en'][k]}")

    ru_text = "\n".join(c.text.get("ru", []))
    en_text = "\n".join(c.text.get("en", []))
    report("word counts comparable", 0.75 < len(ru_text.split()) / max(1, len(en_text.split())) < 1.3, f"ru={len(ru_text.split())} en={len(en_text.split())} words")

    latin = sorted(set(re.findall(r"[A-Za-z][A-Za-z0-9'’.\-]*", ru_text)))
    print("     latin tokens in RU text:", " ".join(latin))
    cyr = sorted(set(re.findall(r"[А-Яа-яЁё]+", en_text)))
    print("     cyrillic tokens in EN text:", " ".join(cyr))

    facts = {
        "ru": ["25 декабря 2026", "до 20 предыдущих", "до 30 дней", "через 15 секунд", "через 30 секунд", "первые 5 символов", "90 дней", "младше 16 лет", "«Удалить навсегда»", "Безопасность паролей", "Вставить логин", "Поверх других окон"],
        "en": ["December 25, 2026", "up to 20 previous", "up to 30 days", "locks 15 seconds", "after 30 seconds", "first 5 characters", "90 days", "under 16", "Password security", "Capture login", "Display over other apps"],
    }
    for lang, needles in facts.items():
        t = ru_text if lang == "ru" else en_text
        missing = [n for n in needles if n not in t]
        report(f"{lang}: key facts present", not missing, f"missing: {missing}" if missing else f"{len(needles)} checked")

    for bad in ["California@", "28 days", "under 13", "WriteMyPass", "<div>test", "summary sell", "missing cases"]:
        report(f"no leftover '{bad}'", bad not in src)

    print("\nExternal links:")
    for h in sorted(set(c.hrefs)):
        if h.startswith("http"):
            print("   ", h)
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
