# Wiring Reference

This is the authoritative pin-by-pin map. If it disagrees with the firmware,
the firmware is wrong — fix the firmware's `pins.h`, not this document.

## Power rails

```
                   ┌──────────────┐
14.8 V (4S LiPo) ──┤ BMS + 15A F  ├── 14.8 V motor rail
                   └──────┬───────┘
                          │
                          ├── BTS7960 #1 VM+ (left motors)
                          ├── BTS7960 #2 VM+ (right motors)
                          │
                          │     ┌─────────────┐
                          └─────┤ MP1584 buck ├── 5 V logic rail
                                └─────────────┘
                                              │
                                              ├── Arduino VIN
                                              ├── BTS7960 #1/#2 VCC (logic)
                                              ├── DHT11, MQ-136, HC-SR04 VCC
                                              ├── PIR VCC
                                              ├── SG90 × 2 VCC

Separate 5 V 3A buck (or USB power bank) → Pi USB-C, 7" LCD, fans
Pi 3.3 V rail → NEO-6M GPS VCC only
```

**Critical rules:**

- Motor rail and logic rail share ground, but power is isolated through the
  buck. Motor stall currents cannot brown out the Arduino.
- Do NOT power Arduino through both VIN and USB simultaneously. When
  deployed, USB is disconnected; during development, USB only (no VIN).
- The 15 A fuse on the motor rail is non-negotiable. Four 12 V gear motors
  at stall can draw 20 A combined — the fuse protects against a jammed
  wheel.

## Arduino UNO R3 pin assignments

| Pin | Dir | Wired to | Role |
|-----|-----|----------|------|
| D2 | IN (INT0) | HC-SR04 ECHO | Ultrasonic echo (interrupt, CHANGE edge) |
| D3 | IN (INT1) | HC-SR501 OUT | PIR motion (interrupt, RISING edge) |
| D4 | OUT | HC-SR04 TRIG | 10 μs trigger pulse |
| D5 | PWM | BTS7960-L **RPWM** | Left forward PWM |
| D6 | PWM | BTS7960-L **LPWM** | Left reverse PWM |
| D7 | OUT | BTS7960-L R_EN + L_EN (tied) | Left driver enable |
| D8 | OUT | BTS7960-R R_EN + L_EN (tied) | Right driver enable |
| D9 | PWM | SG90 pan servo signal | 0–180° |
| D10 | PWM | SG90 tilt servo signal | 0–180° |
| D11 | PWM | BTS7960-R **RPWM** | Right forward PWM |
| D12 | OUT | BTS7960-R **LPWM** | Right reverse PWM (see note) |
| D13 | OUT | Status LED | Heartbeat blink at 2 Hz |
| A0 | IN | MQ-136 AOUT | H₂S analog 0–5 V |
| A1 | IN | IR-left OUT | Digital, read as analog |
| A2 | IN | IR-right OUT | Digital, read as analog |
| A3 | IN | DHT11 DATA | 1-wire via DHT library |
| VIN | PWR | 5 V logic rail (when not USB) | 6–12 V input OK |
| USB | I/O | Pi USB-A | /dev/ttyACM0, 115200 8N1 |

### Note on D12

Arduino UNO R3 has no hardware PWM on D12 (no timer-compare output). Using
`analogWrite()` on D12 falls back to digital HIGH/LOW at duty > 127. This is
fine for our use because:

1. Reverse speed fidelity is less critical than forward.
2. The firmware never writes RPWM and LPWM simultaneously — they're mutually
   exclusive per the BTS7960 truth table.

If you need smooth reverse PWM on the right motor, rewire:

- BTS7960-R LPWM from D12 → D3
- PIR output from D3 → D12
- Move the PIR interrupt setup from INT1 to a pin-change interrupt

## Raspberry Pi 4 pin assignments

| Pi pin | Function | Wired to |
|--------|----------|----------|
| GPIO 15 (RXD, header pin 10) | UART RX | NEO-6M TX |
| GPIO 14 (TXD, header pin 8) | UART TX | NEO-6M RX (unused — GPS only TX) |
| 3.3 V (pin 1) | Power | NEO-6M VCC |
| GND (pin 6) | Ground | NEO-6M GND + common ground |
| USB-A #1 | USB 2.0 | Arduino UNO → /dev/ttyACM0 |
| USB-A #2 | USB 2.0 | Logitech C270 → /dev/video0 |
| USB-A #3 | USB 2.0 | USB audio (mic + speaker) |
| USB-A #4 | USB 2.0 | 4G LTE modem |
| Micro-HDMI | HDMI | 7" LCD panel (victim display) |

## BTS7960 truth table

| Intent | RPWM | LPWM | EN (R_EN+L_EN tied) |
|--------|------|------|---------------------|
| Forward | speed | 0 | HIGH |
| Backward | 0 | speed | HIGH |
| Brake | 0 | 0 | HIGH |
| Coast (dead-man) | 0 | 0 | LOW |

**Never** drive RPWM and LPWM simultaneously high — that's shoot-through
and will destroy the bridge.

## Skid steering logic

| Intent | Left motor | Right motor |
|--------|-----------|-------------|
| Forward | +speed | +speed |
| Backward | -speed | -speed |
| Left turn (skid) | -speed | +speed |
| Right turn (skid) | +speed | -speed |

Both motors run simultaneously. For gentler curves, reduce one side's speed
proportionally instead of reversing it — the firmware currently does full
skid; tuning curves is a future enhancement.
