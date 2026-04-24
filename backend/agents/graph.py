import re
import json
import httpx

API_BASE = 'http://localhost:8080'

def parse_tool_call(response_text: str):
    """Extract TOOL_CALL and ARGS from LLM response."""
    tool_match = re.search(r'TOOL_CALL:\s*(\w+)', response_text)
    args_match = re.search(r'ARGS:\s*(\{.*?\})', response_text, re.DOTALL)
    if tool_match and args_match:
        tool_name = tool_match.group(1)
        try:
            args = json.loads(args_match.group(1))
            return tool_name, args
        except json.JSONDecodeError:
            return None, None
    return None, None

def execute_tool(tool_name: str, args: dict, agent_id: str) -> str:
    """Call the tool via FastAPI. Returns result as a string for the LLM."""
    client = httpx.Client(timeout=60)
    args['agent_id'] = agent_id

    routes = {
        'web_search':    ('/tools/search',          {'query': args.get('query', ''), **args}),
        'browse_url':    ('/tools/browse',           {'url': args.get('url', '')}),
        'run_code':      ('/tools/execute',          {'code': args.get('code',''), 'language': args.get('language','python')}),
        'write_file':    ('/tools/files/write',      {'agent_id': agent_id, 'filename': args.get('filename',''), 'content': args.get('content','')}),
        'read_file':     ('/tools/files/read',       {'agent_id': agent_id, 'filename': args.get('filename','')}),
        'save_memory':   ('/tools/memory/save',      {'agent_id': agent_id, 'content': args.get('content',''), 'tags': args.get('tags',[])}),
        'search_memory': ('/tools/memory/search',    {'agent_id': agent_id, 'query': args.get('query',''), 'limit': args.get('limit',5)}),
        'spawn_agent':   ('/agents/spawn',           {'parent_id': agent_id, **args}),
        'deploy_app':    ('/tools/deploy',          {
            'agent_id':    agent_id,
            'app_name':    args.get('app_name', ''),
            'code':        args.get('code', ''),
            'language':    args.get('language', 'python'),
            'description': args.get('description', ''),
        }),
    }

    if tool_name not in routes:
        return f'Unknown tool: {tool_name}'

    path, payload = routes[tool_name]
    try:
        resp = client.post(f'{API_BASE}{path}', json=payload)
        return json.dumps(resp.json(), indent=2)[:3000]  # cap for context
    except Exception as e:
        return f'Tool error: {e}'


def agent_node(state: dict) -> dict:
    """Main agent reasoning loop — supports tool calls."""
    agent_id = state['agent_id']
    messages = state.get('messages', [])

    # Build the message list for the LLM (add system prompt if first turn)
    llm_messages = messages[-20:]  # keep last 20 turns for context

    # Call the LLM
    response = llm_call(llm_messages)  # your existing LLM call function
    response_text = response.strip()

    # Check if the LLM wants to use a tool
    tool_name, args = parse_tool_call(response_text)

    if tool_name:
        # Execute the tool
        tool_result = execute_tool(tool_name, args, agent_id)

        # Add the assistant's tool call + the tool result to message history
        new_messages = messages + [
            {'role': 'assistant', 'content': response_text},
            {'role': 'user', 'content': f'TOOL_RESULT:\n{tool_result}\n\nContinue based on this result.'}
        ]
        return {**state, 'messages': new_messages, 'last_tool': tool_name}
    else:
        # Final response — no tool call
        new_messages = messages + [{'role': 'assistant', 'content': response_text}]
        return {**state, 'messages': new_messages, 'last_response': response_text}
