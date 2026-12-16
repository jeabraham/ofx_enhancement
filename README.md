# OFX Enhancer

Enhances OFX transaction files with rich merchant details from matching CSV statements. Specifically populates the OFX `<MEMO>` tag (which **Banktivity** maps into its **Note** field) with formatted merchant location and category details.

---

## Features

- **Banktivity Compatible**: Populates the `<MEMO>` tag, which imports directly into Banktivity's transaction - level **Note** field.
- **Smart Formatting**:
  - Capitalizes **Merchant City** (e.g., `VANCOUVER`).
  - Preserves original casing for **State** and **Country** (e.g., `BC, CAN`, `tur, TUR`).
  - Cleans whitespace and non - breaking spaces.
  - Prevents dangling commas when fields (e.g., State) are missing (e.g., `GIZA, EGY - Government Services`).
  - Parameterized so formatting can be adjusted easily.
- **Automatic Match & Disambiguation**: Matches OFX `FITID` suffixes to CSV `Reference Number` records, using transaction amounts to disambiguate identical reference numbers.
- **Excludes Payments**: Skips adding `<MEMO>` tags to payment transactions (e.g., `PAYMENT THANK YOU`).
- **Safe Backups**: Creates a `.bak` backup file (e.g., `statement.ofx.bak`) before overwriting. Can be disabled once confident.
- **macOS Quick Action**: Fully integrated into Finder's context menu with desktop notification banners. Self - contained bundle with fallback embedded script for portability.

---

## How to Use

### Option 1: macOS Finder Quick Action (Recommended)

1. Open **Finder** and navigate to the folder with your files.
2. Highlight both the `.csv` and `.ofx` files (in any order).
3. Right - click (or control - click) and select **Quick Actions** → **Enhance OFX**.
4. A macOS notification will appear in the top - right corner summarizing the update (e.g., `81 of 82 transactions updated (1 payments skipped)`).

### Option 2: Command Line

You can run the enhancer directly in terminal:

```bash
# Pass both files in any order
./enhance_ofx.py path/to/statement.csv path/to/statement.ofx

# Without creating a .bak backup
./enhance_ofx.py --no-backup statement.csv statement.ofx

# Dry run (test changes without saving to disk)
./enhance_ofx.py --dry-run statement.csv statement.ofx

# With desktop notification
./enhance_ofx.py --notify statement.csv statement.ofx
```

---

## Enabling the Quick Action in macOS Settings

If you copy `Enhance OFX.workflow` to another Mac (or if it does not appear in your right - click menu), follow these steps to enable and unblock it:

### Step 1: Clear the Gatekeeper Quarantine Flag (Crucial for Transferred Files)

When files are transferred across Macs (via AirDrop, email, zip, USB, or iCloud Drive), macOS attaches a hidden `com.apple.quarantine` attribute. When quarantined, macOS **silently ignores** the workflow and will not display it in the Quick Actions menu.

Open **Terminal** on the destination machine and run:

```bash
xattr -cr ~/Library/Services/Enhance\ OFX.workflow
```

*(This strips the quarantine attribute from the workflow bundle.)*

---

### Step 2: Enable in System Settings

Depending on your macOS version, the Quick Actions toggles are located in different sections:

#### Fastest Shortcut (All macOS versions):
1. In **Finder**, right - click *any* file.
2. Hover over **Quick Actions** in the menu and click **Customize...** at the bottom of the list.
3. This opens the exact System Settings pane directly. Ensure **Enhance OFX** is checked.

#### Manual Navigation by macOS Version:

- **macOS Sequoia (15)**:
  1. Open **System Settings** → **General** → **Login Items & Extensions**.
  2. Scroll down to the **Extensions** section.
  3. Click **Finder** (or **Quick Actions**).
  4. Ensure the checkbox for **Enhance OFX** is turned **ON**.

- **macOS Sonoma (14) & macOS Ventura (13)**:
  1. Open **System Settings** → **Privacy & Security**.
  2. Scroll down to the bottom and click **Extensions**.
  3. Click **Finder**.
  4. Ensure the toggle for **Enhance OFX** is turned **ON**.

- **Keyboard Shortcuts (All macOS versions)**:
  1. Open **System Settings** → **Keyboard** → click **Keyboard Shortcuts...**.
  2. Select **Services** in the left sidebar.
  3. Expand **Files and Folders**.
  4. Ensure the checkbox for **Enhance OFX** is checked.

---

### Step 3: Refresh the Services Menu & Finder

If it still does not appear immediately, force macOS to reload its services database by running:

```bash
/System/Library/CoreServices/pbs -flush
killall Finder
```

Or double - click `~/Library/Services/Enhance OFX.workflow` (which opens it in **Automator**), then press **Cmd + S** to save and register it with the operating system.

---

## Installing on Another Machine

To install cleanly on any machine, copy this repository (or `install_quick_action.py` and `enhance_ofx.py`) and run:

```bash
python3 install_quick_action.py
```

This installer automatically builds the self - contained `.workflow` bundle with an embedded copy of `enhance_ofx.py`, installs it to `~/Library/Services/`, strips any quarantine flags, and flushes the services cache.

---

## Configuration & Formatting Parameters

At the top of `enhance_ofx.py`, you can customize:

```python
DEFAULT_CREATE_BACKUP: bool = True     # Set to False to stop creating .bak files
CITY_UPPERCASE: bool = True            # Capitalize city names
LOCATION_SEPARATOR: str = ", "         # Separator between city, state, country
CATEGORY_SEPARATOR: str = " - "        # Separator before merchant category
```

---

## Testing

Run the test suite with:

```bash
python3 test_enhance_ofx.py
```
