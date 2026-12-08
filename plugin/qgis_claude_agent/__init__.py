def classFactory(iface):
    from .plugin import ClaudeAgentPlugin

    return ClaudeAgentPlugin(iface)
