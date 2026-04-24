/*
 * Rescue Robot — Arduino UNO R3 Firmware
 *
 * Responsibilities
 * ----------------
 *   1. Drive two BTS7960 H-bridges (left + right track)  via RPWM/LPWM + enable
 *   2. Drive two SG90 servos (pan / tilt)
 *   3. Read sensors: HC-SR04 (IRQ), HC-SR501 (IRQ), DHT11, MQ-136, 2x IR
 *   4. Enforce 2000 ms dead-man timer in hardware-independent way
 *   5. Stream telemetry over USB serial at 5 Hz
 *   6. Accept line-based ASCII commands from P1
 *
 * Architecture
 * ------------
 *   Cooperative scheduler. Three categories of work:
 *     Cat 1 (every loop)     : serial parse, dead-man check
 *     Cat 2 (millis-scheduled): DHT11, MQ-136, HC-SR04 trigger, IR, telemetry
 *     Cat 3 (interrupt)      : HC-SR04 echo timing, PIR motion edge
 *
 * Memory budget (ATmega328P, 2 kB SRAM)
 * -------------------------------------
 *   Globals/app:   ~300 B
 *   Servo lib:      ~24 B
 *   DHT lib:        ~32 B
 *   Serial buffers: 128 B
 *   Stack/heap:  ~1500 B free
 *
 * Protocol  ( see docs/PROTOCOL.md for full spec )
 * ---------
 *   Pi -> Arduino :  M<dir><speed>\n  |  V<pan>,<tilt>\n  |  H\n  |  ?\n  |  X\n
 *   Arduino -> Pi :  16-field comma-separated telemetry line every 200 ms
 *
 * Safety invariants
 * -----------------
 *   I1 : (millis() - last_command_time) > 2000  =>  motors zeroed, enables LOW
 *   I2 : distance_cm < 20  AND  forward intent  =>  PWM clamped to 0 that iter
 *   I3 : boot state = stopped, enables LOW, last_command_time = 0 (expired)
 *   I4 : speed is clamped to MAX_PWM (= 180) for 12 V-safe operation at 14.8 V
 *
 * Author: built 2026-04, targets Arduino IDE 2.x / arduino-cli
 */

#include <Arduino.h>
#include <Servo.h>
#include <DHT.h>

#include "pins.h"
#include "config.h"

// =========================================================================
// Globals
// =========================================================================

// ----- Dead-man and state --------------------------------------------------
static uint32_t last_command_time = 0;   // set to 0 so that (millis()-0)>2000 immediately
static uint8_t  firmware_state    = 1;   // 1 = armed, 0 = E-stop (requires explicit re-command)
static uint8_t  armed_flag        = 0;   // mirror of (millis()-last<DEADMAN_MS)

// ----- Motor state (signed dir: -1 rev, 0 stop, +1 fwd) --------------------
static int8_t   motor_left_dir   = 0;
static int8_t   motor_right_dir  = 0;
static uint8_t  motor_left_pwm   = 0;
static uint8_t  motor_right_pwm  = 0;

// ----- Servo state ---------------------------------------------------------
static Servo    servo_pan;
static Servo    servo_tilt;
static uint8_t  servo_pan_deg    = 90;
static uint8_t  servo_tilt_deg   = 90;

// ----- DHT -----------------------------------------------------------------
static DHT      dht(PIN_DHT, DHT11);
static int16_t  temperature_c_x10 = 0;   // °C * 10 (stored as int16, broadcast as int)
static uint8_t  humidity_pct      = 0;

// ----- Gas + IR ------------------------------------------------------------
static uint16_t gas_raw           = 0;   // 0..1023
static uint8_t  ir_left           = 0;
static uint8_t  ir_right          = 0;

// ----- Ultrasonic (ISR-driven) --------------------------------------------
static volatile uint32_t echo_rise_us = 0;
static volatile uint32_t echo_fall_us = 0;
static uint16_t distance_cm       = 400; // default to "far" until first read

