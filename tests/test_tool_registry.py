import unittest

from src.tools.registry import ToolCategory, ToolRegistry


def _noop(**_kwargs):
    return None


class ToolRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.registry.register(
            name="get_stock_realtime",
            description="stock data",
            category=ToolCategory.DATA_STOCK,
            parameters={"symbol": "stock code"},
            func=_noop,
        )
        self.registry.register(
            name="search_news",
            description="news data",
            category=ToolCategory.DATA_NEWS,
            parameters={"keyword": "search term"},
            func=_noop,
        )
        self.registry.register(
            name="get_company_info",
            description="company data",
            category=ToolCategory.DATA_COMPANY,
            parameters={"symbol": "stock code"},
            func=_noop,
        )

    def test_parent_data_category_collects_all_data_tools(self):
        tool_names = {tool.name for tool in self.registry.get_tools_by_category(ToolCategory.DATA)}
        self.assertEqual(
            tool_names,
            {"get_stock_realtime", "search_news", "get_company_info"},
        )

    def test_get_returns_registered_definition(self):
        tool = self.registry.get("get_stock_realtime")
        self.assertIsNotNone(tool)
        self.assertEqual(tool.name, "get_stock_realtime")

    def test_description_can_be_filtered_by_category(self):
        description = self.registry.get_tools_description([ToolCategory.DATA_STOCK])
        self.assertIn("get_stock_realtime", description)
        self.assertNotIn("search_news", description)


if __name__ == "__main__":
    unittest.main()

