"""
ISO 20022 cash-management message reader (PURE, standard library only). READ ONLY.

Reads the bank-to-customer messages a bank issues about an account:
  camt.052  account report (intraday)      BkToCstmrAcctRpt  -> Rpt  -> Ntry
  camt.053  account statement (end of day) BkToCstmrStmt     -> Stmt -> Ntry
  camt.054  debit/credit notification      BkToCstmrDbtCdtNtfctn -> Ntfctn -> Ntry
Any version of these (e.g. camt.053.001.02 ... .001.12) is accepted: matching is by element name, not by
namespace, because the versions differ only in minor structure.

This is the receive side only. The platform is receive-only, so nothing here builds a payment instruction
(pain.001) or any message that moves money.

What this is NOT: a certification. "ISO 20022 compliant" is a property of the bank channel and of both
parties' message handling; this module only lets the platform read the bank's own camt messages correctly.
Confirm with First Hawaiian Bank which camt messages it issues and how they are delivered.

Safety: messages containing a DOCTYPE or ENTITY declaration are refused (blocks entity-expansion attacks),
size is capped, amounts are exact decimals converted to whole minor units, and the full account number is
never returned (only the last four characters).
"""
import re
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

MAX_BYTES = 2_000_000
PAYMENT_REF = re.compile(r"PRA-[0-9A-F]{10}")  # matches payments._new_payment_reference()

# ISO 4217 minor-unit exponents that are not 2.
_EXP0 = {"BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF"}
_EXP3 = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}

_STATEMENT_ROOTS = {"BkToCstmrAcctRpt": "camt.052", "BkToCstmrStmt": "camt.053", "BkToCstmrDbtCdtNtfctn": "camt.054"}
_CONTAINERS = ("Rpt", "Stmt", "Ntfctn")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _kids(el, name: str):
    return [c for c in el if _local(c.tag) == name]


def _first(el, *path) -> Optional[ET.Element]:
    cur = [el]
    for name in path:
        nxt = [k for e in cur for k in _kids(e, name)]
        if not nxt:
            return None
        cur = nxt
    return cur[0]


def _text(el, *path) -> Optional[str]:
    node = _first(el, *path) if path else el
    if node is None or node.text is None:
        return None
    t = node.text.strip()
    return t or None


def minor_exponent(currency: str) -> int:
    return 0 if currency in _EXP0 else 3 if currency in _EXP3 else 2


def amount_to_minor(text: str, currency: str) -> int:
    """Exact conversion of an ISO 20022 decimal amount to whole minor units. Refuses extra decimals."""
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"bad amount {text!r}") from exc
    scaled = value * (10 ** minor_exponent(currency))
    if scaled != scaled.to_integral_value():
        raise ValueError(f"amount {text!r} has more decimals than {currency} allows")
    return int(scaled)


def _status(entry) -> Optional[str]:
    st = _first(entry, "Sts")
    if st is None:
        return None
    cd = _text(st, "Cd")           # newer versions: <Sts><Cd>BOOK</Cd></Sts>
    return (cd or (st.text or "").strip() or None)


def _all_text(el) -> List[str]:
    return [t.strip() for t in (x.text for x in el.iter()) if t and t.strip()]


