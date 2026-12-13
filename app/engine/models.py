"""Pydantic contracts shared by the engine and the API."""
from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

MAX_CHARS = 20_000


class Status(str, Enum):
    confirmed = "confirmed"
    unclear = "unclear"
    missing = "missing"


class Span(BaseModel):
    start: int
    end: int


class Evidence(BaseModel):
    quote: str
    start: int
    end: int


class Item(BaseModel):
    id: str = ""
    slot: str
    slot_label: str = ""
    value: str
    status: Status
    evidence: Optional[Evidence] = None
    value_span: Optional[Span] = None
    reason: str = ""
    excluded: bool = False
    source: Literal["rules", "llm", "reply", "manual"] = "rules"


class Override(BaseModel):
    action: Literal["confirm", "exclude", "add"]
    slot: str = Field(..., max_length=40)
    match: str = Field("", max_length=500)
    value: str = Field("", max_length=500)
    note: str = Field("", max_length=200)


class VagueTerm(BaseModel):
    term: str
    start: int
    end: int
    slot: str
    why: str
    suggestion: str


class Question(BaseModel):
    slot: str
    text: str
    reason: str
    priority: int


class ChecklistItem(BaseModel):
    text: str
    kind: Literal["deliverable", "confirm", "exclusion"]


class SlotSummary(BaseModel):
    slot: str
    label: str
    status: Status
    priority: int


class Review(BaseModel):
    original: str
    items: list[Item]
    slots: list[SlotSummary]
    vague_terms: list[VagueTerm]
    questions: list[Question]
    brief_markdown: str
    checklist: list[ChecklistItem]
    counts: dict[str, int]
    grounding: dict[str, float | int]
    mode: str
    warnings: list[str] = Field(default_factory=list)


def _check_text(v: str) -> str:
    if not v or not v.strip():
        raise ValueError("text must not be empty")
    if len(v) > MAX_CHARS:
        raise ValueError(f"text must be at most {MAX_CHARS} characters")
    return v


class ReviewRequest(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS)
    use_llm: bool = False
    overrides: list[Override] = Field(default_factory=list, max_length=50)

    @field_validator("text")
    @classmethod
    def _v(cls, v: str) -> str:
        return _check_text(v)


