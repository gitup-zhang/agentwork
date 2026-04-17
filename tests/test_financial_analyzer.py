import unittest
from unittest.mock import patch

from src.tools.financial_analyzer import FinancialAnalyzer


class FinancialAnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.analyzer = FinancialAnalyzer()

    def test_calculate_ma_returns_recent_average(self):
        prices = [1, 2, 3, 4, 5]
        self.assertEqual(self.analyzer.calculate_ma(prices, 3), 4.0)

    def test_analyze_trend_identifies_uptrend(self):
        prices = [float(i) for i in range(1, 80)]
        result = self.analyzer.analyze_trend(prices)

        self.assertEqual(result["trend"], "上涨趋势")
        self.assertGreater(result["confidence"], 0)
        self.assertIn("MA5", result["indicators"])

    def test_calculate_max_drawdown_reports_peak_to_trough(self):
        prices = [100.0, 120.0, 90.0, 95.0]
        result = self.analyzer.calculate_max_drawdown(prices)

        self.assertAlmostEqual(result["max_drawdown"], 0.25, places=4)
        self.assertGreaterEqual(result["drawdown_duration"], 1)

    @patch("src.tools.fallback_data_collector.fallback_data_collector.get_stock_history")
    def test_comprehensive_analysis_wrapper_returns_structured_payload(self, mock_history):
        mock_history.return_value = [
            {"date": f"2024-01-{day:02d}", "close": float(100 + day)}
            for day in range(1, 70)
        ]

        result = self.analyzer.comprehensive_analysis_wrapper("600519")

        self.assertEqual(result["symbol"], "600519")
        self.assertIn("analysis", result)
        self.assertTrue(result["analysis"])

    @patch("src.tools.fallback_data_collector.fallback_data_collector.get_stock_history")
    def test_comprehensive_analysis_wrapper_handles_missing_history(self, mock_history):
        mock_history.return_value = [{"error": "data source unavailable"}]

        result = self.analyzer.comprehensive_analysis_wrapper("600519")

        self.assertEqual(result["symbol"], "600519")
        self.assertIn("error", result)


if __name__ == "__main__":
    unittest.main()

