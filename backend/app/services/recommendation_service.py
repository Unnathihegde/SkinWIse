"""Rule-based product recommendation engine.

Recommendations use only the user's self-reported profile and catalog data.
They never use ML predictions from skin analyses and make no medical claims.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from ..core.database import utcnow
from ..models import Product, Recommendation, SkinAnalysis, SkinProfile, User
from ..schemas.recommendation import RecommendationItem, RecommendationResponse
from .product_service import normalize_ingredient

RECOMMENDATION_LIMITATION_NOTICE = (
    "Cosmetic information only, not a medical diagnosis. Recommendations are "
    "general, non-medical cosmetic suggestions based on the concerns and profile "
    "you provided, any detector findings, and the product catalog. Patch-test first. "
    "See a dermatologist for persistent or painful acne."
)

MAX_RECOMMENDATIONS = 20

CATEGORY_ALIASES = {
    "moisturiser": "moisturizer",
    "moisturisers": "moisturizer",
    "moisturizers": "moisturizer",
    "moisturising": "moisturizer",
    "moisturizing": "moisturizer",
    "cleansers": "cleanser",
    "serums": "serum",
    "sunscreens": "sunscreen",
    "suncream": "sunscreen",
    "sunblock": "sunscreen",
    "toners": "toner",
    "treatments": "treatment",
    "masks": "mask",
}

CONCERN_ALIASES = {
    "dry": "dryness",
    "dehydrated": "dryness",
    "dehydration": "dryness",
    "acne_prone": "acne",
    "blemish": "blemishes",
    "blemishes": "blemishes",
    "oily": "oiliness",
    "shine": "oiliness",
    "sensitive": "sensitivity",
    "irritation": "sensitivity",
    "hyperpigmentation": "pigmentation",
    "dark_spots": "pigmentation",
    "fine_lines": "fine_lines",
    "wrinkles": "fine_lines",
    "ageing": "fine_lines",
    "aging": "fine_lines",
    "uneven texture": "texture",
    "dark circle": "dark_circles",
    "dark circles": "dark_circles",
    "under eye": "dark_circles",
    "under eye darkness": "dark_circles",
    "sun protection": "sun_protection",
    "sun damage": "sun_protection",
    "spf": "sun_protection",
    "fine lines": "fine_lines",
}


@dataclass(frozen=True)
class ConcernRule:
    display: str
    keywords: tuple[str, ...]
    categories: tuple[str, ...]


CONCERN_RULES: dict[str, ConcernRule] = {
    "dryness": ConcernRule(
        "dryness",
        ("glycerin", "hyaluronic acid", "ceramide", "squalane", "shea butter", "panthenol"),
        ("moisturizer", "cream", "serum"),
    ),
    "acne": ConcernRule(
        "acne",
        ("salicylic acid", "niacinamide", "zinc", "tea tree"),
        ("cleanser", "serum", "treatment", "moisturizer"),
    ),
    "blemishes": ConcernRule(
        "blemishes",
        ("salicylic acid", "niacinamide", "zinc", "tea tree"),
        ("cleanser", "serum", "treatment"),
    ),
    "oiliness": ConcernRule(
        "oiliness",
        ("niacinamide", "salicylic acid", "zinc", "clay"),
        ("cleanser", "toner", "serum", "moisturizer"),
    ),
    "redness": ConcernRule(
        "redness",
        ("niacinamide", "centella", "panthenol", "azelaic acid", "green tea"),
        ("serum", "moisturizer", "cream"),
    ),
    "sensitivity": ConcernRule(
        "sensitivity",
        ("centella", "panthenol", "oat", "ceramide", "squalane"),
        ("cleanser", "moisturizer", "cream", "serum"),
    ),
    "pigmentation": ConcernRule(
        "pigmentation",
        ("vitamin c", "niacinamide", "arbutin", "tranexamic acid", "licorice"),
        ("serum", "sunscreen", "treatment"),
    ),
    "texture": ConcernRule(
        "texture",
        ("glycolic acid", "lactic acid", "salicylic acid", "niacinamide"),
        ("toner", "serum", "treatment"),
    ),
    "fine_lines": ConcernRule(
        "fine lines",
        ("retinol", "peptide", "hyaluronic acid", "vitamin c"),
        ("serum", "moisturizer", "cream"),
    ),
    "dullness": ConcernRule(
        "dullness",
        ("vitamin c", "niacinamide", "glycolic acid"),
        ("serum", "toner", "moisturizer"),
    ),
    "sun_protection": ConcernRule(
        "sun protection",
        ("spf", "uv"),
        ("sunscreen",),
    ),
}

CONCERN_TAG_TERMS: dict[str, tuple[str, ...]] = {
    "acne": ("anti acne", "acne prone", "acne marks", "pore cleaning", "blackheads"),
    "blemishes": ("anti acne", "acne prone", "acne marks", "dark spots"),
    "oiliness": ("oil balance", "oily", "sebum", "non comedogenic"),
    "dryness": ("hydration", "moisturization", "dry skin", "repair"),
    "pigmentation": ("dark spots", "brightens", "acne marks", "de pigmentation"),
    "dullness": ("brightens", "radiance"),
    "fine_lines": ("fine lines", "wrinkles", "retinal", "peptide"),
    "sun_protection": ("spf", "sun damage", "sunscreen", "uv filters"),
    "dark_circles": ("dark circles", "dark circle", "under eye", "under eye darkness"),
}

DARK_CIRCLE_TAG_TERMS = ("dark circles", "dark circle", "under eye", "under eye darkness")

SKIN_TYPE_CATEGORIES: dict[str, tuple[str, ...]] = {
    "dry": ("moisturizer", "cream", "serum"),
    "oily": ("cleanser", "toner", "serum", "moisturizer"),
    "combination": ("cleanser", "moisturizer", "serum"),
    "normal": ("cleanser", "moisturizer", "sunscreen"),
    "sensitive": ("cleanser", "moisturizer", "cream"),
}


def _normalize_category(value: str) -> str:
    normalized = normalize_ingredient(value)
    return CATEGORY_ALIASES.get(normalized, normalized)


def _normalize_concern(value: str) -> str:
    normalized = normalize_ingredient(value)
    return CONCERN_ALIASES.get(normalized, normalized)


EXCLUSION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "fragrance": ("fragrance", "parfum", "perfume"),
    "sulphates": ("sulphate", "sulfate", "sodium laureth", "sodium lauryl"),
    "sulphate": ("sulphate", "sulfate", "sodium laureth", "sodium lauryl"),
    "sulfates": ("sulphate", "sulfate", "sodium laureth", "sodium lauryl"),
    "sulfate": ("sulphate", "sulfate", "sodium laureth", "sodium lauryl"),
    "parabens": ("paraben", "methylparaben", "propylparaben", "butylparaben", "ethylparaben"),
    "paraben": ("paraben", "methylparaben", "propylparaben", "butylparaben", "ethylparaben"),
}


def _ingredient_matches_exclusion(
    ingredients: set[str], exclusions: set[str]
) -> bool:
    expanded: set[str] = set()
    for exclusion in exclusions:
        if not exclusion:
            continue
        expanded.add(exclusion)
        expanded.update(EXCLUSION_SYNONYMS.get(exclusion, ()))
    for exclusion in expanded:
        for ingredient in ingredients:
            if exclusion == ingredient or exclusion in ingredient or ingredient in exclusion:
                return True
    return False


def _has_keyword(ingredients: set[str], keyword: str) -> bool:
    normalized_keyword = normalize_ingredient(keyword)
    return any(
        normalized_keyword == ingredient or normalized_keyword in ingredient
        for ingredient in ingredients
    )


def _has_tag_match(tags: list[str], terms: tuple[str, ...]) -> list[str]:
    matched: list[str] = []
    for raw_tag in tags:
        normalized_tag = normalize_ingredient(raw_tag)
        if any(term in normalized_tag or normalized_tag == term for term in terms):
            matched.append(raw_tag)
    return matched


def _latest_detector_concerns(db: Session, user: User) -> list[str]:
    """Return normalized concern labels from the latest completed detector analysis only."""
    latest_analysis = db.scalar(
        select(SkinAnalysis)
        .options(selectinload(SkinAnalysis.detected_concerns))
        .where(SkinAnalysis.user_id == user.id, SkinAnalysis.status == "completed")
        .order_by(SkinAnalysis.created_at.desc(), SkinAnalysis.id.desc())
    )
    if latest_analysis is None:
        return []
    labels: list[str] = []
    seen: set[str] = set()
    for finding in latest_analysis.detected_concerns:
        if finding.kind != "detector":
            continue
        concern = _normalize_concern(finding.label)
        if concern and concern not in seen:
            seen.add(concern)
            labels.append(concern)
    return labels


def _concern_display(concern: str) -> str:
    if concern == "dark_circles":
        return "dark circles"
    rule = CONCERN_RULES.get(concern)
    return rule.display if rule else concern.replace("_", " ")


def _build_reason(
    *,
    product: Product,
    source_phrases: list[str],
    tag_matches: list[str],
    concerns_matched: list[str],
    keyword_matches: list[str],
    category_matched: bool,
    skin_type_matched: bool,
    skin_type: str | None,
    budget_max: Decimal | None,
) -> str:
    sentences: list[str] = []
    if source_phrases:
        sentences.append(f"Matched from: {'; '.join(source_phrases)}.")
    if tag_matches:
        sentences.append(
            f"Brand page lists: {', '.join(tag_matches[:3])}."
        )
    if concerns_matched:
        if keyword_matches:
            ingredient_text = ", ".join(keyword_matches[:2])
            concern_text = ", ".join(concerns_matched[:2])
            sentences.append(
                f"Contains {ingredient_text}, a cosmetic ingredient commonly used in "
                f"products for {concern_text}."
            )
        elif not tag_matches:
            concern_text = ", ".join(concerns_matched[:2])
            sentences.append(
                f"Its category ({product.category}) is commonly included in routines "
                f"for {concern_text}."
            )
    if category_matched:
        sentences.append(f"Matches your preferred category ({product.category}).")
    if skin_type_matched and skin_type:
        sentences.append(
            f"Fits the {skin_type} skin type you selected in your profile."
        )
    if budget_max is not None and product.price is not None:
        sentences.append(
            f"Priced at {product.currency} {Decimal(product.price):.2f}, within your "
            f"budget of {Decimal(budget_max):.2f}."
        )
    elif product.price is None:
        sentences.append("Price is not shown on the official site.")
    if not sentences:
        sentences.append(
            "It is in the product catalogue, avoids the ingredients you asked to exclude, "
            "and fits the profile filters you provided."
        )
    return " ".join(sentences)


def _serialize_item(product: Product, reason: str, rank: int) -> RecommendationItem:
    return RecommendationItem(
        product_id=product.id,
        brand=product.brand,
        name=product.name,
        category=product.category,
        price=float(product.price) if product.price is not None else None,
        currency=product.currency,
        ingredients=[ingredient.name for ingredient in product.ingredients],
        source_url=product.source_url,
        concern_tags=list(product.concern_tags or []),
        price_checked_at=product.price_checked_at,
        reason=reason,
        rank=rank,
    )


def generate_recommendations(
    db: Session,
    user: User,
    profile: SkinProfile | None,
    *,
    ticked_concerns: list[str] | None = None,
    excluded_ingredients: list[str] | None = None,
    brand_filter: str | None = None,
    category_filter: str | None = None,
) -> RecommendationResponse:
    products = list(
        db.scalars(
            select(Product)
            .options(selectinload(Product.ingredients))
            .order_by(Product.id.asc())
        )
        .unique()
        .all()
    )
    catalogue_empty = not products
    now = utcnow()

    db.execute(delete(Recommendation).where(Recommendation.user_id == user.id))
    db.commit()

    profile_concerns = (
        [_normalize_concern(item) for item in profile.concerns if item.strip()]
        if profile is not None
        else []
    )
    ticked = [
        _normalize_concern(item)
        for item in (ticked_concerns or [])
        if item and item.strip()
    ]
    detector_concerns = _latest_detector_concerns(db, user)
    query_exclusions = {
        normalize_ingredient(item)
        for item in (excluded_ingredients or [])
        if item and item.strip()
    }
    normalized_brand_filter = (
        " ".join(brand_filter.strip().split()).lower()
        if brand_filter and brand_filter.strip()
        else None
    )
    normalized_category_filter = (
        _normalize_category(category_filter)
        if category_filter and category_filter.strip()
        else None
    )

    if (
        not products
        or (
            profile is None
            and not ticked
            and not detector_concerns
            and not query_exclusions
            and normalized_brand_filter is None
            and normalized_category_filter is None
        )
    ):
        return RecommendationResponse(
            recommendations=[],
            items=[],
            total=0,
            catalogue_empty=catalogue_empty,
            missing_concern_notices=[],
            limitation_notice=RECOMMENDATION_LIMITATION_NOTICE,
            generated_at=now,
        )

    # Combine concern sources in deterministic order, preserving all origins per concern.
    concern_sources: dict[str, list[str]] = {}
    for concern in profile_concerns:
        concern_sources.setdefault(concern, [])
        if "You told us" not in concern_sources[concern]:
            concern_sources[concern].append("You told us")
    for concern in ticked:
        concern_sources.setdefault(concern, [])
        if "Ticked on this page" not in concern_sources[concern]:
            concern_sources[concern].append("Ticked on this page")
    for concern in detector_concerns:
        concern_sources.setdefault(concern, [])
        if "Possible spots found in your photo" not in concern_sources[concern]:
            concern_sources[concern].append("Possible spots found in your photo")

    exclusions = (
        {normalize_ingredient(item) for item in profile.ingredient_exclusions if item.strip()}
        if profile is not None
        else set()
    ) | query_exclusions
    preferred_categories = (
        {_normalize_category(item) for item in profile.preferred_categories if item.strip()}
        if profile is not None
        else set()
    )
    budget_max = (
        Decimal(profile.budget_max)
        if profile is not None and profile.budget_max is not None
        else None
    )
    skin_type = (
        (profile.skin_type.value if hasattr(profile.skin_type, "value") else profile.skin_type)
        if profile is not None
        else None
    )
    skin_type_categories = SKIN_TYPE_CATEGORIES.get(str(skin_type), ()) if skin_type else ()

    scored: list[tuple[int, Product, str, set[str]]] = []
    for product in products:
        ingredients = {
            normalize_ingredient(item.name) for item in product.ingredients
        } | {normalize_ingredient(item.normalized_name) for item in product.ingredients}
        ingredients.discard("")
        if exclusions and _ingredient_matches_exclusion(ingredients, exclusions):
            continue
        if normalized_brand_filter and " ".join(product.brand.strip().split()).lower() != normalized_brand_filter:
            continue
        if budget_max is not None and product.price is not None and Decimal(product.price) > budget_max:
            continue
        category = _normalize_category(product.category)
        if normalized_category_filter and category != normalized_category_filter:
            continue
        if preferred_categories and category not in preferred_categories:
            continue

        product_tags = list(product.concern_tags or [])
        score = 0
        concerns_matched: list[str] = []
        matched_concern_keys: set[str] = set()
        keyword_matches: list[str] = []
        tag_matches: list[str] = []
        source_phrases: list[str] = []

        for concern, origins in concern_sources.items():
            display = _concern_display(concern)
            if concern == "dark_circles":
                matched_dc_tags = _has_tag_match(product_tags, DARK_CIRCLE_TAG_TERMS)
                if matched_dc_tags:
                    matched_concern_keys.add(concern)
                    concerns_matched.append(display)
                    tag_matches.extend(matched_dc_tags)
                    score += 4
                    for origin in origins:
                        source_phrases.append(f"{origin} ({display})")
                continue

            matched_tags = _has_tag_match(
                product_tags, CONCERN_TAG_TERMS.get(concern, ())
            )
            rule = CONCERN_RULES.get(concern)
            matched_keywords = (
                [kw for kw in rule.keywords if ingredients and _has_keyword(ingredients, kw)]
                if rule is not None
                else []
            )
            matched_category = bool(
                not product_tags and rule is not None and category in rule.categories
            )
            if matched_tags or matched_keywords or matched_category:
                matched_concern_keys.add(concern)
                concerns_matched.append(display)
                tag_matches.extend(matched_tags)
                keyword_matches.extend(matched_keywords)
                score += (
                    3 * len(matched_tags)
                    + 2 * len(matched_keywords)
                    + (1 if matched_category else 0)
                )
                for origin in origins:
                    source_phrases.append(f"{origin} ({display})")

        # If user has active concerns (especially ticked/photo) and product matched none,
        # keep only when no concerns were specified at all.
        if concern_sources and not matched_concern_keys and profile is None:
            continue

        category_matched = bool(preferred_categories and category in preferred_categories)
        if category_matched:
            score += 3
        skin_type_matched = bool(skin_type_categories and category in skin_type_categories)
        if skin_type_matched:
            score += 1

        reason = _build_reason(
            product=product,
            source_phrases=list(dict.fromkeys(source_phrases)),
            tag_matches=list(dict.fromkeys(tag_matches)),
            concerns_matched=list(dict.fromkeys(concerns_matched)),
            keyword_matches=list(dict.fromkeys(keyword_matches)),
            category_matched=category_matched,
            skin_type_matched=skin_type_matched,
            skin_type=str(skin_type) if skin_type else None,
            budget_max=budget_max,
        )
        scored.append((score, product, reason, matched_concern_keys))

    scored.sort(
        key=lambda item: (
            -item[0],
            Decimal(item[1].price) if item[1].price is not None else Decimal("99999999.99"),
            item[1].brand.lower(),
            item[1].name.lower(),
            item[1].id,
        )
    )
    selected = scored[:MAX_RECOMMENDATIONS]
    for rank, (_score, product, reason, _keys) in enumerate(selected, start=1):
        db.add(
            Recommendation(
                user_id=user.id,
                product_id=product.id,
                reason=reason,
                rank=rank,
            )
        )
    if selected:
        db.commit()

    missing_concern_notices: list[str] = []
    if "dark_circles" in concern_sources and not any(
        "dark_circles" in keys for _s, _p, _r, keys in selected
    ):
        missing_concern_notices.append(
            "Dark circles: no verified product in our catalogue for this yet."
        )

    items = [
        _serialize_item(product, reason, rank)
        for rank, (_score, product, reason, _keys) in enumerate(selected, start=1)
    ]
    return RecommendationResponse(
        recommendations=items,
        items=items,
        total=len(items),
        catalogue_empty=False,
        missing_concern_notices=missing_concern_notices,
        limitation_notice=RECOMMENDATION_LIMITATION_NOTICE,
        generated_at=now,
    )
