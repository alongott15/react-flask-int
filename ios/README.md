# Rebel Run for iPhone (native app)

A native SwiftUI app for iOS 17+. It talks to the same Rebel Run server as the web app
(the Flask backend in `../backend`), so your plan, runs, XP and hangar are the same everywhere.

<table>
  <tr>
    <td><img src="../docs/screenshots/ios/12-dashboard.jpg" width="180" alt="Command deck"></td>
    <td><img src="../docs/screenshots/ios/15-launch-bay.jpg" width="180" alt="Launch bay"></td>
    <td><img src="../docs/screenshots/ios/16-live-run.jpg" width="180" alt="Live run"></td>
    <td><img src="../docs/screenshots/ios/17-debrief.jpg" width="180" alt="Debrief"></td>
  </tr>
  <tr>
    <td><img src="../docs/screenshots/ios/14-medbay-scan.jpg" width="180" alt="Med-bay scan"></td>
    <td><img src="../docs/screenshots/ios/21-galaxy-map.jpg" width="180" alt="Galaxy map"></td>
    <td><img src="../docs/screenshots/ios/24-galaxy-badges.jpg" width="180" alt="Badges"></td>
    <td><img src="../docs/screenshots/ios/25-settings.jpg" width="180" alt="Settings"></td>
  </tr>
</table>

All 25 screenshots in [docs/screenshots/ios](../docs/screenshots/ios) are taken by the UI tour on CI
(push a commit with `[screenshots]` in its message to refresh them).

What the native app adds over the web app:

| | Web app (PWA) | iPhone app |
|---|---|---|
| GPS with the screen locked | ✗ (screen must stay on) | ✓ background location |
| Lock Screen & Dynamic Island | ✗ | ✓ Live Activity: time, distance, pace, current interval |
| Apple Health | GPX import only | ✓ saves runs with route · ✓ imports Apple Watch runs |
| Voice crew over music | ✓ | ✓ ducks Spotify instead of pausing it |
| Haptics on interval changes / splits | limited | ✓ |
| Reminders | calendar feed | ✓ local notifications on mission days (+ calendar feed) |
| App lock | ✗ | ✓ Face ID / passcode |
| Passkeys | ✓ | ✓ (needs a paid Apple developer account, see below) |

Everything else is here too: onboarding and plan builder, the opening crawl, story transmissions,
command deck, med-bay check-ins, missions (move/skip/restore), launch bay, debrief and rewards,
logbook with charts and maps, GPX import/export, galaxy map, crew, hangar, badges, Spotify
mission soundtracks, sessions, security log, data export and account deletion.

---

## 1. Run a Rebel Run server

The app needs your server reachable over **HTTPS** (plain `http://` is only accepted for
`localhost` / `*.local` while developing). Follow [docs/DEPLOY.md](../docs/DEPLOY.md).
On first launch the app asks for the server address, e.g. `rebelrun.example.com`.

## 2. Install the app on your iPhone

Pick one:

### A. Mac + Xcode with your free Apple ID (simplest)

1. Install Xcode 16+ from the Mac App Store, then XcodeGen: `brew install xcodegen`.
2. Make the bundle ID yours (free accounts need a unique one). In `ios/project.yml` change
   `com.rebelrun.app` (and `com.rebelrun.app.widgets`, `…tests`, `…uitests`) to e.g. `com.yourname.rebelrun`.
3. Generate and open the project:
   ```bash
   cd ios
   xcodegen generate
   open RebelRun.xcodeproj
   ```
4. Select the **RebelRun** target → *Signing & Capabilities* → Team: your Apple ID (“Personal Team”).
   Do the same for **RebelRunWidgets**.
5. Plug in your iPhone, enable *Settings → Privacy & Security → Developer Mode*, pick it as the run
   destination and press ▶︎. The first time, trust the developer in *Settings → General → VPN & Device Management*.

Apps signed with a free account expire after **7 days** — just press ▶︎ again to refresh.

### B. Unsigned IPA from CI + AltStore / SideStore (no Mac needed after setup)

