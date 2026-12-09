import os
import unittest
from unittest.mock import patch

from langchain_core.runnables import RunnableLambda

from backend.pipeline.rag.generator import generate


def make_hit(content="Attention uses queries, keys, and values."):
    return {
        "chunk": {
            "chunk_id": "chunk-1",
            "type": "text",
            "content": content,
            "metadata": {"page": 1, "section": "Attention"},
        }
    }


class GeneratorTests(unittest.TestCase):
    def test_langchain_groq_chain_receives_question_and_retrieved_context(self):
        def echo_human_prompt(prompt_value):
            return prompt_value.to_messages()[-1].content

        with (
            patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}),
            patch(
                "langchain_groq.ChatGroq",
                return_value=RunnableLambda(echo_human_prompt),
            ) as chat_groq,
        ):
            answer, mode = generate("What are the inputs?", [make_hit()])

        self.assertIn("What are the inputs?", answer)
        self.assertIn("Attention uses queries, keys, and values.", answer)
        self.assertEqual(mode, "llm: openai/gpt-oss-120b")
        chat_groq.assert_called_once_with(
            model="openai/gpt-oss-120b", temperature=0.2, max_tokens=1500
        )

    def test_without_groq_key_returns_extractive_passage(self):
        with patch.dict(os.environ, {}, clear=True):
            answer, mode = generate("What are the inputs?", [make_hit()])

        self.assertIn("Best matching passage", answer)
        self.assertIn("Attention uses queries, keys, and values.", answer)
        self.assertEqual(mode, "extractive")


if __name__ == "__main__":
    unittest.main()
