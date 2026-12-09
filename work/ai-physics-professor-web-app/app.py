import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, session
from openai import OpenAI


APP_DIR = Path(__file__).resolve().parent
DEFAULT_KEY_PATH = APP_DIR.parent.parent / "key-vault" / "openai" / "api.key"
MODEL_NAME = "gpt-4o-mini"

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "local-development-only-change-me")

SYSTEM_MESSAGE = {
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


def load_api_key():
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        return api_key.strip()

    key_path = Path(os.getenv("OPENAI_API_KEY_PATH", DEFAULT_KEY_PATH))
    if not key_path.exists():
        raise FileNotFoundError(f"OpenAI API key not found at '{key_path}'.")

    api_key = key_path.read_text(encoding="utf-8").strip()
    if not api_key:
        raise ValueError(f"The API key file '{key_path}' is empty.")
    return api_key


def get_history():
    return session.setdefault("physics_chat_history", [SYSTEM_MESSAGE.copy()])


def is_physics_question(client, question):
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


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/chat")
def chat():
    data = request.get_json(silent=True) or {}
    question = data.get("message", "").strip()

    if not question:
        return jsonify({"error": "Please enter a physics question."}), 400

    history = get_history()

    try:
        client = OpenAI(api_key=load_api_key())

        if not is_physics_question(client, question):
            return jsonify({
                "reply": (
                    "This assistant is dedicated to physics topics. "
                    "Please ask a question related to mechanics, thermodynamics, "
                    "electromagnetism, optics, relativity, quantum physics, or astrophysics."
                ),
                "physics": False,
            })

        history.append({"role": "user", "content": question})
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=history,
            temperature=0.3,
            max_tokens=1200,
        )
        answer = response.choices[0].message.content
        history.append({"role": "assistant", "content": answer})
        session["physics_chat_history"] = history

        return jsonify({"reply": answer, "physics": True})

    except (FileNotFoundError, ValueError) as error:
        return jsonify({"error": str(error)}), 500
    except Exception as error:
        if history and history[-1].get("role") == "user":
            history.pop()
            session["physics_chat_history"] = history
        return jsonify({"error": f"Unable to answer the question: {error}"}), 500


@app.post("/reset")
def reset():
    session["physics_chat_history"] = [SYSTEM_MESSAGE.copy()]
    return jsonify({"status": "Conversation reset."})


if __name__ == "__main__":
    app.run(debug=True)
