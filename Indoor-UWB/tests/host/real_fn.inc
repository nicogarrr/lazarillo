// real_fn.inc - snapshot VERBATIM de la formula DS-TWR upstream Fhilb tal
// como estaba ANTES del fix APS013 (fw 0014, PR #82). Referencia para el
// banco A/B (fv.cpp): muestra el error de la formula vieja con deriva de
// cristal. NO es el codigo actual de la libreria.
// Extraido de DW3000/src/DW3000.cpp @ 33b409b5 (pre-0014).
#include <cstdint>
struct DW3000Class {
    static constexpr bool DEBUG_OUTPUT = false;
    static long double getClockOffset(int32_t ext_clock_offset) {
        return (long double)ext_clock_offset * (-0.5731e-3f) / 1000000;
    }
    static int ds_processRTInfo(int t_roundA, int t_replyA, int t_roundB, int t_replyB, int clk_offset) {
        int reply_diff = t_replyA - t_replyB;
        long double clock_offset = t_replyA > t_replyB ? 1.0 + getClockOffset(clk_offset) : 1.0 - getClockOffset(clk_offset);
        int first_rt = t_roundA - t_replyB;
        int second_rt = t_roundB - t_replyA;
        int combined_rt = (first_rt + second_rt - (reply_diff - (reply_diff * clock_offset))) / 2;
        return combined_rt / 2; // divided by 2 to get just one range
    }
};
