#!/usr/bin/env python3
"""
OFX Enhancer
Enhances OFX transaction files with rich merchant details from associated CSV exports.
Specifically populates the <MEMO> tag (which Banktivity imports into its Note field)
with formatted merchant location and category details.
"""

import argparse
import csv
import html
import os
import re
import shutil
import subprocess
import sys
from typing import Callable, Dict, List, Optional, Tuple

# ==============================================================================
# Configuration & Formatting Parameters
# ==============================================================================

DEFAULT_CREATE_BACKUP: bool = True
CITY_UPPERCASE: bool = True
LOCATION_SEPARATOR: str = ", "
CATEGORY_SEPARATOR: str = " - "


def clean_text(text: Optional[str]) -> str:
    """Strip whitespace and normalize non-breaking spaces."""
    if not text:
        return ""
    return text.replace("\xa0", " ").strip()


def parse_amount(amt_str: Optional[str]) -> float:
    """Parse a currency string like '$8.76' or '-$731.42' to a float."""
    if not amt_str:
        return 0.0
    cleaned = re.sub(r"[^\d.-]", "", amt_str.strip())
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def default_format_memo(
    city: str,
    state: str,
    country: str,
    category: str,
    city_upper: bool = CITY_UPPERCASE,
    loc_sep: str = LOCATION_SEPARATOR,
    cat_sep: str = CATEGORY_SEPARATOR,
) -> str:
    """
    Format merchant geographic and category details into a memo string.
    
    Guarantees:
    - City is capitalized (if city_upper is True).
    - State and Country preserve original casing.
    - No dangling commas when fields (e.g. State) are missing.
    - Non-breaking spaces and redundant whitespaces are cleaned.
    
    Example output:
    "VANCOUVER, BC, CAN - Eating Places and Restaurants"
    "GIZA, EGY - Government Services - Not Elsewhere Classified"
    """
    cleaned_city = clean_text(city)
    if city_upper and cleaned_city:
        cleaned_city = cleaned_city.upper()

    cleaned_state = clean_text(state)
    cleaned_country = clean_text(country)
    cleaned_category = clean_text(category)

    # Clean location components without dangling commas
    loc_parts = [p for p in (cleaned_city, cleaned_state, cleaned_country) if p]
    location = loc_sep.join(loc_parts)

    if location and cleaned_category:
        return f"{location}{cat_sep}{cleaned_category}"
    elif location:
        return location
    elif cleaned_category:
        return cleaned_category
    return ""


def is_payment_transaction(stmttrn_xml: str, csv_row: Optional[Dict[str, str]] = None) -> bool:
    """
    Determine whether a transaction is a payment / credit card payment.
    Payment transactions should not have a MEMO tag added.
    """
    trntype_m = re.search(r"<TRNTYPE>(.*?)</TRNTYPE>", stmttrn_xml, re.IGNORECASE)
    if trntype_m and trntype_m.group(1).strip().upper() == "PAYMENT":
        return True

    name_m = re.search(r"<NAME>(.*?)</NAME>", stmttrn_xml, re.IGNORECASE)
    if name_m and "PAYMENT" in name_m.group(1).upper():
        return True

    if csv_row:
        merchant_name = clean_text(csv_row.get("Merchant Name", "")).upper()
        if merchant_name.startswith("PAYMENT"):
            return True
        activity_type = clean_text(csv_row.get("Activity Type", "")).upper()
        if "PAYMENT" in activity_type:
            return True
        # If no merchant city and no category description, it is likely a non-purchase transaction
        cat = clean_text(csv_row.get("Merchant Category Description", ""))
        city = clean_text(csv_row.get("Merchant City", ""))
        if not cat and not city and "PAYMENT" in merchant_name:
            return True

    return False


def escape_xml(text: str) -> str:
    """Escape XML special characters for valid OFX representation."""
    return html.escape(text, quote=False)


# ==============================================================================
# OFX Enhancement Core Logic
# ==============================================================================

