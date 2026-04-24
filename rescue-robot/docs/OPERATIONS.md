# Operations Runbook

Practical procedures for running, debugging, and recovering the rescue robot.

## Starting the system

Power on the Pi. Everything auto-starts via systemd:

1. `cloudflared.service` — tunnel connects to Cloudflare edge (~3 s)
2. `rescue-robot-p3.service` — P3 starts
3. P3 waits for `/dev/ttyACM0` and `/dev/video0` to appear (up to 60 s)
4. P3 spawns P1 and P2 in parallel
5. P1 opens Arduino serial, waits for `READY\n` banner
6. P2 opens camera and patches aiortc to use `h264_v4l2m2m`
7. Both report `/healthz` = ok
8. Chromium kiosk (user service) opens `http://127.0.0.1:8088/`

Total: ~15 s from power-on to operator-ready.

## Operator connection flow

1. Operator visits `https://dashboard.example.com` (Vercel).
2. First API call triggers Cloudflare Access sign-in.
3. After auth, dashboard hits `/api/ice-config` for TURN creds.
4. `ControlSocketService` opens `/control/ws`.
5. `MediaPeerService` acquires mic + camera, posts SDP offer to `/webrtc/offer`.
6. ICE completes via TURN relay (typically 2–4 s).
7. `MissionState` transitions `BOOTING → READY → DRIVING`.

## Common debugging

### "Dashboard shows Cannot reach robot"

```bash
# On the Pi:
sudo systemctl status rescue-robot-p3.service
sudo systemctl status cloudflared.service
sudo journalctl -fu rescue-robot-p3.service --since="5 minutes ago"
curl http://127.0.0.1:8003/healthz | jq .
```

Expected: P3 reports `p1.state=healthy`, `p2.state=healthy`.

### "Video connects but freezes after 10 seconds"

Usually a TURN bandwidth issue. Check:

```bash
curl http://127.0.0.1:8003/healthz | jq .turn
```

If `endpoint_in_use=none`, TURN is unreachable. The robot is on a network
that's blocking outbound UDP to the TURN server. Switch the 4G carrier or
enable the backup TURN.

### "Motors don't respond even though dashboard says DRIVING"

Check Arduino serial:

```bash
sudo systemctl stop rescue-robot-p3.service
# Now P1 is stopped and the serial port is free
picocom /dev/ttyACM0 -b 115200
# Type: ? <enter>
# Should see a telemetry line back
# Type: MF100 <enter>
# Motors should run forward. Stop with: MS <enter>
# Exit picocom: Ctrl-A, Ctrl-X
sudo systemctl start rescue-robot-p3.service
```

### "Arduino resets every time P1 starts"

Verify `dsrdtr=False` is being respected:

```bash
stty -F /dev/ttyACM0 -hupcl
```

The `hupcl` flag being on causes DTR to drop when the port closes, which
resets Arduino on reopen. `dsrdtr=False` + `-hupcl` is defence in depth.

### "Dashboard Command status is UP, but stays in BOOTING"

The `BOOTING` state is set when all three transports are DOWN. If command
has just come up but video/TURN haven't, the dashboard should transition to
`READY`. If it stays at `BOOTING`, check the browser console for WebRTC
errors — usually microphone/camera permissions.

## Frozen process recovery (automatic)

If P1 stops responding to `/healthz` for 30 s, P3 sends SIGTERM, waits 3 s,
then SIGKILL, then respawns. This is logged:

```
WARN killing_frozen service=p1 pid=1234 reason=frozen
INFO spawned       service=p1 pid=1456 reason=frozen
```

Downtime: ~35 s. During this window, the Arduino dead-man has fired (2 s
after the last command), so the robot is safely stopped.

## Manual E-stop

From the dashboard: press **Space** or click **EMERGENCY STOP**.

Programmatically:
```bash
echo 'X' | sudo -u rescue-robot socat - /dev/ttyACM0,b115200
```

Note: this requires P1 to be stopped (it holds the serial lock). For
emergency, just cut power to the motor rail.

## Log locations

- `sudo journalctl -u rescue-robot-p3.service` — P3 + children (stdout/err)
- `sudo journalctl -u cloudflared.service` — tunnel daemon
- `/var/log/rescue-robot/` — reserved (currently unused, journald is canonical)

All Python logs are structured JSON. Grep by field:

```bash
sudo journalctl -u rescue-robot-p3.service -o cat | jq 'select(.event=="motor_rejected")'
```

## Updating

```bash
cd /path/to/repo
git pull
sudo bash deploy/install.sh       # rsyncs code + restarts services
```

Arduino firmware updates require physical access (USB upload). Temporarily
stop P1 so the port is free:

```bash
sudo systemctl stop rescue-robot-p3.service
cd hardware/arduino/rescue_robot
arduino-cli compile --fqbn arduino:avr:uno .
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:uno .
sudo systemctl start rescue-robot-p3.service
```
