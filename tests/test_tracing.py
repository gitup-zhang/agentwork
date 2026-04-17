import asyncio
import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

from src.tracing import in_memory_tracer


class InMemoryTracerTests(unittest.TestCase):
    def setUp(self):
        in_memory_tracer.reset()

    def test_tracer_builds_nested_span_tree(self):
        context = in_memory_tracer.start_trace("request.test", {"query": "测试追踪"})
        dispatcher_span = in_memory_tracer.start_span(
            context["trace_id"],
            operation="workflow.dispatcher",
            parent_span_id=context["root_span_id"],
            span_type="workflow_node",
        )
        llm_span = in_memory_tracer.start_span(
            context["trace_id"],
            operation="llm.DispatcherAgent.dispatch",
            parent_span_id=dispatcher_span,
            span_type="llm",
        )

        in_memory_tracer.finish_span(
            context["trace_id"],
            llm_span,
            result={"selected_agent": "QAAgent"},
        )
        in_memory_tracer.finish_span(
            context["trace_id"],
            dispatcher_span,
            result={"selected_agent": "QAAgent"},
        )
        in_memory_tracer.finish_trace(
            context["trace_id"],
            result={"answer": "完成"},
        )

        trace = in_memory_tracer.get_trace(context["trace_id"])
        summary = in_memory_tracer.get_trace_summary(context["trace_id"])

        self.assertIsNotNone(trace)
        self.assertEqual(trace["root_span"]["operation"], "request.test")
        self.assertEqual(trace["root_span"]["children"][0]["operation"], "workflow.dispatcher")
        self.assertEqual(
            trace["root_span"]["children"][0]["children"][0]["operation"],
            "llm.DispatcherAgent.dispatch",
        )
        self.assertEqual(summary["total_spans"], 3)
        self.assertEqual(summary["error_span_count"], 0)


class WorkflowTraceIntegrationTests(unittest.TestCase):
    def setUp(self):
        in_memory_tracer.reset()
    
    def _load_workflow_module(self):
        fake_langchain_openai = types.ModuleType("langchain_openai")
        fake_langchain_chroma = types.ModuleType("langchain_chroma")
        
        class DummyChatOpenAI:
            def __init__(self, *args, **kwargs):
                self.args = args
                self.kwargs = kwargs
        
        class DummyOpenAIEmbeddings:
            def __init__(self, *args, **kwargs):
                self.args = args
                self.kwargs = kwargs
        
        class DummyChroma:
            def __init__(self, *args, **kwargs):
                self.args = args
                self.kwargs = kwargs
                self._collection = self
            
            def add_documents(self, *args, **kwargs):
                return None
            
            def add_texts(self, *args, **kwargs):
                return None
            
            def similarity_search(self, *args, **kwargs):
                return []
            
            def similarity_search_with_score(self, *args, **kwargs):
                return []
            
            def max_marginal_relevance_search(self, *args, **kwargs):
                return []
            
            def get(self, *args, **kwargs):
                return {"ids": []}
            
            def delete(self, *args, **kwargs):
                return None
            
            def count(self):
                return 0
        
        fake_langchain_openai.ChatOpenAI = DummyChatOpenAI
        fake_langchain_openai.OpenAIEmbeddings = DummyOpenAIEmbeddings
        fake_langchain_chroma.Chroma = DummyChroma
        
        with patch.dict(
            sys.modules,
            {
                "langchain_openai": fake_langchain_openai,
                "langchain_chroma": fake_langchain_chroma,
            },
        ):
            workflow_module = sys.modules.get("src.workflow")
            if workflow_module is None:
                workflow_module = importlib.import_module("src.workflow")
            else:
                workflow_module = importlib.reload(workflow_module)
        
        return workflow_module

    def test_run_attaches_trace_metadata_to_final_state(self):
        try:
            workflow_module = self._load_workflow_module()
        except (ImportError, ModuleNotFoundError, OSError) as exc:
            self.skipTest(f"optional runtime dependency unavailable: {exc}")

        with patch.object(workflow_module.user_memory_manager, "get_memory_summary", return_value="暂无用户偏好信息"), \
             patch.object(workflow_module.user_memory_manager, "add_memory", new=AsyncMock(return_value={"success": False})):
            system = workflow_module.MultiAgentSystem()

            async def fake_ainvoke(state):
                final_state = dict(state)
                final_state["answer"] = "trace ok"
                final_state["current_agent"] = "QAAgent"
                final_state["is_finished"] = True
                return final_state

            system.app.ainvoke = AsyncMock(side_effect=fake_ainvoke)

            result = asyncio.run(system.run("请测试 trace"))

        self.assertIn("trace_id", result)
        self.assertEqual(result["metadata"]["trace_id"], result["trace_id"])
        self.assertIn("trace_summary", result["metadata"])
        self.assertIn("trace", result["metadata"])
        self.assertEqual(result["metadata"]["trace"]["root_span"]["operation"], "request.run")
        self.assertGreaterEqual(result["metadata"]["trace_summary"]["total_spans"], 1)


if __name__ == "__main__":
    unittest.main()
