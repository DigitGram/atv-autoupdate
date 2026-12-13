#!/usr/bin/env python3
"""Fills or replaces translations in a .po file from a JSON table {msgid: msgstr}.

Usage: python3 tools/fill_po.py po/de.po table.json
Plural entries are skipped; edit those in the .po file directly.
"""
import json
import sys


def unquote(text):
	return text[1:-1].replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def quote(text):
	return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def main(path, table_path):
	with open(table_path) as fd:
		table = json.load(fd)
	blocks = open(path).read().split("\n\n")
	done = set()
	for index, block in enumerate(blocks):
		lines = block.split("\n")
		if any(line.startswith("msgid_plural") for line in lines):
			continue
		msgid, msgstr_at, current = "", None, None
		for number, line in enumerate(lines):
			if line.startswith("msgid "):
				current, msgid = "id", unquote(line[6:])
			elif line.startswith("msgstr "):
				current, msgstr_at = "str", number
			elif line.startswith('"') and current == "id":
				msgid += unquote(line)
		if msgid in table and msgstr_at is not None:
			blocks[index] = "\n".join(lines[:msgstr_at] + ["msgstr " + quote(table[msgid])])
			done.add(msgid)
	missing = set(table) - done
	if missing:
		sys.exit(f"Not found in {path}: {sorted(missing)}")
	with open(path, "w") as fd:
		fd.write("\n\n".join(blocks))


if __name__ == "__main__":
	main(*sys.argv[1:])
