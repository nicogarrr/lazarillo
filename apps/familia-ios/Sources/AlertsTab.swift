import SwiftUI

/// Pestaña «Avisos»: lo que el AlertEngine del móvil del mayor sube a
/// elder_alert_messages (migración 006): escudo anti-estafa, SOS, pulsera y
/// bienestar. Los textos llegan ya con la marca [Lazarillo SIMULADO] mientras
/// el canal real no esté autorizado y se muestran tal cual. Espejo de
/// AlertsScreen en Android.
struct AlertsTab: View {
    @EnvironmentObject var store: FamilyStore

    var body: some View {
        if store.alerts.isEmpty {
            ContentUnavailableView {
                Label("Sin avisos", systemImage: "bell.slash")
            } description: {
                Text("Cuando su móvil bloquee algo sospechoso o pida ayuda, aparecerá aquí.")
            }
        } else {
            List(store.alerts) { alert in
                let elderName = store.elders.first(where: { $0.id == alert.elderId })?.name ?? ""
                VStack(alignment: .leading, spacing: 6) {
                    HStack(spacing: 8) {
                        Text(alert.level)
                            .font(.caption2.bold())
                            .foregroundStyle(.white)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(tint(alert), in: Capsule())
                        if !alert.dateLabel.isEmpty {
                            Text(alert.dateLabel)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                        if !elderName.isEmpty {
                            Text(elderName)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                    Text(alert.text)
                        .font(.subheadline)
                        .fixedSize(horizontal: false, vertical: true)
                    let status = alert.statusLabel(currentUserId: store.authUserId)
                    if !status.isEmpty {
                        Text(status)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    if alert.pendingAck {
                        HStack(spacing: 8) {
                            Button("Me encargo") {
                                Task { await store.acknowledgeAlert(alert, resolve: false) }
                            }
                            Button("Resolver") {
                                Task { await store.acknowledgeAlert(alert, resolve: true) }
                            }
                        }
                        .font(.footnote.weight(.semibold))
                        .buttonStyle(.bordered)
                        // Confirmaciones con significado (022):
                        // detienen o aceleran el escalado. Texto
                        // llano: qué se espera de ti, sin siglas.
                        HStack(spacing: 8) {
                            Button("Voy yo") {
                                Task { await store.confirmAlert(alert, kind: "voy") }
                            }
                            .tint(Brand.callGreen)
                            Button("Llamo yo") {
                                Task { await store.confirmAlert(alert, kind: "llamo") }
                            }
                            .tint(Brand.photosBlue)
                            Button("No puedo") {
                                Task { await store.confirmAlert(alert, kind: "no_puedo") }
                            }
                            .tint(.gray)
                        }
                        .font(.footnote.weight(.semibold))
                        .buttonStyle(.bordered)
                    }
                }
                .padding(.vertical, 4)
                .accessibilityElement(children: .contain)
                .accessibilityLabel(
                    "Aviso \(alert.level). \(alert.text)"
                        + (status.isEmpty
                            ? ". Sin confirmar. Confirma si vas tú."
                            : ". \(status)."))
            }
            .refreshable { await store.refresh() }
        }
    }

    private func tint(_ alert: AlertMessage) -> Color {
        switch alert.levelRank {
        case 3: return Brand.danger
        case 2: return Brand.radioWarm
        case 1: return Brand.photosBlue
        default: return Color.gray
        }
    }
}
