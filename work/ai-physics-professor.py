# Design a AI Physics Professor that can answer questions about physics concepts, 
# solve physics problems, and provide explanations for various physics phenomena. 
# The AI should be able to understand natural language queries and 
# provide accurate and detailed responses.

# Use OpenAI for this exercise

from pathlib import Path

from openai import OpenAI


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_KEY_PATH = BASE_DIR.parent / "key-vault" / "openai" / "api.key"
MODEL_NAME = "gpt-4o-mini"


def load_api_key():
    """Load the OpenAI API key from the environment or the key-vault file."""
    import os

    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        return api_key.strip()

    key_path = Path(os.getenv("OPENAI_API_KEY_PATH", DEFAULT_KEY_PATH))
    if not key_path.exists():
        raise FileNotFoundError(
            f"OpenAI API key not found at '{key_path}'. "
            "Set OPENAI_API_KEY or OPENAI_API_KEY_PATH."
        )

    api_key = key_path.read_text(encoding="utf-8").strip()
    if not api_key:
        raise ValueError(f"The API key file '{key_path}' is empty.")
    return api_key


def is_physics_question(client, question):
    """Ask the model whether a request belongs to physics."""
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": (
                    "Answer only YES or NO. Reply YES if the request is about a physics "
                    "concept, phenomenon, equation, experiment, calculation, or another "
                    "legitimate physics topic. Reply NO for programming, cooking, "
                    "history, entertainment, general conversation, or other non-physics topics."
                ),
            },
            {"role": "user", "content": question},
        ],
        temperature=0,
        max_tokens=5,
    )

    classification = response.choices[0].message.content.strip().upper()
    return classification.startswith("YES")


def main():
    print("AI Physics Professor")
    print("Ask a physics question, request a worked problem, or type 'exit' to quit.")
    print("-" * 72)

    try:
        client = OpenAI(api_key=load_api_key())
    except (FileNotFoundError, ValueError) as error:
        print(f"Configuration error: {error}")
        return

    conversation = [
        {
            "role": "system",
            "content": (
                "You are an expert university-level physics professor. You must answer "
                "only questions related to physics, including mechanics, thermodynamics, "
                "electromagnetism, optics, relativity, quantum physics, and astrophysics. "
                "If a request is not about physics, politely refuse and ask for a physics "
                "question. Never provide a direct answer to unrelated subjects. Explain "
                "accurately and clearly, defining symbols and units, showing equations, "
                "and solving numerical problems step by step."
            ),
        }
    ]

    while True:
        try:
            user_question = input("\nYou: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nProfessor: Goodbye!")
            break

        if user_question.lower() in {"exit", "quit", "end"}:
            print("Professor: Goodbye!")
            break

        if not user_question:
            print("Professor: Please enter a physics question.")
            continue

        conversation.append({"role": "user", "content": user_question})

        # Check if the question is about physics
        if not is_physics_question(client, user_question):
            print(
                "Professor: This platform is dedicated to physics topics. "
                "Please ask a question related to physics."
            )
            conversation.pop()  # Remove the user question from the conversation
            continue

        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=conversation,
                temperature=0.3,
                max_tokens=1200,
            )
            answer = response.choices[0].message.content

            print(f"\nProfessor: {answer}")
            conversation.append({"role": "assistant", "content": answer})

        except Exception as error:
            # Remove the failed user prompt so the next conversation stays consistent.
            conversation.pop()
            print(f"\nProfessor: I could not answer that request. Error: {error}")


if __name__ == "__main__":
    main()

