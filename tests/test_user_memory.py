import asyncio
import os
import unittest
from pathlib import Path

from src.memory.user_memory import UserMemoryManager


class UserMemoryManagerTests(unittest.TestCase):
    def test_add_memory_uses_local_fallback_without_crashing(self):
        temp_memory_file = Path("data_cache") / f"unit_test_user_memory_{os.getpid()}.json"

        manager = UserMemoryManager(user_id="unit_test_user")
        manager._use_mem0 = False
        manager._memory_file = str(temp_memory_file)
        manager._local_memory = {
            "display_preference": [],
            "risk_profile": [],
            "watchlist": [],
            "trading_constraints": [],
        }

        result = asyncio.run(
            manager.add_memory("我偏好简洁输出，最好用表格展示关键数据。")
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["category"], "display_preference")
        self.assertTrue(manager._local_memory["display_preference"])


if __name__ == "__main__":
    unittest.main()
