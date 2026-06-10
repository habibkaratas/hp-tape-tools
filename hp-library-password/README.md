# HP library / autoloader temporary front-panel password

When the **administrative password** on an HP tape library or autoloader front
panel is lost, these devices accept a **time-based service password** that you
compute from the unit's own clock. This regenerates it.

Same algorithm in two languages — use whichever you have:

- `hpe-tape-loader-reset.py` — Python 3
- `hpe-tape-loader-reset.js` — Node.js

## Supported families

Known to use this scheme: HP **1/8 G2** autoloader, and the **ESL E-Series**,
**EML**, **MSL G3 Series**, and **Galactica** libraries. Others in the same
generation may match.

## How to use

1. On the front panel, read the unit's **current date and hour**
   (typically `Main → Info → ...`; minutes are not used).
2. Run the tool with that date/hour:
   ```bash
   python hpe-tape-loader-reset.py 2022 1 1 0      # YYYY MM DD HH
   node   hpe-tape-loader-reset.js  2022 1 1 0
   ```
   With no arguments it uses the constants set at the top of the file.
3. Enter the printed code in the front-panel service/password menu. The code
   is valid **only for that date and hour**, so don't dawdle — if the hour
   rolls over, regenerate it.

## Algorithm

```
c = (hour*1001 + day*101 + month + year) * 123
if c > 99_999_999:  ->  44122333          # overflow fallback
else:
    squash each digit into 1..4:  0|9 -> 1,  >4 -> minus 4,  else unchanged
    left-pad with '1' to 8 digits
```

The digits are constrained to **1–4** because these panels enter the password
with four navigation buttons. The code is **hour-dependent**, so it rotates
every hour.

### Note on the 8-digit padding

This implementation always pads to **8 digits** (matching the larger-library
behaviour). Some earlier autoloader reimplementations only ever prepend a
single `1`, which yields a 7-digit code in the early-hours case where the
multiplied value lands at 6 digits. If your specific unit rejects the 8-digit
form at low hours, try the single-`1` variant for that device.

## Intent

This is the documented vendor recovery path for a **lost administrative
password**, for use by the owner/administrator of the equipment to restore
front-panel access. It does not bypass data security or encryption — it only
unlocks the library's own control panel.
