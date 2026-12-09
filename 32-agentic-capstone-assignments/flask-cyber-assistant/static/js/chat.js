const form = document.querySelector("#chat-form");
const questionInput = document.querySelector("#question");
const messagesElement = document.querySelector("#messages");
const sendButton = document.querySelector("#send-button");
const healthLabel = document.querySelector("#health-label");
const healthDot = document.querySelector("#health-dot");
const history = [];

function addMessage(role, text, toolEvents = [], error = false, workflow = null) {
  const article = document.createElement("article");
  article.className = `message ${role === "user" ? "user-message" : "assistant-message"}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = role === "user" ? "Y" : "S";

  const body = document.createElement("div");
  body.className = "message-body";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  const name = document.createElement("strong");
  name.textContent = role === "user" ? "You" : "Sentinel";
  const label = document.createElement("span");
  label.textContent = role === "user" ? "You" : "Assistant";
  meta.append(name, label);

  const textElement = document.createElement("div");
  textElement.className = `message-text${error ? " error-text" : ""}`;
  textElement.textContent = text;
  body.append(meta, textElement);

  if (role === "assistant" && !error) {
    if (workflow) body.append(createWorkflowResults(workflow));
    body.append(createToolResults(toolEvents));
  }
  article.append(avatar, body);
  messagesElement.append(article);
  messagesElement.scrollTop = messagesElement.scrollHeight;
  return article;
}

function createWorkflowResults(workflow) {
  const container = document.createElement("section");
  container.className = "workflow-results";
  const heading = document.createElement("strong");
  heading.className = "workflow-heading";
  heading.textContent = "Workflow";
  container.append(heading);

  for (const step of workflow.steps || []) {
    const row = document.createElement("div");
    row.className = `workflow-step${step.status === "error" ? " workflow-failed" : ""}`;
    const name = document.createElement("strong");
    name.textContent = step.name;
    const status = document.createElement("span");
    status.textContent = step.status === "completed" ? "Completed" : "Needs attention";
    const detail = document.createElement("p");
    detail.textContent = step.detail || "";
    row.append(name, status, detail);
    container.append(row);
  }
  return container;
}

function createToolResults(toolEvents) {
  const container = document.createElement("div");
  container.className = "tool-results";

  if (!toolEvents.length) {
    const note = document.createElement("div");
    note.className = "tool-card";
    const summary = document.createElement("div");
    summary.className = "tool-name";
    summary.style.padding = "10px 12px";
    summary.textContent = "No external tools were called for this response.";
    note.append(summary);
    container.append(note);
    return container;
  }

  for (const event of toolEvents) {
    const details = document.createElement("details");
    details.className = `tool-card${event.status === "error" ? " tool-failed" : ""}`;
    const summary = document.createElement("summary");
    const check = document.createElement("span");
    check.className = "tool-check";
    check.textContent = event.status === "error" ? "!" : "✓";
    const name = document.createElement("span");
    name.className = "tool-name";
    name.textContent = event.name;
    const status = document.createElement("span");
    status.className = "tool-status";
    status.textContent = event.status === "error" ? "Tool error" : "Used";
    summary.append(check, name, status);

    const content = document.createElement("div");
    content.className = "tool-detail";
    addToolDetail(content, "Input", JSON.stringify(event.arguments ?? {}, null, 2));
    if (event.result) addToolDetail(content, "Result preview", event.result);
    details.append(summary, content);
    container.append(details);
  }
  return container;
}

function addToolDetail(parent, labelText, value) {
  const label = document.createElement("label");
  label.textContent = labelText;
  const pre = document.createElement("pre");
  pre.textContent = value;
  parent.append(label, pre);
}

async function checkHealth() {
  try {
    const response = await fetch("/api/health");
    const data = await response.json();
    if (data.model_configured) {
      healthLabel.textContent = data.cis_configured
        ? "Assistant ready"
        : "Model ready · CIS source needs setup";
      healthDot.classList.add("ready");
    } else {
      healthLabel.textContent = "Configure an LLM API key";
      healthDot.classList.add("error");
    }
  } catch {
    healthLabel.textContent = "Service status unavailable";
    healthDot.classList.add("error");
  }
}

async function submitQuestion(question) {
  const text = question.trim();
  if (!text || sendButton.disabled) return;

  addMessage("user", text);
  const pending = addMessage("assistant", "Checking the relevant sources…");
  pending.querySelector(".message-text").classList.add("loading-text");
  sendButton.disabled = true;
  questionInput.disabled = true;

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text, history }),
    });
    const data = await response.json();
    pending.remove();

    if (!response.ok) {
      addMessage("assistant", data.error || "The request failed.", [], true);
      return;
    }

    history.push(
      { role: "user", content: text },
      { role: "assistant", content: data.answer },
    );
    if (history.length > 12) history.splice(0, history.length - 12);
    addMessage("assistant", data.answer, data.tools_used || [], false, data.workflow);
  } catch (error) {
    pending.remove();
    addMessage("assistant", `Could not reach the application: ${error.message}`, [], true);
  } finally {
    sendButton.disabled = false;
    questionInput.disabled = false;
    questionInput.focus();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = questionInput.value;
  questionInput.value = "";
  questionInput.style.height = "auto";
  submitQuestion(text);
});

questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 130)}px`;
});

document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => {
    questionInput.value = button.textContent;
    submitQuestion(questionInput.value);
    questionInput.value = "";
  });
});

checkHealth();
