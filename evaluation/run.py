"""Run from project root: python -m evaluation.run"""
import argparse
import hashlib
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

FIELDS = ('length', 'width', 'height')
TOLERANCE = 0.001


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def score(case, raw, accepted, api_error=False):
    try:
        parsed = json.loads(raw) if raw is not None else None
    except (ValueError, TypeError):
        parsed = None
    valid = (isinstance(parsed, dict) and set(parsed) == set(FIELDS)
             and all(v is None or numeric(v) for v in parsed.values()))
    correct = {}
    for field in FIELDS:
        expected = case['expected'][field]
        value = parsed.get(field) if isinstance(parsed, dict) else None
        present = isinstance(parsed, dict) and field in parsed
        correct[field] = bool(present and (value is None if expected is None else
                              numeric(value) and abs(value - expected) <= TOLERANCE))
    unknown = [f for f in FIELDS if case['expected'][f] is None]
    invented = sum(isinstance(parsed, dict) and f in parsed and parsed[f] is not None for f in unknown)
    return dict(schema_valid=valid, field_correct=correct,
                exact_match=valid and all(correct.values()),
                action_correct=not api_error and valid and accepted == (case['expected_action']=='accept'),
                accepted=accepted, unknown_fields=len(unknown), invented_fields=invented)


def fraction(n, d):
    return n / d if d else None


def summarize(rows):
    n=len(rows)
    latencies=sorted(r['latency_seconds'] for r in rows)
    unknown=sum(r['score']['unknown_fields'] for r in rows)
    return dict(
        examples=n,
        api_errors=sum(r['api_error'] for r in rows),
        schema_valid_rate=fraction(sum(r['score']['schema_valid'] for r in rows),n),
        exact_match_rate=fraction(sum(r['score']['exact_match'] for r in rows),n),
        field_accuracy={f:fraction(sum(r['score']['field_correct'][f] for r in rows),n) for f in FIELDS},
        action_accuracy=fraction(sum(r['score']['action_correct'] for r in rows),n),
        unknown_field_count=unknown,
        invented_field_count=sum(r['score']['invented_fields'] for r in rows),
        unknown_field_accuracy=fraction(sum(r['score']['field_correct'][f] for r in rows for f in FIELDS if r['expected'][f] is None),unknown),
        mean_latency_seconds=fraction(sum(latencies),n),
        p95_latency_seconds=latencies[math.ceil(.95*n)-1] if n else None,
    )


def main():
    parser=argparse.ArgumentParser(description='Оценка реального извлечения размеров Groq')
    parser.add_argument('--dataset',type=Path,default=Path(__file__).with_name('rooms.json'))
    parser.add_argument('--output',type=Path,default=Path('evaluation_results')/datetime.now().strftime('%Y%m%d_%H%M%S'))
    parser.add_argument('--limit',type=int)
    parser.add_argument('--delay',type=float,default=1.0)
    args=parser.parse_args()
    if args.delay<0 or (args.limit is not None and args.limit<1):parser.error('delay >= 0, limit >= 1')
    data_bytes=args.dataset.read_bytes()
    cases=json.loads(data_bytes.decode('utf-8-sig'))
    if args.limit:cases=cases[:args.limit]
    from estimator import llm_client
    # Check dependencies/key before launching the dataset; no network call here.
    llm_client.get_groq_client()
    original=llm_client._request
    args.output.mkdir(parents=True,exist_ok=False)
    rows=[]
    for case in cases:
        captured={}
        def capture(*a,**kw):
            captured['prompt']=a[1] if len(a)>1 else kw.get('system')
            captured['raw']=original(*a,**kw)
            return captured['raw']
        start=time.perf_counter()
        error_type=None
        accepted=False
        try:
            with patch.object(llm_client,'_request',side_effect=capture):
                result=llm_client.extract_room_parameters(case['text'])
            # Same application bounds, even if an old local RoomData lacks them.
            accepted=all(numeric(result.get(f)) and 0<result[f]<=500 for f in FIELDS)
        except Exception as error:
            error_type=type(error).__name__
        elapsed=time.perf_counter()-start
        api_error='raw' not in captured
        row=dict(id=case['id'],category=case['category'],text=case['text'],expected=case['expected'],
                 expected_action=case['expected_action'],raw=captured.get('raw'),
                 prompt=captured.get('prompt'),error_type=error_type,api_error=api_error,
                 latency_seconds=elapsed,
                 score=score(case,captured.get('raw'),accepted,api_error))
        rows.append(row)
        with (args.output/'predictions.jsonl').open('a',encoding='utf-8') as out:
            out.write(json.dumps(row,ensure_ascii=False)+'\n')
        print(f"{case['id']}: exact={row['score']['exact_match']}, error={error_type}")
        if args.delay:time.sleep(args.delay)
    report=dict(created_utc=datetime.now(timezone.utc).isoformat(),
                model=os.getenv('GROQ_MODEL') or 'openai/gpt-oss-20b',
                dataset_sha256=hashlib.sha256(data_bytes).hexdigest(),
                llm_client_sha256=hashlib.sha256(Path(llm_client.__file__).read_bytes()).hexdigest(),
                tolerance_m=TOLERANCE,overall=summarize(rows),
                categories={c:summarize([r for r in rows if r['category']==c]) for c in sorted({r['category'] for r in rows})})
    (args.output/'metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report['overall'],ensure_ascii=False,indent=2))
    print('Отчёт:',args.output)


if __name__=='__main__':main()
