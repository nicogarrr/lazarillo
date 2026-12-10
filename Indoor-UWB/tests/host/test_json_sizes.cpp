// Measures the exact JSON documents the tag builds, with the same ArduinoJson
// version (6.21.5) used on device. Guards the StaticJsonDocument budgets.
#include <cstdio>
#include <cstring>
#include <ArduinoJson.h>

#define NUM_ANCHORS 6
#define TAG_ID 1
static const int ID_PONG[NUM_ANCHORS] = {1, 2, 3, 4, 5, 6};

int main() {
    // ---- /data + /ws document (mirrors getDataJson) ----
    {
        StaticJsonDocument<1792> doc;
        JsonArray anchorsArray = doc.createNestedArray("anchors");
        for (int i = 0; i < NUM_ANCHORS; i++) {
            JsonObject a = anchorsArray.createNestedObject();
            a["id"] = ID_PONG[i];
            a["dist"] = 123.45;          // cm, worst-ish width
            a["rssi"] = -100.0;
            a["nlos"] = true;
        }
        JsonObject pos = doc.createNestedObject("position");
        pos["x"] = 10.6; pos["y"] = 6.40; pos["z"] = 2.50;
        JsonObject units = doc.createNestedObject("units");
        units["position"] = "m"; units["dist"] = "cm";
        doc["seq"] = 4294967295UL;
        doc["boot_id"] = 4294967295UL;
        JsonArray sg = doc.createNestedArray("sigma_m");
        for (int k = 0; k < 3; k++) sg.add(1.23456);
        doc["fix_valid"] = true;
        doc["fix_age_ms"] = 4294967295UL;
        doc["z_clamped"] = true;

        char buf[1792];
        size_t n = serializeJson(doc, buf, sizeof buf);
        printf("/data json: %zu bytes serialized, doc capacity 1792, doc usage %u\n",
               n, (unsigned)doc.memoryUsage());
        if (n >= sizeof buf - 16) { printf("FAIL: /data buffer too tight\n"); return 1; }
        if (doc.memoryUsage() > 1792) { printf("FAIL: /data doc overflow\n"); return 1; }
    }
    // ---- /config document (mirrors setup() snprintf build, worst width) ----
    {
        char buf[512];
        for (int n_anchors : {6, 12, 24}) {
            size_t off = 0;
            off += snprintf(buf + off, sizeof buf - off, "{\"anchors_xy\":[");
            for (int i = 0; i < n_anchors; i++)
                off += snprintf(buf + off, sizeof buf - off, "%s[%.2f,%.2f]",
                                i ? "," : "", -10.60, 99.99); // peor ancho con %.2f
            off += snprintf(buf + off, sizeof buf - off,
                            "],\"limits\":{\"x\":%.2f,\"y\":%.2f},\"cfg\":{\"v\":%lu,\"src\":\"%s\"}}",
                            10.60, 6.40, 4294967295UL, "autocal-app-android.12"); // peor ancho: v max + src 23 chars
            printf("/config con %2d anclas: %zu bytes (buffer 512)\n", n_anchors, off);
            if (n_anchors <= 12 && off >= sizeof buf) {
                printf("FAIL: /config no cabe con %d anclas\n", n_anchors); return 1;
            }
        }
    }
    // ---- MQTT document (mirrors TaskComms publish) ----
    {
        StaticJsonDocument<1024> doc;
        doc["tag_id"] = TAG_ID;
        doc["timestamp_ms"] = 4294967295UL;
        doc["seq"] = 4294967295UL;
        doc["utc_s"] = 4294967295UL; doc["utc_ms"] = 1000;
        doc["boot_id"] = 4294967295UL;
        doc["units"] = "m";
        JsonArray sg = doc.createNestedArray("sigma_m");
        for (int k = 0; k < 3; k++) sg.add(1.23456);
        doc["fix_valid"] = true;
        doc["fix_age_ms"] = 4294967295UL;
        doc["z_clamped"] = true;
        JsonObject pos = doc.createNestedObject("position");
        pos["x"] = 10.6; pos["y"] = 6.40; pos["z"] = 2.50;
        JsonObject ad = doc.createNestedObject("anchor_distances");
        JsonObject an = doc.createNestedObject("anchor_nlos");
        for (int i = 0; i < NUM_ANCHORS; i++) {
            char key[4]; snprintf(key, sizeof key, "%d", ID_PONG[i]); ad[key] = 12.34; an[key] = true;
            
        }
        char buf[1024];
        size_t n = serializeJson(doc, buf, sizeof buf);
        printf("mqtt json: %zu bytes serialized, doc capacity 1024, doc usage %u\n",
               n, (unsigned)doc.memoryUsage());
        if (n >= sizeof buf - 16) { printf("FAIL: mqtt buffer too tight\n"); return 1; }
        if (doc.memoryUsage() > 1024) { printf("FAIL: mqtt doc overflow\n"); return 1; }
    }
    printf("JSON SIZES: ALL PASS\n");
    return 0;
}
