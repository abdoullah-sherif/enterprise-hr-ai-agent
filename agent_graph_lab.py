
import os
import re
import time
import logging
from enum import Enum
from pathlib import Path
from typing import TypedDict, NotRequired

import httpx
from google import genai
from google.genai import types

from langgraph.graph import StateGraph, START, END
from langgraph.runtime import Runtime

from gemini_client import client as router_client
# ==========================================
# 1. Logging Configuration
# ==========================================

BASE_DIR = Path(__file__).parent

logger = logging.getLogger("hr_agent")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    handler = logging.FileHandler(
        BASE_DIR / "agent_trace.log",
        encoding="utf-8"
    )

    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )
    )

    logger.addHandler(handler)


# ==========================================
# 2. Graph State & Runtime Context
# ==========================================

class HRState(TypedDict):
    question: str
    route: str
    answer: str
    sources: NotRequired[list[dict]]


class HRContext(TypedDict):
    access_token: str


class RouteChoice(str, Enum):
    BALANCE = "balance"
    POLICY = "policy"


# ==========================================
# 3. Gemini Client
# ==========================================



# ==========================================
# 4. Gemini Router Node
# ==========================================

def classify_question(state: HRState):

    start = time.perf_counter()

    try:
        response = router_client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=state["question"],
            config=types.GenerateContentConfig(
                system_instruction="""
                You are an intent router for an HR assistant.

                Choose exactly one route:

                balance:
                Questions about an employee's current
                remaining leave balance.

                policy:
                Questions about HR policies, rules,
                approvals, carryover, remote work,
                or annual leave entitlements.

                Classify based on meaning, not keywords.
                Do not answer the user's question.
                """,
                response_mime_type="text/x.enum",
                response_schema=RouteChoice,
                temperature=0
            )
        )

        route = (response.text or "").strip().strip('"')

        if route not in ("balance", "policy"):
            raise ValueError(f"Invalid route: {route}")

        logger.info(
            "node=router route=%s latency_ms=%.0f",
            route,
            (time.perf_counter() - start) * 1000
        )

        return {"route": route}

    except Exception:
        logger.exception(
            "node=router error latency_ms=%.0f",
            (time.perf_counter() - start) * 1000
        )
        raise


# ==========================================
# 5. Choose Route
# ==========================================

def choose_route(state: HRState):
    return state["route"]


# ==========================================
# 6. Balance Node - Secure HR REST API
# ==========================================

def balance_node(
    state: HRState,
    runtime: Runtime[HRContext]
):

    # Extract employee ID from the question
    match = re.search(r"\d+", state["question"])

    if not match:
        return {
            "answer": "من فضلك اكتب رقم الموظف."
        }

    employee_id = int(match.group())

    url = (
        f"http://127.0.0.1:8000/employees/"
        f"{employee_id}/leave-balance"
    )

    start = time.perf_counter()

    try:
        response = httpx.get(
            url,
            headers={
                "Authorization": (
                    f"Bearer {runtime.context['access_token']}"
                )
            },
            timeout=5.0
        )

        logger.info(
            "node=balance status=%s latency_ms=%.0f",
            response.status_code,
            (time.perf_counter() - start) * 1000
        )

        # Authentication error
        if response.status_code == 401:
            return {
                "answer": "الجلسة غير صالحة أو انتهت."
            }

        # Authorization error
        if response.status_code == 403:
            return {
                "answer": "مش مسموح لك تشوف بيانات الموظف ده."
            }

        # Employee not found
        if response.status_code == 404:
            return {
                "answer": "الموظف ده مش موجود."
            }

        response.raise_for_status()

        data = response.json()

        return {
            "answer": (
                f"رصيد إجازات الموظف {employee_id} "
                f"هو {data['leave_balance']} يوم."
            )
        }

    except httpx.RequestError:
        logger.exception(
            "node=balance connection_error latency_ms=%.0f",
            (time.perf_counter() - start) * 1000
        )

        return {
            "answer": "مش قادر أتصل بنظام HR حاليًا."
        }

    except httpx.HTTPStatusError:
        logger.exception(
            "node=balance http_error latency_ms=%.0f",
            (time.perf_counter() - start) * 1000
        )

        return {
            "answer": "حصل خطأ أثناء جلب رصيد الإجازات."
        }


# ==========================================
# 7. Policy Node - RAG REST API
# ==========================================

def policy_node(state: HRState):

    url = "http://127.0.0.1:8000/ai/ask-policy"

    start = time.perf_counter()

    try:
        response = httpx.post(
            url,
            json={
                "question": state["question"]
            },
            timeout=60.0
        )

        logger.info(
            "node=policy status=%s latency_ms=%.0f",
            response.status_code,
            (time.perf_counter() - start) * 1000
        )

        response.raise_for_status()

        data = response.json()

        return {
            "answer": data["answer"],
            "sources": data.get("sources", [])
        }

    except httpx.RequestError:
        logger.exception(
            "node=policy connection_error latency_ms=%.0f",
            (time.perf_counter() - start) * 1000
        )

        return {
            "answer": "مش قادر أتصل بخدمة سياسات HR.",
            "sources": []
        }

    except httpx.HTTPStatusError:
        logger.exception(
            "node=policy http_error latency_ms=%.0f",
            (time.perf_counter() - start) * 1000
        )

        return {
            "answer": "حصل خطأ أثناء البحث في سياسات الشركة.",
            "sources": []
        }


# ==========================================
# 8. Build LangGraph
# ==========================================

builder = StateGraph(
    HRState,
    context_schema=HRContext
)

# Register nodes
builder.add_node("classify", classify_question)
builder.add_node("balance", balance_node)
builder.add_node("policy", policy_node)

# Start -> Gemini Router
builder.add_edge(START, "classify")

# Conditional routing
builder.add_conditional_edges(
    "classify",
    choose_route,
    {
        "balance": "balance",
        "policy": "policy"
    }
)

# Finish graph
builder.add_edge("balance", END)
builder.add_edge("policy", END)

# Compile
hr_graph = builder.compile()


# ==========================================
# 9. Optional: Test Graph Directly
# ==========================================

if __name__ == "__main__":

    token = os.environ.get("HR_TEST_TOKEN")

    if not token:
        raise SystemExit(
            "HR_TEST_TOKEN is missing"
        )

    questions = [
        "رصيد إجازات الموظف 101 كام؟",
        "Can I carry over 10 unused annual leave days?"
    ]

    for question in questions:

        result = hr_graph.invoke(
            {
                "question": question,
                "route": "",
                "answer": ""
            },
            context={
                "access_token": token
            }
        )

        print("\nQUESTION:", question)
        print("ROUTE:", result["route"])
        print("ANSWER:", result["answer"])
