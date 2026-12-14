
import os
from dotenv import load_dotenv

load_dotenv(".env", override=True)

APP_NAME = "Talent Market Scout"
APP_VERSION = "1.0.0"

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
