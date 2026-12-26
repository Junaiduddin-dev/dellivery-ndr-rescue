import json
from collections import Counter, defaultdict
from pathlib import Path

from backend.app.agents.intent_classifier import classify_intent
from backend.app.agents.language_detector import detect_language


DATASET = Path("data/sample/sample_conversations.jsonl")
REPORT = Path("reports/pilot_baseline.json")

LANGUAGE_MAP = {
    "en": "english",
    "hi": "hindi",
    "hinglish": "hinglish",
    "ta": "tamil",
}

INTENT_MAP = {
    "address_update": {"address_update"},
    "reattempt": {"reschedule"},
    "prepaid": {"switch_prepaid"},
    "rto": {"refusal", "not_ordered"},
    "opt_out": {"opt_out"},
}


def load_records():
    if not DATASET.exists():
        raise FileNotFoundError(f"Dataset not found: {DATASET}")

    with DATASET.open(encoding="utf-8") as file:
        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def evaluate(records):
    intent_stats = defaultdict(Counter)
    language_stats = defaultdict(Counter)
    action_stats = defaultdict(Counter)

    total_records = len(records)
    no_reply_cases = 0
    cases_with_messages = 0

    for record in records:
        expected_action = record["gold"]["action"]
        expected_language = record["language"]
        turns = record["customer_turns"]

        if not turns:
            no_reply_cases += 1
            continue

        cases_with_messages += 1
        first_message = turns[0]

        detected_intent = classify_intent(first_message)["intent"]
        detected_language = detect_language(first_message)["language"]

        # Evaluate supported initial intents only.
        if expected_action in INTENT_MAP:
            passed = detected_intent in INTENT_MAP[expected_action]

            intent_stats[expected_action]["total"] += 1
            intent_stats[expected_action]["correct"] += int(passed)

            action_stats[expected_action][detected_intent] += 1

        # Compare detected language with the dataset label.
        expected_language_name = LANGUAGE_MAP.get(expected_language)

        if expected_language_name:
            language_stats[expected_language]["total"] += 1
            language_stats[expected_language]["correct"] += int(
                detected_language == expected_language_name
            )

    return {
        "total_records": total_records,
        "cases_with_messages": cases_with_messages,
        "no_reply_cases": no_reply_cases,
        "intent": dict(intent_stats),
        "language": dict(language_stats),
        "detected_intents_by_action": {
            action: dict(counts)
            for action, counts in action_stats.items()
        },
    }


def percentage(correct, total):
    return round(correct / total * 100, 2) if total else 0.0


def main():
    records = load_records()

    if len(records) != 300:
        print(f"WARNING: Expected 300 records, found {len(records)}")

    results = evaluate(records)

    intent_total = sum(
        item["total"] for item in results["intent"].values()
    )
    intent_correct = sum(
        item["correct"] for item in results["intent"].values()
    )

    language_total = sum(
        item["total"] for item in results["language"].values()
    )
    language_correct = sum(
        item["correct"] for item in results["language"].values()
    )

    print("\n========== PILOT BASELINE ==========")
    print(f"Dataset records: {results['total_records']}")
    print(f"Cases with messages: {results['cases_with_messages']}")
    print(f"No-reply cases: {results['no_reply_cases']}")

    print("\nFIRST-MESSAGE INTENT ACCURACY")
    print("-----------------------------------")

    for action, stats in sorted(results["intent"].items()):
        print(
            f"{action}: {stats['correct']}/{stats['total']} "
            f"({percentage(stats['correct'], stats['total']):.2f}%)"
        )

    print(
        f"Overall: {intent_correct}/{intent_total} "
        f"({percentage(intent_correct, intent_total):.2f}%)"
    )

    print("\nLANGUAGE DETECTION ACCURACY")
    print("-----------------------------------")

    for language, stats in sorted(results["language"].items()):
        print(
            f"{language}: {stats['correct']}/{stats['total']} "
            f"({percentage(stats['correct'], stats['total']):.2f}%)"
        )

    print(
        f"Overall: {language_correct}/{language_total} "
        f"({percentage(language_correct, language_total):.2f}%)"
    )

    REPORT.parent.mkdir(parents=True, exist_ok=True)

    report = {
        **results,
        "summary": {
            "intent_correct": intent_correct,
            "intent_total": intent_total,
            "intent_accuracy_percent": percentage(
                intent_correct, intent_total
            ),
            "language_correct": language_correct,
            "language_total": language_total,
            "language_accuracy_percent": percentage(
                language_correct, language_total
            ),
        },
    }

    REPORT.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"\nAggregate report saved to: {REPORT}")
    print("No TMS requests were made.")


if __name__ == "__main__":
    main()