def enhance_ofx(
    csv_path: str,
    ofx_path: str,
    create_backup: bool = DEFAULT_CREATE_BACKUP,
    dry_run: bool = False,
    format_fn: Callable[..., str] = default_format_memo,
) -> Dict[str, object]:
    """
    Enhance the OFX file using data from the CSV file.
    
    Returns a dictionary summarizing the results:
    {
        "total": int,
        "updated": int,
        "payments": int,
        "unmatched": int,
        "backup_path": Optional[str],
        "csv_path": str,
        "ofx_path": str
    }
    """
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    if not os.path.exists(ofx_path):
        raise FileNotFoundError(f"OFX file not found: {ofx_path}")

    # Read CSV records
    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        csv_rows = list(reader)

    # Build CSV candidate pools keyed by Reference Number
    csv_pool_by_ref: Dict[str, List[Dict[str, str]]] = {}
    for row in csv_rows:
        ref = clean_text(row.get("Reference Number", ""))
        if ref:
            csv_pool_by_ref.setdefault(ref, []).append(row)

    # Read OFX content
    with open(ofx_path, mode="r", encoding="utf-8", errors="replace") as f:
        ofx_content = f.read()

    # Pattern to match each STMTTRN element
    stmttrn_pattern = re.compile(r"(<STMTTRN>.*?</STMTTRN>)", re.DOTALL | re.IGNORECASE)
    matches = list(stmttrn_pattern.finditer(ofx_content))

    updated_count = 0
    payment_count = 0
    unmatched_count = 0
    new_chunks = []
    last_end = 0

    for match in matches:
        start, end = match.span()
        new_chunks.append(ofx_content[last_end:start])
        last_end = end

        stmttrn_xml = match.group(1)

        fitid_m = re.search(r"<FITID>(.*?)</FITID>", stmttrn_xml, re.IGNORECASE)
        amt_m = re.search(r"<TRNAMT>(.*?)</TRNAMT>", stmttrn_xml, re.IGNORECASE)

        fitid = clean_text(fitid_m.group(1)) if fitid_m else ""
        trnamt = parse_amount(amt_m.group(1)) if amt_m else 0.0

        # Check if payment
        if is_payment_transaction(stmttrn_xml):
            payment_count += 1
            new_chunks.append(stmttrn_xml)
            continue

        # Find matching CSV row: reference number matches suffix or substring of FITID
        matched_row: Optional[Dict[str, str]] = None
        candidate_ref = None

        for ref, rows in csv_pool_by_ref.items():
            if ref and (fitid.endswith(ref) or ref in fitid):
                candidate_ref = ref
                if len(rows) == 1:
                    matched_row = rows[0]
                else:
                    # Match by amount among multiple rows with the same reference number
                    for r in rows:
                        row_amt = parse_amount(r.get("Amount"))
                        if abs(abs(trnamt) - abs(row_amt)) < 0.005:
                            matched_row = r
                            break
                    if not matched_row and rows:
                        matched_row = rows[0]
                break

        if candidate_ref and matched_row:
            csv_pool_by_ref[candidate_ref].remove(matched_row)

        if not matched_row:
            unmatched_count += 1
            new_chunks.append(stmttrn_xml)
            continue

        # Check if matched row itself indicates a payment
        if is_payment_transaction(stmttrn_xml, matched_row):
            payment_count += 1
            new_chunks.append(stmttrn_xml)
            continue

        # Format memo
        city = matched_row.get("Merchant City", "")
        state = matched_row.get("Merchant State or Province", "")
        country = matched_row.get("Merchant Country Code", "")
        category = matched_row.get("Merchant Category Description", "")

        memo_text = format_fn(city, state, country, category)
        if not memo_text:
            new_chunks.append(stmttrn_xml)
            continue

        escaped_memo = escape_xml(memo_text)
        memo_tag = f"<MEMO>{escaped_memo}</MEMO>"

        # Update or insert <MEMO>
        if re.search(r"<MEMO>.*?</MEMO>", stmttrn_xml, re.IGNORECASE):
            updated_stmttrn = re.sub(
                r"<MEMO>.*?</MEMO>",
                memo_tag,
                stmttrn_xml,
                count=1,
                flags=re.IGNORECASE,
            )
        elif re.search(r"</NAME>", stmttrn_xml, re.IGNORECASE):
            updated_stmttrn = re.sub(
                r"(</NAME>)",
                rf"\1{memo_tag}",
                stmttrn_xml,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            updated_stmttrn = re.sub(
                r"(</STMTTRN>)",
                rf"{memo_tag}\1",
                stmttrn_xml,
                count=1,
                flags=re.IGNORECASE,
            )

        new_chunks.append(updated_stmttrn)
        updated_count += 1

    new_chunks.append(ofx_content[last_end:])
    modified_ofx = "".join(new_chunks)

    backup_path = None
    if not dry_run:
        if create_backup:
            backup_path = ofx_path + ".bak"
            shutil.copy2(ofx_path, backup_path)

        with open(ofx_path, mode="w", encoding="utf-8") as f:
            f.write(modified_ofx)

    return {
        "total": len(matches),
        "updated": updated_count,
        "payments": payment_count,
        "unmatched": unmatched_count,
        "backup_path": backup_path,
        "csv_path": csv_path,
        "ofx_path": ofx_path,
    }


# ==============================================================================
# macOS Integration & Notifications
# ==============================================================================

def send_macos_notification(title: str, message: str, subtitle: str = "") -> None:
    """Send a native macOS user notification via AppleScript."""
    try:
        title_esc = title.replace('"', '\\"')
        msg_esc = message.replace('"', '\\"')
        subtitle_esc = subtitle.replace('"', '\\"')

        sub_part = f'subtitle "{subtitle_esc}"' if subtitle_esc else ""
        script = f'display notification "{msg_esc}" with title "{title_esc}" {sub_part}'
        subprocess.run(["osascript", "-e", script], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def resolve_file_pair(files: List[str]) -> Tuple[str, str]:
    """
    Given a list of file paths (from Finder or CLI), identify which is CSV and which is OFX.
    Raises ValueError if not exactly one CSV and one OFX file are provided.
    """
    if len(files) != 2:
        raise ValueError(f"Expected exactly 2 files (1 .csv and 1 .ofx), but received {len(files)} files.")

    csv_candidates = [f for f in files if f.lower().endswith(".csv")]
    ofx_candidates = [f for f in files if f.lower().endswith(".ofx")]

    if len(csv_candidates) == 1 and len(ofx_candidates) == 1:
        return csv_candidates[0], ofx_candidates[0]

    # If extensions weren't definitive, inspect file content
    def is_ofx(path: str) -> bool:
        try:
            with open(path, "r", errors="ignore") as f:
                head = f.read(500)
                return "<OFX>" in head.upper() or "OFXHEADER" in head.upper()
        except Exception:
            return False

    if is_ofx(files[0]) and not is_ofx(files[1]):
        return files[1], files[0]
    elif is_ofx(files[1]) and not is_ofx(files[0]):
        return files[0], files[1]

    raise ValueError("Could not distinguish one .csv and one .ofx file from the selected files.")


# ==============================================================================
# Command Line Interface
# ==============================================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Enhance OFX transaction records with merchant details from a matching CSV file."
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="The two files selected in Finder (1 .csv and 1 .ofx in any order).",
    )
    parser.add_argument("--csv", dest="csv_path", help="Explicit path to CSV file.")
    parser.add_argument("--ofx", dest="ofx_path", help="Explicit path to OFX file.")
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Do not create a .bak backup before overwriting the OFX file.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect changes without writing to disk.",
    )
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Display macOS notification banner upon completion or failure.",
    )
    parser.add_argument(
        "--install-quick-action",
        action="store_true",
        help="Install Finder Quick Action to ~/Library/Services.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.install_quick_action:
        from install_quick_action import install_quick_action
        success = install_quick_action()
        return 0 if success else 1

    csv_path = args.csv_path
    ofx_path = args.ofx_path

    if not csv_path or not ofx_path:
        if len(args.files) == 2:
            try:
                csv_path, ofx_path = resolve_file_pair(args.files)
            except ValueError as e:
                msg = str(e)
                print(f"Error: {msg}", file=sys.stderr)
                if args.notify:
                    send_macos_notification("Enhance OFX Error", msg)
                return 1
        else:
            msg = f"Expected 2 files (1 .csv and 1 .ofx), but received {len(args.files)}."
            print(f"Error: {msg}\nUsage: enhance_ofx.py <file.csv> <file.ofx>", file=sys.stderr)
            if args.notify:
                send_macos_notification("Enhance OFX Error", msg)
            return 1

    create_backup = not args.no_backup

    try:
        result = enhance_ofx(
            csv_path=csv_path,
            ofx_path=ofx_path,
            create_backup=create_backup,
            dry_run=args.dry_run,
        )

        ofx_name = os.path.basename(ofx_path)
        updated = result["updated"]
        total = result["total"]
        payments = result["payments"]
        unmatched = result["unmatched"]

        summary_msg = f"{updated} of {total} transactions updated ({payments} payments skipped)."
        if unmatched:
            summary_msg += f" {unmatched} unmatched."

        print(f"Success: {ofx_name}")
        print(f"  {summary_msg}")
        if result["backup_path"]:
            print(f"  Backup saved to: {result['backup_path']}")

        if args.notify:
            send_macos_notification(
                title="Enhance OFX",
                message=summary_msg,
                subtitle=f"{ofx_name} Updated",
            )
        return 0

    except Exception as e:
        err_msg = str(e)
        print(f"Error processing files: {err_msg}", file=sys.stderr)
        if args.notify:
            send_macos_notification("Enhance OFX Failed", err_msg)
        return 1


if __name__ == "__main__":
    sys.exit(main())
