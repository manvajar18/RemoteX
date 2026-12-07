## Secure remote access (Tailscale)

RemoteX is reachable only from my own devices, over HTTPS, from any network.

- The backend listens on `127.0.0.1` only (not on the LAN).
- `tailscale serve --bg 8000` publishes it inside my private tailnet with a real HTTPS certificate.
- The app uses `https://<machine>.<tailnet>.ts.net`, and plain HTTP is blocked in release builds.
- Tailscale Funnel (public internet access) is never enabled.
- Token authentication, device pairing and instant revoke still apply on top of Tailscale.

Setup: install Tailscale on the PC and the phone with the same account, enable HTTPS in the Tailscale admin
console, run the backend with `--host 127.0.0.1`, then run `tailscale serve --bg 8000`.