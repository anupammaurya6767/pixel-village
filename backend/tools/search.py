# ~/village/tools/search.py

import os
from tavily import TavilyClient
from typing import Optional

_client = None

def get_tavily_client() -> TavilyClient:
    global _client
    if _client is None:
        api_key = os.getenv('TAVILY_API_KEY')
        if not api_key:
            raise ValueError('TAVILY_API_KEY not set in environment')
        _client = TavilyClient(api_key=api_key)
    return _client

def web_search(
    query: str,
    max_results: int = 5,
    search_depth: str = 'basic',  # 'basic' or 'advanced'
    include_answer: bool = True,
    agent_id: Optional[str] = None
) -> dict:
    """
    Search the web using Tavily. Returns structured results agents can use.
    - basic: 1 API credit, fast
    - advanced: 2 API credits, more thorough
    """
    client = get_tavily_client()

    response = client.search(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        include_answer=include_answer,
        include_raw_content=False,
    )

    return {
        'query': query,
        'answer': response.get('answer', ''),
        'results': [
            {
                'title': r.get('title', ''),
                'url': r.get('url', ''),
                'content': r.get('content', ''),
                'score': r.get('score', 0),
            }
            for r in response.get('results', [])
        ],
        'agent_id': agent_id,
    }
