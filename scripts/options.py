"""Compare complete options without turning owner preferences into weights."""
import json


def text(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value.splitlines()) != 1:
        raise ValueError("Enter a single nonblank line without outer spaces")
    return value


def labels(values):
    if not isinstance(values, list) or not values or len(set(map(text, values))) != len(values):
        raise ValueError("Use a nonempty list of unique labels")
    return values


def missing_cases(option, name, cases):
    checks = option["checks"]
    if not isinstance(checks, dict) or set(checks).difference(cases):
        raise ValueError(f"Unknown case in {name}")
    for check in checks.values():
        text(check)
    return [key for key in cases if key not in checks]


def burden(option):
    price = option["burden"]
    if not isinstance(price, list) or len(price) != 3 or any(type(x) is not int or x < 0 for x in price):
        raise ValueError("Enter nonnegative counts for steps, dependencies and maintainers")
    return price


def domination(costs):
    result = {}
    for name, price in costs.items():
        result[name] = [
            other for other, alternative in costs.items()
            if alternative != price and all(x <= y for x, y in zip(alternative, price))
        ]
    return result


def assess(plan):
    cases = labels(plan["cases"])
    options = plan["options"]
    if not isinstance(options, list) or not options:
        raise ValueError("Supply at least one option")
    names = labels([o["name"] for o in options])
    missing, costs = {}, {}
    for option, name in zip(options, names):
        missing[name] = missing_cases(option, name, cases)
        price = burden(option)
        if not missing[name]:
            costs[name] = price
    dominated = domination(costs)
    return dict(missing=missing, dominated_by=dominated,
                shortlist=[k for k in costs if not dominated[k]])


def failure_rows(plan):
    risks = plan['failures']
    if not isinstance(risks,list) or not risks:
        raise ValueError("Describe a credible failure and recovery")
    failures = []
    for row in risks:
        if not isinstance(row,list) or len(row)!=4 or row[0] not in plan['cases']:
            raise ValueError("Use case, trigger, recovery and verification")
        failures.append(' · '.join(map(text,row)))
    return failures


def render(plan):
    result = assess(plan)
    name = text(plan['choice'])
    if name not in result['dominated_by']:
        raise ValueError("The selected option must cover every case")
    selected = next(o for o in plan['options'] if o['name']==name)
    reasons = text(plan['reason'])
    if result['dominated_by'][name]:
        reasons += '\nTradeoff — ' + text(plan['tradeoff'])
    description = [text(plan[k]) for k in ('outcome','exclusions','execution','prerequisites')]
    mapping = [f"- {k} · {selected['checks'][k]}" for k in plan['cases']]
    failures = failure_rows(plan)
    return {'SOLUTION.md':'\n\n'.join(['# '+name,*description,reasons,*mapping]),
            'TRACEABILITY.md':'\n'.join(['# Planned checks',*mapping]),
            'BUILD_HANDOFF.md':'\n\n'.join(['# '+name,*description,text(plan['sequence']),*mapping,'Await implementation and verification.']),
            'FAILURE_REGISTER.md':'\n'.join(['# Case · trigger · recovery · check',*failures])}


if __name__ == '__main__':
    import argparse
    import sys
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--draft', action='store_true', help='Preview solution and handoff documents')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf8")
    try:
        plan = json.loads(args.plan.read_bytes())
        print(json.dumps(render(plan) if args.draft else assess(plan), indent=2, ensure_ascii=False))
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(str(error))