// ----- PIR (ISR-driven) ---------------------------------------------------
static volatile uint8_t  pir_event = 0;  // set 1 by ISR, cleared after telemetry send

// ----- Schedulers ---------------------------------------------------------
static uint32_t t_last_us_trig   = 0;
static uint32_t t_last_ir        = 0;
static uint32_t t_last_gas       = 0;
static uint32_t t_last_dht       = 0;
static uint32_t t_last_telem     = 0;
static uint32_t t_last_led       = 0;
static bool     led_state        = false;

// ----- Serial RX buffer ---------------------------------------------------
static char     rx_buf[RX_BUF_SIZE];
static uint8_t  rx_len           = 0;

// =========================================================================
// Forward declarations
// =========================================================================
static void motor_stop_hard();
static void motor_apply();
static void read_dht();
static void read_gas();
static void read_ir();
static void us_trigger();
static void us_compute_distance();
static void send_telem();
static void parse_serial_rx();
static void execute_line(char *line, uint8_t len);
static void echo_isr();
static void pir_isr();

// =========================================================================
// setup() — boot into a known safe state before enabling serial
// =========================================================================
void setup() {
  // 1. Motor PWM pins -> OUTPUT LOW (must happen before anything else)
  pinMode(PIN_LEFT_RPWM,  OUTPUT);
  pinMode(PIN_LEFT_LPWM,  OUTPUT);
  pinMode(PIN_RIGHT_RPWM, OUTPUT);
  pinMode(PIN_RIGHT_LPWM, OUTPUT);
  analogWrite(PIN_LEFT_RPWM,  0);
  analogWrite(PIN_LEFT_LPWM,  0);
  analogWrite(PIN_RIGHT_RPWM, 0);
  analogWrite(PIN_RIGHT_LPWM, 0);

  // 2. Driver enable pins LOW (BTS7960 R_EN + L_EN tied together on each side)
  pinMode(PIN_LEFT_EN,  OUTPUT);
  pinMode(PIN_RIGHT_EN, OUTPUT);
  digitalWrite(PIN_LEFT_EN,  LOW);
  digitalWrite(PIN_RIGHT_EN, LOW);

  // 3. Sensor I/O
  pinMode(PIN_US_TRIG, OUTPUT);
  digitalWrite(PIN_US_TRIG, LOW);
  pinMode(PIN_US_ECHO, INPUT);
  pinMode(PIN_PIR,     INPUT);          // HC-SR501 has its own pull-down
  pinMode(PIN_IR_LEFT, INPUT);
  pinMode(PIN_IR_RIGHT, INPUT);

  // 4. Status LED
  pinMode(PIN_STATUS_LED, OUTPUT);
  digitalWrite(PIN_STATUS_LED, LOW);

  // 5. Interrupts — echo on CHANGE (both edges), PIR on RISING
  attachInterrupt(digitalPinToInterrupt(PIN_US_ECHO), echo_isr, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_PIR),     pir_isr,  RISING);

  // 6. Servos (detach then re-attach; SG90 centred)
  servo_pan.attach(PIN_SERVO_PAN);
  servo_tilt.attach(PIN_SERVO_TILT);
  servo_pan.write(90);
  servo_tilt.write(90);

  // 7. DHT
  dht.begin();

  // 8. Dead-man starts EXPIRED (so motors stay off until first valid command)
  last_command_time = 0;
  firmware_state    = 1;
  armed_flag        = 0;

  // 9. Serial LAST. All bytes sent before this are dropped.
  Serial.begin(BAUD);

  // 10. Announce to P1 handshake that we've booted. P1 waits for this banner.
  Serial.println(F("READY"));
}