class UpdateRequest(BaseModel):
    original: str = Field(..., max_length=MAX_CHARS * 3)  # imported documents can be longer than typed text
    reply: str = Field(..., max_length=MAX_CHARS)
    questions: list[Question] = Field(default_factory=list)
    use_llm: bool = False

    @field_validator("original", "reply")
    @classmethod
    def _v(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("text must not be empty")
        return v


class SlotChange(BaseModel):
    slot: str
    label: str
    before: Status
    after: Status


class UpdateResponse(BaseModel):
    before: Review
    after: Review
    changes: list[SlotChange]
    brief_diff: list[str]


class AgentStep(BaseModel):
    n: int
    tool: str
    args: dict[str, str] = Field(default_factory=dict)
    summary: str
    ms: float


class AgentResponse(BaseModel):
    goal: str
    steps: list[AgentStep]
    answer: str
    mode: str
    warnings: list[str] = Field(default_factory=list)
    review: Review


class AgentRequest(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS)
    goal: str = Field("", max_length=500)
    reply: Optional[str] = Field(None, max_length=MAX_CHARS)
    questions: list[Question] = Field(default_factory=list)
    use_llm: bool = False

    @field_validator("text")
    @classmethod
    def _v(cls, v: str) -> str:
        return _check_text(v)


# ---- estimate ------------------------------------------------------------------
class EstimateLine(BaseModel):
    label: str
    kind: Literal["base", "page", "feature", "platform", "revisions", "risk"]
    low_h: float
    high_h: float
    basis: str = ""
    quote: Optional[str] = None
    assumption: bool = False


class EstimateResponse(BaseModel):
    lines: list[EstimateLine]
    low_h: float
    high_h: float
    rate: float
    currency: str
    cost_low: float
    cost_high: float
    spread_pct: int
    confidence: Literal["high", "medium", "low"]
    budget: Optional[dict] = None
    timeline: dict
    assumptions: list[str]
    quote_markdown: str
    review: Review


CURRENCY_CODES = Literal["INR", "USD", "EUR", "GBP"]


class EstimateRequest(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS * 3)
    rate: float = Field(800, gt=0, le=1_000_000)
    currency: CURRENCY_CODES = "INR"
    hours_per_week: float = Field(30, gt=0, le=100)
    use_llm: bool = False
    overrides: list[Override] = Field(default_factory=list, max_length=50)

    @field_validator("text")
    @classmethod
    def _v(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("text must not be empty")
        return v


# ---- scope guard ---------------------------------------------------------------
class ScopeChange(BaseModel):
    kind: Literal["new", "changed", "removed", "confirm", "possible", "info", "in_scope"]
    slot: str
    label: str
    value: str
    before: Optional[str] = None
    quote: Optional[str] = None
    start: Optional[int] = None
    end: Optional[int] = None
    note: str = ""
    low_h: float = 0
    high_h: float = 0


class ScopeResponse(BaseModel):
    verdict: Literal["in_scope", "change_request"]
    summary: str
    changes: list[ScopeChange]
    extra_low_h: float
    extra_high_h: float
    message: str


class ScopeRequest(BaseModel):
    agreed: str = Field(..., max_length=MAX_CHARS * 4)
    message: str = Field(..., max_length=MAX_CHARS)
    agreed_overrides: list[Override] = Field(default_factory=list, max_length=50)

    @field_validator("agreed", "message")
    @classmethod
    def _v(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("text must not be empty")
        return v


# ---- WhatsApp chat import --------------------------------------------------------
UPLOAD_B64_MAX = 22_000_000  # about 16 MB of file data


class ChatMessage(BaseModel):
    i: int
    sender: str
    time: str
    text: str
    kind: Literal["text", "voice", "image"] = "text"
    from_client: bool
    start: Optional[int] = None
    end: Optional[int] = None
    iso: Optional[str] = None
    channel: Literal["whatsapp", "email"] = "whatsapp"


class Superseded(BaseModel):
    slot: str
    label: str
    value: str
    message: int
    reason: str


class ChatResponse(BaseModel):
    review: Review
    client: str
    participants: list[str]
    messages: list[ChatMessage]
    item_message: dict[str, int]
    superseded: list[Superseded]


class ChatRequest(BaseModel):
    text: Optional[str] = Field(None, max_length=200_000)
    filename: str = Field("chat.txt", max_length=200)
    data_b64: Optional[str] = Field(None, max_length=UPLOAD_B64_MAX)
    client: Optional[str] = Field(None, max_length=80)
    use_llm: bool = False


# ---- document intake ---------------------------------------------------------------
class DocPage(BaseModel):
    n: int
    label: str
    start: int
    end: int


class DocumentResponse(BaseModel):
    review: Review
    kind: Literal["pdf", "docx", "image", "text", "voice"]
    filename: str
    pages: list[DocPage]
    ocr: bool = False


class VoiceRequest(BaseModel):
    filename: str = Field("voice.opus", max_length=200)
    data_b64: str = Field(..., max_length=UPLOAD_B64_MAX)
    use_llm: bool = False


class TranscribeRequest(BaseModel):
    filename: str = Field("voice.webm", max_length=200)
    data_b64: str = Field(..., max_length=UPLOAD_B64_MAX)
    mode: Literal["auto", "hinglish", "english"] = "auto"


class TranscribeResponse(BaseModel):
    text: str
    detected_mode: Literal["hinglish", "en-IN", "en-US"] = "en-IN"
    detected_label: str = "English (IN)"


class DocumentRequest(BaseModel):
    filename: str = Field(..., max_length=200)
    data_b64: str = Field(..., max_length=UPLOAD_B64_MAX)
    use_llm: bool = False


# ---- proposal and sign-off ---------------------------------------------------------
class Deliverable(BaseModel):
    name: str
    done_when: str
    quote: Optional[str] = None


class Milestone(BaseModel):
    n: int
    name: str
    due: str
    percent: int
    amount: float
    items: list[str]


class Addon(BaseModel):
    name: str
    slot: Literal["features", "pages"] = "features"
    quote: str = ""
    done_when: str
    low_h: float = 0
    high_h: float = 0
    price: float = 0


class Proposal(BaseModel):
    title: str
    freelancer: str = ""
    client: str = ""
    currency: str
    price: float
    rate: float = 800
    start: str
    end: str
    deliverables: list[Deliverable]
    out_of_scope: list[str]
    optional_addons: list[Addon] = Field(default_factory=list)
    milestones: list[Milestone]
    terms: list[str]
    assumptions: list[str]
    warnings: list[str]
    created: str
    markdown: str


class ProposalRequest(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS * 3)
    rate: float = Field(800, gt=0, le=1_000_000)
    currency: CURRENCY_CODES = "INR"
    hours_per_week: float = Field(30, gt=0, le=100)
    start: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    price: Optional[float] = Field(None, gt=0, le=1_000_000_000)
    freelancer: str = Field("", max_length=80)
    client: str = Field("", max_length=80)
    use_llm: bool = False
    overrides: list[Override] = Field(default_factory=list, max_length=50)

    @field_validator("text")
    @classmethod
    def _v(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("text must not be empty")
        return v


class SealRequest(BaseModel):
    proposal: dict
    signer: str = Field(..., min_length=2, max_length=80)

    @field_validator("signer")
    @classmethod
    def _s(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Type your full name to sign")
        return v


class VerifyRequest(BaseModel):
    proposal: dict
    signer: str = Field(..., max_length=80)
    signed_at: str = Field(..., max_length=40)
    seal: str = Field(..., pattern=r"^[0-9a-f]{64}$")


# ---- conversation sync ---------------------------------------------------------------
class SyncRegister(BaseModel):
    id: str = Field(..., pattern=r"^[a-z0-9]{20,40}$")
    public_key: str = Field(..., max_length=2000)
    key_hash: str = Field(..., pattern=r"^[0-9a-f]{64}$")


class SyncAuth(BaseModel):
    sync_key: str = Field(..., min_length=20, max_length=200)
    ids: list[str] = Field(default_factory=list, max_length=500)


class ConvMessage(BaseModel):
    sender: str = Field(..., max_length=200)
    time: str = Field("", max_length=60)
    iso: Optional[str] = Field(None, max_length=40)
    text: str = Field(..., max_length=MAX_CHARS)
    kind: Literal["text", "voice", "image"] = "text"
    channel: Literal["whatsapp", "email"] = "email"


class ConversationRequest(BaseModel):
    messages: list[ConvMessage] = Field(..., min_length=1, max_length=2000)
    client: Optional[str] = Field(None, max_length=200)
    use_llm: bool = False
