"""
Runs evals/cases.json through the live endpoint and reports how many
category predictions matched. Run this against a real running server:

    uvicorn src.main:app --reload   # in one terminal
    python evals/run_eval.py         # in another

Uses real model calls unless LLM_STUB=1 is set in the server's environment.
"""
import json
import sys
from pathlib import Path

import httpx

CASES_PATH = Path(__file__).parent / "cases.json"
ENDPOINT = "http://127.0.0.1:8000/enrich"


def main():
    cases = json.loads(CASES_PATH.read_text())
    correct = 0
    results = []

    with httpx.Client(timeout=60.0) as client:
        for case in cases:
            resp = client.post(ENDPOINT, json=case["input"])
            if resp.status_code != 200:
                results.append((case["id"], "FAIL", f"HTTP {resp.status_code}: {resp.text}"))
                continue

            body = resp.json()
            got_category = body.get("category")
            expected = case["expected_category"]
            match = got_category == expected
            if match:
                correct += 1

            flag_note = ""
            if "expected_flag" in case:
                has_flag = case["expected_flag"] in body.get("quality_flags", [])
                flag_note = f" | expected_flag={case['expected_flag']} present={has_flag}"

            results.append((
                case["id"],
                "PASS" if match else "FAIL",
                f"expected={expected} got={got_category}{flag_note} | note: {case['note']}",
            ))

    print(f"\n{'='*60}\nEVAL RESULTS: {correct}/{len(cases)} category matches\n{'='*60}")
    for case_id, status, detail in results:
        print(f"[{status}] case {case_id}: {detail}")

    print(f"\nScore: {correct}/{len(cases)} ({round(100 * correct / len(cases))}%)")


if __name__ == "__main__":
    sys.exit(main())
