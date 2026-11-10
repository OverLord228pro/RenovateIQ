"""Validated planning engine. All intervals are [start, end), dates in ISO format."""
from datetime import date, timedelta
import copy
import json
import argparse


def day(value):
    if not isinstance(value, str):
        raise ValueError("Expected ISO date string")
    return date.fromisoformat(value)


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("Invalid integer")
    return value


def validate(project):
    """Validate the shared JSON contract before scheduling or calling tools."""
    day(project['start'])
    if 'as_of' in project:
        day(project['as_of'])
    if 'deadline' in project:
        day(project['deadline'])
    if not isinstance(project['tasks'], list):
        raise ValueError('tasks must be a list')
    crews = project['crews']
    if not isinstance(crews, dict):
        raise ValueError('crews must be an object')
    for spec in crews.values():
        for d in spec.get('unavailable', []):
            day(d)
    for d in project.get('holidays', []):
        day(d)
    ids = set()
    for t in project['tasks']:
        if not isinstance(t['id'], str) or not t['id'].strip() or t['id'] in ids:
            raise ValueError('Duplicate or empty ID')
        ids.add(t['id'])
        if not isinstance(t['title'], str) or not t['title'].strip():
            raise ValueError('Empty title')
        if t['crew'] not in crews:
            raise ValueError('Unknown crew')
        integer(t['days'], 1)
        integer(t.get('lag_days', 0))
        if not isinstance(t.get('after', []), list):
            raise ValueError('after must be a list')
        if t.get('status', 'pending') not in ('pending', 'done', 'active'):
            raise ValueError('Unknown status')
        if 'ready' in t:
            day(t['ready'])
        status = t.get('status', 'pending')
        if status != 'pending':
            if 'as_of' not in project:
                raise ValueError('Progress requires as_of')
            begin = day(t['actual_start'])
            if begin < day(project['start']) or begin > day(project['as_of']):
                raise ValueError('Invalid actual start')
            if status == 'done':
                end = day(t['actual_end'])
                if end <= begin or end > day(project['as_of']):
                    raise ValueError('Invalid actual end')
            else:
                integer(t['remaining_days'], 1)
    # Kahn-style topological pass also validates references and cycles.
    pending = list(project['tasks'])
    visited, ordered = set(), []
    for t in pending:
        if any(p not in ids for p in t.get('after', [])):
            raise ValueError('Unknown dependency')
    while pending:
        t = next((t for t in pending if set(t.get('after', [])) <= visited), None)
        if t is None:
            raise ValueError('Dependency cycle')
        ordered.append(t)
        visited.add(t['id'])
        pending.remove(t)
    return ordered


def available(project, crew, d):
    return (d.weekday() < 5 and d.isoformat() not in project.get('holidays', [])
            and d.isoformat() not in project['crews'][crew].get('unavailable', []))


def allocate(project, crew, begin, count, occupied):
    """Work may pause on unavailable days. Horizon prevents endless searching."""
    slots = []
    for offset in range(36500):
        d = begin + timedelta(days=offset)
        if available(project, crew, d) and d not in occupied:
            slots.append(d)
            if len(slots) == count:
                return slots
    raise ValueError('No feasible allocation within 100 years')


def audit(project, rows):
    """Independent invariant checker, including factual inconsistencies."""
    tasks = {t['id']: t for t in project['tasks']}
    found = {r['id']: r for r in rows}
    errors, used = [], set()
    if len(found) != len(rows) or set(found) != set(tasks):
        return ['Task coverage mismatch']
    for id_, t in tasks.items():
        r = found[id_]
        begin, end = day(r['start']), day(r['end'])
        if begin >= end:
            errors.append(id_ + ': invalid interval')
        boundary = max([day(project['start']), day(t.get('ready', project['start']))]
                       + [day(found[p]['end']) + timedelta(days=t.get('lag_days', 0))
                          for p in t.get('after', [])])
        if begin < boundary:
            errors.append(id_ + ': dependency/readiness violation')
        slots = [day(d) for d in r['work_dates']]
        if len(set(slots)) != len(slots) or any(d < begin or d >= end for d in slots):
            errors.append(id_ + ': invalid work dates')
        if t.get('status', 'pending') != 'done':
            expected = t['remaining_days'] if t.get('status') == 'active' else t['days']
            if len(slots) != expected:
                errors.append(id_ + ': duration violation')
            if any(not available(project, t['crew'], d) for d in slots):
                errors.append(id_ + ': calendar violation')
        # Completed work conservatively reserves its whole actual interval.
        if t.get('status') == 'done':
            slots = [begin + timedelta(days=i) for i in range((end-begin).days)]
        if t.get('status') == 'active':
            slots += [begin + timedelta(days=i)
                      for i in range((day(project['as_of'])-begin).days)]
        for d in slots:
            key = (t['crew'], d)
            if key in used:
                errors.append(id_ + ': crew conflict')
            used.add(key)
    return errors


