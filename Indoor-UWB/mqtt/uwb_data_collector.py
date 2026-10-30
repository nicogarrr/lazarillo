# TFG UWB Data Collector Ultimate - Optimized for anchors 1-5
"""
Optimized UWB data collector with:
- Automatic MQTT broker detection
- Thread-safe high frequency data capture
- No real-time filtering (post-processing)
- Real-time statistics
- Compatible with anchors 1, 2, 3, 4, 5, 6
- All distances in meters (no unit conversion needed)
"""

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
import datetime
import os
import time
import json
import argparse
import signal
import sys
import math
from threading import Lock

# ===== OPTIMIZED CONFIGURATIONS =====
DEFAULT_BROKERS = [
    ("10.42.0.1", "Local Test 2")
]
# OPTIMIZED: Reduced timeouts to eliminate gaps
MQTT_CONNECT_TIMEOUT = 1  
MQTT_KEEPALIVE = 15       
MQTT_LOOP_TIMEOUT = 0.01  

class UWBDataCollector:
    def __init__(self, mqtt_server=None, mqtt_port=1883, output_dir="uwb_data"):
        self.mqtt_server = mqtt_server
        self.mqtt_port = mqtt_port
        self.output_dir = output_dir
        
        # Create output directory
        os.makedirs(output_dir, exist_ok=True)
        
        # Files with unique timestamp
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # *** MAIN FILES FOR ANCHORS 1-6 ***
        # self.ranging_file = os.path.join(output_dir, f"uwb_ranging_{timestamp}.csv") # DISABLED
        self.positions_file = os.path.join(output_dir, f"uwb_positions_{timestamp}.csv")
        
        # Headers - all distances in meters (no conversion needed)
        self.RANGING_HEADER = "Tag_ID,Timestamp_ms,Anchor_ID,Raw_Distance_m,Filtered_Distance_m,Signal_Power_dBm,Anchor_Status"
        # Columnas originales primero (compatibilidad con replay/analyze); la
        # telemetria del firmware (lote 4/5) se anade al final.
        self.POSITIONS_HEADER = ("timestamp,tag_id,x,y,z,anchor_1_dist,anchor_2_dist,anchor_3_dist,"
            "anchor_4_dist,anchor_5_dist,anchor_6_dist,device_timestamp,"
            "sigma_x,sigma_y,sigma_z,fix_valid,fix_age_ms,z_clamped,seq,utc_s,"
            "anchor_1_rssi,anchor_2_rssi,anchor_3_rssi,anchor_4_rssi,anchor_5_rssi,anchor_6_rssi,"
            "anchor_1_fp,anchor_2_fp,anchor_3_fp,anchor_4_fp,anchor_5_fp,anchor_6_fp,"
            "boot_id,utc_ms,"
            "anchor_1_nlos,anchor_2_nlos,anchor_3_nlos,anchor_4_nlos,anchor_5_nlos,anchor_6_nlos")
        
        # File handles
        self.ranging_handle = None
        self.positions_handle = None
        
        # Thread safety
        self.file_lock = Lock()
        
        # Improved statistics
        self.stats = {
            'total_messages': 0,
            'ranging_messages': 0,
            'position_messages': 0,
            'positions_in_bounds': 0,
            'positions_out_bounds': 0,
            'weak_signals': 0,
            'strong_signals': 0,
            'last_position': None,
            'last_timestamp': None,
            'start_time': time.time(),
            'anchor_stats': {str(i): {'total': 0, 'responses': 0, 'rssi_sum': 0} for i in [1, 2, 3, 4, 5, 6]},
            'session_id': timestamp,
            # Contrato MQTT: perdidas / reinicios / datos no validos (antes invisibles)
            'positions_valid': 0,     # payload valido (incluye stale)
            'stale_fixes': 0,         # fix_valid == False (posicion retenida, no medida)
            'z_clamped': 0,
            'invalid_payloads': 0,    # JSON roto o posicion no finita/nula: NO se escribe fila
            'bad_units': 0,           # payload con units != 'm' (subconjunto de invalid_payloads): NO se escribe fila
            'lost_msgs': 0,           # huecos de seq dentro del mismo boot_id
            'dup_or_reordered': 0,    # seq <= ultimo visto en el mismo boot_id
            'delayed_old_boot': 0,    # mensaje retrasado de un boot_id ya retirado (sin cambio de estado)
            'reboots': 0,             # cambios de boot_id por tag
        }
        self._seq_state = {}  # tag_id -> {boot, seq, retired[]}
        
        # MQTT client (API v2)
        client_id = f"uwb-collector-{timestamp}-{os.getpid()}"
        self.client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=client_id)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        
        # Optimized configuration for high frequency
        self.client.max_inflight_messages_set(200)
        self.client.max_queued_messages_set(1000)
        
        # Initialize files
        self.init_csv_files()
        
        print(f"TFG UWB Data Collector ULTIMATE")
        print(f"Output directory: {output_dir}")
        print(f"Configuration: Anchors 1-6, maximum capture, all data in meters")
        print("=" * 60)

    def init_csv_files(self):
        """Initialize CSV files with headers"""
        try:
            # Ranging file (raw data) - DISABLED
            # self.ranging_handle = open(self.ranging_file, 'w', buffering=1)
            # self.ranging_handle.write(self.RANGING_HEADER + '\n')
            # print(f"Ranging file: {os.path.basename(self.ranging_file)}")
            
            # Positions file (for replay)
            self.positions_handle = open(self.positions_file, 'w', buffering=1) 
            self.positions_handle.write(self.POSITIONS_HEADER + '\n')
            print(f"Positions file: {os.path.basename(self.positions_file)}")
            
        except Exception as e:
            print(f"Error creating files: {e}")
            sys.exit(1)

    def detect_mqtt_broker(self):
        """Detect available MQTT broker automatically"""
        if self.mqtt_server:
            # Broker specified
            return self.mqtt_server, "Manual"
            
        print("Detecting MQTT broker automatically...")
        
        for broker_ip, network_name in DEFAULT_BROKERS:
            try:
                print(f"   Testing {broker_ip} ({network_name})...")
                test_client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="uwb_test")
                test_client.connect(broker_ip, self.mqtt_port, MQTT_CONNECT_TIMEOUT)  # OPTIMIZED: 1s timeout
                test_client.loop_start()
                time.sleep(0.5)  # REDUCED: 0.5s vs 1s
                test_client.disconnect()
                test_client.loop_stop()
                
                print(f"Broker found: {broker_ip} ({network_name})")
                return broker_ip, network_name
                
            except Exception as e:
                print(f"   Failed {broker_ip}: {str(e)[:40]}...")
                continue
        
        return None, None

    def on_connect(self, client, userdata, flags, rc, properties=None):
        """MQTT connection callback"""
        if rc == 0:
            print(f"Connected to MQTT broker (rc={rc})")
            
            # Subscribe to current tag topics
            topics = [
                ("uwb/tag/logs", 0),           # Ranging CSV data
                ("uwb/tag/+/status", 0),       # JSON states with position
                ("uwb/indoor/logs", 0),        # Additional indoor data  
                ("uwb/tag/+/raw", 0),          # Raw data if exists
            ]
            
            for topic, qos in topics:
                client.subscribe(topic, qos)
                print(f"Subscribed: {topic}")
                
        else:
            print(f"MQTT connection error (rc={rc})")

    def on_disconnect(self, client, userdata, flags, rc, properties=None):
        """MQTT disconnection callback"""
        print(f"Disconnected from broker (rc={rc})")

    def on_message(self, client, userdata, msg):
        """Process MQTT messages thread-safe"""
        try:
            timestamp_system = time.time()
            topic = msg.topic
            payload = msg.payload.decode('utf-8')
            
            with self.file_lock:
                self.stats['total_messages'] += 1
            
            # Process according to topic
            if topic in ["uwb/tag/logs", "uwb/indoor/logs"]:
                self.process_ranging_data(payload, timestamp_system)
                
            elif topic.startswith("uwb/tag/") and topic.endswith("/status"):
                self.process_position_data(payload, timestamp_system)
                
            # Log unknown topics (debug)
            elif self.stats['total_messages'] % 200 == 0:
                print(f"Unknown topic: {topic}")

            # Statistics every 100 messages
            if self.stats['total_messages'] % 100 == 0:
                self.print_statistics()
                
        except Exception as e:
            print(f"Error processing message: {e}")

    def process_ranging_data(self, payload, timestamp_system):
        """Process ranging CSV data - already in meters, no conversion needed"""
        try:
            with self.file_lock:
                self.stats['ranging_messages'] += 1
            
            if payload and len(payload.split(',')) >= 7:
                try:
                    parts = payload.split(',')
                    anchor_id = parts[2]
                    raw_distance_m = float(parts[3])       # Already in meters
                    filtered_distance_m = float(parts[4])  # Already in meters
                    signal_power = float(parts[5])
                    anchor_status = int(parts[6])
                    
                    if anchor_id in self.stats['anchor_stats']:
                        with self.file_lock:
                            self.stats['anchor_stats'][anchor_id]['total'] += 1
                            
                            if anchor_status == 1:
                                self.stats['anchor_stats'][anchor_id]['responses'] += 1
                                self.stats['anchor_stats'][anchor_id]['rssi_sum'] += signal_power
                            
                            # Classify signals
                            if signal_power > -90:
                                self.stats['strong_signals'] += 1
                            else:
                                self.stats['weak_signals'] += 1
                                
                except Exception as e:
                    print(f"Error processing ranging statistics: {e}")
                
                # Write data (NO FILTERS)
                # if self.ranging_handle:
                #    with self.file_lock:
                #        self.ranging_handle.write(payload + '\n')
                        
        except Exception as e:
            print(f"Error ranging data: {e}")

    # ---- validacion estructural (ANTES de tocar estadisticas o escribir) ----
    @staticmethod
    def _is_num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    @staticmethod
    def _is_u32(v):
        return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2**32

    def _validate_position(self, data):
        """Devuelve dict normalizado o None si el payload es estructuralmente invalido.
        Campos opcionales: ausentes OK; presentes con tipo erroneo (incl. null donde no
        se admite) -> invalido. No muta nada."""
        isnum, isu32 = self._is_num, self._is_u32
        if not isinstance(data, dict) or not isinstance(data.get('position'), dict):
            return None
        pos = data['position']
        vals = [pos.get(k) for k in ('x', 'y', 'z')]
        if not all(isnum(v) for v in vals):
            return None
        tag_id = data.get('tag_id', 0)
        if not isinstance(tag_id, int) or isinstance(tag_id, bool) or not (-2**31 <= tag_id < 2**31):
            return None   # mismo rango int32 que acepta el replay
        out = {'tag_id': tag_id, 'x': float(vals[0]), 'y': float(vals[1]), 'z': float(vals[2])}
        for k in ('fix_valid', 'z_clamped'):
            if k in data:
                if not isinstance(data[k], bool):
                    return None
                out[k] = data[k]
        for k in ('seq', 'boot_id'):
            if k in data:
                if not isu32(data[k]):
                    return None
                out[k] = data[k]
        for k in ('timestamp_ms', 'utc_ms'):
            if k in data and not (isnum(data[k]) and data[k] >= 0):
                return None
        for k in ('utc_s', 'fix_age_ms'):   # null legitimo
            if k in data and data[k] is not None and not (isnum(data[k]) and data[k] >= 0):
                return None
        if 'sigma_m' in data:
            sg = data['sigma_m']
            if not isinstance(sg, list) or len(sg) > 3 or not all(v is None or isnum(v) for v in sg):
                return None
        for k in ('anchor_distances', 'anchor_rssi', 'anchor_fp', 'anchor_nlos'):
            if k in data:
                d = data[k]
                if not isinstance(d, dict):
                    return None
                for kk, vv in d.items():
                    ok = isnum(vv) or (k == 'anchor_nlos' and isinstance(vv, bool))
                    if not isinstance(kk, str) or not ok:
                        return None
        return out

    def process_position_data(self, payload, timestamp_system):
        """Procesa un status MQTT. Orden: contar recibido -> validar TODO -> (si valido)
        estadisticas + fila. Un payload invalido solo incrementa invalid_payloads."""
        try:
            with self.file_lock:
                self.stats['position_messages'] += 1
            try:
                data = json.loads(payload)
            except ValueError:
                data = None
            if isinstance(data, dict) and 'units' in data and data['units'] != 'm':
                # El CSV y el replay asumen METROS; cm/mm escritos como m darian posiciones x100.
                with self.file_lock:
                    self.stats['bad_units'] += 1
                    self.stats['invalid_payloads'] += 1
                return
            v = self._validate_position(data)
            if v is None:
                with self.file_lock:
                    self.stats['invalid_payloads'] += 1
                return
            tag_id, x, y, z = v['tag_id'], v['x'], v['y'], v['z']
            device_timestamp = data.get('timestamp_ms', 0)
            fv = v.get('fix_valid')   # True / False / None(ausente: firmware antiguo)

            ad = data.get('anchor_distances', {})
            anchor_distances = {str(i): ad.get(str(i), ad.get(str(i * 10), 0.0)) for i in range(1, 7)}
            sg = (data.get('sigma_m', []) + [None, None, None])[:3]
            ar = data.get('anchor_rssi', {})
            af = data.get('anchor_fp', {})
            an = data.get('anchor_nlos', {})
            fix_age = data.get('fix_age_ms')
            utc_s = data.get('utc_s')
            dt_timestamp = datetime.datetime.fromtimestamp(timestamp_system)
            row = [
                dt_timestamp.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3], tag_id, x, y, z,
                anchor_distances['1'], anchor_distances['2'], anchor_distances['3'],
                anchor_distances['4'], anchor_distances['5'], anchor_distances['6'],
                device_timestamp,
                sg[0] if sg[0] is not None else '',
                sg[1] if sg[1] is not None else '',
                sg[2] if sg[2] is not None else '',
                data.get('fix_valid', ''),
                fix_age if fix_age is not None else '',
                data.get('z_clamped', ''),
                data.get('seq', ''),
                utc_s if utc_s is not None else '',
                ar.get('1', ''), ar.get('2', ''), ar.get('3', ''),
                ar.get('4', ''), ar.get('5', ''), ar.get('6', ''),
                af.get('1', ''), af.get('2', ''), af.get('3', ''),
                af.get('4', ''), af.get('5', ''), af.get('6', ''),
                data.get('boot_id', ''),
                data.get('utc_ms', ''),
            ] + [an.get(str(i), '') for i in range(1, 7)]
            line = ','.join(str(c) for c in row) + '\n'

            self._track_seq(tag_id, v.get('boot_id'), v.get('seq'))
            with self.file_lock:
                self.stats['positions_valid'] += 1
                if v.get('z_clamped') is True:
                    self.stats['z_clamped'] += 1
                if fv is False:
                    self.stats['stale_fixes'] += 1      # retenida: no cuenta como medida
                elif -1.0 <= x <= 11.6 and -1.0 <= y <= 7.35:  # room 10.60x6.35 + 1 m
                    self.stats['positions_in_bounds'] += 1
                else:
                    self.stats['positions_out_bounds'] += 1
                self.stats['last_position'] = [x, y, z]
                self.stats['last_timestamp'] = timestamp_system
                if self.positions_handle:
                    self.positions_handle.write(line)
        except Exception as e:
            print(f"Error position data: {e}")

    def _track_seq(self, tag_id, boot_id, seq):
        """Perdidas por huecos de seq (uint32, wrap). boot_id es aleatorio (esp_random):
        sin orden. Por tag se guarda el boot actual y los RETIRADOS: un mensaje retrasado
        de un boot retirado se clasifica 'delayed_old_boot' sin cambiar estado (no es un
        reinicio ni corrompe seq). Sin boot_id/seq no se afirma reinicio ni perdida."""
        if seq is None:
            return
        known = boot_id is not None
        if not known:
            return  # no mezclar secuencias legacy con un boot identificado
        with self.file_lock:
            st = self._seq_state.get(tag_id)
            if st is None:
                self._seq_state[tag_id] = {'boot': boot_id if known else None, 'seq': seq, 'retired': []}
                return
            if known and st['boot'] is not None and boot_id != st['boot']:
                if boot_id in st['retired']:
                    self.stats['delayed_old_boot'] += 1
                    return
                self.stats['reboots'] += 1
                st['retired'] = (st['retired'] + [st['boot']])[-64:]
                st['boot'], st['seq'] = boot_id, seq
                return
            if known and st['boot'] is not None:    # mismo boot
                d = (seq - st['seq']) % 2**32
                if d == 0 or d >= 2**31:
                    self.stats['dup_or_reordered'] += 1
                    return
                self.stats['lost_msgs'] += d - 1
            st['boot'] = boot_id if known else st['boot']
            st['seq'] = seq

    def print_statistics(self):
        """Print comprehensive real-time statistics"""
        uptime = time.time() - self.stats['start_time']
        
        print(f"\nUWB COLLECTOR STATISTICS ({uptime:.0f}s)")
        print("=" * 50)
        print(f"Total messages: {self.stats['total_messages']}")
        print(f"Ranging: {self.stats['ranging_messages']} ({self.stats['ranging_messages']/max(1,uptime):.1f}/s)")
        print(f"Positions: {self.stats['position_messages']} ({self.stats['position_messages']/max(1,uptime):.1f}/s)")
        
        # Data quality
        measured = self.stats['positions_in_bounds'] + self.stats['positions_out_bounds']
        if measured > 0:
            in_bounds_pct = self.stats['positions_in_bounds'] / measured * 100
            print(f"In valid area: {in_bounds_pct:.1f}% of {measured} measured fixes (excl. stale/invalid)")
        
        st = self.stats
        print(f"Stale fixes: {st['stale_fixes']}  z_clamped: {st['z_clamped']}  invalid: {st['invalid_payloads']}")
        print(f"Lost (seq gaps): {st['lost_msgs']}  dup/reorder: {st['dup_or_reordered']}  reboots: {st['reboots']}  delayed-old-boot: {st['delayed_old_boot']}")

        if self.stats['weak_signals'] + self.stats['strong_signals'] > 0:
            strong_pct = self.stats['strong_signals'] / (self.stats['weak_signals'] + self.stats['strong_signals']) * 100
            print(f"Strong signals: {strong_pct:.1f}%")
        
        # Individual anchors
        print(f"\nPer anchor:")
        for anchor_id, anchor_stats in self.stats['anchor_stats'].items():
            if anchor_stats['total'] > 0:
                response_rate = anchor_stats['responses'] / anchor_stats['total'] * 100
                avg_rssi = anchor_stats['rssi_sum'] / anchor_stats['responses'] if anchor_stats['responses'] > 0 else 0
                print(f"  A{anchor_id}: {response_rate:.0f}% resp, {avg_rssi:.0f}dBm")
        print("=" * 50)

    def run(self):
        """Execute main collector"""
        try:
            # Detect broker
            broker_ip, network_name = self.detect_mqtt_broker()
            if not broker_ip:
                print("No MQTT broker available")
                print("Solutions:")
                print("   - Enable iPhone hotspot 'iPhone of Nicolas'")  
                print("   - Connect to home WiFi 'MOVISTAR_PLUS_40B0'")
                print("   - Run local broker: mosquitto -v -p 1883")
                return False
                
            self.mqtt_server = broker_ip
            print(f"Using broker: {broker_ip} ({network_name})")
            
            # Connect
            self.client.connect(self.mqtt_server, self.mqtt_port, MQTT_KEEPALIVE)
            
            # Handler for Ctrl+C
            def signal_handler(sig, frame):
                print(f"\nStopping collector...")
                self.cleanup()
                sys.exit(0)
            
            signal.signal(signal.SIGINT, signal_handler)
            
            print("Collector started. Ctrl+C to stop.")
            print("Capturing UWB data - all measurements in meters")
            
            # Main loop
            last_stats = time.time()
            self.client.loop_start()
            
            while True:
                time.sleep(MQTT_LOOP_TIMEOUT)
                
                # Stats every 30 seconds
                if time.time() - last_stats > 30:
                    self.print_statistics()
                    last_stats = time.time()
                    
            return True
            
        except Exception as e:
            print(f"Error in collector: {e}")
            return False
        finally:
            self.cleanup()

    def cleanup(self):
        """Cleanup resources"""
        if getattr(self, '_cleaned', False):
            return
        self._cleaned = True
        print("\nCleaning up resources...")
        
        if self.client.is_connected():
            self.client.loop_stop()
            self.client.disconnect()
            
        if self.ranging_handle:
            self.ranging_handle.close()
            # print(f"Ranging closed: {os.path.basename(self.ranging_file)}")
            
        if self.positions_handle:
            self.positions_handle.close()
            print(f"Positions closed: {os.path.basename(self.positions_file)}")
            
        self.print_statistics()
        print("Collector stopped correctly")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TFG UWB - Data Collector for Anchors 1-6")
    parser.add_argument("--mqtt-server", help="MQTT broker IP (auto-detection if not specified)")
    parser.add_argument("--mqtt-port", type=int, default=1883, help="MQTT port")
    parser.add_argument("--output-dir", default="uwb_data", help="Output directory")
    
    args = parser.parse_args()
    
    collector = UWBDataCollector(
        mqtt_server=args.mqtt_server,
        mqtt_port=args.mqtt_port,
        output_dir=args.output_dir
    )
    
    success = collector.run()
    sys.exit(0 if success else 1)