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
from ..models import Product, Recommendation, SkinProfile, User
from ..schemas.recommendation import RecommendationItem, RecommendationResponse
from .product_service import normalize_ingredient

RECOMMENDATION_LIMITATION_NOTICE = (
    "Recommendations are general, non-medical cosmetic suggestions based only on "
    "the skin profile you entered and the product catalog. They do not diagnose "
    "or treat any skin condition and are not a substitute for advice from a "
    "dermatologist or other qualified professional."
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
    "uneven_texture": "texture",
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
}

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


def _ingredient_matches_exclusion(
    ingredients: set[str], exclusions: set[str]
) -> bool:
    for exclusion in exclusions:
        if not exclusion:
            continue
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


def _build_reason(
    *,
    product: Product,
    concerns_matched: list[str],
    keyword_matches: list[str],
    category_matched: bool,
    skin_type_matched: bool,
    skin_type: str | None,
    budget_max: Decimal | None,
) -> str:
    sentences: list[str] = []
    if concerns_matched:
        if keyword_matches:
            ingredient_text = ", ".join(keyword_matches[:2])
            concern_text = ", ".join(concerns_matched[:2])
            sentences.append(
                f"Contains {ingredient_text}, a cosmetic ingredient commonly used in "
                f"products for {concern_text}."
            )
        else:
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
    if budget_max is not None:
        sentences.append(
            f"Priced at {product.currency} {Decimal(product.price):.2f}, within your "
            f"budget of {Decimal(budget_max):.2f}."
        )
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
        price=float(product.price),
        currency=product.currency,
        ingredients=[ingredient.name for ingredient in product.ingredients],
        source_url=product.source_url,
        reason=reason,
        rank=rank,
    )


def generate_recommendations(
    db: Session, user: User, profile: SkinProfile | None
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

    if profile is None or not products:
        return RecommendationResponse(
            recommendations=[],
            items=[],
            total=0,
            catalogue_empty=catalogue_empty,
            limitation_notice=RECOMMENDATION_LIMITATION_NOTICE,
            generated_at=now,
        )

    exclusions = {
        normalize_ingredient(item) for item in profile.ingredient_exclusions if item.strip()
    }
    preferred_categories = {
        _normalize_category(item) for item in profile.preferred_categories if item.strip()
    }
    concerns = [_normalize_concern(item) for item in profile.concerns if item.strip()]
    budget_max = Decimal(profile.budget_max) if profile.budget_max is not None else None
    skin_type = (profile.skin_type.value if hasattr(profile.skin_type, "value") else profile.skin_type) or None
    skin_type_categories = SKIN_TYPE_CATEGORIES.get(str(skin_type), ()) if skin_type else ()

    scored: list[tuple[int, Product, str]] = []
    for product in products:
        ingredients = {
            normalize_ingredient(item.name) for item in product.ingredients
        } | {normalize_ingredient(item.normalized_name) for item in product.ingredients}
        ingredients.discard("")
        if exclusions and _ingredient_matches_exclusion(ingredients, exclusions):
            continue
        if budget_max is not None and Decimal(product.price) > budget_max:
            continue
        category = _normalize_category(product.category)
        if preferred_categories and category not in preferred_categories:
            continue

        score = 0
        concerns_matched: list[str] = []
        keyword_matches: list[str] = []
        for concern in concerns:
            rule = CONCERN_RULES.get(concern)
            if rule is None:
                continue
            matched_keywords = [
                keyword for keyword in rule.keywords if ingredients and _has_keyword(ingredients, keyword)
            ]
            matched_category = category in rule.categories
            if matched_keywords or matched_category:
                concerns_matched.append(rule.display)
                keyword_matches.extend(matched_keywords)
                score += 2 * len(matched_keywords) + (1 if matched_category else 0)
        # Show the concern name when only the category matched.
        if not concerns_matched and concerns:
            for concern in concerns:
                rule = CONCERN_RULES.get(concern)
                if rule and category in rule.categories:
                    concerns_matched.append(rule.display)
                    score += 1

        category_matched = bool(preferred_categories and category in preferred_categories)
        if category_matched:
            score += 3
        skin_type_matched = bool(skin_type_categories and category in skin_type_categories)
        if skin_type_matched:
            score += 1

        reason = _build_reason(
            product=product,
            concerns_matched=concerns_matched,
            keyword_matches=list(dict.fromkeys(keyword_matches)),
            category_matched=category_matched,
            skin_type_matched=skin_type_matched,
            skin_type=str(skin_type) if skin_type else None,
            budget_max=budget_max,
        )
        scored.append((score, product, reason))

    scored.sort(
        key=lambda item: (
            -item[0],
            Decimal(item[1].price),
            item[1].brand.lower(),
            item[1].name.lower(),
            item[1].id,
        )
    )
    selected = scored[:MAX_RECOMMENDATIONS]
    for rank, (_score, product, reason) in enumerate(selected, start=1):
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

    items = [
        _serialize_item(product, reason, rank)
        for rank, (_score, product, reason) in enumerate(selected, start=1)
    ]
    return RecommendationResponse(
        recommendations=items,
        items=items,
        total=len(items),
        catalogue_empty=False,
        limitation_notice=RECOMMENDATION_LIMITATION_NOTICE,
        generated_at=now,
    )
