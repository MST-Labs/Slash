"""Offline project generator and failure-driven patch planner. No examination data."""
import json,re

LEVEL={"orders":1,"sync":2,"refunds":3}
LABELS={"orders":"L1  Order ledger","sync":"L2  Warehouse sync","refunds":"L3  Refund service"}
CONTRACT="Read every API page. Allow three attempts per page. Store the first delta per event ID exactly once. On exhaustion return 503 and leave no partial writes."
FILES=("api.py","repository.py","service.py")
SIGNALS=("duplicate write","missing page","transient failure")
# Edits include plausible but incorrect alternatives. Public execution selects repairs.
SQL=("INSERT OR REPLACE","INSERT OR IGNORE","INSERT OR IGNORE")
CURSOR=("None","reply['next']","reply['next'] if cursor == 0 else None")
ATTEMPTS=(1,2,3)

def generate(key,index,variant):
    if key not in LEVEL or type(index)!=int or not 0<=index<3**LEVEL[key] or not re.fullmatch("[a-f0-9]{8}",variant):
        raise ValueError("Invalid project")
    table=key+"_"+variant
    field=("events","data","items")[int(variant,16)%3]
    # Defects are injected into one more component at each successive level.
    insert=SQL[index%3]
    commit="db.commit()" if index%3!=2 else "pass  # omitted commit"
    cursor=CURSOR[index//3%3] if LEVEL[key]>=2 else "reply['next']"
    attempts=ATTEMPTS[index//9] if LEVEL[key]>=3 else 3
    api=f"""def fetch(request, offset, call):
    fault_at = request.get('fault_at', 0)
    if offset == fault_at and call < request['fault'] + fault_at // request['page']:
        return {{'status': 503}}
    end = offset + request['page']
    rows = request['rows']
    return {{'status': 200, '{field}': rows[offset:end], 'next': end if end < len(rows) else None}}
"""
    repo=f"""def setup(db):
    db.execute('CREATE TABLE {table} (event TEXT PRIMARY KEY, delta INTEGER NOT NULL)')

def save(db, rows):
    db.executemany('{insert} INTO {table} VALUES (?, ?)', rows)

def snapshot(db):
    return [list(row) for row in db.execute('SELECT event, delta FROM {table} ORDER BY event')]
"""
    service=f"""def solve(request, db):
    cursor, calls = 0, 0
    while cursor is not None:
        for attempt in range({attempts}):
            reply = fetch(request, cursor, calls)
            calls += 1
            if reply['status'] == 200:
                break
        if reply['status'] != 200:
            db.rollback()
            return {{'status': 503, 'count': 0, 'total': 0}}
        save(db, reply['{field}'])
        cursor = {cursor}
    {commit}
    rows = snapshot(db)
    return {{'status': 200, 'count': len(rows), 'total': sum(row[1] for row in rows)}}
"""
    return dict(zip(FILES,(api,repo,service)))

def programs(key):
    return [json.dumps(generate(key,i,"00000000"),sort_keys=True) for i in range(3**LEVEL[key])]

def diagnose(inputs,marks):
    failed=set()
    for x,passed in zip(inputs,marks):
        if not passed:
            failed.add(2 if x["fault"] else 1 if len(x["rows"])>x["page"] else 0)
    return sorted(failed)

def patches(key,index,signals):
    for signal in signals:
        if signal<LEVEL[key]:
            place=3**signal
            digit=index//place%3
            for alt in range(3):
                if alt!=digit:
                    yield index+(alt-digit)*place,signal


def repair(key,base,dev,run,hint):
    inputs=[x for x,_ in dev]
    selected=base
    marks=run("develop",[base],dev)[0]
    tried=1
    trace=[]
    for _ in range(LEVEL[key]):
        signals=diagnose(inputs,marks)
        if not signals:
            break
        edits=list(patches(key,selected,signals))
        if not edits:
            break
        # Try a previously verified lower-level edit first when the symptoms recur.
        reused=False
        if hint is not None:
            preferred=[e for e in edits if e[1]<LEVEL[key]-1
                       and e[0]//3**e[1]%3==hint//3**e[1]%3]
            if preferred:
                first=run("develop",[preferred[0][0]],dev)[0]
                tried+=1
                reused=sum(first)>sum(marks) and all(not a or b for a,b in zip(marks,first))
                if reused:
                    edits=preferred[:1]
                    results=[first]
        if not reused:
            results=run("develop",[n for n,_ in edits],dev)
            tried+=len(edits)
        valid=[i for i,new in enumerate(results) if sum(new)>sum(marks)
               and all(not a or b for a,b in zip(marks,new))]
        if not valid:
            break
        best=max(valid,key=lambda i:sum(results[i]))
        target,fault=edits[best]
        trace.append(dict(reused=reused,failure=SIGNALS[fault],source=selected,target=target,
                          before=sum(marks),after=sum(results[best]),alternatives=len(edits)))
        marks=results[best]
        selected=target
    return selected,tried,trace
