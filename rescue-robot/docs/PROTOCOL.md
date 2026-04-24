# Protocol Reference

Every interface between components in the system is defined here.
Implementation details are in the corresponding source files; this is the
public contract.

## 1. Arduino ↔ P1 (USB Serial)

**Transport:** USB CDC ACM, 115200 8N1, LF-terminated ASCII lines.
**Ownership:** P1 holds `/dev/ttyACM0` with `O_EXCL` + `fcntl.flock`.
**DTR handling:** P1 opens with `dsrdtr=False` to suppress reset.

### Commands (P1 → Arduino)

| Command | Format | Purpose |
|---------|--------|---------|
| Motor | `M<dir><speed>\n` | `dir ∈ {F,B,L,R,S}`, `speed ∈ 0..255` |
| Servo | `V<pan>,<tilt>\n` | Each 0..180 |
| Heartbeat | `H\n` | Keep dead-man fresh only; does not change motors |
| Status | `?\n` | Returns one telemetry line immediately |
| E-stop | `X\n` | Hard disarm until next `M` command |

Examples: `MF180\n`, `MB100\n`, `MS\n`, `V90,45\n`, `H\n`.

### Telemetry (Arduino → P1, every 200 ms)

16 fields, comma-separated, LF-terminated. Fixed positional order — P1
rejects any line without exactly 16 fields.

```
<fw_state>,<motor_left_dir>,<motor_left_pwm>,<motor_right_dir>,<motor_right_pwm>,
<pan>,<tilt>,<armed>,<distance_cm>,<pir>,<temp_c_x10>,<humidity>,<gas_raw>,
<ir_left>,<ir_right>,<millis>\n
```

Example:
```
1,1,180,1,180,90,90,1,45,0,285,65,312,0,0,123456789
```

- `temp_c_x10`: temperature × 10 as integer (28.5 °C → `285`)
- `millis`: uint32 rolls over ~49 days; Pi tolerates
- `armed=1` iff `(millis() - last_command_time) ≤ 2000`

### Boot banner

On reset, Arduino sends `READY\n` exactly once. P1 waits up to 5 s for this
banner before declaring handshake failure (exit code 3).

---

## 2. Browser ↔ P1 (WebSocket `/control/ws`)

**Transport:** WSS over Cloudflare Tunnel.
**Auth:** `Cf-Access-Jwt-Assertion` header (injected by Cloudflare Access).
**Format:** JSON text frames.

### Outbound (browser → P1)

```json
{"type":"motor","direction":"forward|backward|left|right|stop","speed":0..255,"ts":1716287234.56}
{"type":"servo","pan":0..180,"tilt":0..180,"ts":…}
{"type":"heartbeat","ts":…}
{"type":"resume_from","ts":1716287234.56}
{"type":"estop","ts":…}
{"type":"ack_alert","alert_id":"abc-123"}
```

### Inbound (P1 → browser)

**Telemetry** (every 200 ms):
```json
{
  "type":"telemetry","server_ts":1716287234.56,
  "temperature_c":28.5,"humidity_pct":65,"gas_raw":312,
  "distance_cm":45,"pir":0,"ir_left":0,"ir_right":0,
  "lat":23.5149,"lon":91.1959,"gps_fix":3,"gps_sats":9,
  "motor_left_dir":1,"motor_left_pwm":180,
  "motor_right_dir":1,"motor_right_pwm":180,
  "pan_deg":90,"tilt_deg":90,"armed":1,
  "turn_primary_reachable":true,"turn_backup_reachable":true,
  "turn_endpoint_in_use":"primary",
  "clients_connected":1,"last_telem_age_ms":180
}
```

**Buffered telemetry** (after `resume_from`):
```json
{"type":"buffered_telemetry","snapshots":[…],"gap_start":…,"gap_end":…}
```

**Alert** (edge-triggered on threshold breach):
```json
{"type":"alert","alert_id":"uuid","severity":"warning|critical",
 "sensor":"gas|temperature|distance|pir","value":…,"threshold":…,
 "message":"…","ts":…}
```

