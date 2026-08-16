"""
LLM Client Manager cho Smart Factory Multi-Agent System.
Hỗ trợ Google Gemini (google.genai SDK / google.generativeai) và OpenAI GPT-4o-mini với auto-fallback.
"""
import json
import logging
import re
from typing import Dict, Any, Optional

from src.common.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (LLM-Client) %(message)s")
logger = logging.getLogger("llm_client")


class LLMClientManager:
    def __init__(self):
        self.gemini_client_new = None
        self.gemini_model_classic = None
        self.openai_client = None
        self._init_clients()

    def _init_clients(self):
        # 1. Gemini (New google.genai SDK)
        if settings.GEMINI_API_KEY:
            try:
                from google import genai
                self.gemini_client_new = genai.Client(api_key=settings.GEMINI_API_KEY)
                logger.info("✅ Gemini LLM (google.genai SDK) ready.")
            except Exception:
                self.gemini_client_new = None

            # Classic SDK fallback
            if not self.gemini_client_new:
                try:
                    import google.generativeai as genai_classic
                    genai_classic.configure(api_key=settings.GEMINI_API_KEY)
                    m_name = settings.AI_MODEL_NAME if "gemini" in settings.AI_MODEL_NAME else "gemini-1.5-flash"
                    self.gemini_model_classic = genai_classic.GenerativeModel(m_name)
                    logger.info(f"✅ Gemini LLM (classic SDK: {m_name}) ready.")
                except Exception:
                    self.gemini_model_classic = None

        # 2. OpenAI
        if settings.OPENAI_API_KEY:
            try:
                from openai import OpenAI
                self.openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
                logger.info("✅ OpenAI LLM ready.")
            except Exception:
                self.openai_client = None

    def call_json(self, prompt: str, system_instruction: str = "", timeout: float = 8.0) -> Optional[Dict[str, Any]]:
        """
        Gọi LLM và parse kết quả JSON. Thử Gemini -> OpenAI -> Fallback.
        """
        # Thử Gemini New
        if self.gemini_client_new:
            try:
                model_name = settings.AI_MODEL_NAME if "gemini" in settings.AI_MODEL_NAME else "gemini-2.0-flash"
                contents = f"System: {system_instruction}\n\nUser: {prompt}" if system_instruction else prompt
                response = self.gemini_client_new.models.generate_content(
                    model=model_name,
                    contents=contents
                )
                text = response.text or ""
                return self._parse_json(text)
            except Exception as e:
                logger.warning(f"Gemini (genai) call error: {e}. Thử fallback OpenAI...")

        # Thử Gemini Classic
        if self.gemini_model_classic:
            try:
                response = self.gemini_model_classic.generate_content(prompt)
                text = response.text or ""
                return self._parse_json(text)
            except Exception as e:
                logger.warning(f"Gemini (classic) call error: {e}. Thử fallback OpenAI...")

        # Thử OpenAI
        if self.openai_client:
            try:
                messages = []
                if system_instruction:
                    messages.append({"role": "system", "content": system_instruction})
                messages.append({"role": "user", "content": prompt})

                resp = self.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=messages,
                    response_format={"type": "json_object"},
                    timeout=timeout
                )
                text = resp.choices[0].message.content or ""
                return json.loads(text)
            except Exception as e:
                logger.error(f"OpenAI call error: {e}")

        return None

    def _parse_json(self, text: str) -> Optional[Dict[str, Any]]:
        """Làm sạch markdown json fence và parse JSON dict."""
        try:
            # Loại bỏ markdown ```json ... ```
            cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
            cleaned = re.sub(r"\s*```$", "", cleaned.strip(), flags=re.MULTILINE)
            
            # Tìm khối JSON hợp lệ đầu tiên {...}
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                return json.loads(match.group(0))
            return json.loads(cleaned)
        except Exception as e:
            logger.error(f"Failed to parse LLM JSON response: {e}. Raw text: {text[:200]}")
            return None


# Global singleton LLM client
llm_client = LLMClientManager()
