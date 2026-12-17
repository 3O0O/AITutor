from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import (
    _stem_graph, _public_bindings, model_relations, ExecutableProblemGraph, SolutionGraph, re)

def work_context(baseline, target_pair, *, public_stem=""):
    """Collect the independent pedagogical paths available from public math alone."""
    contexts = []
    signed_targets = {}
    for key in ('initial_primary','spec_independent'):
        if key not in baseline:
            continue
        spec = baseline[key]['spec'] if key == 'initial_primary' else baseline[key]
        graph, answers = _stem_graph(spec)
        if graph.steps and graph.requested_outputs:
            graph, facts = _public_bindings(graph, spec)
            contexts.append({'solution_graph':graph.to_dict(),'public_facts':facts,
                             'instructional_relations':model_relations(spec),
                             'protected_answers':answers,'coverage_complete':True,
                             'source':'frozen_pedagogical_' + key})
            break
    if target_pair['alignment']['status'] == 'VERIFIED':
        for side in ('primary', 'independent'):
            graph = ExecutableProblemGraph.from_dict(target_pair[side])
            result = target_pair['alignment'][side + '_result']
            if len(result['answers']) != len(graph.solution.requested_outputs):
                continue
            if (result.get("status") == "VERIFIED" and
                    any(s.operation == "signed_balance" for s in graph.solution.steps)):
                witness = result.get("witness", {})
                roles = {s.role: witness.get(s.name) for s in graph.symbols
                         if s.role in {"positive_total", "signed_total", "negative_sum"}}
                if (set(roles) == {"positive_total", "signed_total", "negative_sum"}
                        and all(type(v) is int for v in roles.values())
                        and roles["positive_total"] - 2 * roles["negative_sum"] == roles["signed_total"]):
                    # Store only the public-facing target condition; the protected
                    # subset, its sum and the optimal answer never enter a prompt.
                    signed_targets[graph.sha256] = {"signed_total": roles["signed_total"],
                        "maximizes_product": graph.objective.sense == "maximize" and
                             re.fullmatch(r"prod\(\s*[A-Za-z_]\w*\s*\)", graph.objective.expression) is not None}
            facts = {s.name:s.lower for s in graph.symbols if s.lower is not None and s.lower == s.upper}
            for c in graph.constraints:
                match = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*==\s*([+-]?\d+(?:/\d+)?)\s*', c.expression)
                if match:
                    facts[match[1]] = match[2]
            answers = dict(zip(graph.solution.requested_outputs,result['answers']))
            contexts.append({'solution_graph':graph.solution.to_dict(),'public_facts':facts,
                             'protected_answers':answers,'coverage_complete':True,
                             'source':'live_' + side})
    if not contexts:
        contexts.append({'solution_graph':SolutionGraph().to_dict(),'public_facts':{},
                         'protected_answers':{},'coverage_complete':False,'source':'no_grounded_path'})
    context = {**contexts[0], 'public_stem':public_stem, 'additional_paths':contexts[1:]}
    if signed_targets:
        context["signed_target_conditions"] = signed_targets
    return context


