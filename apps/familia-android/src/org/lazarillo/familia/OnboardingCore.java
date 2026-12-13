package org.lazarillo.familia;

/**
 * Primeros pasos de la familia: qué falta para que la app deje de ser una
 * demo y pase a cuidar a un mayor real, en orden y con una sola acción.
 *
 * Antes el onboarding estaba enterrado (botón de la nube arriba →
 * «Conexión con los móviles» → «Familia y LazarilloOS») y los estados
 * vacíos («Sin mayores») eran un callejón sin botón. Esta lógica pura
 * decide el siguiente paso desde el estado real; las pantallas solo
 * pintan la tarjeta y abren el diálogo que toca.
 *
 * Sin Android ni red: los tests de host la cubren entera.
 */
final class OnboardingCore {
    private OnboardingCore() {}

    enum Step {
        CONECTAR_NUBE,
        CUENTA_Y_FAMILIA,
        DAR_DE_ALTA_MAYOR,
        LISTO
    }

    /**
     * Siguiente paso. {@code realElderCount} cuenta solo mayores reales
     * (los de ejemplo del modo prueba no completan el alta).
     */
    static Step next(boolean cloudConfigured, boolean hasAccount, int realElderCount) {
        if (!cloudConfigured) return Step.CONECTAR_NUBE;
        if (!hasAccount) return Step.CUENTA_Y_FAMILIA;
        if (realElderCount <= 0) return Step.DAR_DE_ALTA_MAYOR;
        return Step.LISTO;
    }

    /** Pasos completados de 3, para la línea «Paso X de 3». */
    static int completed(Step step) {
        switch (step) {
            case CONECTAR_NUBE: return 0;
            case CUENTA_Y_FAMILIA: return 1;
            case DAR_DE_ALTA_MAYOR: return 2;
            default: return 3;
        }
    }

    static String title(Step step) {
        switch (step) {
            case CONECTAR_NUBE: return "Conecta la nube";
            case CUENTA_Y_FAMILIA: return "Crea tu cuenta y tu familia";
            case DAR_DE_ALTA_MAYOR: return "Da de alta a tu mayor";
            default: return "Todo conectado";
        }
    }

    static String body(Step step) {
        switch (step) {
            case CONECTAR_NUBE:
                return "Sin nube, la app solo enseña datos de ejemplo. Guarda la dirección "
                        + "y la clave pública de Supabase que te dé quien instala Lazarillo.";
            case CUENTA_Y_FAMILIA:
                return "Tu cuenta es la que te deja ver solo a tu familia. Crea la familia "
                        + "o únete con el código de quien ya esté dentro.";
            case DAR_DE_ALTA_MAYOR:
                return "Crea la ficha de la persona mayor y enlaza su móvil con el código "
                        + "que saldrá aquí. Hasta entonces no hay datos reales que enseñar.";
            default:
                return "Ya hay un mayor real enlazado.";
        }
    }

    static String actionLabel(Step step) {
        switch (step) {
            case CONECTAR_NUBE: return "Conectar la nube";
            case CUENTA_Y_FAMILIA: return "Crear cuenta o unirme";
            case DAR_DE_ALTA_MAYOR: return "Dar de alta un mayor";
            default: return "Ver familia";
        }
    }

    /** true si el paso se resuelve en «Conexión con los móviles» y no en «Familia y LazarilloOS». */
    static boolean opensCloudSettings(Step step) {
        return step == Step.CONECTAR_NUBE;
    }
}