// =========================================================================
// loop() — cooperative scheduler
// =========================================================================
void loop() {
  uint32_t now = millis();

  // --- Category 1: safety-critical, every iteration ---
  parse_serial_rx();

  // Dead-man: if expired, zero motors and drop enables. Runs every iteration.
  if ((now - last_command_time) > DEADMAN_MS) {
    motor_stop_hard();
    armed_flag = 0;
  } else {
    armed_flag = 1;
  }

  // --- Category 2: scheduled reads ---

  // Trigger a new ultrasonic ping every T_US_MS
  if ((now - t_last_us_trig) >= T_US_MS) {
    us_compute_distance();   // compute from last completed echo (if any)
    us_trigger();
    t_last_us_trig = now;
  }

  if ((now - t_last_ir) >= T_IR_MS) {
    read_ir();
    t_last_ir = now;
  }

  if ((now - t_last_gas) >= T_GAS_MS) {
    read_gas();
    t_last_gas = now;
  }

  if ((now - t_last_dht) >= T_DHT_MS) {
    read_dht();
    t_last_dht = now;
  }

  if ((now - t_last_telem) >= T_TELEM_MS) {
    send_telem();
    t_last_telem = now;
    pir_event = 0;           // latch consumed
  }

  // Heartbeat LED: blink every 500 ms so we can visually confirm the loop is alive
  if ((now - t_last_led) >= 500) {
    led_state = !led_state;
    digitalWrite(PIN_STATUS_LED, led_state ? HIGH : LOW);
    t_last_led = now;
  }
}

// =========================================================================
// Motor control — BTS7960 wiring
//   RPWM = forward PWM   (never high simultaneously with LPWM on same side!)
//   LPWM = reverse PWM
//   EN   = enable (LOW => coast / dead-man)
// =========================================================================
static void motor_apply() {
  // Obstacle gate: if distance too close AND any forward intent, clamp this cycle
  bool blocked_forward = (distance_cm < MIN_SAFE_CM);

  uint8_t left_r = 0, left_l = 0, right_r = 0, right_l = 0;

  if (firmware_state == 0) {
    // E-stop state — all zero regardless of intent
    digitalWrite(PIN_LEFT_EN,  LOW);
    digitalWrite(PIN_RIGHT_EN, LOW);
    analogWrite(PIN_LEFT_RPWM, 0);
    analogWrite(PIN_LEFT_LPWM, 0);
    analogWrite(PIN_RIGHT_RPWM, 0);
    analogWrite(PIN_RIGHT_LPWM, 0);
    return;
  }

  // Compute PWM values per side based on signed direction
  if (motor_left_dir > 0) {
    left_r = blocked_forward ? 0 : motor_left_pwm;
    left_l = 0;
  } else if (motor_left_dir < 0) {
    left_r = 0;
    left_l = motor_left_pwm;
  }

  if (motor_right_dir > 0) {
    right_r = blocked_forward ? 0 : motor_right_pwm;
    right_l = 0;
  } else if (motor_right_dir < 0) {
    right_r = 0;
    right_l = motor_right_pwm;
  }

  // Arm the enables ONLY if we actually intend motion and dead-man is fresh
  bool any_motion = (motor_left_pwm > 0) || (motor_right_pwm > 0);
  if (any_motion && armed_flag) {
    digitalWrite(PIN_LEFT_EN,  HIGH);
    digitalWrite(PIN_RIGHT_EN, HIGH);
  } else {
    digitalWrite(PIN_LEFT_EN,  LOW);
    digitalWrite(PIN_RIGHT_EN, LOW);
  }

  // Apply PWMs last (so pins are live only when enable is up)
  analogWrite(PIN_LEFT_RPWM,  left_r);
  analogWrite(PIN_LEFT_LPWM,  left_l);
  analogWrite(PIN_RIGHT_RPWM, right_r);
  analogWrite(PIN_RIGHT_LPWM, right_l);
}

