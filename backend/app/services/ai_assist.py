"""AI assistance features, each with a deterministic fallback.

Principles (see docs/ai-models.md):
- Suggestions only; people decide. Nothing here blocks a workflow.
- Never invent preparation times, storage conditions, expiry or food-safety
  claims. Extracted facts are checked against the user's own text.
- Only the text the user is submitting (or public platform facts) is sent to
  the provider. No other users' records, no secrets.
- Every call is logged in ai_prediction_logs (status/latency only, no text).
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ewaste import AiPredictionLog
from app.services import nvidia

logger = logging.getLogger(__name__)


def _log(db: Session, user_id: uuid.UUID | None, task: str, provider: str, model: str | None, status: str,
         latency_ms: int | None = None, error: str | None = None) -> None:
    db.add(AiPredictionLog(user_id=user_id, task=task, provider=provider, model_version=model, status=status,
                           latency_ms=latency_ms, error=error))
    db.commit()


# --- Food listing assistant ---------------------------------------------------------------
UNITS = {
    "plate": "plates", "plates": "plates", "portion": "portions", "portions": "portions", "serving": "portions",
    "servings": "portions", "meal": "portions", "meals": "portions", "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg",
    "kilogram": "kg", "kilograms": "kg", "litre": "litres", "litres": "litres", "liter": "litres", "liters": "litres",
    "l": "litres", "packet": "packets", "packets": "packets", "pack": "packets", "packs": "packets", "box": "boxes",
    "boxes": "boxes", "item": "items", "items": "items", "pieces": "items", "pcs": "items", "loaves": "items",
}
CATEGORY_WORDS = {
    "cooked_meals": ["biryani", "rice", "curry", "dal", "roti", "chapati", "meal", "meals", "pulao", "sabzi", "thali", "pasta", "noodles", "buffet", "cooked", "khichdi", "paneer"],
    "bakery": ["bread", "bun", "buns", "cake", "cakes", "pastry", "pastries", "croissant", "loaf", "loaves", "cookies", "biscuits", "muffin", "bakery"],
    "fruits_vegetables": ["fruit", "fruits", "vegetable", "vegetables", "banana", "bananas", "apple", "apples", "tomato", "tomatoes", "onion", "potato", "potatoes", "greens", "produce"],
    "dairy": ["milk", "curd", "yogurt", "yoghurt", "cheese", "butter", "paneer block", "dairy", "buttermilk"],
    "packaged_food": ["packaged", "packet", "packets", "chips", "snacks", "canned", "tins", "sealed"],
    "grains_staples": ["rice bag", "flour", "atta", "wheat", "lentils", "pulses", "grain", "grains", "sugar", "oil"],
    "beverages": ["juice", "juices", "water bottles", "soft drinks", "tea", "coffee", "beverage", "beverages"],
}
NON_VEG = ["chicken", "mutton", "fish", "egg", "eggs", "meat", "prawn", "prawns", "beef", "pork", "non-veg", "non veg", "nonveg"]
VEGAN = ["vegan"]
VEG = ["veg", "vegetarian", "paneer", "dal", "sabzi"]

QUESTIONS = {
    "prepared_at": "When was the food prepared?",
    "storage_method": "How is it being stored right now (room temperature, refrigerated, frozen or kept hot)?",
    "pickup_deadline": "By when does it need to be picked up?",
    "quantity": "How much is there (for example 40 plates or 12 kg)?",
    "diet": "Is it vegetarian, non-vegetarian or vegan?",
    "category": "What kind of food is it (cooked meals, bakery, produce...)?",
}


@dataclass
class ListingSuggestion:
    source: str  # ai | rules
    title: str | None = None
    description: str | None = None
    category: str | None = None
    diet: str | None = None
    quantity: float | None = None
    quantity_unit: str | None = None
    missing: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    notice: str | None = None


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9\s-]", " ", text.lower()) + " "


def _has_any(text: str, words: list[str]) -> bool:
    t = _words(text)
    return any(f" {w} " in t for w in words)


def _rules(text: str) -> ListingSuggestion:
    s = ListingSuggestion(source="rules")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(plates?|portions?|servings?|meals?|kgs?|kilos?|kilograms?|litres?|liters?|l|packets?|packs?|box(?:es)?|items?|pieces|pcs|loaves)\b", text.lower())
    if m:
        s.quantity, s.quantity_unit = float(m.group(1)), UNITS[m.group(2)]
    for slug, words in CATEGORY_WORDS.items():
        if _has_any(text, words):
            s.category = slug
            break
    if _has_any(text, VEGAN):
        s.diet = "vegan"
    elif _has_any(text, NON_VEG):
        s.diet = "non_veg"
    elif _has_any(text, VEG):
        s.diet = "veg"
    first = re.split(r"[.!\n]", text.strip())[0].strip()
    if first:
        s.title = first[:80][0].upper() + first[1:80]
    return s


def _number_in_text(n: float, text: str) -> bool:
    nums = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)}
    return n in nums


def _finish(s: ListingSuggestion, text: str) -> ListingSuggestion:
    """Deterministic checks applied to every suggestion, AI or not."""
    if s.quantity is not None and not _number_in_text(s.quantity, text):
        s.quantity, s.quantity_unit = None, None  # never keep a quantity the donor didn't write
    if s.diet == "non_veg" and not _has_any(text, NON_VEG):
        s.diet = None
    if s.diet == "vegan" and not _has_any(text, VEGAN):
        s.diet = None
    if s.diet == "veg" and _has_any(text, NON_VEG):
        s.diet = None
    if s.title:
        s.title = " ".join(s.title.split())[:120]
    if s.description:
        s.description = " ".join(s.description.split())[:2000]
    # Times and storage are never suggested: always ask.
    s.missing = [f for f, v in (("category", s.category), ("diet", s.diet), ("quantity", s.quantity)) if v is None]
    s.missing += ["prepared_at", "storage_method", "pickup_deadline"]
    s.questions = [QUESTIONS[f] for f in s.missing]
    return s


def food_listing(db: Session, user_id: uuid.UUID, text: str, categories: dict[str, str]) -> ListingSuggestion:
    settings = get_settings()
    if not settings.nvidia_configured:
        _log(db, user_id, "food_listing_assist", "none", None, "unavailable")
        return _finish(_rules(text), text)

    prompt = (
        "A food donor described surplus food. Extract ONLY facts they stated. Reply with one JSON object:\n"
        '{"title": "<short listing title>", "description": "<clear 1-2 sentence description using only their facts>", '
        '"category": "<slug or null>", "diet": "veg|non_veg|vegan|null", "quantity": <number or null>, "quantity_unit": "<unit or null>"}\n'
        f"Category slugs: {', '.join(categories)}. Units: plates, portions, kg, litres, packets, boxes, items.\n"
        "Never add preparation times, storage details, expiry dates, temperatures or food-safety claims. "
        "Use null for anything not stated.\n\nDonor's text:\n" + text
    )
    try:
        res = nvidia.chat([{"role": "user", "content": prompt}], model=settings.NVIDIA_MODEL, max_tokens=500, temperature=0.1)
    except nvidia.NvidiaUnavailable as exc:
        _log(db, user_id, "food_listing_assist", "nvidia", settings.NVIDIA_MODEL, "error", error=str(exc))
        s = _rules(text)
        s.notice = "AI help isn't available right now, so we filled what we could from your text."
        return _finish(s, text)

    data = nvidia.extract_json_object(res.text, required_key="title") or {}
    if not data:
        _log(db, user_id, "food_listing_assist", "nvidia", res.model, "error", res.latency_ms, "unparseable_response")
        return _finish(_rules(text), text)
    _log(db, user_id, "food_listing_assist", "nvidia", res.model, "ok", res.latency_ms)

    s = ListingSuggestion(source="ai")
    s.title = str(data.get("title") or "").strip() or None
    s.description = str(data.get("description") or "").strip() or None
    cat = data.get("category")
    s.category = cat if cat in categories else None
    diet = data.get("diet")
    s.diet = diet if diet in ("veg", "non_veg", "vegan") else None
    unit = str(data.get("quantity_unit") or "").lower()
    try:
        q = float(data["quantity"]) if data.get("quantity") is not None else None
    except (TypeError, ValueError):
        q = None
    if q and q > 0 and unit in ("plates", "portions", "kg", "litres", "packets", "boxes", "items"):
        s.quantity, s.quantity_unit = q, unit
    return _finish(s, text)


# --- E-waste preparation guide (curated, not generated) -----------------------------------------
GENERAL_STEPS = [
    "Keep the item dry and in one piece; don't try to dismantle it yourself.",
    "Put small items (cables, chargers, mice) together in one bag or box so nothing gets lost.",
    "Hand items only to the recycler's collector named on your request.",
]
DATA_STEPS = [
    "Back up anything you want to keep.",
    "Sign out of your accounts, then reset the device to factory settings to erase personal data.",
    "Remove SIM and memory cards.",
]
GUIDE: dict[str, dict[str, Any]] = {
    "mobile_phones": {"why": "Phones contain valuable metals and a lithium battery that must be handled by trained recyclers.", "steps": DATA_STEPS + ["If the battery is swollen, don't charge it; mention it in the item description."]},
    "tablets": {"why": "Tablets contain recoverable metals and a lithium battery.", "steps": DATA_STEPS + ["If the battery is swollen, don't charge it; mention it in the item description."]},
    "laptops": {"why": "Laptops contain circuit boards, metals and a lithium battery.", "steps": DATA_STEPS[:2] + ["Remove any external drives, USB sticks or discs.", "Include the charger if you're recycling it too (add it as a separate item)."]},
    "desktop_computers": {"why": "Computers contain circuit boards, metals and storage drives holding your data.", "steps": ["Back up your files.", "Erase the storage drive, or tell the recycler you want the drive destroyed.", "Unplug all cables."]},
    "monitors": {"why": "Older CRT monitors contain leaded glass; flat screens contain electronics and sometimes mercury backlights.", "steps": ["Keep the screen intact; cracked screens should be wrapped in cloth or cardboard.", "Unplug and include the power cable if you're recycling it."]},
    "keyboards": {"why": "Keyboards contain plastics and circuit boards that can be recovered.", "steps": ["Remove any batteries from wireless keyboards and list them as batteries."]},
    "mice": {"why": "Mice contain small circuit boards and, if wireless, batteries.", "steps": ["Remove batteries from wireless mice and list them as batteries."]},
    "chargers_adapters": {"why": "Chargers and cables contain copper and other recoverable materials.", "steps": ["Bundle cables loosely with a tie or rubber band."]},
    "batteries": {"why": "Batteries can leak or cause fires if damaged or short-circuited, so they need specialist recycling.", "steps": ["Tape over the terminals (the metal ends) of each battery.", "Keep them in a dry container away from heat.", "If a battery is swollen, leaking or hot, keep it separate and mention it in the description."]},
    "circuit_boards": {"why": "Circuit boards contain precious and hazardous metals.", "steps": ["Keep boards in a box so components don't break off."]},
    "printers": {"why": "Printers contain electronics, motors and leftover ink or toner.", "steps": ["Remove paper.", "Leave cartridges in place or bag them separately so they don't leak."]},
    "televisions": {"why": "TVs contain circuit boards and screens that need specialist handling.", "steps": ["Keep the screen intact and upright if possible.", "Include the remote's batteries as a separate battery item."]},
    "other_components": {"why": "Most electronics contain materials that can be recovered.", "steps": ["Describe the item so the recycler can confirm they accept it."]},
}


def ewaste_guide(slug: str) -> dict[str, Any] | None:
    g = GUIDE.get(slug)
    if g is None:
        return None
    return {"category": slug, "why_recycle": g["why"], "before_pickup": g["steps"], "general": GENERAL_STEPS,
            "note": "General guidance only. Follow any instructions from your recycler and local rules."}


# --- EcoLoop assistant --------------------------------------------------------------------------
FAQ: list[tuple[list[str], str]] = [
    (["donate", "donation", "surplus", "list food", "food donor"],
     "To donate food, choose the Food donor role, then go to Dashboard → Donate surplus food → New donation. Describe the food, set when it was prepared, how it's stored and the latest pickup time, place the pickup pin and publish. Verified NGOs nearby can then request it, and you choose which one gets it."),
    (["ngo", "request food", "find food", "discover"],
     "NGOs register during onboarding with their registration number, service radius, capacity and the food they accept. After the EcoLoop team verifies the NGO, it can browse donations nearby (Find food donations), request them and assign pickups to its team or a volunteer."),
    (["verify", "verification", "verified", "pending"],
     "NGOs and recyclers are checked by the EcoLoop team before partner features unlock. You can see the status on your Dashboard; if something needs fixing, the reason is shown there and you can update details in Account."),
    (["e-waste", "ewaste", "electronic", "recycle", "phone", "laptop", "battery", "charger"],
     "To recycle electronics, choose the Citizen role, then Dashboard → Recycle e-waste → New collection request. Add each item (a photo gives you a category suggestion, but you choose the category), set your address and when you're available, then choose a verified recycler. You can follow the request until it's recycled."),
    (["volunteer", "pickup", "deliver"],
     "Volunteers set how they travel, which days they're available and how far they'll go. NGOs can assign nearby volunteers to collect accepted donations; assigned pickups appear under My pickups, where you mark them picked up and delivered."),
    (["safe", "safety", "expiry", "expired", "spoil"],
     "EcoLoop doesn't judge food safety. Donors state the details they know, and the receiving NGO checks the food on collection under applicable food-safety rules. Listings close automatically after their pickup deadline."),
    (["password", "login", "sign in", "google", "account"],
     "You can sign in with email and password or with Google. Use 'Forgot password?' on the sign-in page to get a reset link, and manage your details, password and sessions under Account."),
    (["privacy", "address", "phone", "data"],
     "Your exact address and phone number are only shared with the people handling your pickup: the accepted NGO and collector for donations, or the recycler after it accepts your request. Others see only the approximate area."),
]
FALLBACK_ANSWER = ("I can help with donating food, finding donations as an NGO, volunteering, recycling e-waste, "
                   "verification and your account. Could you rephrase your question?")


def _faq_answer(question: str) -> str:
    q = question.lower()
    best = max(FAQ, key=lambda item: sum(1 for k in item[0] if k in q))
    return best[1] if any(k in q for k in best[0]) else FALLBACK_ANSWER


@dataclass
class AssistantReply:
    answer: str
    source: str  # ai | faq


def assistant(db: Session, user_id: uuid.UUID, messages: list[dict[str, str]], public_facts: str) -> AssistantReply:
    settings = get_settings()
    question = messages[-1]["content"]
    if not settings.nvidia_configured:
        _log(db, user_id, "assistant", "none", None, "unavailable")
        return AssistantReply(_faq_answer(question), "faq")

    knowledge = "\n".join(f"- {answer}" for _, answer in FAQ)
    system = (
        "You are the EcoLoop assistant. EcoLoop connects surplus food donors with verified NGOs and volunteers, "
        "and helps people send electronics to verified recyclers. Answer briefly (under 120 words) and only about "
        "using EcoLoop, food rescue or general e-waste recycling. Use these facts:\n" + knowledge +
        "\nPublic platform figures (from completed records): " + public_facts +
        "\nYou have no access to any user's account, donations, requests or personal data, and must not claim otherwise; "
        "point people to the relevant page instead. Never give food-safety verdicts or medical, legal or "
        "hazardous-material handling advice beyond the general guidance above. If unsure, say so."
    )
    started = time.perf_counter()
    try:
        res = nvidia.chat([{"role": "system", "content": system}, *messages[-6:]], model=settings.NVIDIA_MODEL,
                          max_tokens=400, temperature=0.3)
    except nvidia.NvidiaUnavailable as exc:
        _log(db, user_id, "assistant", "nvidia", settings.NVIDIA_MODEL, "error",
             int((time.perf_counter() - started) * 1000), str(exc))
        return AssistantReply(_faq_answer(question), "faq")
    _log(db, user_id, "assistant", "nvidia", res.model, "ok", res.latency_ms)
    # Some models emit LaTeX arrows or markdown emphasis; keep plain text.
    answer = re.sub(r"\$\\(?:rightarrow|to|Rightarrow)\$", "→", res.text)
    answer = re.sub(r"\*\*(.+?)\*\*", r"\1", answer).strip()[:1500]
    return AssistantReply(answer or _faq_answer(question), "ai" if answer else "faq")