**Alert clear** (threshold returns to safe):
```json
{"type":"alert_clear","sensor":"gas","ts":…}
```

**Command rejected**:
```json
{"type":"command_rejected","reason":"grammar|rate_limit|obstacle|disarmed",
 "detail":{…},"original":{…}}
```

---

## 3. Browser → P1 (HTTP `/api/ice-config`)

**Method:** GET
**Auth:** `Cf-Access-Jwt-Assertion` header
**Rate limit:** 5 per minute per operator email

### Response 200
```json
{
  "ice_servers":[
    {"urls":["turn:primary:3478?transport=udp","turn:primary:443?transport=tcp"],
     "username":"1716316834:operator@org.example","credential":"<base64-hmac>"},
    {"urls":["turn:backup:3478?transport=udp"],
     "username":"1716316834:operator@org.example","credential":"<base64-hmac>"}
  ],
  "ice_transport_policy":"relay",
  "expires_at":1716316834
}
```

Username format: `<expires-unix>:<operator-id>`.
Password: `base64(HMAC-SHA1(TURN_STATIC_AUTH_SECRET, username))`.
Same secret is configured in coturn as `static-auth-secret`.

### Error responses

- `401`: missing or invalid Cf Access JWT
- `429`: rate limited (5/min exceeded)

---

## 4. Browser → P2 (HTTP `/webrtc/offer`)

**Method:** POST
**Auth:** `Cf-Access-Jwt-Assertion` header
**Content-Type:** `application/json`

### Request
```json
{"sdp":"v=0\r\no=- ...","type":"offer"}
```

### Response 200
```json
{"sdp":"v=0\r\no=- ...","type":"answer"}
```

Handles both initial offers and ICE-restart offers. aiortc distinguishes
automatically via ICE ufrag change.

---

## 5. Victim kiosk → P2 (HTTP `/webrtc/victim-offer`)

Same shape as `/webrtc/offer`. **Localhost only** — P2 rejects
non-loopback client IPs. Not exposed via cloudflared.

---

## 6. `/healthz` endpoints

Every process exposes `GET /healthz` returning JSON. HTTP 200 for
`ok`/`degraded`, 503 for `error`.

### P1
```json
{"status":"ok","serial_connected":true,"last_telem_age_ms":180,
 "gps_fix":3,"gps_sats":9,"clients_connected":1,
 "uptime_s":245,"version":"1.0.0"}
```

### P2
```json
{"status":"ok","camera_opened":true,"mic_opened":true,"speaker_opened":true,
 "active_peer_connections":1,"ice_states":["connected"],
 "encoder":"h264_v4l2m2m","uptime_s":245,"version":"1.0.0"}
```

### P3
```json
{"status":"ok","version":"1.0.0","uptime_s":12340,
 "p1":{"state":"healthy","pid":1234,"uptime_s":12000,"strikes":0,"reported":{…}},
 "p2":{"state":"healthy","pid":1235,"uptime_s":12000,"strikes":0,"reported":{…}},
 "cloudflared":{"healthy":true},
 "turn":{"primary_reachable":true,"backup_reachable":true,"endpoint_in_use":"primary","last_check_ts":…}}
```

---

## 7. Shared file: `/run/rescue-robot/turn_status.json`

Written atomically by P3 (write-to-temp + rename) every 30 s.
Read by P1 every 5 s.

```json
{
  "primary_reachable": true,
  "backup_reachable": true,
  "endpoint_in_use": "primary",
  "last_check_ts": 1716287234.56
}
```

---

## 8. Exit code contract

Enforced between P1/P2 and P3's ProcessManager.

| Code | Meaning | P3 response |
|------|---------|-------------|
| 0 | Clean exit (likely duplicate detected) | Wait 10 s, check pgrep, spawn only if none |
| 1 | Generic crash | Respawn immediate (500 ms debounce) |
| 2 | Config / validation error | Respawn immediate |
| 3 | Arduino handshake failure (P1) | Wait 5 s, respawn |
| 4 | Device open failed (camera/serial) | Wait 5 s, respawn |
| 100 | Fatal (corrupt config) | **Do not respawn** — human intervention required |
