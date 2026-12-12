
from fastapi import FastAPI
import httpx
from pydantic import BaseModel, Field

from google import genai
from google.genai import types
from fastapi import HTTPException

from agent_graph_lab import hr_graph, logger
from fastapi import Depends, HTTPException
from auth import get_current_employee

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from auth import get_current_employee, security
import chromadb
from gemini_client import client
import time

app = FastAPI()

class LeaveRequest(BaseModel):
    employee_id: int
    days: int = Field(gt=0)
    reason: str
    confirmed: bool = False

# Mock employee data
employees = {
    101: 12,
    102: 3
}






class AskRequest(BaseModel):
    question: str = Field(min_length=1)



@app.post("/ai/ask-policy")
def ask_policy(request: AskRequest):

    # Step 1: Measure Retrieval
    retrieval_start = time.perf_counter()

    results = policy_collection.query(
        query_texts=[request.question],
        n_results=3,
        include=["documents", "metadatas", "distances"]
    )

    retrieval_ms = (
        time.perf_counter() - retrieval_start
    ) * 1000

    # Step 2: Relevance Filtering
    THRESHOLD = 1.1  # Demo only

    matches = []

    for doc, metadata, distance in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0]
    ):
        if distance < THRESHOLD:
            matches.append({
                "document": doc,
                "source": metadata["source"],
                "page": metadata["page"],
                "chunk": metadata["chunk"],
                "distance": round(distance, 4)
            })

    if not matches:
        logger.info(
            "node=rag retrieval_ms=%.0f "
            "generation_ms=0 matches=0",
            retrieval_ms
        )

        return {
            "answer": "مش لاقي معلومات كافية في سياسات الشركة.",
            "sources": []
        }

    # Step 3: Build Context
    context = "\n\n".join(
        f"Source: {item['source']}, "
        f"Page: {item['page']}\n"
        f"{item['document']}"
        for item in matches
    )

    # Step 4: Measure Gemini Generation
    generation_start = time.perf_counter()

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction="""
            أنت مساعد HR في شركة مصرية.
            جاوب بالمصري باختصار وبوضوح.
            استخدم المعلومات الموجودة في CONTEXT فقط.
            متخترعش أي سياسة.
            لو المعلومات مش كافية، وضح ده.
            """
        ),
        contents=f"""
        CONTEXT:
        {context}

        QUESTION:
        {request.question}
        """
    )

    generation_ms = (
        time.perf_counter() - generation_start
    ) * 1000

    # Step 5: Log Performance
    logger.info(
        "node=rag retrieval_ms=%.0f "
        "generation_ms=%.0f matches=%d",
        retrieval_ms,
        generation_ms,
        len(matches)
    )

    return {
        "answer": response.text,
        "sources": matches
    }



@app.post("/leave-requests")
def create_leave_request(
    request: LeaveRequest,
    current_employee: int = Depends(get_current_employee)
):

    # Guardrail 1: Authorization
    if request.employee_id != current_employee:
        raise HTTPException(
            status_code=403,
            detail="Cannot request leave for another employee"
        )

    # Guardrail 2: User confirmation
    if not request.confirmed:
        raise HTTPException(
            status_code=409,
            detail="User confirmation is required"
        )

    # Guardrail 3: Business validation
    balance = employees.get(current_employee)

    if balance is None:
        raise HTTPException(
            status_code=404,
            detail="Employee not found"
        )

    if request.days > balance:
        raise HTTPException(
            status_code=400,
            detail="Insufficient leave balance"
        )

    # Demo only: no database write
    return {
        "status": "validated_only",
        "employee_id": current_employee,
        "requested_days": request.days,
        "message": "Request passed validation"
    }


@app.get("/hello/{name}")
def hello(name:str):
    return {"message": f"Hello AI Engineer {name}!"}


@app.get("/employees/{employee_id}")
def get_employee(employee_id: int):
    return {"employee_id": employee_id ,
            "message": "Employee not found"
            }



