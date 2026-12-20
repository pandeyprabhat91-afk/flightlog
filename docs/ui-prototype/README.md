# FlightLog UI/UX prototype (Phase 0)

Static high-fidelity prototype for the planned forensic-cockpit redesign. It is wired to a trimmed
snapshot of the real `00000003.BIN` analysis (`data.js`) and is not connected to the live app.

## Run

```bash
python3 -m http.server 8792 --bind 127.0.0.1   # from the flightlog directory
# open http://127.0.0.1:8792/docs/ui-prototype/index.html
```

## Screens

- **Overview** - verdict strip, fact ledger, track map + mode scrubber, Needs attention, system health tiles, flights.
- **Systems** - system tabs, metric strip, charts, compact check rows with evidence disclosure and Inspector drawer.
- **Timeline** - play/scrub controls, map follow, moment readout, event list, synced altitude/speed charts.
- **Evidence** - stream coverage, recording gaps, findings, not-assessable checks.
- **Report** - visual export cards, analyst notes, source fingerprint.
- **Compare** - saved-analysis picker mock.
- **Mobile** - bottom navigation, stacked cards, full-width map/charts.

Screenshots: `screenshots/overview-desktop.png`, `systems-desktop.png`, `timeline-desktop.png`,
`overview-mobile.png`.

Colours: ink `#10181F` rail, canvas `#F3F5F4`, surface `#FFFFFF`, accent cobalt `#2457C5`
plus semantic pass / caution / fail / unknown. Fonts: bundled Roboto variable (400/500/600) for UI and IBM Plex Mono for data.