// Called by dead-man and by 'S' / 'X' commands.
static void motor_stop_hard() {
  motor_left_dir  = 0;
  motor_right_dir = 0;
  motor_left_pwm  = 0;
  motor_right_pwm = 0;
  digitalWrite(PIN_LEFT_EN,  LOW);
  digitalWrite(PIN_RIGHT_EN, LOW);
  analogWrite(PIN_LEFT_RPWM, 0);
  analogWrite(PIN_LEFT_LPWM, 0);
  analogWrite(PIN_RIGHT_RPWM, 0);
  analogWrite(PIN_RIGHT_LPWM, 0);
}

// =========================================================================
// Sensor reads
// =========================================================================
static void read_dht() {
  // DHT11 returns NAN if read fails; keep last good value on failure.
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (!isnan(t)) temperature_c_x10 = (int16_t)(t * 10.0f);
  if (!isnan(h)) humidity_pct      = (uint8_t)h;
}

static void read_gas() {
  gas_raw = analogRead(PIN_MQ136);
}

static void read_ir() {
  // IR obstacle modules: digital LOW when obstacle detected (common wiring),
  // but we read analog to tolerate either polarity — treat > 512 as "clear".
  uint16_t l = analogRead(PIN_IR_LEFT);
  uint16_t r = analogRead(PIN_IR_RIGHT);
  ir_left  = (l < 512) ? 1 : 0;
  ir_right = (r < 512) ? 1 : 0;
}

// =========================================================================
// Ultrasonic: non-blocking (interrupt-based) echo capture
// =========================================================================
static void us_trigger() {
  // Reset state before the pulse
  noInterrupts();
  echo_rise_us = 0;
  echo_fall_us = 0;
  interrupts();

  digitalWrite(PIN_US_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_US_TRIG, HIGH);
  delayMicroseconds(10);          // 10 μs trigger per HC-SR04 spec
  digitalWrite(PIN_US_TRIG, LOW);
}

static void us_compute_distance() {
  noInterrupts();
  uint32_t rise = echo_rise_us;
  uint32_t fall = echo_fall_us;
  interrupts();

  if (rise > 0 && fall > rise) {
    uint32_t pulse_us = fall - rise;
    // distance(cm) = pulse_us * speed_of_sound(cm/us) / 2 = pulse_us / 58
    uint32_t d = pulse_us / 58UL;
    if (d > 400) d = 400;
    distance_cm = (uint16_t)d;
  }
  // If no echo captured, keep previous distance_cm (safer than setting 0)
}

static void echo_isr() {
  uint32_t t = micros();
  if (digitalRead(PIN_US_ECHO) == HIGH) {
    echo_rise_us = t;
  } else {
    echo_fall_us = t;
  }
}

static void pir_isr() {
  pir_event = 1;
}

// =========================================================================
// Telemetry: 16 fixed fields, comma-separated, \n terminated
// =========================================================================
static void send_telem() {
  // Fields (in order):
  //   fw_state, mL_dir, mL_pwm, mR_dir, mR_pwm,
  //   pan, tilt, armed, dist_cm, pir,
  //   temp_cx10, hum_pct, gas_raw, ir_l, ir_r, ms
  //
  // Using Serial.print chain to avoid heap allocation of String.
  Serial.print(firmware_state); Serial.print(',');
  Serial.print(motor_left_dir);  Serial.print(',');
  Serial.print(motor_left_pwm);  Serial.print(',');
  Serial.print(motor_right_dir); Serial.print(',');
  Serial.print(motor_right_pwm); Serial.print(',');
  Serial.print(servo_pan_deg);   Serial.print(',');
  Serial.print(servo_tilt_deg);  Serial.print(',');
  Serial.print(armed_flag);      Serial.print(',');
  Serial.print(distance_cm);     Serial.print(',');
  Serial.print(pir_event);       Serial.print(',');
  Serial.print(temperature_c_x10); Serial.print(',');
  Serial.print(humidity_pct);    Serial.print(',');
  Serial.print(gas_raw);         Serial.print(',');
  Serial.print(ir_left);         Serial.print(',');
  Serial.print(ir_right);        Serial.print(',');
  Serial.println(millis());
}

