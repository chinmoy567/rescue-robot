/*
 * pins.h — central pin map. Edit here, nowhere else.
 * Matches the wiring diagram in docs/WIRING.md.
 */
#ifndef RR_PINS_H
#define RR_PINS_H

// --- BTS7960 left driver ---
#define PIN_LEFT_RPWM   5    // forward PWM (Timer0)
#define PIN_LEFT_LPWM   6    // reverse PWM (Timer0)
#define PIN_LEFT_EN     7    // R_EN + L_EN tied; HIGH = armed

// --- BTS7960 right driver ---
#define PIN_RIGHT_RPWM  11   // Timer2
#define PIN_RIGHT_LPWM  12   // Note: D12 has no PWM on UNO; see NOTE below
#define PIN_RIGHT_EN    8

// --- Servos (use PWM-capable pins on Timer1) ---
#define PIN_SERVO_PAN   9
#define PIN_SERVO_TILT  10

// --- Ultrasonic ---
#define PIN_US_TRIG     4
#define PIN_US_ECHO     2    // must be INT0 or INT1 capable (D2 or D3)

// --- PIR ---
#define PIN_PIR         3    // INT1

// --- DHT11 ---
#define PIN_DHT         A3   // A3 used as digital via DHT library

// --- MQ-136 ---
#define PIN_MQ136       A0

// --- IR obstacle ---
#define PIN_IR_LEFT     A1
#define PIN_IR_RIGHT    A2

// --- Status LED ---
#define PIN_STATUS_LED  13

/*
 * NOTE on D12 (PIN_RIGHT_LPWM):
 *   Arduino UNO R3 does NOT have hardware PWM on D12. The Servo library also
 *   uses Timer1, which would preclude D9/D10 hardware PWM.
 *
 *   For this firmware we use analogWrite() on D12 which falls back to a
 *   digital HIGH/LOW based on the duty threshold (>127 = HIGH, else LOW).
 *   That is acceptable here because:
 *     - We never drive RPWM and LPWM simultaneously (guarded in motor_apply),
 *       so D12 is either 0 (stop/forward) or active for reverse at full drive.
 *     - Reverse speed fidelity is less critical than forward.
 *
 *   If smooth reverse PWM is required, rewire RIGHT_LPWM to D3 (but then PIR
 *   must move to D2 and ECHO to D3, which is fine — both are INT-capable).
 *   The current layout was chosen so that PIR (RISING edge only) and ECHO
 *   (CHANGE edge, time-critical) both get dedicated interrupts.
 */

#endif
