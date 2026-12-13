#!/usr/bin/env python3
"""Genera anchor_node.h transcribiendo MECANICAMENTE el cuerpo de anchor.ino.

Las unicas transformaciones (listadas aqui, revisables) adaptan el entorno
Arduino al nodo emulado; la logica queda caracter a caracter:
  DW3000.            -> radio.
  millis()           -> (unsigned long)t_ms
  Serial.            -> ser.
  ESP.restart()      -> on_restart()
  delayMicroseconds(x) -> advance_us(x)
  delay(x)           -> advance_us((x)*1000)

Robustez (carril 8):
  - Las transformaciones NO tocan comentarios ni literales: se buscan sobre
    una copia enmascarada (extract_core.mask_comments_and_literals) y se
    aplican sobre el texto original por posicion. Antes un "millis()" o
    "DW3000." dentro de un string o comentario tambien se reescribia.
  - El emparejado de llaves ignora comentarios/literales/raw strings.
  - El estado global del sketch (variables + struct AnchorStats) se EXTRAE
    VERBATIM del propio sketch como en extract_core (inicializadores
    incluidos): antes era una copia a mano que podia quedar desfasada en
    silencio (p.ej. un valor inicial cambiado en anchor.ino no llegaba al
    emulador). `static` se quita SOLO de la primera linea (la firma), nunca
    de posibles statics locales del cuerpo.
  - ID_PONG se extrae con su inicializador; los harness del emulador lo
    sobrescriben por nodo tras construirlo (verificado en scenarios.cpp,
    multitag.cpp, emu_fall*.cpp). En el sketch es `static const int`
    (una sola ancla por placa); en el nodo emulado se quita el `const`
    para poder sobrescribirlo por nodo, sin cambiar el valor inicial.

Uso: gen_anchor_node.py <anchor.ino> <out.h>
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from extract_core import mask_comments_and_literals, match_brace

src = open(sys.argv[1]).read()
masked = mask_comments_and_literals(src)

FUNCS = ["deltaTs40", "parseFrameHeader", "isValidPeerSender", "setStage", "manageActivity", "handleStage0_AwaitRanging",
         "handleStage1_SendResponse", "handleStage2_AwaitSecondResponse",
         "handleStage3_SendInfo", "handleStage4_Cleanup", "handleUnknownStage",
         "resetToStage0", "printPerformanceStats", "reInitRadio"]

# Estado global del sketch extraido verbatim (nombre -> regex de su linea).
# Si una declaracion desaparece del sketch, la generacion FALLA (fail-loud).
STATE_DECLS = [
    r"static int rx_status\s*;",
    r"static const int ID_PONG\s*=\s*\d+\s*;",
    r"static const long long MAX_DELTA_TS40\s*=\s*\d+LL\s*;",  # deltaTs40 lo usa
    r"static int curr_stage\s*=\s*\d+\s*;",
    r"static unsigned long stage_entered_ms\s*=\s*\d+\s*;",
    r"static int t_roundB\s*=\s*\d+\s*;",
    r"static int t_replyB\s*=\s*\d+\s*;",
    r"static long long rx\s*=\s*\d+\s*;",
    r"static long long tx\s*=\s*\d+\s*;",
    r"unsigned long lastSuccessfulActivityTime\s*=\s*\d+\s*;",
    r"unsigned long lastDebugOutput\s*=\s*\d+\s*;",
    r"const unsigned long ANCHOR_RECOVER_TIMEOUT_MS\s*=\s*\d+\s*;",
    r"const unsigned long DEBUG_INTERVAL_MS\s*=\s*\d+\s*;",
    r"const unsigned long STAGE_TIMEOUT_MS\s*=\s*\d+\s*;",
    r"const unsigned long RESPONSE_DELAY_US\s*=\s*\d+\s*;",
    r"const int SILENCE_REARM_LIMIT\s*=\s*\d+\s*;",
    r"static int consecutive_silences\s*=\s*\d+\s*;",
    # La maquina de mantenimiento NO se transcribe (los escenarios del
    # emulador no abren sesiones MAINT), pero manageActivity transcribe su
    # guarda de propiedad exclusiva, que referencia maint_stage. Se extrae
    # el estado para que la transcripcion siga siendo verbatim.
    r"static int maint_stage\s*=\s*\d+\s*;",
    r"static long long rx_final\s*=\s*\d+\s*;",  # timestamp final capturado en stage 2
    r"static int peer_sender\s*=\s*\d+\s*;",  # sender del poll aceptado (eco en resp/report)
    r"static bool maint_active\s*=\s*false\s*;",  # guarda de manageActivity
    r"static const int MAINT_ID_BASE\s*=\s*0x[0-9A-Fa-f]+\s*;",  # isValidPeerSender
]


def extract_fn(name):
    # captura desde "tipo name(" hasta la llave de cierre balanceada
    # (sobre el texto enmascarado; la extraccion sale del original)
    m = re.search(r'\n(\w[\w\s\*&]*?\b' + re.escape(name) + r'\s*\([^)]*\)\s*\{)', masked)
    if not m:
        raise SystemExit(f"no encuentro {name}")
    start = m.start(1)
    i = masked.index('{', m.end(1) - 1)
    end = match_brace(masked, i, name)
    return src[start:end]


def extract_state():
    """Declaraciones globales verbatim -> miembros del struct (sin `static`)."""
    members = []
    for pat in STATE_DECLS:
        m = re.search(r"^" + pat + r"[ \t]*$", masked, re.MULTILINE)
        if not m:
            raise SystemExit(f"no encuentro la declaracion de estado /{pat}/")
        decl = src[m.start():m.end()].strip()
        decl = re.sub(r"^static ", "", decl)  # miembro, no estatico
        if decl.startswith("const int ID_PONG"):
            decl = decl[len("const "):]  # harness lo sobrescribe por nodo
        if "=" not in decl:
            # global sin inicializador: en el sketch es zero-init; el miembro
            # necesita el = 0 explicito para no quedar indeterminado
            decl = decl[:-1].rstrip() + " = 0;  // = 0: zero-init de global en el sketch"
        members.append("  " + decl)
    # struct FrameHeader {...};  (cabecera de trama, parseFrameHeader la devuelve)
    m = re.search(r"^struct FrameHeader \{[^}]*\};", masked, re.MULTILINE)
    if not m:
        raise SystemExit("no encuentro struct FrameHeader")
    members.append("  " + src[m.start():m.end()])
    # struct AnchorStats {...} stats;  (bloque con llaves balanceadas)
    m = re.search(r"^struct AnchorStats", masked, re.MULTILINE)
    if not m:
        raise SystemExit("no encuentro struct AnchorStats")
    brace = masked.index("{", m.start())
    end = match_brace(masked, brace, "AnchorStats")
    semi = masked.index(";", end)
    members.append("  " + src[m.start():semi + 1].replace("\n", "\n  "))
    return "\n".join(members)


def replace_outside(code, old, new):
    """Sustituye `old` solo fuera de comentarios/literales (por posicion)."""
    mk = mask_comments_and_literals(code)
    out = []
    i = 0
    while True:
        j = mk.find(old, i)
        if j == -1:
            out.append(code[i:])
            return "".join(out)
        out.append(code[i:j])
        out.append(new)
        i = j + len(old)


def re_sub_outside(code, pattern, repl):
    """Como re.sub pero solo en zonas de codigo (no comentarios/literales)."""
    mk = mask_comments_and_literals(code)
    out = []
    i = 0
    for m in re.finditer(pattern, mk):
        out.append(code[i:m.start()])
        out.append(m.expand(repl))
        i = m.end()
    out.append(code[i:])
    return "".join(out)


body = []
for fn in FUNCS:
    text = extract_fn(fn)
    # quita `static` SOLO de la primera linea (la firma -> metodo);
    # un `static` local del cuerpo NUNCA se toca (antes el regex ^static lo
    # quitaba en todo el cuerpo y convertia estaticas locales en automaticas)
    text = re.sub(r"\A\s*static ", "", text)
    body.append(text)
code = "\n\n".join(body)

code = replace_outside(code, "DW3000.", "radio.")
code = replace_outside(code, "millis()", "(unsigned long)t_ms")
code = replace_outside(code, "Serial.printf", "ser.printf")
code = replace_outside(code, "Serial.println", "ser.println")
code = replace_outside(code, "ESP.restart()", "on_restart()")
code = re_sub_outside(code, r'delayMicroseconds\(([^)]+)\)', r'advance_us(\1)')
code = re_sub_outside(code, r'\bdelay\(([^)]+)\)', r'advance_us((\1)*1000)')

state = extract_state()

header = """// GENERADO por gen_anchor_node.py desde anchor.ino. NO EDITAR A MANO.
// Transcripcion mecanica (ver cabecera del generador): la logica del ancla
// real corre dentro del emulador.
#pragma once
#include <cstdarg>
#include "net.h"
struct AnchorNode {
  net::EmuRadio radio;
  double t_ms = 0;             // reloj local del nodo (millis emulado)
  bool restarted = false;
  struct Ser {
    void printf(const char*, ...) {}
    void println(const char* = "") {}
  } ser;
  void on_restart() { restarted = true; }
  void advance_us(unsigned long us) { t_ms += us / 1000.0; }

  // ===== estado global del sketch (VERBATIM, extraido; miembros) =====
%s

  void step() { // = loop() del sketch
    manageActivity();
    switch (curr_stage) {
      case 0: handleStage0_AwaitRanging(); break;
      case 1: handleStage1_SendResponse(); break;
      case 2: handleStage2_AwaitSecondResponse(); break;
      case 3: handleStage3_SendInfo(); break;
      case 4: handleStage4_Cleanup(); break;
      default: handleUnknownStage(); break;
    }
  }

%s
};
""" % (state, code)
open(sys.argv[2], "w").write(header)
print(f"OK: {len(FUNCS)} funciones + {len(STATE_DECLS) + 1} declaraciones de estado "
      f"transcritas -> {sys.argv[2]}")
