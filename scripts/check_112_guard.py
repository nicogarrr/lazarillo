#!/usr/bin/env python3
"""Guarda estatica del 112: la app solo puede abrir el marcador (ACTION_DIAL).

Comprueba, sin compilar Android:
  * SosActivity usa TelecomHelper.dialOnly(..., "112") y no placeDirectCall.
  * TelecomHelper.placeDirectCall degrada los numeros de emergencia a dialOnly
    antes de cualquier ACTION_CALL/TelecomManager.placeCall.
  * TelecomHelper.dialOnly usa ACTION_DIAL y nunca ACTION_CALL/placeCall.
  * Ningun fuente Java de apps/ pone 112 junto a ACTION_CALL/placeCall.

No sustituye a los tests de Robolectric ni a una prueba en movil real: es una
guarda barata para que una regresion evidente no llegue al repositorio.
"""
from pathlib import Path
import re
import sys

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
APPS = ROOT / "apps"
TELECOM = APPS / "lazarilloos" / "src" / "org" / "lazarillo" / "os" / "TelecomHelper.java"
SOS = APPS / "lazarilloos" / "src" / "org" / "lazarillo" / "os" / "SosActivity.java"

bad = []


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        bad.append(f"{path}: no se pudo leer ({exc})")
        return ""


def method_body(text: str, signature: str) -> str:
    """Devuelve el cuerpo de un metodo por su firma (llaves equilibradas)."""
    i = text.find(signature)
    if i < 0:
        return ""
    start = text.find("{", i)
    if start < 0:
        return ""
    depth = 0
    for j in range(start, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[start : j + 1]
    return ""


def check_telecom() -> None:
    text = read(TELECOM)
    if not text:
        return
    dial = method_body(text, "public static void dialOnly")
    direct = method_body(text, "public static void placeDirectCall")
    if not dial:
        bad.append(f"{TELECOM}: no se encontro dialOnly")
        return
    if not direct:
        bad.append(f"{TELECOM}: no se encontro placeDirectCall")
        return
    if "Intent.ACTION_DIAL" not in dial:
        bad.append(f"{TELECOM}: dialOnly debe usar Intent.ACTION_DIAL")
    if "Intent.ACTION_CALL" in dial or "placeCall" in dial:
        bad.append(f"{TELECOM}: dialOnly NO puede iniciar una llamada")
    if "esNumeroEmergencia" not in direct:
        bad.append(
            f"{TELECOM}: placeDirectCall debe comprobar esNumeroEmergencia "
            "antes de llamar"
        )
    if "dialOnly" not in direct:
        bad.append(
            f"{TELECOM}: placeDirectCall debe degradar emergencias a dialOnly"
        )
    guard_at = direct.find("esNumeroEmergencia")
    call_at = max(direct.find("Intent.ACTION_CALL"), direct.find("placeCall"))
    if guard_at >= 0 and call_at >= 0 and guard_at > call_at:
        bad.append(
            f"{TELECOM}: la guarda de emergencia debe ir ANTES de ACTION_CALL/placeCall"
        )


def check_sos() -> None:
    text = read(SOS)
    if not text:
        return
    if 'TelecomHelper.dialOnly(SosActivity.this, "112")' not in text:
        bad.append(
            f"{SOS}: el boton 112 debe usar TelecomHelper.dialOnly(..., \"112\")"
        )
    for n, line in enumerate(text.splitlines(), 1):
        if "112" not in line:
            continue
        low = line.lower()
        if "placedirectcall" in low or "action_call" in low or "placecall" in low:
            bad.append(f"{SOS}:{n}: el 112 no puede usar llamada automatica: {line.strip()}")
        # Comentarios que digan "112 automatico" se permiten solo si niegan
        # ("nunca", "no", "solo"). La regla dura es el codigo de arriba.


def check_all_java() -> None:
    if not APPS.exists():
        return
    for path in APPS.rglob("*.java"):
        text = read(path)
        if not text:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if "112" not in line:
                continue
            low = line.lower()
            if "action_call" in low or "placecall" in low:
                bad.append(
                    f"{path.relative_to(ROOT)}:{n}: 112 junto a llamada automatica: "
                    f"{line.strip()}"
                )


def check_doc() -> None:
    doc = ROOT / "docs" / "EMERGENCIAS-112.md"
    try:
        text = doc.read_text(encoding="utf-8")
    except OSError:
        return
    low = text.lower()
    if "no hay llamada autom" not in low and "no hay llamada automatica" not in low:
        bad.append(f"{doc}: falta la declaracion explicita de que NO hay llamada automatica")
    if "action_dial" not in low:
        bad.append(f"{doc}: falta la referencia a ACTION_DIAL como unico camino")


def main() -> int:
    check_telecom()
    check_sos()
    check_all_java()
    check_doc()
    if bad:
        print("FALLO: guarda del 112", file=sys.stderr)
        for item in bad:
            print(f" - {item}", file=sys.stderr)
        return 1
    print("112: solo ACTION_DIAL manual; sin llamada automatica")
    return 0


if __name__ == "__main__":
    sys.exit(main())
