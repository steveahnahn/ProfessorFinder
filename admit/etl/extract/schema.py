"""Pydantic models for admissions requirements extraction."""

from datetime import date
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class TrackType(str, Enum):
    """Program track types."""

    FULL_TIME = "full-time"
    PART_TIME = "part-time"
    EXECUTIVE = "executive"
    ONLINE = "online"
    HYBRID = "hybrid"


class TestStatus(str, Enum):
    """Test requirement status."""

    REQUIRED = "required"
    OPTIONAL = "optional"
    NOT_REQUIRED = "not_required"
    WAIVED = "waived"


class DeadlineType(str, Enum):
    """Application deadline types."""

    PRIORITY = "priority"
    FINAL = "final"
    ROLLING = "rolling"
    EARLY = "early"
    REGULAR = "regular"


class AudienceType(str, Enum):
    """Deadline audience types."""

    DOMESTIC = "domestic"
    INTERNATIONAL = "international"
    BOTH = "both"


class Citation(BaseModel):
    """Citation for extracted information."""

    kind: str  # "html" or "pdf"
    selector: Optional[str] = None  # XPath for HTML
    page: Optional[int] = None  # Page number for PDF
    line_start: Optional[int] = None  # Line number for PDF
    table: Optional[int] = None  # Table number for PDF
    snippet: str = Field(max_length=300)  # Text snippet for verification


class ProgramIdentity(BaseModel):
    """Program identification information."""

    institution: Optional[str] = None
    institution_citation: Optional[str] = None

    school: Optional[str] = None
    school_citation: Optional[str] = None

    department: Optional[str] = None
    department_citation: Optional[str] = None

    program_name: Optional[str] = None
    program_name_citation: Optional[str] = None

    degree: Optional[str] = None  # "MBA", "MS", "MA", "PhD", etc.
    degree_citation: Optional[str] = None

    track: Optional[TrackType] = None
    track_citation: Optional[str] = None


class TestRequirement(BaseModel):
    """Standardized test requirements."""

    # TOEFL
    toefl_min: Optional[int] = None
    toefl_min_citation: Optional[str] = None
    toefl_preferred: Optional[int] = None
    toefl_preferred_citation: Optional[str] = None
    code_toefl: Optional[str] = None  # Institution TOEFL code
    code_toefl_citation: Optional[str] = None

    # IELTS
    ielts_min: Optional[float] = None
    ielts_min_citation: Optional[str] = None
    ielts_preferred: Optional[float] = None
    ielts_preferred_citation: Optional[str] = None

    # Duolingo
    duolingo_min: Optional[int] = None
    duolingo_min_citation: Optional[str] = None

    # GRE
    gre_status: Optional[TestStatus] = None
    gre_status_citation: Optional[str] = None
    gre_verbal_min: Optional[int] = None
    gre_verbal_min_citation: Optional[str] = None
    gre_quant_min: Optional[int] = None
    gre_quant_min_citation: Optional[str] = None
    gre_writing_min: Optional[float] = None
    gre_writing_min_citation: Optional[str] = None
    code_gre: Optional[str] = None  # Institution GRE code
    code_gre_citation: Optional[str] = None

    # GMAT
    gmat_status: Optional[TestStatus] = None
    gmat_status_citation: Optional[str] = None
    gmat_min: Optional[int] = None
    gmat_min_citation: Optional[str] = None
    gmat_preferred: Optional[int] = None
    gmat_preferred_citation: Optional[str] = None

    @field_validator("toefl_min", "toefl_preferred")
    @classmethod
    def validate_toefl_scores(cls, v):
        if v is not None and not (0 <= v <= 120):
            raise ValueError("TOEFL scores must be between 0 and 120")
        return v

    @field_validator("ielts_min", "ielts_preferred")
    @classmethod
    def validate_ielts_scores(cls, v):
        if v is not None and not (0 <= v <= 9):
            raise ValueError("IELTS scores must be between 0 and 9")
        return v


class Deadline(BaseModel):
    """Application deadline information."""

    type: DeadlineType
    type_citation: Optional[str] = None

    iso_date: Optional[str] = None  # ISO format date string
    iso_date_citation: Optional[str] = None

    audience: AudienceType = AudienceType.BOTH
    audience_citation: Optional[str] = None

    notes: Optional[str] = None  # Additional deadline information
    notes_citation: Optional[str] = None

    @field_validator("iso_date")
    @classmethod
    def validate_iso_date(cls, v):
        if v is not None:
            try:
                # Validate ISO date format
                date.fromisoformat(v)
            except ValueError:
                raise ValueError("Date must be in ISO format (YYYY-MM-DD)")
        return v