def plan(project):
    ordered = validate(project)
    start = day(project['start'])
    now = day(project.get('as_of', project['start']))
    occupied = {c: set() for c in project['crews']}
    rows = {}
    # Reserve facts first; a future task cannot move historical work.
    for t in ordered:
        if t.get('status') == 'done':
            begin, end = day(t['actual_start']), day(t['actual_end'])
            occupied[t['crew']].update(begin + timedelta(days=i) for i in range((end-begin).days))
            rows[t['id']] = dict(id=t['id'], title=t['title'], crew=t['crew'],
                                 start=str(begin), end=str(end), work_dates=[], reasons=['actual completed interval'])
    for t in ordered:
        if t.get('status') == 'active':
            begin = day(t['actual_start'])
            occupied[t['crew']].update(begin + timedelta(days=i) for i in range((now-begin).days))
            slots = allocate(project, t['crew'], now, t['remaining_days'], occupied[t['crew']])
            occupied[t['crew']].update(slots)
            rows[t['id']] = dict(id=t['id'], title=t['title'], crew=t['crew'], start=str(begin),
                                 end=str(slots[-1]+timedelta(days=1)), work_dates=list(map(str, slots)),
                                 reasons=['actual start preserved; remaining work forecast'])
    for t in ordered:
        if t['id'] in rows:
            continue
        boundary = max([start, now, day(t.get('ready', str(start)))]
                       + [day(rows[p]['end']) + timedelta(days=t.get('lag_days', 0))
                          for p in t.get('after', [])])
        slots = allocate(project, t['crew'], boundary, t['days'], occupied[t['crew']])
        occupied[t['crew']].update(slots)
        reasons = ['project/as_of >= ' + str(max(start, now))]
        if t.get('ready'):
            reasons.append('material/readiness >= ' + t['ready'])
        reasons += ['after ' + p + ' + calendar lag ' + str(t.get('lag_days', 0)) for p in t.get('after', [])]
        if slots[0] > boundary:
            reasons.append('crew/calendar moved start from ' + str(boundary))
        rows[t['id']] = dict(id=t['id'], title=t['title'], crew=t['crew'], start=str(slots[0]),
                             end=str(slots[-1]+timedelta(days=1)), work_dates=list(map(str, slots)), reasons=reasons)
    result = [rows[t['id']] for t in ordered]
    errors = audit(project, result)
    if errors:
        raise ValueError('Inconsistent schedule or actual facts: ' + '; '.join(errors))
    finish = max((r['end'] for r in result), default=str(start))
    deadline = project.get('deadline')
    return dict(tasks=result, finish_exclusive=finish,
                deadline_missed=bool(deadline and day(finish) > day(deadline)+timedelta(days=1)),
                warnings=['Input durations/dependencies require expert confirmation; heuristic is not optimal.'])


def revise(project, changes, previous):
    """Apply only readiness delays; progress is submitted in the project itself."""
    updated = copy.deepcopy(project)
    by_id = {t['id']: t for t in updated['tasks']}
    for id_, value in changes.items():
        if id_ not in by_id or by_id[id_].get('status', 'pending') != 'pending':
            raise ValueError('Can delay only known pending tasks')
        t = by_id[id_]
        t['ready'] = str(max(day(value), day(t.get('ready', project['start']))))
    result = plan(updated)
    old = {r['id']: r for r in previous['tasks']}
    result['changes'] = [dict(id=r['id'], old_start=old[r['id']]['start'], new_start=r['start'],
                              old_end=old[r['id']]['end'], new_end=r['end'])
                         for r in result['tasks'] if r['id'] in old and
                         (r['start'], r['end']) != (old[r['id']]['start'], old[r['id']]['end'])]
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('project')
    parser.add_argument('--delays')
    args = parser.parse_args()
    try:
        with open(args.project, encoding='utf-8') as f:
            project = json.load(f)
        result = plan(project)
        if args.delays:
            with open(args.delays, encoding='utf-8') as f:
                result = revise(project, json.load(f), result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, 'Invalid project: ' + str(exc) + '\n')
