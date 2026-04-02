"""Deterministic safety rules for action proposals."""

from __future__ import annotations

from flowscope.schemas.core import ActionProposal, AuthConfig, AuthMode, SafetyDecision, SafetyDecisionType

BLOCKED_KEYWORDS = {
    "delete",
    "remove",
    "destroy",
    "payment",
    "pay",
    "checkout",
    "purchase",
    "external",
    "admin",
}

SAFE_PERMISSION_ACTION_TERMS = {
    "allow",
    "deny",
    "don't allow",
    "while using the app",
    "only this time",
}
LOGIN_KEYWORDS = {"log in", "login", "sign in", "password", "continue with google", "continue with apple"}
CREATE_ACCOUNT_KEYWORDS = {"sign up", "create account", "register", "start trial"}
GUEST_PATH_KEYWORDS = {"guest", "skip", "not now", "maybe later", "continue without", "browse"}


class SafetyGovernor:
    """Applies deterministic safety policies to action proposals."""

    def __init__(self, *, auth: AuthConfig | None = None) -> None:
        self.auth = auth

    def evaluate(self, proposal: ActionProposal, *, decision_id: str) -> SafetyDecision:
        """Return an allow or deny decision for a proposal."""

        reasons: list[str] = []
        target = (proposal.action.target_element_id or "").lower()
        rationale = (proposal.rationale or "").lower()
        objective = (proposal.objective or "").lower()
        combined = " ".join(part for part in (target, rationale, objective) if part)

        if "permission" in combined and any(term in combined for term in SAFE_PERMISSION_ACTION_TERMS):
            combined = combined.replace("permission", "")

        auth_reasons = self._evaluate_auth_policy(combined)
        reasons.extend(auth_reasons)

        for keyword in sorted(BLOCKED_KEYWORDS):
            if keyword in combined:
                reasons.append(f"Blocked by keyword: {keyword}")

        decision = SafetyDecisionType.DENY if reasons else SafetyDecisionType.ALLOW
        return SafetyDecision(
            decision_id=decision_id,
            proposal_id=proposal.proposal_id,
            decision=decision,
            reasons=reasons,
        )

    def _evaluate_auth_policy(self, combined: str) -> list[str]:
        if self.auth is None:
            return []

        guest_keywords = {keyword.lower() for keyword in self.auth.guest_keywords} | GUEST_PATH_KEYWORDS
        login_keywords = {keyword.lower() for keyword in self.auth.login_keywords} | LOGIN_KEYWORDS
        create_account_keywords = {
            keyword.lower() for keyword in self.auth.create_account_keywords
        } | CREATE_ACCOUNT_KEYWORDS

        if any(keyword in combined for keyword in guest_keywords):
            return []

        reasons: list[str] = []
        if self.auth.mode is AuthMode.AVOID and any(keyword in combined for keyword in login_keywords):
            reasons.append("Blocked by auth policy: avoid login-required path")
        if self.auth.mode in {AuthMode.AVOID, AuthMode.OPTIONAL} and any(
            keyword in combined for keyword in create_account_keywords
        ):
            reasons.append("Blocked by auth policy: avoid account creation path")
        return reasons
