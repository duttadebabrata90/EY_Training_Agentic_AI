import os

from flask import Flask, jsonify, render_template, request, session
from groq import Groq


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KEY_PATH = os.path.join(
    BASE_DIR,
    "..",
    "..",
    "key-vault",
    "groq",
    "api.key",
)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "local-development-only-change-me")

MODEL_NAME = "openai/gpt-oss-20b"
SYSTEM_MESSAGE = {"role": "system", "content": "You are a helpful and friendly assistant."}


def get_api_key():
    api_key = os.getenv("GROQ_API_KEY")
    if api_key:
        return api_key.strip()

    key_path = os.getenv("GROQ_API_KEY_PATH", DEFAULT_KEY_PATH)
    with open(key_path, "r", encoding="utf-8") as key_file:
        return key_file.read().strip()


def get_history():
    return session.setdefault("chat_history", [SYSTEM_MESSAGE.copy()])


def reset_history():
    session["chat_history"] = [SYSTEM_MESSAGE.copy()]


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/chat")
def chat():
    data = request.get_json(silent=True) or {}
    user_message = data.get("message", "").strip()

    if not user_message:
        return jsonify({"error": "Please enter a message."}), 400

    history = get_history()
    history.append({"role": "user", "content": user_message})

    try:
        client = Groq(api_key=get_api_key())
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=history,
            max_tokens=500,
            temperature=0.7,
        )
        output_text = response.choices[0].message.content
        history.append({"role": "assistant", "content": output_text})
        session["chat_history"] = history

        return jsonify({"reply": output_text})

    except Exception as error:
        history.pop()
        session["chat_history"] = history
        return jsonify({"error": f"The chatbot could not respond: {error}"}), 500


@app.post("/reset")
def reset():
    reset_history()
    return jsonify({"status": "Conversation reset."})


if __name__ == "__main__":
    app.run(debug=True)