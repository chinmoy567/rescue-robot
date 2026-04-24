/*
 * config.h — firmware-wide tuning constants.
 * Any numeric value that a reviewer might ask "why this number?" lives here.
 */
#ifndef RR_CONFIG_H
#define RR_CONFIG_H

// Serial
#define BAUD            115200

// Dead-man timer (ms).
// 2000 ms balances two failure modes:
//   too short (e.g. 500 ms): normal 4G cell-tower handovers (~1.5 s pauses)
//     would trigger false dead-man events, making the robot feel unreliable.
//   too long (e.g. 5000 ms): at 0.5 m/s that's 2.5 m of uncontrolled motion,
//     unacceptable near a trapped person.
// 2000 ms gives ~1 m worst-case uncontrolled travel and tolerates realistic
// network pauses.
#define DEADMAN_MS      2000

// PWM cap (0..255). 180 ≈ 70 % duty at 14.8 V ≈ 10.4 V average — safe for
// nominal-12 V motor windings fed directly from a 4S LiPo at full charge.
#define MAX_PWM         180

// Sensor cadences (ms).
// HC-SR04: 100 ms (10 Hz) — obstacle info must be fresh for the safety gate.
//          Minimum interval per datasheet: 60 ms (echo decay).
// IR:      100 ms — matches HC-SR04 so both edges feed the same gate.
// MQ-136:  500 ms — H2S concentration changes slowly; 20 s warm-up per boot.
// DHT11:   2000 ms — datasheet minimum interval; faster returns stale data.
// Telem:   200 ms (5 Hz) — matches Pi dashboard rate and P1 ring buffer cadence.
#define T_US_MS         100
#define T_IR_MS         100
#define T_GAS_MS        500
#define T_DHT_MS        2000
#define T_TELEM_MS      200

// Obstacle gate threshold. Forward motion is blocked when distance < this.
#define MIN_SAFE_CM     20

// Serial RX line buffer — longest legal command is "V180,180\n" = 10 chars.
#define RX_BUF_SIZE     32

#endif
