# Arduino Firmware

This folder is an Arduino IDE sketch. Targets UNO R3 (ATmega328P, 16 MHz).

## Dependencies

Install via Library Manager or `arduino-cli lib install`:

- `Servo` — built-in, no install needed
- `DHT sensor library` by Adafruit

## Build + flash

### Using Arduino IDE 2.x

1. Open `rescue_robot.ino`
2. Board: Arduino AVR Boards → Arduino Uno
3. Port: `/dev/ttyACM0`
4. Sketch → Upload

### Using arduino-cli

```bash
arduino-cli core install arduino:avr
arduino-cli lib install "DHT sensor library"
arduino-cli compile --fqbn arduino:avr:uno .
arduino-cli upload  -p /dev/ttyACM0 --fqbn arduino:avr:uno .
```

### On the Pi (remote flash)

Stop P1 first so the serial port is free:

```bash
sudo systemctl stop rescue-robot-p3.service
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:uno .
sudo systemctl start rescue-robot-p3.service
```

## Testing without the Pi

Connect the Arduino to your laptop USB. Open Serial Monitor at **115200 baud,
Newline line ending**.

You should see `READY` once at startup, then 5 Hz telemetry lines.

Type commands:

```
MF120    <-- forward at speed 120
MS       <-- stop
V45,90   <-- pan 45°, tilt 90°
?        <-- query status (one immediate telemetry line)
X        <-- emergency stop (disarm until next M command)
H        <-- heartbeat (keeps dead-man fresh, does not change motors)
```

## SRAM / flash usage

Current build as of this writing:

- Program storage: ~14 kB of 32 kB (44% used)
- Dynamic memory: ~580 B of 2 kB (28% used)

There is substantial headroom for additional sensors or features.

## Dead-man behaviour verification

With motors running, unplug the USB cable. Motors should stop within 2 s.

With motors running and USB connected, leave Serial Monitor idle for 2 s.
Motors should stop (no heartbeats → dead-man fires). Send any command to
re-arm.

## Memory layout (for curious reviewers)

- Globals/app vars: ~300 B (see `rescue_robot.ino` top-of-file comment block)
- Servo library: ~24 B (uses Timer1)
- DHT library: ~32 B (1-wire state machine)
- Serial buffers: 128 B (64 RX + 64 TX, default)
- Stack: dynamic, typically <200 B

Total RAM headroom well under the 2 kB ceiling.
