# Ticket Assistant v3.1.1

Windows desktop application using PySide6 and Playwright to connect to a locally running Chrome session.

## Development setup

1. Install Python (the existing project has Python 3.11/3.13 bytecode; no supported-version matrix has been verified).
2. Run `install.bat` to create `.venv` and install `requirements.txt`.
3. Obtain a valid `license.json` from the project owner and place it beside `main.py`. Licenses and signing keys are intentionally not included in Git.
4. Run `run_chrome.bat`, then sign in to the ticket website manually.
5. Run `run.bat`.

The application connects to Chrome at `http://127.0.0.1:9222`. The launcher uses a local `ChromeProfile` directory, which must never be committed.

## Project layout

- `main.py`: application entry point and license validation.
- `ui/main_window.py`: desktop UI and worker thread.
- `bots/thaiticketmajor.py`: page detection, round selection, queue handling, zone and seat selection.
- `config/settings.py`: local browser and timing settings.
- `license/`: license validation and public verification key.
- `TicketAssistant_v3_1_1.spec`, `build_exe.bat`: Windows executable packaging.

## Round selection and queue entry fixes

The owner's reports ("some show rounds cannot be selected", "clicking to receive/join the queue does not work") were traced to these causes in `bots/thaiticketmajor.py`, reproduced with offline fixtures and fixed:

- Performance page: only the first event block was read, and rounds whose `query` differed from the block's majority were dropped, so those rounds raised "ไม่พบรอบการแสดง". All blocks are now read; `ticket_type` filters blocks when it matches.
- Round text matching: whitespace/newlines, `18.00` vs `18:00` and the `น.` suffix broke matches, while a partial match let `8:00` pick `18:00`. Matching is now normalized and token based (`match_rounds`).
- A requested round that is visible but not open yet used to stop the bot; it now waits and reloads the performance page.
- Booking dropdown `select#rdId`: AUTO replaced the round chosen on the performance page with the first option; disabled/placeholder options were not handled; a hidden native select timed out; `round_done` was set without checking the page loaded the round. The round is now confirmed (URL `rdId` / zone map) and retried at most 3 times; a missing or disabled round raises instead of continuing with another round.
- Queue click: under on-sale load the round/queue click waited for a slow navigation, then the fallback `el.click()`/`goto` aborted or crashed it. A started navigation is now awaited without re-navigating; links that open a new tab are followed.
- Queue detection used free page text: FAQ text on the performance page ("waiting room", "เข้าคิว") stopped the pre-sale refresh, and the queue page text "เข้าคิวแล้ว" was treated as the entry page. Detection now uses the queue host and real DOM (Join button, Queue-it widgets).
- Join waiting room: a disabled button was "clicked" with a synthetic event that bot-detect ignores, and success was reported anyway. The bot now waits for the button to be enabled, clicks once with a real click, confirms the page changed, and otherwise retries later. CAPTCHA/visitor verification stays manual.


## Speed and accuracy changes

Measured with the offline fixtures (local headless Chromium; over CDP to a real Chrome each saved round-trip is worth more):

| Step | Before | After |
|---|---|---|
| Read rounds on the performance page | 107 ms | 3 ms |
| Read a 40-zone image map | 957 ms | ~45 ms |
| Click zone until the seat map is ready | 3.6 s | ~0.25 s |

- Rounds and zones are read with one in-page JavaScript call instead of one call per element/attribute.
- Zones are clicked with a real mouse click on their position in the map image. The old Playwright click on `<area>` always timed out (2.2 s) and fell back to a synthetic JS call.
- A zone that does not open (sold out / popup) now fails over to the next zone in priority instead of stopping the bot; a site popup ends the wait immediately. When all zones fail, a new scan cycle starts.
- While waiting for the sale, the bot watches the local DOM every 0.2 s, so a round button enabled by the page's own JavaScript is clicked without waiting for the next reload. This sends no extra requests to the site.
- Removed a fixed 350 ms delay after the zone step.

### Tests

```
pip install playwright pytest
python -m pytest -q tests
```

The tests use sanitized HTML fixtures in `tests/fixtures/` served through `page.route()`; every other request is aborted, so no live site is contacted. Set `TTM_TEST_CHROMIUM` to a Chromium/Chrome executable if Playwright's bundled browser is not installed. The fixtures model the selectors the bot uses; they are not captures of the live site, so live verification on a real event is still required.

## License and build notes

The original builder documentation names 2026-09-30; `generate_tester_license.bat` currently specifies 2026-10-20. Both dates precede 2026-11-24. A valid owner-issued license is required for interactive testing; do not disable validation to work around this.