class ApplicationComponent(BaseModel):
    """Application components and requirements."""

    # Transcripts
    transcripts_required: Optional[bool] = None
    transcripts_required_citation: Optional[str] = None
    transcripts_unofficial_ok: Optional[bool] = None
    transcripts_unofficial_ok_citation: Optional[str] = None

    # Letters of recommendation
    letters_count: Optional[int] = None
    letters_count_citation: Optional[str] = None
    letters_academic_required: Optional[int] = None
    letters_academic_required_citation: Optional[str] = None
    letters_professional_required: Optional[int] = None
    letters_professional_required_citation: Optional[str] = None

    # Essays/Statements
    statement_purpose_required: Optional[bool] = None
    statement_purpose_required_citation: Optional[str] = None
    statement_purpose_word_limit: Optional[int] = None
    statement_purpose_word_limit_citation: Optional[str] = None

    personal_statement_required: Optional[bool] = None
    personal_statement_required_citation: Optional[str] = None

    essays_count: Optional[int] = None
    essays_count_citation: Optional[str] = None

    # Resume/CV
    resume_required: Optional[bool] = None
    resume_required_citation: Optional[str] = None

    # Application fee
    fee_amount: Optional[int] = None
    fee_amount_citation: Optional[str] = None
    fee_waiver_available: Optional[bool] = None
    fee_waiver_available_citation: Optional[str] = None

    # GPA requirements
    gpa_min: Optional[float] = None
    gpa_min_citation: Optional[str] = None
    gpa_preferred: Optional[float] = None
    gpa_preferred_citation: Optional[str] = None

    @field_validator("fee_amount")
    @classmethod
    def validate_fee_amount(cls, v):
        if v is not None and not (0 <= v <= 1000):
            raise ValueError("Application fee must be between $0 and $1000")
        return v

    @field_validator("gpa_min", "gpa_preferred")
    @classmethod
    def validate_gpa(cls, v):
        if v is not None and not (0.0 <= v <= 4.0):
            raise ValueError("GPA must be between 0.0 and 4.0")
        return v


class Provenance(BaseModel):
    """Provenance information for the extraction."""

    source_url: str
    extraction_date: str  # ISO format timestamp
    citations: List[Citation] = []


class RequirementSet(BaseModel):
    """Complete set of admissions requirements for a program."""

    program_identity: ProgramIdentity
    tests: TestRequirement
    deadlines: List[Deadline] = []
    components: ApplicationComponent
    provenance: Provenance

    # Metadata
    confidence: float = Field(ge=0.0, le=1.0)  # Extraction confidence
    status: str = "extracted"  # "extracted", "reviewed", "approved"
    notes: Optional[str] = None  # Any additional extraction notes


class ValidationResult(BaseModel):
    """Result of requirement set validation."""

    is_valid: bool
    confidence_score: float
    validation_errors: List[str] = []
    validation_warnings: List[str] = []

    # Citation completeness
    total_fields: int
    cited_fields: int
    citation_coverage: float


# Simplified schema for initial extraction
class SimpleRequirements(BaseModel):
    """Simplified requirements model for basic extraction."""

    # Test scores
    toefl_min: Optional[int] = None
    ielts_min: Optional[float] = None
    gre_required: Optional[bool] = None
    gmat_required: Optional[bool] = None

    # Application components
    application_fee: Optional[int] = None
    letters_of_rec: Optional[int] = None

    # Deadlines (simplified)
    application_deadline: Optional[str] = None  # ISO date

    # Program info
    program_name: Optional[str] = None
    degree_type: Optional[str] = None

    # Citations for each field
    toefl_min_citation: Optional[str] = None
    ielts_min_citation: Optional[str] = None
    gre_required_citation: Optional[str] = None
    gmat_required_citation: Optional[str] = None
    application_fee_citation: Optional[str] = None
    letters_of_rec_citation: Optional[str] = None
    application_deadline_citation: Optional[str] = None
    program_name_citation: Optional[str] = None
    degree_type_citation: Optional[str] = None
