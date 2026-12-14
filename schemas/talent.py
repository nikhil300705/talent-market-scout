
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict


class TalentProfile(BaseModel):
    """Candidate or talent profile."""

    name: str = "Candidate"
    skills: List[str] = Field(default_factory=list)
    experience_years: float = Field(default=0, ge=0)
    location: Optional[str] = None
    current_role: Optional[str] = None
    desired_role: Optional[str] = None
    resume_text: Optional[str] = None


class JobProfile(BaseModel):
    """Normalized job posting."""

    title: str
    company: str
    required_skills: List[str] = Field(default_factory=list)
    location: Optional[str] = None
    experience_required: float = Field(default=0, ge=0)
    description: Optional[str] = None
    salary_min: Optional[float] = Field(default=None, ge=0)
    salary_max: Optional[float] = Field(default=None, ge=0)
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None
    posted_date: Optional[str] = None
    employment_type: Optional[str] = None


class Evidence(BaseModel):
    """Traceable evidence supporting a market insight."""

    claim: str
    source: str
    sample_size: int = Field(default=0, ge=0)
    explanation: Optional[str] = None


class DemandAnalysis(BaseModel):
    """Hiring demand findings."""

    demand_level: Literal["Low", "Moderate", "High", "Very High", "Insufficient Data"]
    total_postings: int = Field(default=0, ge=0)
    key_findings: List[str] = Field(default_factory=list)
    evidence: List[Evidence] = Field(default_factory=list)
    confidence: Literal["Low", "Medium", "High"] = "Low"


class CompensationAnalysis(BaseModel):
    """Salary and compensation findings."""

    currency: Optional[str] = None
    salary_period: Optional[str] = None
    postings_with_salary: int = Field(default=0, ge=0)
    minimum_salary: Optional[float] = Field(default=None, ge=0)
    median_salary: Optional[float] = Field(default=None, ge=0)
    maximum_salary: Optional[float] = Field(default=None, ge=0)
    key_findings: List[str] = Field(default_factory=list)
    confidence: Literal["Low", "Medium", "High"] = "Low"


class SkillInsight(BaseModel):
    """A skill's observed frequency in job postings."""

    skill: str
    posting_count: int = Field(default=0, ge=0)
    percentage: float = Field(default=0, ge=0, le=100)
    category: Optional[str] = None


class SkillsAnalysis(BaseModel):
    """Skills demand findings."""

    top_skills: List[SkillInsight] = Field(default_factory=list)
    emerging_skills: List[str] = Field(default_factory=list)
    key_findings: List[str] = Field(default_factory=list)
    confidence: Literal["Low", "Medium", "High"] = "Low"


class EmployerInsight(BaseModel):
    """Employer-level hiring observation."""

    company: str
    posting_count: int = Field(default=0, ge=0)
    locations: List[str] = Field(default_factory=list)
    job_titles: List[str] = Field(default_factory=list)


class EmployerAnalysis(BaseModel):
    """Employer landscape findings."""

    employers: List[EmployerInsight] = Field(default_factory=list)
    key_findings: List[str] = Field(default_factory=list)
    confidence: Literal["Low", "Medium", "High"] = "Low"


class MarketBrief(BaseModel):
    """Final structured Talent Market Scout report."""

    model_config = ConfigDict(
        json_schema_extra={
            "description": "Evidence-based talent market intelligence report"
        }
    )

    report_title: str
    target_role: str
    target_location: str
    experience_level: Optional[str] = None

    total_jobs_analyzed: int = Field(default=0, ge=0)
    data_sources: List[str] = Field(default_factory=list)
    data_collection_date: str

    demand: DemandAnalysis
    compensation: CompensationAnalysis
    skills: SkillsAnalysis
    employers: EmployerAnalysis

    market_summary: str
    recommendations: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)

    overall_confidence: Literal["Low", "Medium", "High"] = "Low"
