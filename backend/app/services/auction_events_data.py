"""
Verified auction events. Add an entry only after reading it from the source page; set verified_on to that date.
count_basis says where the count comes from; an aggregator count is not an official count. count=None means unknown.
Times are the sale's local time with its UTC offset (Texas CST = -06:00, Hawaii HST = -10:00). Date-only = no time published.
"""

_TX = "Texas trustee and tax sales are held on the first Tuesday of the month, 10 a.m. to 4 p.m., at the county courthouse or a designated site."

EVENTS = [
    {
        "id": "howard-tx-2026-12-01", "category": "properties", "region": "mainland",
        "title": "Howard County tax foreclosure auction (Big Spring, TX)",
        "location": "Howard County Courthouse steps, 300 Main Street, Big Spring, TX",
        "starts_at": "2026-12-01T10:00:00-06:00", "count": 18,
        "count_basis": "city public notice (18 tax-delinquent tracts), reported by KBest Media 2026-11-20",
        "bid_mode": "in person; cashier's check or money order; as-is, sheriff's/constable's deed",
        "notes": "Opening minimum bids $767.53 to $28,374.49. Registration deadline was Nov 24 and required proof of no delinquent taxes, so a new bidder is likely already shut out. Contact 806-853-9381.",
        "source_url": "https://www.kbst.com/city-of-big-spring-schedules-december-1-tax-foreclosure-auction-for-18-local-properties/",
        "verified_on": "2026-11-28",
    },
    {
        "id": "bexar-tx-2026-12-01", "category": "properties", "region": "mainland",
        "title": "Bexar County foreclosure sales (San Antonio, TX)",
        "location": "Bexar County courthouse or site designated by the commissioners court",
        "starts_at": "2026-12-01T10:00:00-06:00", "count": 537,
        "count_basis": "AGGREGATOR (Texas Signals) posted count, 477 trustee + 57 delinquent-tax + 3 online; not an official county count",
        "bid_mode": "mostly in person; some counties use an online platform",
        "notes": "Count changes until the sale. Confirm each property with the county clerk and the substitute trustee in its notice. " + _TX,
        "source_url": "https://texassignals.com/auctions/bexar",
        "verified_on": "2026-11-28",
    },
    {
        "id": "kauai-oio-2026-12-03", "category": "properties", "region": "hawaii",
        "title": "Kauai foreclosure auction: 4220 Oio Street, Lihue",
        "location": "Front steps of the Kauai Judiciary Complex, 3970 Kaana Street, Lihue",
        "starts_at": "2026-12-03T12:00:00-10:00", "count": 1,
        "count_basis": "published foreclosure notice (The Garden Island)",
        "bid_mode": "in person, open bid, no minimum bid; 10% of the high bid in certified or cashier's check at close, balance at title delivery",
        "notes": "Sold as-is; sale is subject to court confirmation.",
        "source_url": "https://classifieds.thegardenisland.com/legal-notices/foreclosures/0001540551-01/",
        "verified_on": "2026-11-28",
    },
    {
        "id": "treasury-vessel-air-2026-12-02", "category": "other", "region": "mainland",
        "title": "US Treasury Vessel & Aircraft Auction", "location": "not stated on the listing",
        "starts_at": "2026-12-02", "count": None, "count_basis": "Treasury general property page lists the sale; no item count shown",
        "bid_mode": "see Treasury page", "notes": "",
        "source_url": "https://www.treasury.gov/auctions/treasury/gp/", "verified_on": "2026-11-28",
    },
    {
        "id": "treasury-nationwide-2026-12-09", "category": "other", "region": "mainland",
        "title": "US Treasury Nationwide Online Auction", "location": "online",
        "starts_at": "2026-12-09", "count": None, "count_basis": "Treasury general property page lists the sale; no item count shown",
        "bid_mode": "online", "notes": "",
        "source_url": "https://www.treasury.gov/auctions/treasury/gp/", "verified_on": "2026-11-28",
    },
]


def _tre(day, n, where):
    return {
        "id": f"treasury-rp-{day}", "category": "properties", "region": "mainland",
        "title": f"US Treasury real property auction ({where})", "location": where,
        "starts_at": day, "count": n, "count_basis": "Treasury real property page, listed as Scheduled",
        "bid_mode": "see Treasury page", "notes": "",
        "source_url": "https://www.treasury.gov/auctions/treasury/rp/realprop.shtml", "verified_on": "2026-11-28",
    }


EVENTS += [
    _tre("2026-12-11", 2, "Orlando FL office condo; South Bay FL duplex"),
    _tre("2026-12-16", 1, "Selma OR single family"),
    _tre("2026-12-17", 1, "Sherman TX single family"),
    _tre("2026-12-18", 1, "Killeen TX single family"),
    _tre("2027-01-15", 2, "Kissimmee FL; Winter Garden FL single family"),
    _tre("2027-01-22", 3, "Canton OH; North Canton OH x2 single family"),
    _tre("2027-01-27", 1, "Mission TX single family"),
    _tre("2027-01-28", 1, "Elgin TX land with structures"),
    _tre("2027-01-29", 2, "Big Sandy TX mixed-use; Diana TX commercial"),
]
