<div align="center">

# Lazarillo

### Care at home without turning the home into a hospital

**A complete home-care product for older adults who live alone:**<br>
camera-free indoor localisation, a simplified phone, family apps and a
family-scoped cloud.

[Spanish README](README.md) · [Contributing](CONTRIBUTING.md) ·
[Security](SECURITY.md) · [Licence map](LICENSE)

![Lazarillo: ESP32 anchors and a UWB tag at home, the simplified LazarilloOS phone and the family app](docs/assets/lazarillo-hero.svg)

</div>

> **In one sentence:** ESP32 anchors with UWB DW3000 and Wi-Fi CSI help
> identify which room the person is in, with no cameras; the person wears a
> small **tag** pendant and uses a simplified phone to call, follow
> medication and ask for help; family members stay connected through their
> app. Everything is connected.

## The complete product

| Piece | What it does for the person | What is in this repository |
|---|---|---|
| **Camera-free home** | Room-level localisation and activity context without recording images | ESP32/DW3000 anchors and tag, Wi-Fi CSI node, IMU sensors, fusion solver and a software wind tunnel |
| **LazarilloOS** | A phone that does not intimidate: calls, photos, radio, medication, agenda, bus times and **HELP** in large buttons | Android kiosk with Essential/Medium/Advanced profiles, SOS, anti-scam protection and offline operation |
| **Family app** | Support without surveillance: status, contacts, medication, agenda, volume and alerts | Android and iOS apps, invitation-based linking and “On my way / Calling / Can't” acknowledgements |
| **Family-scoped cloud** | Each family sees only its own older adult; local functions keep working if the network drops | Supabase Auth + Postgres with row-level security, private Storage and Edge Functions |
| **Test bench** | Test homes, failures and dead anchors before installing anything in a real house | Simulator, synthetic homes, HIL design, Blender visualisation of simulation and host tests |

<p align="center">
  <img src="apps/lazarilloos/tests/out/profile-esencial.png" width="240" alt="LazarilloOS Essential profile: call, photos, radio and help in large buttons">
  <img src="apps/lazarilloos/tests/out/mejora5-sos-confirmacion.png" width="240" alt="LazarilloOS help confirmation with countdown and I am OK and I need help buttons">
  <img src="apps/familia-android/tests/out/mejora6-familia-estado-pulsera.png" width="240" alt="Family app with example data: status, room, map and quiet places">
</p>

<p align="center"><em>Bench screenshots with example data: LazarilloOS Essential · help confirmation · Family app.</em></p>

## Honest status

**Complete product in pilot validation; not validated as a medical
device.** A 2025 undergraduate thesis measured UWB localisation on real
hardware (5 anchors + 1 tag, indoor court, P95 27.6 cm). The current code
adds 6 anchors/1 tag, two-tag firmware, CSI, apps and cloud, with a green
host bench on the HEAD audited on 13 Dec 2026: kiosk 426/426, Family
169/169, SQL migrations 001–030, Edge Functions on real Deno, ESP32 builds
and z-solver tests. It is still tested on host, emulator and simulation,
**not validated on real boards, phones or Supabase**. The real alert
channel exists **behind a disabled flag**, without FCM/APNs credentials or
a pilot family: until it is switched on, every alert to people is
**SIMULATED**. Lazarillo does not replace telecare or emergency services.

Evidence is labelled throughout the Spanish documentation as **MEDIDO**
(measured), **SIMULADO** (simulated) or **DISEÑO** (design). Simulation
results — including the wind tunnel and Blender scene — are not field
accuracy claims.

## Start here

- Product, architecture, evidence and quick start: [README.md](README.md)
  (Spanish, canonical).
- Current status: [docs/ESTADO-2026-12.md](docs/ESTADO-2026-12.md).
- Pilot validation protocol:
  [docs/VALIDACION-PILOTO.md](docs/VALIDACION-PILOTO.md).
- Security and privacy: [docs/SEGURIDAD.md](docs/SEGURIDAD.md) and
  [SECURITY.md](SECURITY.md).
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).

## Licences

This repository is public, but there is **no single global licence**. Each
component keeps its own terms — MIT apps and RuView-derived CSI, GPLv3
DW3000 driver and firmware that links it, Apache-2.0 ESPHome UWB, and
original thesis/product code with rights reserved pending a licence
decision. See the [licence map](LICENSE) and [NOTICE](NOTICE) before
reusing or distributing anything.

---

*Lazarillo does not replace telecare or emergency services. If someone is
in danger, call your local emergency number (112 in Spain).*
