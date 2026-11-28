"""ISO 20022 camt reader. Sample messages follow the camt.052/053/054 element structure."""
import pytest

from app.services import iso20022

NS054 = "urn:iso:std:iso:20022:tech:xsd:camt.054.001.08"
NS053 = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.02"

CAMT054 = f"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="{NS054}"><BkToCstmrDbtCdtNtfctn><Ntfctn>
  <Acct><Id><Othr><Id>0000123456789</Id></Othr></Id></Acct>
  <Ntry><NtryRef>N1</NtryRef><Amt Ccy="USD">7500.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts>
    <BookgDt><Dt>2026-11-24</Dt></BookgDt><AcctSvcrRef>FHB-0001</AcctSvcrRef>
    <NtryDtls><TxDtls><Refs><EndToEndId>NOTPROVIDED</EndToEndId></Refs>
      <RmtInf><Ustrd>Fee for PRA-AB12CD34EF thank you</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
  <Ntry><Amt Ccy="USD">120.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>PDNG</Cd></Sts><AcctSvcrRef>FHB-0002</AcctSvcrRef>
    <NtryDtls><TxDtls><RmtInf><Ustrd>PRA-0000000001</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
  <Ntry><Amt Ccy="USD">50.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><AcctSvcrRef>FHB-0003</AcctSvcrRef></Ntry>
  <Ntry><Amt Ccy="USD">75.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><RvslInd>true</RvslInd><Sts><Cd>BOOK</Cd></Sts><AcctSvcrRef>FHB-0004</AcctSvcrRef></Ntry>
</Ntfctn></BkToCstmrDbtCdtNtfctn></Document>"""

CAMT053 = f"""<Document xmlns="{NS053}"><BkToCstmrStmt><Stmt>
  <Acct><Id><IBAN>US00FHB000012345678</IBAN></Id></Acct>
  <Ntry><Amt Ccy="USD">1000.50</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>BOOK</Sts><AcctSvcrRef>S1</AcctSvcrRef>
    <NtryDtls><TxDtls><RmtInf><Strd><CdtrRefInf><Ref>PRA-1111111111</Ref></CdtrRefInf></Strd></RmtInf></TxDtls></NtryDtls></Ntry>
  <Ntry><Amt Ccy="USD">300.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>BOOK</Sts><AcctSvcrRef>S2</AcctSvcrRef>
    <NtryDtls>
      <TxDtls><AmtDtls><TxAmt><Amt Ccy="USD">100.00</Amt></TxAmt></AmtDtls><RmtInf><Ustrd>PRA-AAAAAAAAAA</Ustrd></RmtInf></TxDtls>
      <TxDtls><AmtDtls><TxAmt><Amt Ccy="USD">200.00</Amt></TxAmt></AmtDtls><RmtInf><Ustrd>PRA-BBBBBBBBBB</Ustrd></RmtInf></TxDtls>
    </NtryDtls></Ntry>
</Stmt></BkToCstmrStmt></Document>"""


def test_camt054_credits_and_filters():
    r = iso20022.parse_camt(CAMT054)
    assert r["message_type"] == "camt.054"
    assert r["account_suffix"] == "6789"                       # never the full number
    assert r["debit_count"] == 1
    assert len(r["reversals"]) == 1 and r["reversals"][0]["event_id"] == "iso20022:FHB-0004"
    booked = [c for c in r["credits"] if c["booked"]]
    assert len(booked) == 1
    c = booked[0]
    assert (c["event_id"], c["bank_reference"], c["payment_reference"]) == ("iso20022:FHB-0001", "FHB-0001", "PRA-AB12CD34EF")
    assert (c["currency"], c["amount_minor"], c["booking_date"]) == ("USD", 750_000, "2026-11-24")
    pending = [c for c in r["credits"] if not c["booked"]]
    assert len(pending) == 1 and pending[0]["status"] == "PDNG"
    assert r["booked_credit_totals_minor"] == {"USD": 750_000}  # pending and reversal are not counted


def test_camt053_structured_reference_and_batch_split():
    r = iso20022.parse_camt(CAMT053)
    assert r["message_type"] == "camt.053"
    refs = {c["event_id"]: (c["payment_reference"], c["amount_minor"]) for c in r["credits"]}
    assert refs["iso20022:S1"] == ("PRA-1111111111", 100_050)
    assert refs["iso20022:S2#1"] == ("PRA-AAAAAAAAAA", 10_000)
    assert refs["iso20022:S2#2"] == ("PRA-BBBBBBBBBB", 20_000)
    assert r["booked_credit_totals_minor"] == {"USD": 130_050}


def test_credit_without_pra_reference_is_returned_but_has_none():
    xml = f'<Document xmlns="{NS054}"><BkToCstmrDbtCdtNtfctn><Ntfctn><Ntry><Amt Ccy="USD">9.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><AcctSvcrRef>X</AcctSvcrRef></Ntry></Ntfctn></BkToCstmrDbtCdtNtfctn></Document>'
    c = iso20022.parse_camt(xml)["credits"][0]
    assert c["payment_reference"] is None and c["booked"]


@pytest.mark.parametrize("cur,text,minor", [("USD", "7500.00", 750_000), ("USD", "0.01", 1), ("JPY", "1500", 1500),
                                            ("KWD", "1.234", 1234), ("USD", "12", 1200)])
def test_amount_to_minor_is_exact_and_currency_aware(cur, text, minor):
    assert iso20022.amount_to_minor(text, cur) == minor


@pytest.mark.parametrize("cur,text", [("USD", "1.005"), ("JPY", "10.5"), ("USD", "abc")])
def test_amount_with_too_many_decimals_or_garbage_is_refused(cur, text):
    with pytest.raises(ValueError):
        iso20022.amount_to_minor(text, cur)


def test_doctype_and_entity_declarations_are_refused():
    evil = '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]><Document><BkToCstmrStmt/></Document>'
    with pytest.raises(ValueError, match="DOCTYPE"):
        iso20022.parse_camt(evil)


@pytest.mark.parametrize("bad", ["", "   ", "not xml", "<Other/>", f'<Document xmlns="{NS054}"><Foo/></Document>'])
def test_non_camt_input_is_refused(bad):
    with pytest.raises(ValueError):
        iso20022.parse_camt(bad)


def test_oversize_message_is_refused():
    with pytest.raises(ValueError, match="too large"):
        iso20022.parse_camt("<Document>" + "a" * iso20022.MAX_BYTES + "</Document>")
