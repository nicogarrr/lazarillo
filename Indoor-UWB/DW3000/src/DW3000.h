/*
 * Copyright (c) 2023 by Philipp Hafkemeyer
 * Qorvo DW3000 library for Arduino
 * 
 * This project is licensed under the GNU GPL v3.0 License.
 * you may not use this file except in compliance with the License.
 * 
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
*/

#ifndef Morse_h
#define Morse_h

#include "Arduino.h"
#include "DW3000Constants.h"


// Diagnostico crudo por trama recibida (opt-in; no cambia ninguna escala ni valor existente).
// Registros (direccion base:sub): IP_DIAG_1 0x0C:0x2C, IP_DIAG_2/3/4 0x0C:0x30/34/38, IP_DIAG_12 0x0C:0x58, DGC_DBG 0x03:0x60.
// Campos verificados en fuente (ver tests/host/DIAG_RAW_SOURCES.md): PAC = IP_DIAG_12[11:0]; DGC_DECISION = DGC_DBG[30:28];
// F1/F2/F3 = IP_DIAG_2/3/4[21:0] (con 2 bits fraccionarios). IP_DIAG_1 (channel area) mide 17 bits en C0 y 19 en D0/E0 segun
// el driver Qorvo para Android: se guarda la palabra de 32 bits SIN enmascarar para decidir la mascara fuera de linea.
struct DW3000RawDiag {
	uint32_t ip_diag1_raw;
	uint16_t pac;
	uint8_t dgc;
	uint32_t f1, f2, f3;
	bool valid;
};

class DW3000Class {
	public:
		static int config[9]; 

		// Chip Setup
		static void spiSelect(uint8_t cs);

		static void begin();
		static bool init(); // false if the chip never reached IDLE (bounded wait; was an endless loop)

		static void writeSysConfig();
		static void configureAsTX();
		static void setupGPIO();

		// Double-Sided Ranging
		static bool ds_sendFrame(int stage); // false if the chip never reported TX done
		static bool ds_sendRTInfo(int t_roundB, int t_replyB); // false if the chip never reported TX done
		static int  ds_processRTInfo(int t_roundA, int t_replyA, int t_roundB, int t_replyB, int clock_offset);
		static int  ds_getStage();
		static bool ds_isErrorFrame();
		static void ds_sendErrorFrame();

		// Radio Settings
		static void setChannel(uint8_t data);
		static void setPreambleLength(uint8_t data);
		static void setPreambleCode(uint8_t data);
		static void setPACSize(uint8_t data);
		static void setDatarate(uint8_t data);
		static void setPHRMode(uint8_t data);
		static void setPHRRate(uint8_t data);

		// Protocol Settings
		static void setMode(int mode);
		static void setTXFrame(unsigned long long frame_data);
		static void setFrameLength(int frame_len);
		static void setTXAntennaDelay(int delay);
		static void setRXAntennaDelay(int delay);
		static void setSenderID(int senderID);
		static void setDestinationID(int destID);

		// Status Checks
		static int receivedFrameSucc();
		static int sentFrameSucc();
		static int getSenderID();
		static int getDestinationID();
		static bool checkForIDLE();
		static bool checkSPI();

		// Radio Analytics
		static double getSignalStrength();
		static double getFirstPathSignalStrength();
		static void readRawDiag(DW3000RawDiag* d);
		static int getTXAntennaDelay();
		static long double getClockOffset();
		static long double getClockOffset(int32_t ext_clock_offset);
		static int getRawClockOffset();
		static float getTempInC();

		static unsigned long long readRXTimestamp();
		static unsigned long long readTXTimestamp();
		
		// Chip Interaction
		static uint32_t write(int base, int sub, uint32_t data, int data_len);
		static uint32_t write(int base, int sub, uint32_t data);

		static uint32_t read(int base, int sub);
		static uint8_t read8bit(int base, int sub);
		static uint32_t readOTP(uint8_t addr);
		
		// Delayed Sending Settings
		static void writeTXDelay(uint32_t delay);
		static void prepareDelayedTX();

		// Radio Stage Settings / Transfer and Receive Modes
		static void delayedTXThenRX();
		static void delayedTX();
		static void standardTX();
		static void standardRX();
		static void TXInstantRX();

		// DW3000 Firmware Interaction
		static void softReset();
		static void hardReset();
		static void clearSystemStatus();

		// Hardware Status Information
		static void pullLEDHigh(int led);
		static void pullLEDLow(int led);

		// Calculation and Conversion
		static double convertToCM(int dw3000_ps_units);
		static void calculateTXRXdiff();

		// Printing
		static void printRoundTripInformation();
		static void printDouble(double val, unsigned int precision, bool linebreak);

	private:
		// Single Bit Settings
		static void setBit(int reg_addr, int sub_addr, int shift, bool b);
		static void setBitLow(int reg_addr, int sub_addr, int shift);
		static void setBitHigh(int reg_addr, int sub_addr, int shift);

		// Fast Commands
		static void writeFastCommand(int cmd);

		// SPI Interaction
		static uint32_t readOrWriteFullAddress(uint32_t base, uint32_t sub, uint32_t data, uint32_t data_len, uint32_t readWriteBit);
		static uint32_t sendBytes(int b[], int lenB, int recLen); 
		
		//Soft Reset Helper Method
		static void clearAONConfig();

		// Other Helper Methods
		static unsigned int countBits(unsigned int number);
		static int checkForDevID();
};

extern DW3000Class DW3000;
#endif