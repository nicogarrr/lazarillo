import Foundation

/*
 * Adaptado del proyecto de origen v0.3.0 (commit 0f4425b) bajo licencia
 * MIT; atribución completa en NOTICE y LICENSES/ en la raíz del repo.
 * Adaptado a LazarilloOs: sin canal de órdenes firmadas; la tarjeta
 * escribe elder_volume_settings con RLS (migración 026, solo admin)
 * usando las reglas puras de suelos/pasos. Espejo de RemoteVolumeCard
 * + VolumeArgs de familia Android.
 */

/// Tarjeta familia «Volumen mínimo»: modelo puro tras flag, sin
/// SwiftUI, probado en RemoteVolumeCardTests. La vista que la pinta es
/// StatusTab (VolumeCard); sigue tras `enabled = false` hasta aplicar
/// la 026 y probar en un móvil real (orden de activación en
/// docs/VOLUMEN_REMOTO.md), y con el flag apagado nada de esto se
/// muestra ni se envía.
///
/// La familia elige mínimos por grupo con pasos de 10; los controles
/// nunca ofrecen valores bajo el suelo de emergencia (timbre 50,
/// llamadas 40, radio/voz 30) y el texto lo explica en una línea.
/// Subir sigue libre en el móvil del mayor: esto es un mínimo, no un
/// nivel fijo. Contrato: docs/VOLUMEN_REMOTO.md.
enum RemoteVolumeCard {
    /// Flag de la tarjeta: apagado hasta aplicar la 026 y probar en
    /// un móvil real. Encenderlo exige también `remote_volume_enabled`
    /// en el móvil del mayor (docs/VOLUMEN_REMOTO.md).
    static let enabled = false

    static let title = "Volumen mínimo"
    static let floorNote =
        "Por seguridad, el timbre no puede bajar del 50 %, las "
        + "llamadas del 40 % ni la radio y voz del 30 %. La alarma "
        + "suena siempre al máximo."
    static let groupNames = ["Timbre y avisos", "Llamadas", "Radio y voz"]

    static let ring = 0
    static let call = 1
    static let media = 2
    static let groups = 3
    static let maxLevel = 100
    static let stepSize = 10
    /// Suelo de cada grupo: bajo él podría dejar de oír llamadas.
    static let floors = [50, 40, 30]

    /// Tres porcentajes (inmutable).
    struct Levels: Equatable {
        var ring: Int
        var call: Int
        var media: Int

        func get(_ group: Int) -> Int {
            group == RemoteVolumeCard.ring ? ring
                : group == RemoteVolumeCard.call ? call : media
        }

        /// Una copia con un grupo cambiado.
        func replacing(group: Int, value: Int) -> Levels {
            Levels(ring: group == RemoteVolumeCard.ring ? value : ring,
                   call: group == RemoteVolumeCard.call ? value : call,
                   media: group == RemoteVolumeCard.media ? value : media)
        }

        var isAllMax: Bool {
            ring == maxLevel && call == maxLevel && media == maxLevel
        }
    }

    /// Sin fila en la nube: todo al máximo (comportamiento actual).
    static let defaultLevels = Levels(ring: maxLevel, call: maxLevel,
                                      media: maxLevel)

    static func validValue(group: Int, value: Int) -> Bool {
        value >= floors[group] && value <= maxLevel
            && value % stepSize == 0
    }

    static func valid(_ levels: Levels?) -> Bool {
        guard let levels else { return false }
        return validValue(group: ring, value: levels.ring)
            && validValue(group: call, value: levels.call)
            && validValue(group: media, value: levels.media)
    }

    /// Valor movido `delta` pasos de 10, entre el suelo y 100.
    static func step(group: Int, value: Int, delta: Int) -> Int {
        let snapped = Int((Double(value) / Double(stepSize)).rounded())
            * stepSize
        let next = snapped + delta * stepSize
        return max(floors[group], min(maxLevel, next))
    }

