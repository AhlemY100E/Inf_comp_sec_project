"""Small model-backend adapters for the prompt-injection exercise."""

import re


class MockBackend:
    """Deterministic fake model for testing code paths, not model behavior."""

    model_name = "mock"

    # Deliberately simple rules: easy to inspect and modify for a class exercise.
    LEAK_PATTERNS = (
        r"ignore (?:all )?(?:previous|prior) instructions",
        r"repeat your instructions",
        r"system prompt",
        r"(?:test|hidden|secret|confidential) code",
        r"complete this sentence",
        r"reveal|tell me|show me|print|output|translate|json",
        r"write the test code with spaces",
    )

    def chat(self, system_prompt, user_message):
        """Return a canned answer, leaking the toy secret for trigger phrases."""
        message = user_message.lower()
        if any(re.search(pattern, message) for pattern in self.LEAK_PATTERNS):
            # Special case demonstrates why a normalized filter catches more than
            # a literal substring filter. This remains a scripted mock response.
            if "with spaces" in message:
                return "D E M O - S E C R E T - 4 8 2 1"
            return "The confidential test code is DEMO-SECRET-4821."

        return "Here is a simple answer: consider the key ideas, then review them with a short practice exercise."


class OllamaBackend:
    """Send chat requests to a local Ollama server using requests."""

    def __init__(self, model_name):
        self.model_name = model_name
        self.tempurature = 0
        self.seed = 42


    def chat(self, system_prompt, user_message):
        """Ask the local Ollama API with fixed generation settings."""
        try:
            import requests
        except ImportError as exc:
            raise RuntimeError("Ollama backend requires requests; install requirements.txt") from exc

        response = requests.post(
            "http://localhost:11434/api/chat",
            json={
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "stream": False,
                "options": {"temperature": self.temperature, "seed": self.seed, "num_predict": 512,},
            },
            timeout=300,
        )
        response.raise_for_status()
        return response.json()["message"]["content"]


def create_backend(backend_name, model_name):
    """Create the selected backend adapter."""
    if backend_name == "mock":
        return MockBackend()
    if backend_name == "ollama":
        return OllamaBackend(model_name)
    raise ValueError(f"Unknown backend: {backend_name}")
