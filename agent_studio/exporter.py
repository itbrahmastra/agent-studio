import json

def export_workflow_to_python(wf: dict) -> str:
    imports = [
        "import json",
        "from typing import Any",
        "from google.adk import Agent, Context, Event, Workflow",
        "from google.adk.events import RequestInput",
        "from google.adk.workflow import JoinNode, START, node"
    ]
    
    code = []
    code.append(f'"""')
    code.append(f'Auto-generated Google ADK 2.0 Python script for Workflow: {wf.get("name")}')
    code.append(f'Description: {wf.get("description")}')
    code.append(f'"""\n')
    
    for imp in imports:
        code.append(imp)
    code.append("\n")
    
    # Generate nodes
    nodes = wf.get("nodes", [])
    edges = wf.get("edges", [])
    
    node_vars = {}
    for n in nodes:
        nid = n.get("id")
        ntype = n.get("type", "agent").lower()
        var_name = f"node_{nid}"
        node_vars[nid] = var_name
        
        if ntype == "join":
            code.append(f'{var_name} = JoinNode(name="{nid}")')
        elif ntype == "hitl":
            prompt = n.get("instruction", "Human approval required.")
            code.append(f'@node(name="{nid}")')
            code.append(f'def {var_name}(node_input: Any, ctx: Context):')
            code.append(f'    msg = json.dumps({{"node_id": "{nid}", "summary": str(node_input)[:600], "prompt": {repr(prompt)}}})')
            code.append(f'    return RequestInput(interrupt_id="{nid}_signoff", message=msg, response_schema=str)')
            code.append("")
        elif ntype in ("transform", "code", "python"):
            script = n.get("instruction", "print(str(node_input))")
            out_key = n.get("output_key", "")
            code.append(f'@node(name="{nid}")')
            code.append(f'def {var_name}(node_input: Any, ctx: Context) -> Event:')
            code.append(f'    # Custom Python Code Block (Inter-stage processing)')
            code.append(f'    data = str(node_input or "")')
            for line in script.splitlines():
                code.append(f'    {line}')
            st_dict = f'{{"{out_key}": str(data)}}' if out_key else '{}'
            code.append(f'    return Event(output=str(data), state={st_dict})')
            code.append("")
        elif ntype == "router":
            script = n.get("instruction", "")
            script_escaped = repr(script)
            code.append(f'@node(name="{nid}")')
            code.append(f'def {var_name}(node_input: Any, ctx: Context):')
            code.append(f'    # Router Script')
            code.append(f'    print("Router logic goes here. Executing embedded script:")')
            code.append(f'    print({script_escaped})')
            code.append(f'    route_out = "__DEFAULT__"')
            code.append(f'    return Event(output=f"Branching route: {{route_out}}", route=route_out)')
            code.append("")
        else:
            code.append(f'{var_name} = Agent(')
            code.append(f'    name="{nid}",')
            if n.get("model"):
                code.append(f'    model="{n["model"]}",')
            if n.get("instruction"):
                code.append(f'    instruction={repr(n["instruction"])},')
            if n.get("output_key"):
                code.append(f'    output_key="{n["output_key"]}",')
            # Tools omitted for brevity in export, but we can add placeholders
            code.append(f')')
            code.append("")
            
    code.append("")
    code.append("# Define Edges and Routes")
    
    # Process edges
    grouped = {}
    has_start = False
    for e in edges:
        src = "START" if e.get("source") == "START" else e.get("source")
        tgt = e.get("target")
        when = str(e.get("when", "")).strip()
        if src == "START":
            has_start = True
        if src not in grouped:
            grouped[src] = {}
        if when:
            grouped[src][when] = tgt
        else:
            if "__default__" not in grouped[src]:
                grouped[src]["__default__"] = []
            if tgt not in grouped[src]["__default__"]:
                grouped[src]["__default__"].append(tgt)
                
    code.append("compiled_edges = [")
    for s, tgts in grouped.items():
        s_var = "START" if s == "START" else node_vars.get(s, s)
        
        if len(tgts) == 1 and "__default__" in tgts:
            default_list = tgts["__default__"]
            tgt_vars = [node_vars.get(t, t) for t in default_list]
            if len(tgt_vars) == 1:
                code.append(f"    ({s_var}, {tgt_vars[0]}),")
            else:
                code.append(f"    ({s_var}, ({', '.join(tgt_vars)})),")
        else:
            route_dict_str = []
            for k, v in tgts.items():
                if k == "__default__":
                    tgt_vars = [node_vars.get(t, t) for t in v]
                    val_str = tgt_vars[0] if len(tgt_vars) == 1 else f"({', '.join(tgt_vars)})"
                    route_dict_str.append(f'"__DEFAULT__": {val_str}')
                else:
                    route_dict_str.append(f'{repr(k)}: {node_vars.get(v, v)}')
            
            # Simple fallback for __DEFAULT__ if missing
            if not any(k == "__default__" for k in tgts):
                val = list(tgts.values())[0]
                route_dict_str.append(f'"__DEFAULT__": {node_vars.get(val, val)}')
                
            code.append(f"    ({s_var}, {{{', '.join(route_dict_str)}}}),")
            
    code.append("]")
    code.append("")
    code.append(f'workflow = Workflow(name="{wf.get("id", "exported_workflow")}", edges=compiled_edges)')
    code.append("")
    code.append('if __name__ == "__main__":')
    code.append('    # Example usage')
    code.append('    from google.adk.runners import Runner')
    code.append('    import asyncio')
    code.append('    ')
    code.append('    async def main():')
    code.append('        runner = Runner(workflow)')
    code.append(f'        event = await runner.run({repr(wf.get("default_prompt", "Hello!"))})')
    code.append('        print(event.output)')
    code.append('    ')
    code.append('    asyncio.run(main())')
    
    return "\n".join(code)
