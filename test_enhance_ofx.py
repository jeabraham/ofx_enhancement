#!/usr/bin/env python3
"""
Unit and integration tests for enhance_ofx.py
"""

import os
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET

from enhance_ofx import (
    clean_text,
    default_format_memo,
    enhance_ofx,
    escape_xml,
    is_payment_transaction,
    parse_amount,
    resolve_file_pair,
)


class TestMemoFormatting(unittest.TestCase):
    def test_full_fields(self):
        result = default_format_memo("Vancouver", "BC", "CAN", "Eating Places and Restaurants")
        self.assertEqual(result, "VANCOUVER, BC, CAN - Eating Places and Restaurants")

    def test_missing_state_no_dangling_comma(self):
        result = default_format_memo("Giza", "", "EGY", "Government Services")
        self.assertEqual(result, "GIZA, EGY - Government Services")

    def test_missing_state_and_country(self):
        result = default_format_memo("Cairo", "", "", "Museums")
        self.assertEqual(result, "CAIRO - Museums")

    def test_missing_city(self):
        result = default_format_memo("", "BC", "CAN", "Retail")
        self.assertEqual(result, "BC, CAN - Retail")

    def test_missing_category(self):
        result = default_format_memo("Vancouver", "BC", "CAN", "")
        self.assertEqual(result, "VANCOUVER, BC, CAN")

    def test_case_preservation_for_state_and_country(self):
        result = default_format_memo("Mardin", "tur", "TUR", "Historic Site")
        self.assertEqual(result, "MARDIN, tur, TUR - Historic Site")

    def test_non_breaking_space_and_whitespace(self):
        result = default_format_memo(" Cairo \xa0", " EGY ", " EGY ", " Gov\xa0Services \xa0")
        self.assertEqual(result, "CAIRO, EGY, EGY - Gov Services")

    def test_all_empty(self):
        result = default_format_memo("", "", "", "")
        self.assertEqual(result, "")


class TestHelperFunctions(unittest.TestCase):
    def test_parse_amount(self):
        self.assertAlmostEqual(parse_amount("$8.76"), 8.76)
        self.assertAlmostEqual(parse_amount("-$731.42"), -731.42)
        self.assertAlmostEqual(parse_amount("1,234.56"), 1234.56)
        self.assertAlmostEqual(parse_amount(""), 0.0)

    def test_escape_xml(self):
        self.assertEqual(escape_xml("AT&T Store"), "AT&amp;T Store")
        self.assertEqual(escape_xml("Item <One> & Two"), "Item &lt;One&gt; &amp; Two")

    def test_is_payment_transaction(self):
        stmttrn_pay = "<STMTTRN><TRNTYPE>PAYMENT</TRNTYPE><NAME>PAYMENT THANK YOU</NAME></STMTTRN>"
        self.assertTrue(is_payment_transaction(stmttrn_pay))

        stmttrn_debit = "<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><NAME>KFC</NAME></STMTTRN>"
        self.assertFalse(is_payment_transaction(stmttrn_debit))

        csv_row_pay = {"Merchant Name": "PAYMENT THANK YOU", "Merchant Category Description": "", "Merchant City": ""}
        self.assertTrue(is_payment_transaction(stmttrn_debit, csv_row_pay))

    def test_resolve_file_pair(self):
        csv_file = "statement.csv"
        ofx_file = "statement.ofx"

        c, o = resolve_file_pair([csv_file, ofx_file])
        self.assertEqual((c, o), (csv_file, ofx_file))

        c, o = resolve_file_pair([ofx_file, csv_file])
        self.assertEqual((c, o), (csv_file, ofx_file))

        with self.assertRaises(ValueError):
            resolve_file_pair(["one.csv"])

        with self.assertRaises(ValueError):
            resolve_file_pair(["one.csv", "two.csv", "three.ofx"])