Every push builds `RebelRun-unsigned.ipa` (GitHub → Actions → **iOS** → artifacts).
Install it with [AltStore](https://altstore.io) or [SideStore](https://sidestore.io), which sign it
with your Apple ID on-device. The same 7-day refresh applies (AltStore does it automatically).

### C. TestFlight / App Store (paid Apple Developer Program, $99/year)

Set your team in Xcode, then *Product → Archive → Distribute App → TestFlight*.
No 7-day expiry, and you can turn on passkeys (below).

---

## 3. First launch

1. Enter your server address → **Connect**.
2. **Enlist** (or sign in). The first account on a fresh server becomes yours.
3. Answer BX-42's briefing — the plan is built for you.
4. Allow **Location → While Using the App** when you launch your first run. Tracking keeps going
   with the screen locked (you'll see the blue location pill). The app never tracks outside a run.
5. Optional, in **Settings**: Apple Health, mission reminders, Face ID lock, Spotify, calendar feed.

## Passkeys (optional, paid account)

iOS only lets an app use passkeys for a domain that vouches for it:

1. Server: set `APPLE_APP_IDS=<TEAMID>.<bundle id>` (e.g. `ABCDE12345.com.yourname.rebelrun`).
   The server then publishes `/.well-known/apple-app-site-association`.
2. App: add this to `ios/RebelRun/RebelRun.entitlements`, with your server's host:
   ```xml
   <key>com.apple.developer.associated-domains</key>
   <array><string>webcredentials:rebelrun.example.com</string></array>
   ```
3. Rebuild. *Settings → Passkeys → Add a passkey*, then sign in with Face ID.

Passkeys created in Safari for the web app work in the native app too (same domain, iCloud Keychain).
Associated Domains isn't available to free accounts — password sign-in (with iCloud Keychain
autofill) works everywhere.

## Spotify

Works the same as on the web: your server needs `SPOTIFY_CLIENT_ID` (see DEPLOY.md). Connecting
from the app opens a secure Apple sign-in sheet; the server hands it a one-time link and ties the
Spotify callback to that sheet with a short-lived browser cookie, then returns you to the app via
`rebelrun://spotify`. Spotify tokens stay encrypted on the server — never on the phone.
Premium lets the app start and control playback; on Free, playlists open in the Spotify app.

---

## Security notes

- Session and CSRF cookies are kept in the **Keychain** (`AfterFirstUnlockThisDeviceOnly`), never in
  plain files; URLSession's own cookie store and cache are disabled. Cookies are bound to the server
  host and cleared if you switch servers.
- Every state-changing request carries the CSRF token, exactly like the web app; the server's
  session revocation, lockouts and rate limits apply unchanged.
- HTTPS is enforced for any non-local server (App Transport Security + the app's own check).
- The in-progress run checkpoint uses iOS file protection; it is deleted as soon as the run is saved
  or discarded.
- Optional Face ID / passcode lock after 2 minutes in the background (never mid-run).

## Development

```bash
cd ios && xcodegen generate
# unit tests (model decoding against real API fixtures, intervals, tracker filter, story, cookies)
xcodebuild test -project RebelRun.xcodeproj -scheme RebelRun -destination 'platform=iOS Simulator,name=iPhone 16 Pro'
```

- The **UI tour** (`RebelRunUITests`) drives the whole app — sign-up, onboarding, crawl, a run,
  rewards, galaxy, settings — and saves screenshots. It runs when a server is listening on
  `http://localhost:5000` (`cd backend && flask --app wsgi run --port 5000`) and skips otherwise.
- Regenerate the API fixtures after changing the backend: `cd backend && python tools/export_ios_fixtures.py`.
- `crew.json` (characters and story lines) is exported from `frontend/src/lib/crew.ts` so both apps
  tell the same story.
- CI (`.github/workflows/ios.yml`) builds on macOS, runs both test targets on a simulator against a
  real local server, uploads the screenshots and an unsigned IPA.

```
ios/
  project.yml            XcodeGen project (app, Live Activity extension, unit + UI tests)
  RebelRun/
    App/                 entry point, app state, root navigation, Face ID lock, reminders
    Core/                API client + Keychain cookie jar, models, formatting, intervals, crew & story, geo
    Design/              theme tokens, components (holo panels, blade bars, buttons), starfield, art views
    Features/            Setup, Auth (+passkeys), Onboarding, Story, Dashboard (+med-bay), Missions,
                         Run (tracker, controller, voice crew, live/debrief), Logbook, Galaxy (+hangar),
                         Settings (+soundtracks), Health, Spotify
    Resources/           asset catalog (portraits, planets, droids, ships, icon), fonts (OFL), crew.json
  RebelRunWidgets/       Live Activity for Lock Screen & Dynamic Island
  Shared/                ActivityKit attributes shared by app and widget
  RebelRunTests/         XCTest + JSON fixtures captured from the real API
  RebelRunUITests/       end-to-end UI tour with screenshots
```
