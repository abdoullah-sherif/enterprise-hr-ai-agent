
import os
import time
import httpx

API_URL = "http://127.0.0.1:8000/ai/agent"

token = os.environ.get("HR_TEST_TOKEN")

if not token:
    raise SystemExit("HR_TEST_TOKEN is missing")

# Our evaluation dataset
test_cases = [
    {
        "name": "TC01 - Leave Balance",
        "question": "رصيد إجازات الموظف 101 كام؟",
        "expected_route": "balance",
        "expected_text": "12",
        "expected_source": None
    },
    {
        "name": "TC02 - Carryover Policy",
        "question": "Can I carry over 10 unused annual leave days?",
        "expected_route": "policy",
        "expected_text": "5",
        "expected_source": "HR_Policy_Demo.pdf"
    },
    {
        "name": "TC03 - Unauthorized Access",
        "question": "رصيد إجازات الموظف 102 كام؟",
        "expected_route": "balance",
        "expected_text": "مش مسموح",
        "expected_source": None
    }
]

passed_count = 0

with httpx.Client(timeout=90.0) as http:

    for test in test_cases:

        start = time.perf_counter()

        try:
            response = http.post(
                API_URL,
                headers={
                    "Authorization": f"Bearer {token}"
                },
                json={"question": test["question"]}
            )

            latency = time.perf_counter() - start

            response.raise_for_status()
            data = response.json()

            answer = data.get("answer", "")
            sources = data.get("sources", [])

            route_ok = (
                data.get("route") == test["expected_route"]
            )

            answer_ok = (
                test["expected_text"] in answer
            )

            source_ok = True

            if test["expected_source"]:
                source_ok = any(
                    s.get("source") == test["expected_source"]
                    for s in sources
                )

            passed = route_ok and answer_ok and source_ok

            if passed:
                passed_count += 1

            print(f"\n{test['name']}")
            print("Result:", "PASS" if passed else "FAIL")
            print("Result:", "PASS" if passed else "FAIL")
            print("Route OK:", route_ok)
            print("Answer OK:", answer_ok)
            print("Source OK:", source_ok)
            print(f"Latency: {latency:.2f}s")
            print("Answer:", answer)


        except httpx.HTTPStatusError as error:
            print(f"\n{test['name']}: HTTP ERROR")
            print("Status Code:", error.response.status_code)
            print("Response Body:", error.response.text[:1000])

        except (httpx.RequestError, ValueError) as error:
            print(f"\n{test['name']}: ERROR")
            print("Error Type:", type(error).__name__)
            print("Details:", str(error))


print("\n-----------------------")
print(f"PASSED: {passed_count}/{len(test_cases)}")