def _credit_from(entry, tx, n_tx: int, index: int, warnings: List[str]) -> Optional[dict]:
    amt_el = None
    if tx is not None:
        # Explicit None checks: an XML leaf element is falsy in Python, so `a or b` would discard a valid Amt.
        amt_el = _first(tx, "AmtDtls", "TxAmt", "Amt")
        if amt_el is None:
            amt_el = _first(tx, "Amt")
    if amt_el is None:
        if n_tx > 1:
            warnings.append("batch entry with several transactions and no per-transaction amount; skipped")
            return None
        amt_el = _first(entry, "Amt")
    if amt_el is None or not (amt_el.text or "").strip():
        warnings.append("entry without an amount; skipped")
        return None
    currency = amt_el.get("Ccy") or ""
    try:
        minor = amount_to_minor(amt_el.text, currency)
    except ValueError as exc:
        warnings.append(str(exc))
        return None
    scope = tx if tx is not None else entry
    svcr = _text(scope, "Refs", "AcctSvcrRef") or _text(entry, "AcctSvcrRef")
    entry_ref = _text(entry, "NtryRef")
    tx_id = _text(scope, "Refs", "TxId")
    e2e = _text(scope, "Refs", "EndToEndId")
    base = svcr or entry_ref or tx_id or e2e
    event_id = None
    if base:
        event_id = f"iso20022:{base}" + (f"#{index}" if n_tx > 1 else "")
    # The payer's reference: look in the structured creditor reference, the free-text remittance, then
    # the end-to-end id. Only a reference that matches the platform's own PRA- format is accepted.
    candidates: List[str] = []
    for sub in (_first(scope, "RmtInf"), _first(entry, "AddtlNtryInf"), scope if e2e else None):
        if sub is not None:
            candidates += _all_text(sub)
    candidates += [x for x in (e2e, tx_id) if x]
    pay_ref = None
    for c in candidates:
        m = PAYMENT_REF.search(c.upper())
        if m:
            pay_ref = m.group(0)
            break
    return {
        "event_id": event_id,
        "bank_reference": svcr or entry_ref,
        "payment_reference": pay_ref,
        "currency": currency,
        "amount_minor": minor,
        "status": _status(entry),
        "booked": _status(entry) == "BOOK",
        "booking_date": _text(entry, "BookgDt", "Dt") or _text(entry, "BookgDt", "DtTm"),
        "value_date": _text(entry, "ValDt", "Dt") or _text(entry, "ValDt", "DtTm"),
    }


def parse_camt(xml_text: str) -> dict:
    """Parse a camt.052/053/054 message. Raises ValueError for anything unsafe or not a recognised message."""
    if not isinstance(xml_text, str) or not xml_text.strip():
        raise ValueError("empty message")
    if len(xml_text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("message too large")
    head = xml_text.upper()
    if "<!DOCTYPE" in head or "<!ENTITY" in head:
        raise ValueError("DOCTYPE/ENTITY declarations are not allowed")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"not well-formed XML: {exc}") from exc
    if _local(root.tag) != "Document":
        raise ValueError("root element is not an ISO 20022 Document")
    body = next((c for c in root if _local(c.tag) in _STATEMENT_ROOTS), None)
    if body is None:
        raise ValueError("not a camt.052/053/054 message")
    message_type = _STATEMENT_ROOTS[_local(body.tag)]
    credits: List[dict] = []
    reversals: List[dict] = []
    warnings: List[str] = []
    debit_count = 0
    account = None
    for container in (c for c in body if _local(c.tag) in _CONTAINERS):
        acct = _first(container, "Acct", "Id")
        if acct is not None:
            account = _text(acct, "IBAN") or _text(acct, "Othr", "Id") or account
        for entry in _kids(container, "Ntry"):
            ind = _text(entry, "CdtDbtInd")
            reversal = (_text(entry, "RvslInd") or "").lower() == "true"
            if ind == "DBIT":
                debit_count += 1
                continue
            if ind != "CRDT":
                warnings.append(f"entry with unknown CdtDbtInd {ind!r}; skipped")
                continue
            txs = [t for d in _kids(entry, "NtryDtls") for t in _kids(d, "TxDtls")]
            targets = txs or [None]
            for i, tx in enumerate(targets, start=1):
                c = _credit_from(entry, tx, len(targets), i, warnings)
                if c is None:
                    continue
                (reversals if reversal else credits).append(c)
    totals: Dict[str, int] = {}
    for c in credits:
        if c["booked"]:
            totals[c["currency"]] = totals.get(c["currency"], 0) + c["amount_minor"]
    return {
        "message_type": message_type,
        "account_suffix": (account or "")[-4:],
        "credit_count": len(credits),
        "booked_credit_totals_minor": totals,
        "debit_count": debit_count,
        "credits": credits,
        "reversals": reversals,
        "warnings": warnings,
    }
