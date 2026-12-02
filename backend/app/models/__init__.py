"""
Import every model here so Base.metadata knows about all tables
when create_all() is called.
"""
from app.models.user import User  # noqa: F401
from app.models.asset import Asset  # noqa: F401
from app.models.listing import Listing, Inspection  # noqa: F401
from app.models.bid import Bid  # noqa: F401
from app.models.claim_intake import ClaimIntake  # noqa: F401
from app.models.lawful_basis import LawfulBasis  # noqa: F401
from app.models.entity_handoff import EntityHandoff  # noqa: F401
from app.models.transaction import Transaction  # noqa: F401
from app.models.jurisdiction_node import JurisdictionNode  # noqa: F401
from app.models.country_legal_profile import CountryLegalProfile  # noqa: F401
from app.models.asset_category import AssetCategory  # noqa: F401
from app.models.audit_log import AuditLog  # noqa: F401
from app.models.precedent_log import PrecedentLog  # noqa: F401
from app.models.ledger import BankEvent, LedgerEntry, SettlementDestination  # noqa: F401
from app.models.memory import MemoryArchive, MemoryChainHead, MemoryRecord, MemoryVerification  # noqa: F401
from app.models.algorithm import AlgorithmParameter  # noqa: F401
from app.models.pass_snapshot import PassSnapshot  # noqa: F401
from app.models.governance import GovernanceState  # noqa: F401
from app.models.outreach_event import OutreachEvent  # noqa: F401
from app.models.property_lead import LeadSourceCursor, PropertyLead  # noqa: F401
from app.models.pile_tracker import OutreachLogEntry, Pile, PileContact, PileEntity  # noqa: F401
from app.models.loop_lease import BackgroundLoopLease  # noqa: F401