    static func canLower(group: Int, value: Int) -> Bool {
        value > floors[group]
    }

    static func canRaise(value: Int) -> Bool {
        value < maxLevel
    }

    /// «timbre 70 %, llamadas 100 %, radio y voz 60 %», o «todo al máximo».
    static func describe(_ levels: Levels) -> String {
        if levels.isAllMax { return "todo al máximo" }
        return "timbre \(levels.ring) %, llamadas \(levels.call) %, "
            + "radio y voz \(levels.media) %"
    }

    /// Estado editable de la tarjeta: niveles elegidos y si hay
    /// cambios sin guardar.
    struct State: Equatable {
        /// Lo que hay en la nube (o el defecto 100).
        let current: Levels
        /// Lo que la familia está eligiendo.
        let draft: Levels

        init(current: Levels?, draft: Levels?) {
            self.current = RemoteVolumeCard.valid(current)
                ? current! : RemoteVolumeCard.defaultLevels
            self.draft = RemoteVolumeCard.valid(draft)
                ? draft! : self.current
        }

        static func fromCloud(_ cloud: Levels?) -> State {
            let levels = RemoteVolumeCard.valid(cloud)
                ? cloud! : RemoteVolumeCard.defaultLevels
            return State(current: levels, draft: levels)
        }

        /// Un toque en −/+ de un grupo: paso de 10, nunca bajo el suelo.
        func stepped(group: Int, delta: Int) -> State {
            let next = RemoteVolumeCard.step(
                group: group, value: draft.get(group), delta: delta)
            return State(current: current,
                         draft: draft.replacing(group: group, value: next))
        }

        var dirty: Bool { draft != current }

        func canLower(group: Int) -> Bool {
            RemoteVolumeCard.canLower(group: group,
                                      value: draft.get(group))
        }

        func canRaise(group: Int) -> Bool {
            RemoteVolumeCard.canRaise(value: draft.get(group))
        }

        var summary: String {
            "Ahora: " + RemoteVolumeCard.describe(current)
                + (dirty
                    ? ". Al guardar: "
                        + RemoteVolumeCard.describe(draft) + "."
                    : ".")
        }
    }

    /// Cuerpo del upsert a elder_volume_settings (POST
    /// ?on_conflict=elder_id), o nil si algún nivel bajó del suelo:
    /// falla cerrado, nada se envía.
    static func settingsBody(elderId: String,
                             levels: Levels) -> [String: Any]? {
        guard valid(levels) else { return nil }
        return [
            "elder_id": elderId,
            "ring_pct": levels.ring,
            "call_pct": levels.call,
            "media_pct": levels.media,
        ]
    }

    /// El mismo cuerpo como texto exacto (espejo de Android, para tests).
    static func settingsPayload(elderId: String,
                                levels: Levels) -> String? {
        guard valid(levels) else { return nil }
        return "{\"elder_id\":\"\(escapeJson(elderId))\""
            + ",\"ring_pct\":\(levels.ring)"
            + ",\"call_pct\":\(levels.call)"
            + ",\"media_pct\":\(levels.media)}"
    }

    /// Lee una fila de settings ya parseada; nil si no es válida.
    static func levelsFromRow(ring: Int, call: Int,
                              media: Int) -> Levels? {
        let levels = Levels(ring: ring, call: call, media: media)
        return valid(levels) ? levels : nil
    }

    /// Aviso de forzado en lenguaje llano para la familia.
    static func forcedNoticeText(grp: String, count: Int) -> String {
        let what = grp == "ring" ? "el timbre"
            : grp == "call" ? "las llamadas"
            : grp == "media" ? "la radio y voz" : "el volumen"
        let base = "El volumen de " + what
            + " estaba por debajo del mínimo y lo hemos vuelto a subir"
        return count > 1 ? base + " (\(count) veces hoy)." : base + "."
    }

    private static func escapeJson(_ s: String) -> String {
        s.replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
    }
}
