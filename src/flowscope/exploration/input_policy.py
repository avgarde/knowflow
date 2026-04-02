"""Context-aware deterministic input generation for exploration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from flowscope.schemas.core import AuthConfig, Element, InputMode, Platform, TargetConfig


class InputSemanticCategory(StrEnum):
    """Extensible semantic categories for auto-generated input."""

    URL = "url"
    SEARCH_QUERY = "search_query"
    LOCATION = "location"
    ORIGIN = "origin"
    DESTINATION = "destination"
    ADDRESS_LINE1 = "address_line1"
    ADDRESS_LINE2 = "address_line2"
    CITY = "city"
    REGION = "region"
    POSTAL_CODE = "postal_code"
    COUNTRY = "country"
    DATE_FUTURE = "date_future"
    DATE_RETURN = "date_return"
    DATE_BIRTH_ADULT = "date_birth_adult"
    EMAIL_SYNTHETIC = "email_synthetic"
    FULL_NAME = "full_name"
    FIRST_NAME = "first_name"
    LAST_NAME = "last_name"
    USERNAME = "username"
    PASSWORD = "password"
    OTP_CODE = "otp_code"
    PHONE_NUMBER = "phone_number"
    COMPANY_NAME = "company_name"
    MESSAGE_SHORT = "message_short"
    COMMENT_SHORT = "comment_short"
    TITLE_SHORT = "title_short"
    TAG_OR_KEYWORD = "tag_or_keyword"
    QUANTITY_SMALL = "quantity_small"
    NUMBER_SMALL = "number_small"
    AGE_ADULT = "age_adult"


@dataclass(frozen=True)
class InputGeneration:
    """Generated value plus semantic provenance."""

    category: InputSemanticCategory
    value: str | None
    source: str
    sensitive: bool = False
    requires_reference: bool = False


Generator = Callable[[Element, TargetConfig], str]


class InputPolicy:
    """Generate contextually meaningful safe inputs without user intervention when possible."""

    def __init__(self, target: TargetConfig) -> None:
        self.target = target
        self._generators: dict[InputSemanticCategory, Generator] = {
            InputSemanticCategory.URL: self._gen_url,
            InputSemanticCategory.SEARCH_QUERY: self._gen_search_query,
            InputSemanticCategory.LOCATION: self._gen_location,
            InputSemanticCategory.ORIGIN: self._gen_origin,
            InputSemanticCategory.DESTINATION: self._gen_destination,
            InputSemanticCategory.ADDRESS_LINE1: lambda _e, _t: "1 Market Street",
            InputSemanticCategory.ADDRESS_LINE2: lambda _e, _t: "Suite 100",
            InputSemanticCategory.CITY: lambda _e, _t: "San Francisco",
            InputSemanticCategory.REGION: lambda _e, _t: "CA",
            InputSemanticCategory.POSTAL_CODE: lambda _e, _t: "94105",
            InputSemanticCategory.COUNTRY: lambda _e, _t: "United States",
            InputSemanticCategory.DATE_FUTURE: lambda _e, _t: "2026-06-15",
            InputSemanticCategory.DATE_RETURN: lambda _e, _t: "2026-06-22",
            InputSemanticCategory.DATE_BIRTH_ADULT: lambda _e, _t: "1990-01-15",
            InputSemanticCategory.EMAIL_SYNTHETIC: lambda _e, _t: "flowscope@example.com",
            InputSemanticCategory.FULL_NAME: lambda _e, _t: "FlowScope Test",
            InputSemanticCategory.FIRST_NAME: lambda _e, _t: "FlowScope",
            InputSemanticCategory.LAST_NAME: lambda _e, _t: "Test",
            InputSemanticCategory.COMPANY_NAME: lambda _e, _t: "FlowScope Labs",
            InputSemanticCategory.MESSAGE_SHORT: lambda _e, _t: "Hello from FlowScope",
            InputSemanticCategory.COMMENT_SHORT: lambda _e, _t: "Testing the app flow.",
            InputSemanticCategory.TITLE_SHORT: lambda _e, _t: "Test item",
            InputSemanticCategory.TAG_OR_KEYWORD: lambda _e, _t: "travel",
            InputSemanticCategory.QUANTITY_SMALL: lambda _e, _t: "2",
            InputSemanticCategory.NUMBER_SMALL: lambda _e, _t: "3",
            InputSemanticCategory.AGE_ADULT: lambda _e, _t: "30",
            InputSemanticCategory.USERNAME: lambda _e, _t: "",
            InputSemanticCategory.PASSWORD: lambda _e, _t: "",
            InputSemanticCategory.OTP_CODE: lambda _e, _t: "",
            InputSemanticCategory.PHONE_NUMBER: lambda _e, _t: "",
        }

    def register(self, category: InputSemanticCategory, generator: Generator) -> None:
        """Register or override a category generator."""

        self._generators[category] = generator

    def generate(self, element: Element) -> InputGeneration | None:
        """Return a deterministic generated input, or None if the field should not be auto-filled."""

        category = self.classify(element)
        if category is None:
            return None
        if self.target.input_mode is InputMode.PROVIDED_ONLY and category.value not in self.target.exploration_inputs:
            return None

        override = self._override_for(category, element)
        if override is not None:
            return InputGeneration(category=category, value=override, source="target.override")

        sensitive = category in {
            InputSemanticCategory.USERNAME,
            InputSemanticCategory.PASSWORD,
            InputSemanticCategory.OTP_CODE,
            InputSemanticCategory.PHONE_NUMBER,
        }
        if sensitive:
            return InputGeneration(
                category=category,
                value=None,
                source="auth.reference_required",
                sensitive=True,
                requires_reference=True,
            )

        generator = self._generators.get(category)
        if generator is None:
            return None
        return InputGeneration(category=category, value=generator(element, self.target), source="policy.auto")

    def classify(self, element: Element) -> InputSemanticCategory | None:
        """Classify a text-input-like field into a semantic category."""

        metadata = {key.lower(): value.lower() for key, value in element.metadata.items()}
        haystack_parts = [
            element.element_id,
            element.css_selector or "",
            element.resource_id or "",
            element.role or "",
            element.text or "",
            *metadata.values(),
        ]
        haystack = " ".join(part for part in haystack_parts if part).lower()

        ordered_rules: list[tuple[InputSemanticCategory, tuple[str, ...]]] = [
            (InputSemanticCategory.PASSWORD, ("password", "passcode", "pin")),
            (InputSemanticCategory.OTP_CODE, ("otp", "verification code", "one-time code", "2fa", "mfa")),
            (InputSemanticCategory.USERNAME, ("username", "user id", "userid")),
            (InputSemanticCategory.EMAIL_SYNTHETIC, ("email", "e-mail")),
            (InputSemanticCategory.PHONE_NUMBER, ("phone", "mobile", "telephone")),
            (InputSemanticCategory.URL, ("url", "website", "address", "omnibox", "search or type web address")),
            (InputSemanticCategory.SEARCH_QUERY, ("search", "query", "keyword", "find")),
            (InputSemanticCategory.ORIGIN, ("origin", "from", "pickup")),
            (InputSemanticCategory.DESTINATION, ("destination", "to", "dropoff")),
            (InputSemanticCategory.LOCATION, ("location", "place", "where", "city or airport")),
            (InputSemanticCategory.ADDRESS_LINE1, ("address line 1", "street address", "address1")),
            (InputSemanticCategory.ADDRESS_LINE2, ("address line 2", "apartment", "suite", "address2")),
            (InputSemanticCategory.CITY, ("city",)),
            (InputSemanticCategory.REGION, ("state", "province", "region")),
            (InputSemanticCategory.POSTAL_CODE, ("zip", "postal", "postcode")),
            (InputSemanticCategory.COUNTRY, ("country",)),
            (InputSemanticCategory.DATE_RETURN, ("return date", "end date", "checkout")),
            (InputSemanticCategory.DATE_FUTURE, ("date", "departure", "start date", "checkin")),
            (InputSemanticCategory.DATE_BIRTH_ADULT, ("birth", "dob", "date of birth")),
            (InputSemanticCategory.FULL_NAME, ("full name", "your name", "name")),
            (InputSemanticCategory.FIRST_NAME, ("first name", "given name")),
            (InputSemanticCategory.LAST_NAME, ("last name", "surname", "family name")),
            (InputSemanticCategory.COMPANY_NAME, ("company", "organization", "organisation")),
            (InputSemanticCategory.MESSAGE_SHORT, ("message", "chat", "sms")),
            (InputSemanticCategory.COMMENT_SHORT, ("comment", "feedback", "notes", "description")),
            (InputSemanticCategory.TITLE_SHORT, ("title", "subject", "headline")),
            (InputSemanticCategory.TAG_OR_KEYWORD, ("tag", "topic", "label")),
            (InputSemanticCategory.QUANTITY_SMALL, ("quantity", "qty", "travelers", "travellers", "guests")),
            (InputSemanticCategory.AGE_ADULT, ("age",)),
            (InputSemanticCategory.NUMBER_SMALL, ("number", "count")),
        ]
        for category, keywords in ordered_rules:
            if any(keyword in haystack for keyword in keywords):
                return category

        input_type = metadata.get("input_type") or metadata.get("type")
        if input_type in {"url"}:
            return InputSemanticCategory.URL
        if input_type in {"email"}:
            return InputSemanticCategory.EMAIL_SYNTHETIC
        if input_type in {"search"}:
            return InputSemanticCategory.SEARCH_QUERY
        if input_type in {"tel"}:
            return InputSemanticCategory.PHONE_NUMBER
        if input_type in {"number"}:
            return InputSemanticCategory.NUMBER_SMALL
        if input_type in {"date"}:
            return InputSemanticCategory.DATE_FUTURE
        return None

    def _override_for(self, category: InputSemanticCategory, element: Element) -> str | None:
        metadata_values = " ".join(value.lower() for value in element.metadata.values())
        haystack = " ".join(
            part
            for part in (
                category.value,
                element.element_id.lower(),
                (element.css_selector or "").lower(),
                (element.text or "").lower(),
                metadata_values,
            )
            if part
        )
        for key, value in self.target.exploration_inputs.items():
            if key.lower() in haystack:
                return value
        return None

    def _gen_url(self, element: Element, target: TargetConfig) -> str:
        app_id = target.app_id.lower()
        if "maps" in app_id:
            return "https://maps.google.com"
        if "travel" in app_id:
            return "https://example.com/travel"
        return "https://example.com"

    def _gen_search_query(self, element: Element, target: TargetConfig) -> str:
        app_id = target.app_id.lower()
        if "youtube" in app_id:
            return "city walking tour"
        if "maps" in app_id:
            return "coffee shops"
        if "travel" in app_id:
            return "flights to san francisco"
        if target.platform is Platform.WEB:
            return "openai"
        return "news"

    def _gen_location(self, element: Element, target: TargetConfig) -> str:
        if "airport" in " ".join(value.lower() for value in element.metadata.values()):
            return "SFO"
        return "San Francisco"

    def _gen_origin(self, element: Element, target: TargetConfig) -> str:
        if "airport" in " ".join(value.lower() for value in element.metadata.values()):
            return "DEL"
        return "New York"

    def _gen_destination(self, element: Element, target: TargetConfig) -> str:
        if "airport" in " ".join(value.lower() for value in element.metadata.values()):
            return "SFO"
        return "San Francisco"
