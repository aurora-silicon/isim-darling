#!/usr/bin/env python3
"""The generated host-library tables (src/startup/mldr/emu/hostlib/gen/) as a whole: mldr reads a row's name through its
offset into strtab, a person and hostlib-ppc-check.py read it in the row's comment, and emu_hl_find() needs sorted rows.
A merge or an edit by hand can make them differ, and nothing else would notice. Reads the sources, compiles nothing:

  python3 tests/mldr/test_hostlib_tables.py"""
import ast
import re
import unittest
from pathlib import Path

GEN = Path(__file__).resolve().parents[2] / "src/startup/mldr/emu/hostlib/gen"
STRING = r'"(?:[^"\\]|\\.)*"'
# Where a row has its name_off: after everything else, or before it
ROWS = {
    "type": re.compile(rf"\t(?:/\* \d+ \*/ )?\{{ .*, (\d+) \}}, // ({STRING})"),
    "field": re.compile(rf"\t\{{ .*, (\d+) \}}, // ({STRING})"),
    "func": re.compile(rf"\t\{{ (\d+), .*\}}, // ({STRING})"),
    "named": re.compile(rf"\t\{{ (\d+), .*\}}, // ({STRING})"),
}
EMPTY = re.compile(r"\t\{ 0(?:, (?:0|\{ 0(?:, 0)* \}))* \},")  # the one row of a table without any


def literal(text):
    return ast.literal_eval("b" + text.strip())


def read(text):
    """The string table, and {kind of table: [(name_off, the comment's name)]}; a line that is neither raises."""
    head, _, tail = text.partition("static const char strtab[] =\n")
    strings, end, _ = tail.partition(";\n")
    if not end:
        raise ValueError("no strtab")
    lines = strings.split("\n")
    if not all(re.fullmatch(rf"\t{STRING}", line) for line in lines):
        raise ValueError("strtab has a line that is not one string")
    tables = {}
    for kind, body in re.findall(r"^static const struct emu_hl_(\w+) \w+\[\] = \{\n(.*?)^\};", head, re.M | re.S):
        if kind not in ROWS:
            continue
        rows = tables.setdefault(kind, [])
        for line in body.splitlines():
            row = ROWS[kind].fullmatch(line)
            if row:
                rows.append((int(row[1]), literal(row[2])))
            elif not EMPTY.fullmatch(line):
                raise ValueError(f"not a row of {kind}: {line}")
    return b"".join(map(literal, lines)) + b"\0", tables


def wrong(text):
    """What is wrong with one generated file."""
    strtab, tables = read(text)
    out = [f"no table of {kind}" for kind in ROWS if kind not in tables]
    for kind, rows in tables.items():
        for off, name in rows:
            if off and strtab[off - 1:off] != b"\0" or strtab[off:off + len(name) + 1] != name + b"\0":
                out.append(f"{kind} {name.decode()}: {off} is not where strtab has it")
        if kind in ("func", "named"):
            names = [name for _, name in rows]
            out += [f"{kind} {b.decode()} comes after {a.decode()}" for a, b in zip(names, names[1:]) if a >= b]
    return out


class Tables(unittest.TestCase):
    def test_every_name_is_where_its_row_says(self):
        files = sorted(GEN.glob("*.c"))
        self.assertGreater(len(files), 20)
        for path in files:
            with self.subTest(path.name):
                self.assertEqual(wrong(path.read_text()), [])

    def test_a_wrong_table_is_noticed(self):
        good = (GEN / "gif.c").read_text()
        first, second = re.findall(rf"^\t\{{ \d+, .*\}}, // {STRING}$", good.partition("emu_hl_func ")[2], re.M)[:2]
        moved = re.sub(r"\d+", lambda m: str(int(m[0]) + 1), first, count=1)
        self.assertEqual(wrong(good), [])
        self.assertEqual(len(wrong(good.replace(first, moved))), 1)
        self.assertEqual(len(wrong(good.replace(f"{first}\n{second}", f"{second}\n{first}"))), 1)
        self.assertGreater(len(wrong(good.replace('\t"EGif', '\t"XEGif', 1))), 5)


if __name__ == "__main__":
    unittest.main()
