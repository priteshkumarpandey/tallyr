from tallyr_eval.baseline import VendorResolver, normalize_name
from tallyr_synth import SynthConfig, Vendor, build_dataset

NO_BANK = ("99999999", "9999999999")


def _vendor(vendor_id: str, name: str, routing: str, account: str) -> Vendor:
    return Vendor(
        id=vendor_id,
        legal_name=name,
        bank_routing=routing,
        bank_account=account,
        payment_terms_days=30,
        template_id=0,
        item_ids=("ITEM-00001",),
    )


RESOLVER = VendorResolver(
    [
        _vendor("V-1", "Northwind Industrial Supply LLC", "11111111", "1111111111"),
        _vendor("V-2", "Harbor Tools Inc", "22222222", "2222222222"),
    ]
)


def test_normalize_maps_suffix_variants_to_one_form() -> None:
    assert normalize_name("Northwind Industrial Supply L.L.C.") == (
        "NORTHWIND INDUSTRIAL SUPPLY LLC"
    )
    assert normalize_name("Harbor Tools Incorporated") == "HARBOR TOOLS INC"
    assert normalize_name("harbor tools, Inc.") == "HARBOR TOOLS INC"


def test_resolves_exact_and_variant_names() -> None:
    for name in (
        "Northwind Industrial Supply LLC",
        "Northwind Industrial Supply L.L.C.",
        "NORTHWIND INDUSTRIAL SUPPLY LLC.",
    ):
        assert RESOLVER.resolve(name, *NO_BANK) == "V-1"


def test_resolves_a_typo_by_fuzzy_match() -> None:
    assert RESOLVER.resolve("Northwnd Industrial Supply LLC", *NO_BANK) == "V-1"


def test_falls_back_to_the_bank_account() -> None:
    assert RESOLVER.resolve("Totally Different Name", "22222222", "2222222222") == "V-2"


def test_unknown_vendor_resolves_to_none() -> None:
    assert RESOLVER.resolve(None, *NO_BANK) is None
    assert RESOLVER.resolve("Nobody Ltd", None, None) is None


def test_resolves_every_generated_invoice() -> None:
    _, splits = build_dataset(
        SynthConfig(n_vendors=40, n_items=200, n_purchase_orders=3000)
    )
    test = splits["test"]
    resolver = VendorResolver(list(test.vendors))
    for labeled in test.invoices:
        invoice = labeled.invoice
        got = resolver.resolve(
            invoice.vendor_name, invoice.bank_routing, invoice.bank_account
        )
        assert got == invoice.vendor_id
