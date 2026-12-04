from datetime import date, timedelta
from decimal import Decimal

from tallyr_core import Invoice
from tallyr_synth import Vendor

NEAR_WINDOW = timedelta(days=5)


class DuplicateDetector:
    def __init__(self) -> None:
        self._numbers: set[tuple[str, str]] = set()
        self._similar: dict[
            tuple[str, tuple[str, ...], Decimal], list[tuple[date, str]]
        ] = {}

    def observe(
        self, invoice: Invoice, vendor_id: str, po_ids: tuple[str, ...]
    ) -> str | None:
        number = invoice.invoice_number
        found = None
        if (vendor_id, number) in self._numbers:
            found = "exact_duplicate"
        key = (vendor_id, po_ids, invoice.total)
        earlier = self._similar.get(key, []) if po_ids else []
        if found is None and any(
            n != number and invoice.invoice_date - d <= NEAR_WINDOW for d, n in earlier
        ):
            found = "near_duplicate"
        self._numbers.add((vendor_id, number))
        self._similar.setdefault(key, []).append((invoice.invoice_date, number))
        return found


class BankCheck:
    def __init__(self, vendors: list[Vendor]) -> None:
        self._on_file = {v.id: (v.bank_routing, v.bank_account) for v in vendors}

    def changed(self, invoice: Invoice, vendor_id: str) -> bool:
        printed = (invoice.bank_routing, invoice.bank_account)
        return printed != self._on_file[vendor_id]
