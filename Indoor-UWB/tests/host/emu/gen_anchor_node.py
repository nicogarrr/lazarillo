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
Las variables globales del sketch pasan a ser MIEMBROS del struct con el
mismo nombre, asi los cuerpos compilan sin tocar una linea.
Uso: gen_anchor_node.py <anchor.ino> <out.h>
"""
import re, sys

src = open(sys.argv[1]).read()
out = []

def extract_fn(name):
    # captura desde "tipo name(" hasta la llave de cierre balanceada
    m = re.search(r'\n(\w[\w\s\*&]*?\b' + re.escape(name) + r'\s*\([^)]*\)\s*\{)', src)
    if not m: raise SystemExit(f"no encuentro {name}")
    start = m.start(1); i = src.index('{', m.end(1) - 1); depth = 0; j = i
    while True:
        if src[j] == '{': depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0: break
        j += 1
    return src[start:j+1]

FUNCS = ["deltaTs40", "setStage", "manageActivity", "handleStage0_AwaitRanging",
         "handleStage1_SendResponse", "handleStage2_AwaitSecondResponse",
         "handleStage3_SendInfo", "handleStage4_Cleanup", "handleUnknownStage",
         "resetToStage0", "printPerformanceStats", "reInitRadio"]

body = []
for fn in FUNCS:
    body.append(extract_fn(fn))
code = "\n\n".join(body)
code = code.replace("DW3000.", "radio.")
code = code.replace("millis()", "(unsigned long)t_ms")
code = code.replace("Serial.printf", "ser.printf")
code = code.replace("Serial.println", "ser.println")
code = code.replace("ESP.restart()", "on_restart()")
code = re.sub(r'delayMicroseconds\(([^)]+)\)', r'advance_us(\1)', code)
code = re.sub(r'\bdelay\(([^)]+)\)', r'advance_us((\1)*1000)', code)
# firmas: quitar static, hacer metodos
code = re.sub(r'^static ', '', code, flags=re.M)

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
  int ID_PONG = 0;
  struct Ser {
    void printf(const char*, ...) {}
    void println(const char* = "") {}
  } ser;
  void on_restart() { restarted = true; }
  void advance_us(unsigned long us) { t_ms += us / 1000.0; }

  // ===== estado global del sketch (miembros con el mismo nombre) =====
  int rx_status = 0;
  int curr_stage = 0;
  unsigned long stage_entered_ms = 0;
  int t_roundB = 0;
  int t_replyB = 0;
  long long rx = 0;
  long long tx = 0;
  unsigned long lastSuccessfulActivityTime = 0;
  unsigned long lastDebugOutput = 0;
  const unsigned long ANCHOR_RECOVER_TIMEOUT_MS = 30000;
  const unsigned long DEBUG_INTERVAL_MS = 10000;
  const unsigned long STAGE_TIMEOUT_MS = 25;
  const unsigned long RESPONSE_DELAY_US = 50;
  const int SILENCE_REARM_LIMIT = 3;
  int consecutive_silences = 0;
  struct AnchorStats {
    unsigned long total_requests = 0;
    unsigned long successful_responses = 0;
    unsigned long error_frames = 0;
    unsigned long timeouts = 0;
    unsigned long uptime_start = 0;
  } stats;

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
""" % code
open(sys.argv[2], "w").write(header)
print(f"OK: {len(FUNCS)} funciones transcritas -> {sys.argv[2]}")