class TestEnhanceOFXIntegration(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_enhance_synthetic_ofx(self):
        csv_content = """Date,Posted Date,Reference Number,Activity Type,Activity Status,Card Number,Merchant Category Description,Merchant Name,Merchant City,Merchant State or Province,Merchant Country Code,Merchant Postal Code,Amount,Rewards,Name on Card
2026-12-13,2026-12-14,"123456",TRANS,APPROVED,************3822,Eating Places and Restaurants,TST-Riviera Cafe,Vancouver,BC,CAN,V5Z3Z1,$15.50,,JOHN DOE
2026-12-10,2026-12-11,"999888",TRANS,APPROVED,************3822,,PAYMENT THANK YOU,,,,,-$100.00,,JOHN DOE
"""
        ofx_content = """<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261213000000</DTPOSTED><TRNAMT>-15.50</TRNAMT><FITID>20261213000000D5812123456</FITID><NAME>TST-Riviera Cafe</NAME></STMTTRN>
<STMTTRN><TRNTYPE>PAYMENT</TRNTYPE><DTPOSTED>20261210000000</DTPOSTED><TRNAMT>100.00</TRNAMT><FITID>20261210000000C0000999888</FITID><NAME>PAYMENT THANK YOU</NAME></STMTTRN>
</BANKTRANLIST></OFX>"""

        csv_path = os.path.join(self.test_dir, "test.csv")
        ofx_path = os.path.join(self.test_dir, "test.ofx")

        with open(csv_path, "w", encoding="utf-8") as f:
            f.write(csv_content)
        with open(ofx_path, "w", encoding="utf-8") as f:
            f.write(ofx_content)

        result = enhance_ofx(csv_path, ofx_path, create_backup=True)

        self.assertEqual(result["total"], 2)
        self.assertEqual(result["updated"], 1)
        self.assertEqual(result["payments"], 1)
        self.assertEqual(result["unmatched"], 0)
        self.assertTrue(os.path.exists(ofx_path + ".bak"))

        # Verify modified OFX
        with open(ofx_path, "r", encoding="utf-8") as f:
            enhanced_text = f.read()

        self.assertIn("<MEMO>VANCOUVER, BC, CAN - Eating Places and Restaurants</MEMO>", enhanced_text)
        self.assertNotIn("<MEMO>", enhanced_text.split("<STMTTRN>")[2])  # Payment trn should have no MEMO

        # Verify it parses as valid XML
        tree = ET.parse(ofx_path)
        self.assertEqual(tree.getroot().tag, "OFX")

    def test_duplicate_reference_numbers_differentiated_by_amount(self):
        csv_content = """Date,Posted Date,Reference Number,Activity Type,Activity Status,Card Number,Merchant Category Description,Merchant Name,Merchant City,Merchant State or Province,Merchant Country Code,Merchant Postal Code,Amount,Rewards,Name on Card
2026-12-03,2026-12-07,"DUPREF01",TRANS,APPROVED,************3822,Bus Lines,Bus 1,Gaziantep,TUR,TUR,27000,$1.39,,JOHN DOE
2026-12-03,2026-12-07,"DUPREF01",TRANS,APPROVED,************3822,Bus Lines,Bus 2,Gaziantep,TUR,TUR,27000,$1.45,,JOHN DOE
"""
        ofx_content = """<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><TRNAMT>-1.45</TRNAMT><FITID>20261203DUPREF01</FITID><NAME>Bus 2</NAME></STMTTRN>
<STMTTRN><TRNTYPE>DEBIT</TRNTYPE><TRNAMT>-1.39</TRNAMT><FITID>20261203DUPREF01</FITID><NAME>Bus 1</NAME></STMTTRN>
</BANKTRANLIST></OFX>"""

        csv_path = os.path.join(self.test_dir, "bus.csv")
        ofx_path = os.path.join(self.test_dir, "bus.ofx")

        with open(csv_path, "w", encoding="utf-8") as f:
            f.write(csv_content)
        with open(ofx_path, "w", encoding="utf-8") as f:
            f.write(ofx_content)

        result = enhance_ofx(csv_path, ofx_path, create_backup=False)
        self.assertEqual(result["updated"], 2)
        self.assertEqual(result["unmatched"], 0)

    def test_real_test_data_nov_2026(self):
        src_csv = "test_data/nov_2026.csv"
        src_ofx = "test_data/nov_2026.ofx"
        if not os.path.exists(src_csv) or not os.path.exists(src_ofx):
            return

        csv_copy = os.path.join(self.test_dir, "nov_2026.csv")
        ofx_copy = os.path.join(self.test_dir, "nov_2026.ofx")
        shutil.copy2(src_csv, csv_copy)
        shutil.copy2(src_ofx, ofx_copy)

        result = enhance_ofx(csv_copy, ofx_copy, create_backup=True)
        self.assertEqual(result["total"], 13)
        self.assertEqual(result["updated"], 12)
        self.assertEqual(result["payments"], 1)
        self.assertEqual(result["unmatched"], 0)

        # XML validity
        tree = ET.parse(ofx_copy)
        self.assertEqual(tree.getroot().tag, "OFX")

    def test_real_test_data_dec_2026(self):
        src_csv = "test_data/dec_2026.csv"
        src_ofx = "test_data/dec_2026.ofx"
        if not os.path.exists(src_csv) or not os.path.exists(src_ofx):
            return

        csv_copy = os.path.join(self.test_dir, "dec_2026.csv")
        ofx_copy = os.path.join(self.test_dir, "dec_2026.ofx")
        shutil.copy2(src_csv, csv_copy)
        shutil.copy2(src_ofx, ofx_copy)

        result = enhance_ofx(csv_copy, ofx_copy, create_backup=True)
        self.assertEqual(result["total"], 82)
        self.assertEqual(result["updated"], 81)
        self.assertEqual(result["payments"], 1)
        self.assertEqual(result["unmatched"], 0)

        # XML validity
        tree = ET.parse(ofx_copy)
        self.assertEqual(tree.getroot().tag, "OFX")


if __name__ == "__main__":
    unittest.main()
