
import os

from google import genai
from google.genai import types


def create_gemini_client():

    gateway_url = os.getenv("AI_GATEWAY_URL")

    # Direct Mode
    if not gateway_url:
        return genai.Client()

    # WSO2 AI Gateway Mode
    gateway_key = os.environ["WSO2_API_KEY"]

    return genai.Client(
        api_key="dummy-api-key",
        http_options=types.HttpOptions(
            base_url=gateway_url.rstrip("/"),
            api_version="v1beta",
            headers={
                "apikey": gateway_key
            },
            client_args={
    "verify": os.getenv("WSO2_TLS_VERIFY", "true").lower() == "true"
}
        )
    )


client = create_gemini_client()
