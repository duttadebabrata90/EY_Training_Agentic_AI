import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import app as assistant_app


def agent_result(tool_name, arguments, tool_result, answer):
    return {
        "messages": [
            SimpleNamespace(
                type="ai",
                content="",
                tool_calls=[
                    {
                        "id": tool_name,
                        "name": tool_name,
                        "args": arguments,
                    }
                ],
            ),
            SimpleNamespace(
                type="tool",
                tool_call_id=tool_name,
                status="success",
                content=tool_result,
            ),
            SimpleNamespace(type="ai", content=answer, tool_calls=[]),
        ]
    }


class FlaskAssistantTests(unittest.TestCase):
    def setUp(self):
        assistant_app.app.config.update(TESTING=True)
        self.client = assistant_app.app.test_client()

    def test_homepage_renders_chat_ui(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Connected tools", response.data)
        self.assertIn(b"chat-form", response.data)

    def test_health_does_not_expose_credentials(self):
        with patch.dict("os.environ", {}, clear=True), patch.object(
            assistant_app, "_get_secret", return_value=""
        ):
            response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "needs_configuration")
        self.assertNotIn("api_key", response.get_json())

    def test_chat_rejects_empty_question(self):
        response = self.client.post("/api/chat", json={"question": "  "})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Enter a question", response.get_json()["error"])

    def test_chat_returns_answer_and_tool_trace(self):
        ai_message = SimpleNamespace(
            content="Patch the affected system and verify its version.",
            tool_calls=[
                {
                    "id": "call-1",
                    "name": "lookup_cve",
                    "args": {"keyword": "OpenSSL"},
                }
            ],
        )
        tool_message = SimpleNamespace(
            type="tool",
            tool_call_id="call-1",
            status="success",
            content="CVE-2025-0001: Example description",
        )
        final_message = SimpleNamespace(
            content="Review the cited CVE and apply the vendor patch.",
            tool_calls=[],
        )
        result = {
            "answer": "Review the cited CVE and apply the vendor patch.",
            "tools_used": assistant_app._tool_events(
                [ai_message, tool_message, final_message]
            ),
            "workflow": {
                "plan": {"use_rag": False, "use_cve": True},
                "steps": [],
            },
        }

        with patch.object(assistant_app, "_run_workflow", return_value=result):
            response = self.client.post(
                "/api/chat",
                json={"question": "Find recent OpenSSL CVEs"},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertIn("vendor patch", payload["answer"])
        self.assertEqual(payload["tools_used"][0]["name"], "lookup_cve")
        self.assertEqual(payload["tools_used"][0]["status"], "success")
        self.assertTrue(payload["workflow"]["plan"]["use_cve"])

    def test_planner_matches_expected_test_routes(self):
        cases = [
            ("How do I disable SMBv1 according to the CIS benchmark?", True, False),
            ("What does CIS recommend for Windows password policies?", True, False),
            ("Show the latest vulnerabilities affecting Windows SMB.", False, True),
            ("List the latest critical CVEs for OpenSSL.", False, True),
            ("How can I secure Windows SMB against recent attacks?", True, True),
            ("Recommend CIS controls for Apache and include recent CVEs.", True, True),
            ("How should I harden OpenSSH based on CIS and current vulnerabilities?", True, True),
            ("How do I secure RDP and identify known vulnerabilities?", True, True),
            ("What CIS recommendations exist for Windows Firewall and recent CVEs?", True, True),
            ("Assess Microsoft Exchange including CIS guidance and latest vulnerabilities.", True, True),
        ]

        for question, use_rag, use_cve in cases:
            with self.subTest(question=question):
                plan = assistant_app.planner_node({"query": question})
                self.assertEqual(plan["use_rag"], use_rag)
                self.assertEqual(plan["use_cve"], use_cve)

    def test_dual_branch_workflow_runs_both_branches_concurrently(self):
        import asyncio

        started = set()
        both_started = asyncio.Event()

        async def run_branch(name, result):
            started.add(name)
            if len(started) == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), timeout=2)
            return result

        retrieval_result = agent_result(
            "ask_cis_windows11",
            {"question": "secure Windows SMB"},
            "CIS SMB guidance",
            "Retrieved CIS recommendations.",
        )
        threat_result = agent_result(
            "lookup_cve",
            {"keyword": "Windows SMB"},
            "CVE evidence",
            "Retrieved vulnerability findings.",
        )
        async def run_retrieval(*args, **kwargs):
            return await run_branch("rag", retrieval_result)

        async def run_threat(*args, **kwargs):
            return await run_branch("cve", threat_result)

        retrieval_agent = SimpleNamespace(ainvoke=AsyncMock(side_effect=run_retrieval))
        threat_agent = SimpleNamespace(ainvoke=AsyncMock(side_effect=run_threat))
        model = SimpleNamespace(
            ainvoke=AsyncMock(
                side_effect=[
                    SimpleNamespace(content="Evidence validated."),
                    SimpleNamespace(content="Final defensive report."),
                ]
            )
        )
        messages = [
            {"role": "user", "content": "How can I secure Windows SMB against recent attacks?"}
        ]

        with (
            patch.object(assistant_app, "_get_retrieval_agent", return_value=retrieval_agent),
            patch.object(assistant_app, "_get_threat_agent", return_value=threat_agent),
            patch.object(assistant_app, "_get_model", return_value=model),
        ):
            result = assistant_app._run_workflow(messages)

        self.assertEqual(started, {"rag", "cve"})
        self.assertEqual(result["answer"], "Final defensive report.")
        self.assertEqual(
            [step["name"] for step in result["workflow"]["steps"]],
            [
                "Planner",
                "Retrieval Agent",
                "Threat Intelligence Agent",
                "Validator",
                "Report",
            ],
        )
        self.assertEqual(
            {event["name"] for event in result["tools_used"]},
            {"ask_cis_windows11", "lookup_cve"},
        )

    def test_single_branch_workflows_only_run_selected_agent(self):
        cases = [
            (
                "What does CIS recommend for Windows password policies?",
                "ask_cis_windows11",
            ),
            ("Show the latest vulnerabilities affecting Windows SMB.", "lookup_cve"),
        ]
        for question, selected_tool in cases:
            with self.subTest(question=question):
                retrieval_agent = SimpleNamespace(
                    ainvoke=AsyncMock(
                        return_value=agent_result(
                            "ask_cis_windows11",
                            {"question": question},
                            "CIS evidence",
                            "CIS findings",
                        )
                    )
                )
                threat_agent = SimpleNamespace(
                    ainvoke=AsyncMock(
                        return_value=agent_result(
                            "lookup_cve",
                            {"keyword": question},
                            "NVD evidence",
                            "CVE findings",
                        )
                    )
                )
                model = SimpleNamespace(
                    ainvoke=AsyncMock(
                        side_effect=[
                            SimpleNamespace(content="Evidence validated."),
                            SimpleNamespace(content="Final report."),
                        ]
                    )
                )
                with (
                    patch.object(
                        assistant_app,
                        "_get_retrieval_agent",
                        return_value=retrieval_agent,
                    ),
                    patch.object(
                        assistant_app,
                        "_get_threat_agent",
                        return_value=threat_agent,
                    ),
                    patch.object(assistant_app, "_get_model", return_value=model),
                ):
                    result = assistant_app._run_workflow(
                        [{"role": "user", "content": question}]
                    )

                selected_agent = (
                    retrieval_agent
                    if selected_tool == "ask_cis_windows11"
                    else threat_agent
                )
                unused_agent = (
                    threat_agent
                    if selected_tool == "ask_cis_windows11"
                    else retrieval_agent
                )
                selected_agent.ainvoke.assert_awaited_once()
                unused_agent.ainvoke.assert_not_awaited()
                self.assertEqual(result["tools_used"][0]["name"], selected_tool)

    def test_report_context_is_bounded_for_rate_limited_models(self):
        import asyncio

        captured = {}

        async def capture_messages(messages):
            captured["messages"] = messages
            return SimpleNamespace(content="A concise defensive report.")

        state = {
            "query": "Assess OpenSSH vulnerabilities.",
            "validation": "validated evidence " * 1000,
            "rag": {"status": "completed", "text": "CIS evidence " * 1000},
            "cve": {"status": "completed", "text": "CVE evidence " * 1000},
            "messages": [
                {"role": "user", "content": "previous question " * 500},
                {"role": "assistant", "content": "previous answer " * 500},
                {"role": "user", "content": "another question " * 500},
                {"role": "assistant", "content": "another answer " * 500},
                {"role": "user", "content": "Assess OpenSSH vulnerabilities."},
            ],
        }
        with patch.object(
            assistant_app,
            "_get_model",
            return_value=SimpleNamespace(ainvoke=AsyncMock(side_effect=capture_messages)),
        ):
            result = asyncio.run(assistant_app.report_node(state))

        prompt_size = sum(
            len(message["content"]) for message in captured["messages"]
        )
        self.assertLess(prompt_size, 8500)
        self.assertEqual(result["final"], "A concise defensive report.")

    def test_missing_model_key_returns_configuration_error(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(
                assistant_app,
                "_run_workflow",
                side_effect=RuntimeError(
                    "Configure OPENAI_API_KEY or GROQ_API_KEY before sending a message."
                ),
            ):
                response = self.client.post(
                    "/api/chat",
                    json={"question": "How do I harden SMB?"},
                )

        self.assertEqual(response.status_code, 503)
        self.assertIn("GROQ_API_KEY", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