The `owner_tools/` directory, signing keys, issued licenses, archives, browser profiles, and generated builds are intentionally excluded. License-generation scripts require owner-only files and cannot run from a clean clone alone. `build_exe.bat` also expects a local `license.json` for distribution.

Keep visitor-presence/CAPTCHA checks manual and preserve the stop before payment. Do not commit cookies, session tokens, private keys, or unsanitized browser captures.

## Seat stage fixes ("free seat found but not booked")

Reproduced offline with `tests/fixtures/booking_seat_map.html` (`tests/test_seats.py`):

| Cause | Old behaviour | Now |
|---|---|---|
| Seat map drawn a moment after `#tableseats` appears | first snapshot saw 0 free → zone switched | re-snapshots up to 2.5 s before leaving the zone |
| `validateseat.php` slower than 1.8 s under load | `VALIDATE_TIMEOUT`, seat skipped | waits up to 8 s, but a "seat not available" popup still fails fast |
| Page marks the seat selected a little after the response | checked after 25 ms → `DOM_NOT_SELECTED` | waits up to 2 s for the selected mark |
| Unrelated modal/legend always visible on the seat page | every click counted as `SEAT_POPUP` | only popups that appear after the click count (`#popup_alert` always counts) |
| Response `{"result":1}` / `"true"` | treated as rejected | accepted |

The snapshot log now shows `Available N (ทั้งหมด T, ไม่ว่าง B, ราคาไม่ตรง P)` and the zone-switch line shows the reason.

## Auto-recovery in the zone / seat stage

Errors while picking a zone or seats (zone map not coming back, a zone page
that will not open, a seat map that breaks) no longer stop the bot. It logs
`♻️ เกิดปัญหา … / กู้คืนอัตโนมัติครั้งที่ N`, skips that zone for the current
cycle, waits a short back-off (0.5 s × attempts, max 5 s), returns to the zone
map URL of the same booking session and keeps scanning until STOP.

Still stops on purpose: login failure, round selection errors (so it never
books a different round than requested), a zone priority that matches no zone,
and anything after seats are held (confirmation step). A queue page is never
reloaded.

## Selling: programs, licenses and releases

`config/products.py` lists the programs sold: Ticket Assistant (`main.py`) and AI Clip Maker (`clip_main.py`). To sell another one, add an entry there, `<exe>_release.spec` and two PDFs in `customer/<key>/`.

- `SETUP.bat` (owner's Windows PC, once): packages, signing key, desktop icons, customer ZIPs, then the license window.
- `license_admin.py` (License Manager, `run_license_admin.bat`): pick the program, enter the customer's email, issue a code; it copies a chat message with the code. Sold outright by default, or for a number of days.
- `owner_key.py`: imports or creates `owner_tools/private_key.pem` (never overwrites it) and writes the matching `license/public_key.py`. If the public key changes, build the customer ZIPs again. The old `owner_tools/generate_license.py` is not used any more.
- `build_release.bat` -> `release/<exe>_v<version>.zip`: only the EXE, its two manuals and, for tickets, `run_chrome.bat`.

A code is the signed license in one line (`TA1-...`), bound to a program and an email, not a computer. It works offline; it cannot be revoked and nothing technical stops a buyer from sharing it, except that their email shows in the program. Older machine-bound and tester licenses still validate if the key is the same. `issued_licenses/` is git-ignored and contains customer emails. Never send `owner_tools/`, `issued_licenses/` or the License Manager to customers.

### AI Clip Maker

- Free: `cogvideox-flash` on `open.bigmodel.cn` (Zhipu). Paid: OpenRouter's video API, or Gemini Omni with a Google AI Studio key (Interactions API, request fields taken from the google-genai SDK; no free tier for video); models are in `PAID_MODELS` in `clip/providers.py` and prices refresh from OpenRouter's public list.
- Each customer uses their own API key, stored with Windows DPAPI. A submitted job is saved at once so it can be collected after a crash; submits are never retried automatically because they may cost money.
- Not tested with a real key yet. The free service's request fields come from its official Python SDK; its public API page lists the sizes, a 512 character prompt limit and no `duration` for the free model, so a clip may be shorter than 10 seconds.

### Sales material

`sales/index.html` is the ticket sales page; `sales/ads/` holds the Facebook images (`node sales/ads/render.cjs`) and captions. Manuals: edit `manuals/render.cjs`, then `python manuals/make_shots.py` and `node manuals/render.cjs`.
