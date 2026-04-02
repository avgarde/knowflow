"""Core shared schemas for FlowScope."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    """Base model with strict validation and no undeclared fields."""

    model_config = ConfigDict(extra="forbid", strict=True)


class Platform(StrEnum):
    """Supported execution platforms."""

    WEB = "web"
    ANDROID = "android"
    IOS = "ios"


class ActionType(StrEnum):
    """Supported concrete actions."""

    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    WAIT = "wait"
    NAVIGATE_BACK = "navigate_back"
    TAP = "tap"
    SWIPE = "swipe"
    BACK = "back"


class SafetyDecisionType(StrEnum):
    """Safety outcomes for an action proposal."""

    ALLOW = "allow"
    DENY = "deny"
    REVIEW = "review"


class ScreenArchetype(StrEnum):
    """High-level kind of screen inferred from a canonical state."""

    HOME = "home"
    ONBOARDING = "onboarding"
    PERMISSION_PROMPT = "permission_prompt"
    SIGN_IN = "sign_in"
    SIGN_UP = "sign_up"
    SEARCH = "search"
    SEARCH_RESULTS = "search_results"
    LISTING = "listing"
    DETAIL = "detail"
    SETTINGS = "settings"
    ACCOUNT = "account"
    DIALOG = "dialog"
    SUCCESS = "success"
    ERROR = "error"
    WEBVIEW = "webview"
    UNKNOWN = "unknown"


class TransitionSemantic(StrEnum):
    """Semantic meaning inferred for a state transition."""

    PRIMARY_NAVIGATION = "primary_navigation"
    OPEN_DETAIL = "open_detail"
    SUBMIT_SEARCH = "submit_search"
    SELECT_RESULT = "select_result"
    DISMISS_DIALOG = "dismiss_dialog"
    GRANT_PERMISSION = "grant_permission"
    DENY_PERMISSION = "deny_permission"
    CONTINUE_GUEST = "continue_guest"
    AUTHENTICATE = "authenticate"
    OPEN_SETTINGS = "open_settings"
    COMPLETE_TASK = "complete_task"
    BACK_NAVIGATION = "back_navigation"
    UNKNOWN = "unknown"


class GateType(StrEnum):
    """Known blocking gates encountered during exploration."""

    AUTH = "auth"
    PERMISSION = "permission"
    ONBOARDING = "onboarding"
    PAYWALL = "paywall"


class EnrichmentProvider(StrEnum):
    """External provider protocol used for model enrichment."""

    OLLAMA = "ollama"


class AppModelEnrichmentConfig(StrictModel):
    """Configuration for optional external app-model enrichment."""

    enabled: bool = False
    provider: EnrichmentProvider = EnrichmentProvider.OLLAMA
    base_url: str = "http://localhost:11434/api"
    model: str | None = None
    timeout_seconds: float = Field(default=30.0, gt=0.0)
    keep_alive: str | None = "5m"
    enrich_with_images: bool = True
    max_screens: int = Field(default=6, ge=1)
    min_confidence_for_skip: float = Field(default=0.85, ge=0.0, le=1.0)
    system_prompt: str | None = None


class InputMode(StrEnum):
    """How non-auth input values should be generated."""

    AUTO = "auto"
    HYBRID = "hybrid"
    PROVIDED_ONLY = "provided_only"


class AuthMode(StrEnum):
    """How FlowScope should treat authentication gates."""

    REQUIRED = "required"
    OPTIONAL = "optional"
    AVOID = "avoid"


class CredentialSource(StrEnum):
    """Where auth material should be sourced from."""

    INLINE = "inline"
    ENV = "env"
    FILE = "file"
    KEYCHAIN_REF = "keychain_ref"


class AuthConfig(StrictModel):
    """Auth policy and credential references for a target."""

    mode: AuthMode = AuthMode.OPTIONAL
    credential_source: CredentialSource = CredentialSource.ENV
    credentials_ref: str | None = None
    username_ref: str | None = None
    password_ref: str | None = None
    otp_ref: str | None = None
    prefer_guest_path: bool = True
    guest_keywords: list[str] = Field(
        default_factory=lambda: ["guest", "skip", "not now", "maybe later", "continue without", "browse"]
    )
    login_keywords: list[str] = Field(
        default_factory=lambda: ["log in", "login", "sign in", "password", "continue with google"]
    )
    create_account_keywords: list[str] = Field(
        default_factory=lambda: ["sign up", "create account", "register", "start trial"]
    )


class TargetConfig(StrictModel):
    """Configuration for a single discovery target."""

    app_id: str
    platform: Platform
    start_url: str | None = None
    allowed_domains: list[str] = Field(default_factory=list)
    app_package: str | None = None
    app_activity: str | None = None
    bundle_id: str | None = None
    device_name: str | None = None
    os_version: str | None = None
    use_emulator: bool = True
    credentials_ref: str | None = None
    auth: AuthConfig | None = None
    input_mode: InputMode = InputMode.AUTO
    exploration_inputs: dict[str, str] = Field(default_factory=dict)
    app_model_enrichment: AppModelEnrichmentConfig | None = None
    max_actions: int = 500
    max_depth: int = 20


class Element(StrictModel):
    """Normalized UI element visible in a perceived state."""

    element_id: str
    platform: Platform
    role: str | None = None
    text: str | None = None
    interactable: bool
    visible: bool
    enabled: bool
    css_selector: str | None = None
    resource_id: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class RawObservation(StrictModel):
    """Raw platform-specific observation captured from a target."""

    observation_id: str
    platform: Platform
    screenshot_path: str | None = None
    dom_html: str | None = None
    view_hierarchy_xml: str | None = None
    url: str | None = None
    title: str | None = None
    network_summary: dict[str, str] | None = None


class PerceivedState(StrictModel):
    """Platform-normalized state derived from a raw observation."""

    raw_state_id: str
    platform: Platform
    visible_text: list[str]
    elements: list[Element]
    forms_detected: list[str] = Field(default_factory=list)
    nav_regions: list[str] = Field(default_factory=list)
    dialogs_detected: list[str] = Field(default_factory=list)
    outcome_signals: list[str] = Field(default_factory=list)


class CanonicalState(StrictModel):
    """Stable representation used for graphing and equivalence."""

    state_id: str
    fingerprint: str
    semantic_summary: str
    structural_signature: str | None = None


class ConcreteAction(StrictModel):
    """Concrete executable action against a target."""

    action_id: str
    action_type: ActionType
    target_element_id: str | None = None
    value: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class ActionProposal(StrictModel):
    """Candidate action proposed by the operator layer."""

    proposal_id: str
    state_id: str
    action: ConcreteAction
    rationale: str | None = None
    objective: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class Transition(StrictModel):
    """State transition produced by executing an action."""

    transition_id: str
    from_state_id: str
    to_state_id: str
    action_id: str
    action_summary: str | None = None
    success: bool
    error_message: str | None = None


class ScreenModel(StrictModel):
    """Inferred model of a single screen/state in the app."""

    state_id: str
    label: str
    archetype: ScreenArchetype
    section_id: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    inferred_from: list[str] = Field(default_factory=list)


class TransitionModel(StrictModel):
    """Inferred semantic model of a transition between states."""

    transition_id: str
    from_state_id: str
    to_state_id: str
    label: str
    semantic: TransitionSemantic
    confidence: float = Field(ge=0.0, le=1.0)


class SectionModel(StrictModel):
    """Inferred app section grouping one or more screens."""

    section_id: str
    label: str
    state_ids: list[str] = Field(default_factory=list)
    archetypes: list[ScreenArchetype] = Field(default_factory=list)


class GateModel(StrictModel):
    """Inferred blocking or decision gate in the app."""

    gate_id: str
    state_id: str
    gate_type: GateType
    label: str
    blocking: bool = True
    confidence: float = Field(ge=0.0, le=1.0)


class AppModel(StrictModel):
    """Inferred app structure learned from explored states and transitions."""

    model_id: str
    run_id: str
    entry_state_id: str | None = None
    screens: list[ScreenModel] = Field(default_factory=list)
    transitions: list[TransitionModel] = Field(default_factory=list)
    sections: list[SectionModel] = Field(default_factory=list)
    gates: list[GateModel] = Field(default_factory=list)


class TraceStep(StrictModel):
    """Single step within a replayable execution trace."""

    step_id: str
    trace_id: str
    index: int = Field(ge=0)
    state_id: str
    observation_id: str
    action_id: str | None = None
    transition_id: str | None = None


class Trace(StrictModel):
    """Ordered sequence of trace steps for a run."""

    trace_id: str
    target_app_id: str
    step_ids: list[str] = Field(default_factory=list)
    status: str = "active"


class TaskHypothesis(StrictModel):
    """Hypothesized user task inferred from explored behavior."""

    hypothesis_id: str
    state_id: str | None = None
    intent: str
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class MeaningfulnessScore(StrictModel):
    """Weighted breakdown for a flow's ranking score."""

    overall: float
    coherence: float = 0.0
    goal_progress: float = 0.0
    outcome: float = 0.0
    plausibility: float = 0.0
    efficiency: float = 0.0
    novelty_penalty: float = 0.0
    notes: list[str] = Field(default_factory=list)


class FlowAnnotation(StrictModel):
    """Evidence-backed annotation for a synthesized flow."""

    annotation_id: str
    flow_id: str
    title: str
    description: str
    intent: str | None = None
    prerequisites: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class SafetyDecision(StrictModel):
    """Safety decision attached to an action proposal."""

    decision_id: str
    proposal_id: str
    decision: SafetyDecisionType
    reasons: list[str] = Field(default_factory=list)


class Flow(StrictModel):
    """Synthesized candidate flow with ranking and annotations."""

    flow_id: str
    name: str = ""
    intent: str | None = None
    achieved_goal: str | None = None
    step_ids: list[str]
    state_ids: list[str] = Field(default_factory=list)
    transition_ids: list[str] = Field(default_factory=list)
    score: float
    score_breakdown: MeaningfulnessScore | None = None
    annotations: list[FlowAnnotation] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
