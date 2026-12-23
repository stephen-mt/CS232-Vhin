"""Native Omnigent tool-group opt-outs for the analytical workspace."""


def analytical_tool_groups() -> dict[str, bool]:
    # Keep native session lifecycle/history and the declared MCP tools. The
    # analytical agent does not need framework browser, policy mutation, task
    # scheduling or independently writable long-term memory. Reviewed Unity
    # knowledge remains the authoritative business context.
    return dict.fromkeys((
        "browser", "scheduled_tasks", "comments", "policies", "agent_discovery",
        "journal", "projects", "user_inbox", "memory", "files", "spaces",
    ), False)
