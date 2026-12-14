#!/usr/bin/env python3
"""Paridad de recursos es/it de LazarilloOS (adaptado del test de AbueloOS
3.4.1, MIT): values-it debe tener exactamente las claves de values —ni
huérfanas que rompan el build ni huecos— y los mismos placeholders.
Un valor vacío solo vale si el español también está vacío (lock_subtitle).
Uso: python3 tools/language_resources_test.py
"""
from pathlib import Path
import collections
import re
import sys
import xml.etree.ElementTree as ET

RES = Path(__file__).resolve().parents[1] / "res"
TOKEN = re.compile(r"%(?:\d+\$)?[a-zA-Z%]|\\u[0-9A-Fa-f]{4}")


def catalogue(folder):
    result = {}
    for file in sorted(folder.glob("strings*.xml")):
        for node in ET.parse(file).getroot():
            if node.tag not in ("string", "string-array", "plurals"):
                continue
            key = (node.tag, node.attrib["name"])
            if key in result:
                raise ValueError(f"{file}: duplicate {key}")
            leaves = {}
            for pos, entry in enumerate(list(node) or [node]):
                value = "".join(entry.itertext()).strip()
                leaves[entry.get("quantity", pos)] = (
                    value, collections.Counter(TOKEN.findall(value)))
            result[key] = leaves
    return result


def main():
    default = catalogue(RES / "values")
    italian = catalogue(RES / "values-it")
    problems = []
    for key in sorted(set(default) | set(italian)):
        if key not in italian:
            problems.append(f"falta en values-it: {key}")
            continue
        if key not in default:
            problems.append(f"huérfana en values-it: {key}")
            continue
        for leaf in set(default[key]) | set(italian[key]):
            es = default[key].get(leaf, ("", collections.Counter()))
            it = italian[key].get(leaf, ("", collections.Counter()))
            if es[1] != it[1]:
                problems.append(f"placeholders distintos en {key}: {es[1]} != {it[1]}")
            if not it[0] and es[0]:
                problems.append(f"vacío en italiano: {key}")
    locales = (RES / "xml" / "locales_config.xml").read_text(encoding="utf-8")
    for code in ("es", "it"):
        if f'android:name="{code}"' not in locales:
            problems.append(f"locales_config.xml sin {code}")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"OK: {len(default)} claves es = {len(italian)} claves it "
          f"({len(italian) / len(default):.0%} de cobertura), placeholders a la par")
    return 0


if __name__ == "__main__":
    sys.exit(main())
