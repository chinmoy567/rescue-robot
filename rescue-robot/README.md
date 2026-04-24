# Rescue Robot

Teleoperated rescue robot for disaster-response scenarios. One operator, one
robot, full two-way video + audio + sensors over 4G, worldwide range via
Cloudflare Tunnel + TURN relay.

## Architecture at a glance

```
┌──────────────────────────────────┐
│ FRONTEND                         │
│  Operator dashboard (Vercel)     │
│  Victim display (Pi HDMI kiosk)  │
└──────────────┬───────────────────┘
               │
   ┌───────────┼───────────┐
   │ TCP       │ UDP       │
   │ Cloudflare│ TURN relay│
   │ Tunnel    │           │
   └───────────┼───────────┘
               │
┌──────────────▼───────────────────┐
│ EDGE (Raspberry Pi 4)             │
│  P1 Control Server (FastAPI)     │
│  P2 Media Server (aiortc)        │
│  P3 Watchdog (supervises P1+P2)  │
└──────────────┬───────────────────┘
               │ USB serial 115200
┌──────────────▼───────────────────┐
│ HARDWARE                         │
│  Arduino UNO R3                  │
│  BTS7960 × 2 motor drivers       │
│  HC-SR04, MQ-136, DHT11, PIR, IR │
└──────────────────────────────────┘
```

## Repository layout

```
rescue-robot/
├── hardware/arduino/rescue_robot/   # Firmware: .ino + pins.h + config.h
├── software/
│   ├── shared/                       # Logging, CF Access, TURN creds
│   ├── p1_control_server/            # Arduino link, GPS, command WS
│   ├── p2_media_server/              # aiortc + hw H.264 + victim display
│   └── p3_watchdog/                  # Process supervisor
├── frontend/operator_dashboard/     # React/TypeScript/Tailwind
├── deploy/
│   ├── pi_setup/provision.sh        # One-shot Pi provisioning
│   ├── systemd/                      # .service files
│   ├── cloudflared/config.yml       # Tunnel ingress rules
│   ├── rescue-robot.sudoers         # P3 → systemctl restart cloudflared
│   ├── .env.example                  # Template for /etc/rescue-robot/.env
│   └── install.sh                    # Deploy code to Pi
└── docs/
    ├── WIRING.md                     # Pin-by-pin hardware reference
    ├── PROTOCOL.md                   # Serial + WebSocket + HTTP contracts
    └── OPERATIONS.md                 # Runbook: start, stop, debug
```

## Prerequisites

- Raspberry Pi 4 (4 GB or 8 GB) running Raspberry Pi OS Bookworm 64-bit
- Arduino UNO R3
- Hardware as listed in `docs/WIRING.md`
- Cloudflare account (free tier) with a domain
- Metered.ca account (free tier, 50 GB/month) for TURN — or self-hosted coturn
- Vercel account (free) for dashboard hosting

## First-time setup

```bash
# On a fresh Pi
sudo bash deploy/pi_setup/provision.sh
sudo reboot

# After reboot
sudo cp deploy/.env.example /etc/rescue-robot/.env
sudo nano /etc/rescue-robot/.env      # fill in secrets

sudo cloudflared tunnel login
sudo cloudflared tunnel create rescue-robot
sudo cloudflared tunnel route dns rescue-robot robot.example.com
sudo nano /etc/cloudflared/config.yml # paste the tunnel UUID

sudo bash deploy/install.sh

# Flash the Arduino (from your laptop, then plug into Pi)
cd hardware/arduino/rescue_robot
arduino-cli compile --fqbn arduino:avr:uno .
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:uno .

# Deploy the dashboard to Vercel
cd frontend/operator_dashboard
npm install
npm run build
vercel deploy --prod
```

## What's deliberately out of scope

- Multi-robot coordination (one operator, one robot)
- Mobile companion app (desktop/laptop browser only)
- Autonomous navigation (teleoperated end-to-end)
- SLAM / 3D mapping (GPS track + path polyline only)
- User accounts beyond Cloudflare Access (one access policy)

## License

MIT.
