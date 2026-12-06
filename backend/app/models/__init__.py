"""Import every model so Alembic autogenerate and metadata.create_all see them."""

from app.models.economics import EconomicObservation, EconomicSeries
from app.models.market import (
    SQFT_PER_SQM,
    MarketSegmentStat,
    OfficialPriceIndex,
    RentalContract,
    SalesTransaction,
    ValuationRecord,
)
from app.models.platform import (
    AnalysisRun,
    AuditEvent,
    ModelVersion,
    ReportRecord,
    SavedScenario,
    User,
    UserSession,
)
from app.models.provenance import (
    DatasetVersion,
    DatasetVersionFile,
    DataSource,
    IngestionIssue,
    IngestionRun,
    TransformationStep,
)
from app.models.reference import Community, CommunityAlias, DldArea, Emirate, Project

__all__ = [
    "SQFT_PER_SQM",
    "AnalysisRun",
    "AuditEvent",
    "Community",
    "CommunityAlias",
    "DataSource",
    "DatasetVersion",
    "DatasetVersionFile",
    "DldArea",
    "EconomicObservation",
    "EconomicSeries",
    "Emirate",
    "IngestionIssue",
    "IngestionRun",
    "MarketSegmentStat",
    "OfficialPriceIndex",
    "ModelVersion",
    "Project",
    "RentalContract",
    "ReportRecord",
    "SalesTransaction",
    "SavedScenario",
    "TransformationStep",
    "User",
    "UserSession",
    "ValuationRecord",
]