@app.get("/employees/{employee_id}/leave-balance")
def get_employee_balance(
    employee_id: int,
    current_employee: int = Depends(get_current_employee)
):

    if current_employee != employee_id:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another employee's balance"
        )

    balance = employees.get(employee_id)

    if balance is None:
        raise HTTPException(
            status_code=404,
            detail="Employee not found"
        )

    return {
        "employee_id": employee_id,
        "leave_balance": balance
    }





def get_leave_balance(employee_id: int) -> dict:
    """Get remaining leave days for an employee by ID."""

    print(f"TOOL EXECUTED for employee {employee_id}")

    url = f"http://127.0.0.1:8000/employees/{employee_id}/leave-balance"

    try:
        response = httpx.get(url, timeout=5.0)

        if response.status_code == 404:
            return {"error": "Employee not found"}

        response.raise_for_status()

        return response.json()

    except httpx.RequestError:
        return {"error": "HR Backend unavailable"}

    except httpx.HTTPStatusError:
        return {"error": "HR Backend returned an error"}


@app.post("/ai/check-balance")
def check_balance(request: AskRequest):

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=request.question,
        config=types.GenerateContentConfig(
            system_instruction="""
            أنت مساعد HR.
            متخمنش رصيد إجازات أي موظف.
            استخدم get_leave_balance لمعرفة الرصيد.
            """,
            tools=[get_leave_balance],
automatic_function_calling=types.AutomaticFunctionCallingConfig(
    disable=True
)
        )
    )


    calls = response.function_calls or []

    if not calls:
        return {"answer": response.text}

    # Step 1: Read Gemini's tool request
    call = calls[0]

    if call.name != "get_leave_balance":
        return {"error": "Unknown tool requested"}

    employee_id = int(call.args["employee_id"])

    # Step 2: Execute the Python function
    tool_result = get_leave_balance(employee_id)

    print("TOOL RESULT:", tool_result)


    # Step 3: Send the tool result back to Gemini
    final_response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=request.question
                    )
                ]
            ),
            response.candidates[0].content,
            types.Content(
                role="user",
                parts=[
                    types.Part.from_function_response(
                        name=call.name,
                        response=tool_result
                    )
                ]
            )
        ]
    )

    return {
        "tool_result": tool_result,
        "answer": final_response.text
    }




# Connect to the existing ChromaDB
chroma_client = chromadb.PersistentClient(
    path="./chroma_data"
)

policy_collection = chroma_client.get_collection(
    name="hr_pdf_policies"
)




@app.post("/ai/ask-policy")
def ask_policy(request: AskRequest):

    # 1. Search the PDF chunks
    results = policy_collection.query(
        query_texts=[request.question],
        n_results=3,
        include=["documents", "metadatas", "distances"]
    )

    matches = []
    THRESHOLD = 1.1  # Demo only

    for doc, metadata, distance in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0]
    ):
        if distance < THRESHOLD:
            matches.append({
                "document": doc,
                "source": metadata["source"],
                "page": metadata["page"],
                "chunk": metadata["chunk"],
                "distance": round(distance, 4)
            })

    if not matches:
        return {
            "answer": "مش لاقي معلومات كافية في سياسات الشركة.",
            "sources": []
        }

    # 2. Prepare context for Gemini
    context = "\n\n".join(
        f"Source: {item['source']}, "
        f"Page: {item['page']}\n"
        f"{item['document']}"
        for item in matches
    )

    # 3. Generate an answer based on retrieved context
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction="""
            أنت مساعد HR في شركة مصرية.
            جاوب بالمصري باختصار.
            اعتمد فقط على المستندات الموجودة في CONTEXT.
            متخترعش أي معلومة.
            لو المستندات مش بتجاوب على السؤال،
            قول إن المعلومات غير كافية.
            """
        ),
        contents=f"""
        CONTEXT:
        {context}

        QUESTION:
        {request.question}
        """
    )

    return {
        "answer": response.text,
        "sources": matches
    }






@app.post("/ai/agent")
def run_agent(
    request: AskRequest,
    current_employee: int = Depends(get_current_employee),
    credentials: HTTPAuthorizationCredentials | None = Depends(security)
):

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Missing access token"
        )

    result = hr_graph.invoke(
        {
            "question": request.question,
            "route": "",
            "answer": ""
        },
        context={
            "access_token": credentials.credentials
        }
    )

    return result