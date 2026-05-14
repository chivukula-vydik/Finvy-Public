import os
from langchain_google_genai import GoogleGenerativeAIEmbeddings

EMBED_DIM = 768

_instance = None


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    global _instance
    if _instance is None:
        _instance = GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001",
            google_api_key=os.environ["GEMINI_API_KEY"],
            output_dimensionality=EMBED_DIM,
        )
    return _instance