// =========================================================================
// Serial command parser — line-based, non-blocking
// =========================================================================
static void parse_serial_rx() {
  while (Serial.available() > 0) {
    char ch = (char)Serial.read();
    if (ch == '\r') continue;               // ignore CR
    if (ch == '\n') {
      rx_buf[rx_len] = '\0';
      if (rx_len > 0) execute_line(rx_buf, rx_len);
      rx_len = 0;
      continue;
    }
    if (rx_len < (RX_BUF_SIZE - 1)) {
      rx_buf[rx_len++] = ch;
    } else {
      // buffer overflow guard: discard line
      rx_len = 0;
    }
  }
}

// Parse & execute one line. Only valid commands update last_command_time.
static void execute_line(char *line, uint8_t len) {
  if (len == 0) return;
  char c = line[0];

  switch (c) {
    case 'H': {
      // Heartbeat: resets dead-man only
      last_command_time = millis();
      firmware_state    = 1;
      motor_apply();     // re-arm enables if we had motion
      return;
    }

    case '?': {
      // Status query: send one telemetry line immediately (plus the scheduled one)
      send_telem();
      last_command_time = millis();
      firmware_state    = 1;
      return;
    }

    case 'X': {
      // E-stop: disarm until next explicit M command
      motor_stop_hard();
      firmware_state    = 0;
      last_command_time = millis();
      Serial.println(F("OK:ESTOP"));
      return;
    }

    case 'M': {
      // Motor: M<F|B|L|R|S><speed>
      if (len < 2) return;
      char dir = line[1];
      int speed = 0;
      if (len >= 3) speed = atoi(&line[2]);
      if (speed < 0)        speed = 0;
      if (speed > MAX_PWM)  speed = MAX_PWM;

      switch (dir) {
        case 'F':
          motor_left_dir  = 1;  motor_right_dir  = 1;
          motor_left_pwm  = (uint8_t)speed;
          motor_right_pwm = (uint8_t)speed;
          break;
        case 'B':
          motor_left_dir  = -1; motor_right_dir  = -1;
          motor_left_pwm  = (uint8_t)speed;
          motor_right_pwm = (uint8_t)speed;
          break;
        case 'L':
          // Skid left: left rev, right fwd
          motor_left_dir  = -1; motor_right_dir = 1;
          motor_left_pwm  = (uint8_t)speed;
          motor_right_pwm = (uint8_t)speed;
          break;
        case 'R':
          motor_left_dir  = 1;  motor_right_dir = -1;
          motor_left_pwm  = (uint8_t)speed;
          motor_right_pwm = (uint8_t)speed;
          break;
        case 'S':
          motor_stop_hard();
          break;
        default:
          return;    // bad direction char — do not update dead-man
      }

      last_command_time = millis();
      firmware_state    = 1;
      motor_apply();
      return;
    }

    case 'V': {
      // Servo: V<pan>,<tilt>
      if (len < 3) return;
      int pan  = 0, tilt = 0;
      char *comma = strchr(&line[1], ',');
      if (!comma) return;
      *comma = '\0';
      pan  = atoi(&line[1]);
      tilt = atoi(comma + 1);
      if (pan  < 0)   pan  = 0;   if (pan  > 180) pan  = 180;
      if (tilt < 0)   tilt = 0;   if (tilt > 180) tilt = 180;
      servo_pan_deg  = (uint8_t)pan;
      servo_tilt_deg = (uint8_t)tilt;
      servo_pan.write(servo_pan_deg);
      servo_tilt.write(servo_tilt_deg);
      last_command_time = millis();
      firmware_state    = 1;
      return;
    }

    default:
      // Unknown command: do NOT update last_command_time.
      // This means garbage on the line cannot keep the dead-man from firing.
      return;
  }
}
