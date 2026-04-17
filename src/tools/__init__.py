from src.tools.registry import tool_registry, ToolCategory, ToolDefinition


def register_all_tools():
    from src.tools.register_tools import register_all_tools as _register_all_tools

    return _register_all_tools()

__all__ = ["tool_registry", "ToolCategory", "ToolDefinition", "register_all_tools"]
