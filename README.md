# iLidl

Unofficial Python client and CLI for Lidl UK receipts and coupons. It uses the same API as the
lidl.co.uk website, authenticated by your logged-in browser session.

## Installation

```bash
pip install ilidl

# Or with uv
uv add ilidl
```

## Authentication

1. Log in at [lidl.co.uk](https://www.lidl.co.uk) in your browser.
2. Tell iLidl which browser to read the session from:

```bash
ilidl login --browser brave
```

This checks the session works and saves the browser name to `~/.config/ilidl/config.toml`.
Cookies are read from the browser on every run, so iLidl picks up the browser's refreshed session.
On macOS the first run asks for Keychain access to the browser's "Safe Storage" key. If it fails
with "Unable to read database file", macOS is blocking your terminal app from reading the
browser's data: add the terminal app under System Settings > Privacy & Security > Full Disk
Access, then restart it.

Supported browsers: `arc`, `brave`, `chrome`, `chromium`, `edge`, `firefox`, `librewolf`, `opera`,
`opera_gx`, `safari`, `vivaldi` (via [browser-cookie3](https://github.com/borisbabic/browser_cookie3)).

If the cookie store cannot be read, copy the cookies from DevTools instead. Open
[your receipts](https://www.lidl.co.uk/mre/), then in DevTools > Network pick a request to
`www.lidl.co.uk/mre/api/...` and copy its `Cookie` request header. `document.cookie` will not
work because the session cookie is HttpOnly.

```bash
export LIDL_COOKIE='authToken=...; ldi-session-info=...'
```

The session token (`authToken`) lasts 30 minutes. When it has expired, iLidl renews it the way the
website does, using your accounts.lidl.com login from the same browser. If that login has expired
too, commands fail with "Lidl session expired": log in at
[lidl.co.uk/mre](https://www.lidl.co.uk/mre/) in the browser and retry. A `LIDL_COOKIE` session
cannot be renewed, so it stops working after 30 minutes.

### Running on a server

A server or bot has no browser to read cookies from, and logging in there is blocked by
reCAPTCHA. Instead, log in once in a browser on your own computer and export the session to a
file:

```bash
ilidl login --browser brave --export lidl-session.txt
```

Copy the file to the server and point iLidl at it:

```bash
export LIDL_COOKIE_FILE=/path/to/lidl-session.txt
ilidl receipts --limit 1
```

The file works like a password, so it is created readable only by you; keep it that way. When the
30-minute token expires, iLidl renews it through the accounts.lidl.com login in the file and
saves the new cookies back, so the file must be writable.

The renewal works only while the accounts.lidl.com login is still valid. Lidl does not say how long
that is: a login left unused for about five weeks had expired. Using it regularly may keep it
alive, so run something cheap on a timer, for example every 6 hours from cron:

```text
0 */6 * * * LIDL_COOKIE_FILE=/path/to/lidl-session.txt ilidl receipts --limit 1 > /dev/null
```

When the login has expired, commands fail with "Lidl session expired". Log in again in the browser
and export the file again. `ilidl doctor` also works with `LIDL_COOKIE_FILE`.

Only one process should renew at a time. Two processes renewing at once each save their own
cookies, and the file keeps whichever saved last.

### Troubleshooting

`ilidl doctor` runs through the setup as a checklist and says how to fix each problem: which
browser it reads, whether the cookies can be read, whether you are logged in, when the session
token expires, whether it can be renewed, and whether receipts and coupons load. It never prints
cookie values.

```text
  ✓ Cookie source            brave browser
  ✓ Read cookies             15 lidl.co.uk, 7 accounts.lidl.com
  ✓ Logged in to lidl.co.uk  authToken cookie found
  ✓ Session token            Expired at 12:54, iLidl will renew it
  ✓ Renewal login            accounts.lidl.com cookies found
  ✓ Lidl session             Renewed and signed in
  ✓ Receipts                 Latest 29 Oct 2026, £12.17 at Llandaff
  ✓ Coupons                  17 available, 16 active
```

Use `ilidl doctor --browser chrome` to check a browser before running `login`.

## CLI usage

```bash
# Receipts (newest first)
ilidl receipts                      # all receipts
ilidl receipts --limit 10
ilidl receipts --from 2026-10-01 --to 2026-10-31
ilidl receipt latest                # most recent receipt with line items
ilidl receipt <id>

# Coupons
ilidl coupons list
ilidl coupons activate <id> [<id>...]
ilidl coupons activate --all        # every inactive coupon that can be activated now
ilidl coupons deactivate <id> [<id>...]
```

`receipts`, `receipt` and `coupons list` support `--json`.

`coupons activate --all` re-lists coupons first. Time-slot coupons, such as the bakery 20% coupon,
get a new ID for each slot, and coupons that have not started yet are skipped.

## Library usage

```python
from ilidl import LidlClient
from ilidl.auth import load_cookies

with LidlClient(load_cookies("brave")) as client:
    receipt = client.latest_receipt()
    for item in receipt.items:
        print(item.name, item.quantity, item.price)
        for discount in item.discounts:
            print("  ", discount.description, -discount.amount)

    for coupon in client.coupons():
        if not coupon.is_activated:
            client.activate_coupon(coupon.id)  # raises CouponError if Lidl refuses
```

On a server, load a session file from `ilidl login --export` instead. The client saves renewed
cookies back to the file:

```python
from ilidl.auth import load_cookie_file

with LidlClient(load_cookie_file("/path/to/lidl-session.txt")) as client:
    print(client.latest_receipt().total)
```

Money values are `Decimal`. `client.receipts()` yields receipt summaries (no line items) and fetches
pages lazily; `client.receipt(id)` fetches the line items.

## Notes

- Only Lidl UK (`www.lidl.co.uk`) is supported.
- Line items come from the receipt's printed HTML, which tags each line with `data-*` attributes.
  See [docs/lidl-web-api.md](docs/lidl-web-api.md) for the endpoints and markup.
- The API is undocumented and may change without notice.
